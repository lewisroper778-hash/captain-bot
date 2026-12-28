"""The Discord side: when to speak, who said what, pictures, and the slash commands."""
from __future__ import annotations

import asyncio
import base64
import io
import logging
import re
import time
from collections import defaultdict, deque

import aiohttp
import discord
from discord import app_commands
from PIL import Image, ImageOps

from . import VERSION, album, codes
from .captain import Captain, Line, Reply, Request
from .config import Settings
from .library import SUFFIXES, Library
from .people import People
from .providers import Brain, BrainUnavailable, TooLarge
from .residence import Residence
from .tools import Sources, Toolbox

log = logging.getLogger(__name__)

Image.MAX_IMAGE_PIXELS = 60_000_000
LIMIT = 1950
FOLLOW_UP_SECONDS = 180
HISTORY_SECONDS = 6 * 3600
LONGEST_HISTORY = 40
QUEUE = 4
CHATTER = re.compile(r"(?:lo+l+|lmf?ao+|ha(?:ha)+|ok(?:ay)?|k|yes|yeah|yep|no|nope|nah|nice|cool|brb|gg|same|true|wow|omg|\W+)[\s!.]*", re.I)
CUSTOM_EMOJI = re.compile(r"<a?(:\w+:)\d+>")


def split_message(text: str, limit: int = LIMIT) -> list[str]:
    """Break long replies at sensible places and keep code blocks intact."""
    parts, fence = [], False
    text = text.strip()
    while text:
        room = limit - (4 if fence else 0) - 4
        if len(text) <= room:
            piece, text = text, ""
        else:
            cut = 0
            for mark in ("\n\n", "\n", ". ", " "):
                found = text.rfind(mark, room // 3, room)
                if found >= 0:
                    cut = found + len(mark)
                    break
            piece, text = text[:cut or room], text[cut or room:]
        opened = fence
        if piece.count("```") % 2:
            fence = not fence
        piece = ("```\n" if opened else "") + piece.strip("\n") + ("\n```" if fence else "")
        if piece.strip():
            parts.append(piece)
        text = text.lstrip("\n")
    return parts


GREETING = r"(?:(?:hey|hi|hiya|hello|oi|ok|okay|yo|so|right|morning|good\s+(?:morning|afternoon|evening)|evening|cheers|thanks)[\s,]+)?"


def without_name(text: str, names: set[str]) -> str:
    """'Dave, decode this' -> 'decode this'"""
    either = "|".join(sorted(map(re.escape, names), key=len, reverse=True))
    text = re.sub(rf"^\s*{GREETING}@?(?:{either})\b[\s,:!]*", "", text, count=1, flags=re.I)
    return re.sub(rf"\s*,\s*(?:{either})\s*([?!.]*)\s*$", r"\1", text, count=1, flags=re.I).strip()


def called_by_name(text: str, names: set[str]) -> bool:
    """'Captain, why...', 'hey cap ...' or '..., captain?', but not 'the captain said'."""
    text = text.strip()
    longest = sorted(map(re.escape, names), key=len, reverse=True)
    either = "|".join(longest)
    start = rf"(?:(?:hey|hi|hiya|hello|oi|ok|okay|yo|so|right|morning|good\s+(?:morning|afternoon|evening)|evening|cheers|thanks)[\s,]+)?@?(?:{either})\b(?!['’]|\s+(?:of|was|is|had|said|on)\b)"
    if re.match(start, text, re.I):
        return True
    return bool(re.search(rf",\s*(?:{either})\s*[?!.\s]*$", text, re.I))


def shrink_image(data: bytes) -> str:
    """Shrink a screenshot so that it is quick to send but instrument text stays readable."""
    with Image.open(io.BytesIO(data)) as image:
        image = ImageOps.exif_transpose(image)
        if image.mode in ("RGBA", "LA", "P"):
            image = image.convert("RGBA")
            flat = Image.new("RGB", image.size, "black")
            flat.paste(image, mask=image.getchannel("A"))
            image = flat
        image = image.convert("RGB")
        image.thumbnail((1600, 1600), Image.LANCZOS)
        out = io.BytesIO()
        image.save(out, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


class CaptainBot(discord.Client):
    def __init__(self, settings: Settings):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(intents=intents, allowed_mentions=discord.AllowedMentions.none(),
                         activity=discord.Activity(type=discord.ActivityType.listening, name="121.5"))
        self.settings = settings
        self.tree = app_commands.CommandTree(self)
        self.library = Library(settings.database, settings.library_dir)
        self.people = People(settings.database)
        self.album = album.Album()
        self.brain: Brain
        self.toolbox: Toolbox
        self.captain: Captain
        self.residence: Residence
        self.http_session: aiohttp.ClientSession | None = None
        self.started = time.time()
        self.locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
        self.waiting: dict[int, int] = defaultdict(int)
        self.recent: dict[int, deque[float]] = defaultdict(deque)
        self.talking_to: dict[int, tuple[int, float]] = {}
        self.jobs: set[asyncio.Task] = set()
        self.synced = False
        add_commands(self)

    async def setup_hook(self) -> None:
        self.http_session = aiohttp.ClientSession()
        self.brain = Brain(self.http_session, local_context=self.settings.local_context, local_threads=self.settings.local_threads)
        self.residence = Residence(self.http_session, self.settings, self.brain)
        self.toolbox = Toolbox(self.http_session, self.settings, self.library, self.brain, self.people)
        self.captain = Captain(self.settings, self.brain, self.toolbox, self.library)
        self._start(self._watch_manuals())
        self._start(self.residence.run())

    def _start(self, work) -> None:
        task = asyncio.create_task(work)
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)

    async def close(self) -> None:
        for job in list(self.jobs):
            job.cancel()
        await super().close()
        if self.http_session:
            await self.http_session.close()

    async def _watch_manuals(self) -> None:
        """Pick up files dropped straight into the manuals folder."""
        while True:
            try:
                for line in await asyncio.to_thread(self.library.sync):
                    log.info("Manuals: %s", line)
            except Exception:
                log.exception("Couldn't check the manuals folder")
            await asyncio.sleep(300)

    async def on_ready(self) -> None:
        log.info("Signed in as %s in %s server(s). Models: %s", self.user, len(self.guilds),
                 ", ".join(m.label for m in self.settings.models))
        if self.synced:
            return
        self.synced = True
        for guild in self.guilds:
            await self._sync(guild)
        await self._clear_old_commands()

    async def on_guild_join(self, guild: discord.Guild) -> None:
        await self._sync(guild)

    async def _sync(self, guild: discord.Guild) -> None:
        # Commands registered per server show up straight away.
        try:
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        except discord.HTTPException as error:
            log.warning("Couldn't register slash commands in %s: %s", guild.id, error)

    async def _clear_old_commands(self) -> None:
        """This Discord account belonged to the old Dave. His account-wide commands would show up but never answer.

        The old Dave registers them again by himself if he is ever started again.
        """
        try:
            old = await self.http.get_global_commands(self.application_id)
            if old:
                await self.http.bulk_upsert_global_commands(self.application_id, [])
                log.info("Tidied away %s commands from the previous bot", len(old))
        except discord.HTTPException as error:
            log.warning("Couldn't tidy the previous bot's commands: %s", error)

    # Deciding whether to speak ---------------------------------------------
    def _names(self, guild: discord.Guild | None) -> set[str]:
        me = guild.me.display_name if guild and guild.me else self.user.display_name
        # Called Dave whatever his Discord name is dressed up as ("Dodgy Dave", "Captain Dave").
        names = {"captain", "skipper", self.settings.name, me, *self.settings.extra_names}
        return {n for n in names if n}

    def is_for_me(self, message: discord.Message) -> bool:
        if message.author.bot or message.type not in (discord.MessageType.default, discord.MessageType.reply):
            return False
        if message.guild is None:
            return self.settings.allow_dms
        if self.user in message.mentions:
            return True
        original = message.reference.resolved if message.reference else None
        if isinstance(original, discord.Message):
            # A reply to someone else is their conversation, unless it names the captain.
            if original.author.id == self.user.id:
                return True
            return called_by_name(message.content, self._names(message.guild))
        if message.mentions or message.role_mentions or message.mention_everyone:
            return called_by_name(message.content, self._names(message.guild))
        if called_by_name(message.content, self._names(message.guild)) or re.match(r"(?:hey\s+)?cap[\s,!?]", message.content + " ", re.I):
            return True
        if not message.attachments and CHATTER.fullmatch(CUSTOM_EMOJI.sub("", message.content).strip() or "."):
            return False
        channel = message.channel
        if channel.id in self.settings.channel_ids or getattr(channel, "parent_id", None) in self.settings.channel_ids:
            return True
        person, when = self.talking_to.get(channel.id, (0, 0.0))
        return person == message.author.id and time.monotonic() - when < FOLLOW_UP_SECONDS

    async def on_message(self, message: discord.Message) -> None:
        if message.author.id == self.user.id:
            return
        if not self.is_for_me(message):
            # Someone else has spoken, so an unaddressed follow-up is no longer clearly for the captain.
            self.talking_to.pop(message.channel.id, None)
            return
        now = time.monotonic()
        times = self.recent[message.author.id]
        while times and now - times[0] > 60:
            times.popleft()
        if len(times) >= self.settings.per_user_per_minute or self.waiting[message.channel.id] >= QUEUE:
            await self._react(message, "⏳")
            return
        times.append(now)
        self.waiting[message.channel.id] += 1
        try:
            async with self.locks[message.channel.id]:
                await self._reply_to(message)
        finally:
            self.waiting[message.channel.id] -= 1

    @staticmethod
    async def _react(message: discord.Message, emoji: str) -> None:
        try:
            await message.add_reaction(emoji)
        except discord.HTTPException:
            pass

    async def _reply_to(self, message: discord.Message) -> None:
        try:
            async with message.channel.typing():
                request = await self._gather(message)
                exact = codes.answer(without_name(message.content, self._names(message.guild)), request.quoted.text if request.quoted else "")
                if exact:
                    reply = Reply(exact)
                else:
                    reply = await self._answer(request)
        except BrainUnavailable as error:
            log.warning("No answer: %s", error)
            reply = Reply(self._apology(error))
        except discord.Forbidden:
            log.warning("Missing permissions in channel %s", message.channel.id)
            return
        except Exception:
            log.exception("Couldn't answer a message")
            reply = Reply("Something's failed on my side there, not yours. Give it another go in a minute.")
        text = reply.text + (f"\n{reply.footer}" if reply.footer else "")
        for index, part in enumerate(split_message(text)):
            try:
                if index == 0 and reply.photo:
                    try:
                        await message.reply(part, mention_author=False, file=discord.File(reply.photo.path))
                    except discord.Forbidden:
                        await message.reply("I'd show you, but I'm not allowed to attach files in this channel.", mention_author=False)
                elif index == 0:
                    await message.reply(part, mention_author=False, suppress_embeds=True)
                else:
                    await message.channel.send(part, suppress_embeds=True)
            except discord.NotFound:
                await message.channel.send(part, suppress_embeds=True)
            except discord.HTTPException as error:
                if index == 0 and error.code == 50035:      # the question was deleted meanwhile
                    await message.channel.send(part, suppress_embeds=True)
                else:
                    log.warning("Couldn't send a reply: %s", error)
                    return
        self.talking_to[message.channel.id] = (message.author.id, time.monotonic())

    async def _answer(self, request: Request) -> Reply:
        try:
            reply = await self.captain.answer(self.settings.name, request)
        except BrainUnavailable:
            if not request.photo:
                raise
            reply = Reply("There you go.")          # the photo still goes, even with nothing to say about it
        reply.photo = request.photo
        return reply

    @staticmethod
    def _apology(error: BrainUnavailable) -> str:
        wait = error.retry_after
        if wait and wait > 90:
            when = f"<t:{int(time.time() + wait)}:R>"
            return f"I've used up my AI allowance for now. I should be back {when}. `/metar` still works in the meantime."
        if wait:
            return f"Busy on the radio. Ask me again in about {int(wait) + 1} seconds."
        return "I can't reach my AI service at the moment. Try again in a couple of minutes. `/metar` still works."

    # Reading the room --------------------------------------------------------
    def _clean(self, message: discord.Message) -> str:
        text = CUSTOM_EMOJI.sub(r"\1", message.clean_content).strip()
        if message.author.id == self.user.id:
            text = re.sub(r"\n-# (?:Sources|Looked up|Figures|Remembered).*\Z", "", text, flags=re.S)
            text = re.sub(r"\s?(?:\[\d\])+", "", text)
        elif message.guild and message.guild.me:
            text = re.sub(rf"^@{re.escape(message.guild.me.display_name)}\s*", "", text)
        if any(self._is_picture(a) for a in message.attachments):
            text = (text + " [picture attached]").strip()
        return text

    def _line(self, message: discord.Message) -> Line:
        speaker = re.sub(r"[\r\n:\[\]]+", " ", message.author.display_name).strip()[:32] or "Someone"
        return Line(speaker, self._clean(message), message.author.id == self.user.id)

    @staticmethod
    def _is_picture(attachment: discord.Attachment) -> bool:
        return (attachment.content_type or "").split(";")[0] in {"image/png", "image/jpeg", "image/webp", "image/gif"}

    async def _gather(self, message: discord.Message) -> Request:
        history, quoted, picture_from = [], None, message
        owners: dict[str, int] = {}
        original = message.reference.resolved if message.reference else None
        async for old in message.channel.history(limit=LONGEST_HISTORY + 6, before=message):
            if (message.created_at - old.created_at).total_seconds() > HISTORY_SECONDS:
                break
            if old.author.bot and old.author.id != self.user.id:
                continue
            line = self._line(old)
            if not line.mine and owners.setdefault(line.speaker, old.author.id) != old.author.id:
                line.speaker += f" ({old.author.name})"             # two people using the same display name
            if line.text:
                history.append(line)
            # "What's this?" straight after posting a screenshot
            if (picture_from is message and not self._has_picture(message) and old.author.id == message.author.id
                    and self._has_picture(old) and (message.created_at - old.created_at).total_seconds() < 180):
                picture_from = old
        history.reverse()
        if isinstance(original, discord.Message):
            quoted = self._line(original)
            if self._has_picture(original) and not self._has_picture(message):
                picture_from = original
        current = self._line(message)
        text = re.sub(r"\s*\[picture attached\]$", "", current.text)
        if owners.get(current.speaker, message.author.id) != message.author.id:
            current.speaker += f" ({message.author.name})"
        images, mine = await self._pictures(picture_from)
        note, photo = "", None
        if mine:
            note = f"The program has checked the picture, and it's one of your own photos: {mine.about}. React as yourself."
        elif images and re.search(r"\b(?:you|u|your|who|dave|harry|recogni[sz]e|familiar)\b", text, re.I):
            note = "The program has checked the picture, and it is not one of your own photos, so don't say it's you or Harry."
        elif not images and (kind := album.wanted(without_name(text, self._names(message.guild)))) and (photo := self.album.pick(kind)):
            note = (f"You're attaching this photo to your reply: {photo.about}. Write one or two short lines to go with it, as yourself"
                    + (", saying what you look like." if re.search(r"look\s+like|describe", text, re.I) else "."))
        if images:
            text += "\n(Look at the attached picture.)"
        on = self.people.is_on(message.author.id)
        about = [fact for _, fact in self.people.facts(message.author.id)] if on else []
        return Request(history, current.speaker, text or "(called your name)", quoted, images, speaker_id=message.author.id,
                       about=about, photo=photo, note=note)

    def _has_picture(self, message: discord.Message) -> bool:
        return any(self._is_picture(a) for a in message.attachments)

    async def _pictures(self, message: discord.Message) -> tuple[list[str], album.Photo | None]:
        """The pictures ready to send to the model, and which of his own photos is among them, if any."""
        images, mine = [], None
        for attachment in [a for a in message.attachments if self._is_picture(a)][:self.settings.max_images]:
            if attachment.size > 20_000_000:
                continue
            try:
                data = await attachment.read()
                images.append(await asyncio.to_thread(shrink_image, data))
                mine = mine or await asyncio.to_thread(self.album.recognise, data)
            except (discord.HTTPException, OSError, ValueError, Image.DecompressionBombError) as error:
                log.info("Couldn't use a picture: %s", type(error).__name__)
        return images, mine


def add_commands(bot: CaptainBot) -> None:
    tree = bot.tree
    quiet = {"ephemeral": True}

    @tree.command(name="metar", description="Live weather and runway winds for an airport (doesn't use the AI)")
    @app_commands.describe(airport="ICAO code, for example EGLL. Up to 4, separated by spaces.")
    async def metar(interaction: discord.Interaction, airport: app_commands.Range[str, 4, 40]):
        await interaction.response.defer(thinking=True)
        text = await bot.toolbox.airport_weather(Sources(), airport)
        text = re.sub(r"\[S\d+\] ", "", text).replace("Error: ", "")
        text = re.sub(r"Say live weather.*", "Try again shortly.", text)
        for part in split_message(text):
            await interaction.followup.send(part)

    @tree.command(name="status", description="How Dave is doing: AI allowance, manuals and version")
    async def status(interaction: discord.Interaction):
        lines = [f"**{bot.settings.name}** v{VERSION}, "
                 f"on duty since <t:{int(bot.started)}:R>"]
        for model in bot.settings.models:
            rest = bot.brain.rest_left(model)
            state = f"back <t:{int(time.time() + rest)}:R>" if rest else "ready"
            if model.local:
                state = "on the TrueNAS, " + bot.residence.state
            lines.append(f"`{model.name}`: {state}, {bot.brain.used[model.label]} requests"
                         + (f" and {bot.brain.tokens[model.label]:,} tokens" if bot.brain.tokens[model.label] else "") + " today")
        if bot.residence.others:
            lines.append(f"Also in Ollama's memory: {', '.join(bot.residence.others)}. Is the original Dave still running?")
        lines.append("Web search: " + ("Tavily" if bot.settings.tavily_key else "Groq browser" if bot.settings.groq_key else "off"))
        lines.append("Pictures: " + ("on" if bot.settings.vision_models and bot.settings.max_images else "off"))
        lines.append(f"Photos of himself: {len(bot.album.photos)}")
        books = bot.library.manuals()
        lines.append(f"Manuals: {sum(not p for *_, p in books)} · Notes: {len(bot.library.notes())}")
        await interaction.response.send_message("\n".join(lines), **quiet)

    manual = app_commands.Group(name="manual", description="Dave's aircraft manuals", guild_only=True,
                                default_permissions=discord.Permissions(manage_guild=True))

    @manual.command(name="add", description="Give Dave a manual to read (PDF or text file)")
    async def manual_add(interaction: discord.Interaction, file: discord.Attachment):
        name = re.sub(r"[^\w .()+-]", "_", file.filename).strip(". ")[:120]
        if "." not in name or "." + name.rsplit(".", 1)[-1].lower() not in SUFFIXES:
            await interaction.response.send_message("I can read PDF, TXT and MD files.", **quiet)
            return
        await interaction.response.defer(thinking=True, ephemeral=True)
        target = bot.library.folder / name
        try:
            data = await file.read()
            await asyncio.to_thread(target.write_bytes, data)
            report = await asyncio.to_thread(bot.library.sync)
        except (discord.HTTPException, OSError):
            log.exception("Couldn't save a manual")
            await interaction.followup.send("I couldn't save that file.", **quiet)
            return
        mine = [r for r in report if name in r]
        await interaction.followup.send(mine[0] + "." if mine else f"I already have {name}.", **quiet)

    @manual.command(name="list", description="Which manuals Dave has")
    async def manual_list(interaction: discord.Interaction):
        books = bot.library.manuals()
        text = "\n".join(f"- {n} " + (f"(can't use it: {p})" if p else f"({c} page{'s' if c != 1 else ''})") for n, c, p in books)
        await interaction.response.send_message((text or "No manuals yet. Add one with `/manual add`.")[:LIMIT], **quiet)

    @manual.command(name="remove", description="Take a manual away and delete its file")
    async def manual_remove(interaction: discord.Interaction, name: str):
        await interaction.response.defer(ephemeral=True)
        done = await asyncio.to_thread(bot.library.remove_manual, name)
        await interaction.followup.send(f"Removed {name}." if done else "I don't have a manual with that name.", **quiet)

    @manual_remove.autocomplete("name")
    async def manual_names(_: discord.Interaction, typed: str):
        return [app_commands.Choice(name=n[:100], value=n) for n, *_ in bot.library.manuals()
                if typed.lower() in n.lower() and len(n) <= 100][:25]

    note = app_commands.Group(name="note", description="Facts and corrections Dave should remember", guild_only=True,
                              default_permissions=discord.Permissions(manage_guild=True))

    @note.command(name="add", description="Teach Dave something, or correct him")
    @app_commands.describe(text="For example: Our Fenix A320 needs the EFB ground power on before the APU will start.")
    async def note_add(interaction: discord.Interaction, text: app_commands.Range[str, 5, 1000]):
        ident = await asyncio.to_thread(bot.library.add_note, text, interaction.user.display_name)
        await interaction.response.send_message(f"Noted ({ident}): {text}")

    @note.command(name="list", description="What Dave has been taught")
    async def note_list(interaction: discord.Interaction):
        rows = [f"**{i}** {t[:180]} ({a})" for i, a, t in bot.library.notes()]
        parts = split_message("\n".join(rows)) or ["No notes yet. Add one with `/note add`."]
        await interaction.response.send_message(parts[0], **quiet)

    @note.command(name="remove", description="Make Dave forget a note")
    async def note_remove(interaction: discord.Interaction, number: int):
        done = await asyncio.to_thread(bot.library.remove_note, number)
        await interaction.response.send_message(f"Forgotten note {number}." if done else "There's no note with that number.", **quiet)

    memory = app_commands.Group(name="memory", description="What Dave remembers about you (only you can see this)", guild_only=True)

    @memory.command(name="show", description="See what Dave remembers about you")
    async def memory_show(interaction: discord.Interaction):
        facts = bot.people.facts(interaction.user.id)
        text = "\n".join(f"**{i}** {t}" for i, t in facts) or "Nothing yet. Tell me something like \"Dave, remember I fly the Fenix A320\"."
        if not bot.people.is_on(interaction.user.id):
            text = "Your memory is off, so I'm not using or saving anything.\n" + text
        await interaction.response.send_message(split_message(text)[0], **quiet)

    @memory.command(name="forget", description="Make Dave forget one thing about you, or everything")
    @app_commands.describe(number="The number from /memory show. Leave it out to forget everything.")
    async def memory_forget(interaction: discord.Interaction, number: int | None = None):
        gone = bot.people.forget(interaction.user.id, ident=number)
        await interaction.response.send_message(f"Forgotten ({gone})." if gone else "There was nothing to forget.", **quiet)

    @memory.command(name="off", description="Stop Dave using or saving anything about you")
    async def memory_off(interaction: discord.Interaction):
        bot.people.switch(interaction.user.id, False)
        await interaction.response.send_message("Memory's off for you. What I already had is kept but not used. `/memory forget` deletes it.", **quiet)

    @memory.command(name="on", description="Let Dave remember things about you again")
    async def memory_on(interaction: discord.Interaction):
        bot.people.switch(interaction.user.id, True)
        await interaction.response.send_message("Memory's on for you.", **quiet)

    choices = [app_commands.Choice(name=c.name, value=c.name) for c in codes.CODES]

    @tree.command(name="decode", description="Decode Morse, binary, Base64, ciphers and more")
    @app_commands.describe(text="The code to decode", kind="Leave this out and I'll work it out", key="The shift for Caesar, or the key word for Vigenère")
    @app_commands.choices(kind=choices)
    async def decode(interaction: discord.Interaction, text: app_commands.Range[str, 1, 3000], kind: app_commands.Choice[str] | None = None,
                     key: app_commands.Range[str, 1, 40] = ""):
        answer = codes.decode(codes.BY_NAME[kind.value], text, key) if kind else codes.answer("decode this: " + text)
        await interaction.response.send_message(answer or "I can't tell what that is. Pick the kind and try again.")

    @tree.command(name="encode", description="Turn text into Morse, binary, Base64, a cipher and more")
    @app_commands.describe(text="The text to encode", key="The shift for Caesar, or the key word for Vigenère")
    @app_commands.choices(kind=choices)
    async def encode(interaction: discord.Interaction, text: app_commands.Range[str, 1, 1500], kind: app_commands.Choice[str],
                     key: app_commands.Range[str, 1, 40] = ""):
        await interaction.response.send_message(codes.encode(codes.BY_NAME[kind.value], text, key))

    async def translated(interaction: discord.Interaction, text: str, language: str, private: bool) -> None:
        await interaction.response.defer(thinking=True, ephemeral=private)
        try:
            answer = await bot.captain.translate(text, language)
        except (BrainUnavailable, TooLarge):
            answer = "I can't get to my translator at the moment. Try again in a minute."
        for part in split_message(answer):
            await interaction.followup.send(part, ephemeral=private)

    @tree.command(name="translate", description="Translate something into another language")
    @app_commands.describe(text="What to translate", to="The language you want. English if you leave it out.")
    async def translate(interaction: discord.Interaction, text: app_commands.Range[str, 1, 1800], to: app_commands.Range[str, 2, 40] = "English"):
        await translated(interaction, text, re.sub(r"[^\w ()-]", "", to), False)

    @tree.context_menu(name="Translate to English")
    async def translate_message(interaction: discord.Interaction, message: discord.Message):
        if not message.content.strip():
            await interaction.response.send_message("There's no text in that message.", **quiet)
            return
        await translated(interaction, message.clean_content, "English", True)

    tree.add_command(memory)
    tree.add_command(manual)
    tree.add_command(note)

    @tree.error
    async def failed(interaction: discord.Interaction, error: app_commands.AppCommandError):
        log.error("Command failed", exc_info=error)
        send = interaction.followup.send if interaction.response.is_done() else interaction.response.send_message
        try:
            await send("That didn't work. The details are in the bot's log.", **quiet)
        except discord.HTTPException:
            pass
