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

from . import VERSION, album, codes, files
from .banter import LINES, Banter
from .captain import FROM_MEMORY, UPSET, Captain, Line, Reply, Request, small_talk, thread, upset
from .config import Settings
from .database import upgrade
from .keeper import AT_ONCE, Keeper, Said
from .library import SUFFIXES, Library
from .people import NotSaved, People
from .providers import Brain, BrainUnavailable, TooLarge
from .recall import (ALL_ABOUT_ME, ASKS_MEMORY, EVERYTHING, FORGET, RELATED, REMEMBER, Meaning, closest, in_third_person, manners_in, spot)
from .residence import Residence
from .tools import Sources, Toolbox

log = logging.getLogger(__name__)

Image.MAX_IMAGE_PIXELS = 60_000_000
LIMIT = 1950
FOLLOW_UP_SECONDS = 180
HISTORY_SECONDS = 6 * 3600
LONGEST_HISTORY = 40
HINT_DAYS = 21
NOTICE = ("-# By the way, I remember things you tell me, so you don't have to repeat yourself. It stays on our own server. "
          "/memory shows it, fixes it or switches it off.")
HINT = "-# I know a bit more about your setup, but I keep that at home. /memory cloud lets my cleverer brain use it."
QUEUE = 4
CHATTER = re.compile(r"(?:lo+l+|lmf?ao+|ha(?:ha)+|ok(?:ay)?|k|yes|yeah|yep|no|nope|nah|nice|cool|brb|gg|same|true|wow|omg|\W+)[\s!.]*", re.I)
CANT_READ = "can't read: "
FILE_SECONDS = 1200
ABOUT_A_FILE = re.compile(r"\b(?:it|this|that|these|those|file|log|pdf|doc(?:ument)?|spreadsheet|sheet|csv|attach\w*|report|page|line|row|column|error|crash\w*)\b", re.I)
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


GREETING = (r"(?:(?:hey|hi|hiya|hello|oi|ok|okay|yo|so|right|al{1,2}right|all\s+right|alrite|now\s+then|ey\s+up|wotcha|sup|how\s+do"
            r"|(?:good\s+)?(?:morning|afternoon|evening|night)|evenin|mornin|cheers|ta|thanks|thank\s+you|nice\s+one|welcome\s+back)[\s,]+)?")


def without_name(text: str, names: set[str]) -> str:
    """'Dave, decode this' -> 'decode this'"""
    either = "|".join(sorted(map(re.escape, names), key=len, reverse=True))
    text = re.sub(rf"^\s*{GREETING}@?(?:{either})\b[\s,:!]*", "", text, count=1, flags=re.I)
    return re.sub(rf"\s*,\s*(?:{either})\s*([?!.]*)\s*$", r"\1", text, count=1, flags=re.I).strip()


def as_dave(text: str, names: set[str]) -> str:
    """'Good morning skipper' -> 'good morning dave', and 'Captain, roast me' -> 'roast me', to match his own lines."""
    either = "|".join(sorted(map(re.escape, names), key=len, reverse=True))
    text = re.sub(rf"@?\b(?:{either})\b", "dave", text, flags=re.I).strip()
    return re.sub(r"^dave\b[\s,:!.]*(?=\w)", "", text, count=1, flags=re.I)


def called_by_name(text: str, names: set[str]) -> bool:
    """'Captain, why...', 'hey cap ...' or '..., captain?', but not 'the captain said'."""
    text = text.strip()
    longest = sorted(map(re.escape, names), key=len, reverse=True)
    either = "|".join(longest)
    start = rf"{GREETING}@?(?:{either})\b(?!['’]|\s+(?:of|was|is|had|said|on)\b)"
    if re.match(start, text, re.I):
        return True
    return bool(re.search(rf",\s*(?:{either})\s*[?!.\s]*$", text, re.I))


def ago(when: float) -> str:
    days = (time.time() - when) / 86400
    return "Earlier today" if days < 0.6 else "Yesterday" if days < 1.6 else f"{days:.0f} days ago" if days < 14 else f"{days / 7:.0f} weeks ago" if days < 60 else f"{days / 30:.0f} months ago"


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
        upgrade(settings.database)
        self.library = Library(settings.database, settings.library_dir)
        self.people = People(settings.database)
        self.album = album.Album()
        self.banter = Banter(settings.swearing)
        self.tame = Banter(swearing=False)              # for people who'd rather he didn't swear
        self.signed: dict[int, int] = {}
        self.opened: dict[int, files.Posted] = {}       # files already read, so a second question is instant
        self.brain: Brain
        self.toolbox: Toolbox
        self.captain: Captain
        self.residence: Residence
        self.meaning: Meaning
        self.keeper: Keeper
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
        self.captain = Captain(self.settings, self.brain, self.toolbox, self.library, self.banter)
        self._start(self._watch_manuals())
        self._start(self.residence.run())
        home = next((m for m in (*self.settings.models, *self.settings.vision_models) if m.local), None)
        self.meaning = Meaning(self.http_session, home.url if home else "")
        self.keeper = Keeper(self.people, self.brain, self.meaning, home, self._conversation, lambda text: bool(UPSET.search(text)))
        self._start(self.keeper.run())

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
                reply = await self._about_memory(message, request)
                if not reply:
                    await self._recollect(message, request)
                    reply = self._without_ai(message, request) or await self.captain.answer(self.settings.name, request)
                    self._sign_off(message, request, reply)
                await self._take_in(message, request, reply)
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

    def _without_ai(self, message: discord.Message, request: Request) -> Reply | None:
        """Everything he can answer from code or his own lines: instant, free, and the same whichever model is running."""
        names = self._names(message.guild)
        said = without_name(message.content, names)
        exact = codes.answer(said, request.quoted.text if request.quoted else "")
        if exact:
            return Reply(exact)
        if request.note.startswith(CANT_READ):
            return Reply(request.note.removeprefix(CANT_READ))
        if request.is_him and len(request.text.split("\n")[0].split()) <= 7:
            return Reply(album.THATS_ME)
        if request.images or request.files or upset(request):
            return None
        kind = album.wanted(said)
        if request.loose_end or not request.manners.banter:
            return None
        if kind and (photo := self.album.pick(kind)):
            text = album.LOOKS if re.search(r"look\s+like|describe", said, re.I) else photo.says
            return Reply(text, photo=photo)
        line = (self.tame if request.manners.clean else self.banter).reply(as_dave(message.content, names), message.channel.id)
        return Reply(line) if line else None

    # Memory ------------------------------------------------------------------
    @staticmethod
    def is_open(channel) -> bool:
        """Whether everyone on the server can read this channel. If that can't be worked out, it counts as private."""
        try:
            if getattr(channel, "is_private", lambda: False)():
                return False
            return bool(channel.permissions_for(channel.guild.default_role).view_channel)
        except AttributeError:
            return False

    def _named(self, guild, name: str) -> int | None:
        """The one member who goes by this name, or nobody if it could be more than one."""
        found = {m.id for m in getattr(guild, "members", None) or [] if not m.bot and name.casefold() in
                 {m.display_name.casefold(), m.name.casefold(), m.display_name.split(" ")[0].casefold()}}
        return found.pop() if len(found) == 1 else None

    async def _save(self, message: discord.Message, fact: str, *, asked: bool, weight: int = 3) -> str:
        """Raises NotSaved with the reason."""
        person, open = message.author.id, self.is_open(message.channel)
        vector = (await self.meaning.of([fact]))[0]
        saved = await asyncio.to_thread(lambda: self.people.remember(person, fact, asked=asked, weight=weight, place=message.channel.id, open=open, vector=vector))
        related = RELATED.match(fact)
        if saved and related and (other := self._named(message.guild, related["name"])) and other != person:
            self.people.link(person, saved, other)
        return saved

    async def _about_memory(self, message: discord.Message, request: Request) -> Reply | None:
        """Remembering, forgetting and "what do you know about me", all done here so that none of it goes online."""
        said = without_name(message.content, self._names(message.guild))
        person = message.author.id
        if ALL_ABOUT_ME.fullmatch(said):
            facts = self.people.facts(person, message.channel.id)
            hidden = len(self.people.facts(person)) - len(facts)
            text = f"Right, {request.speaker}. Here's what's in my head:\n" + "\n".join(f"- {f.text}" for f in facts) if facts else "Not a lot yet, to be honest. Tell me what you fly."
            if hidden:
                text += "\nThere's a bit more from a private chat, which stays there. `/memory show` has the lot."
            return Reply(text if self.people.is_on(person) else "Your memory's off, so I'm not keeping anything. `/memory on` changes that.", FROM_MEMORY)
        match = FORGET.fullmatch(said)
        if match:
            if EVERYTHING.fullmatch(match["what"]):
                gone = self.people.forget(person)
                return Reply("Done. Clean slate. Who are you again?" if gone else "There was nothing in there anyway.")
            if match["what"].strip(" .!").lower() not in ("it", "that", "this"):
                gone = self.people.forget(person, match["what"])
                return Reply("Gone. Never heard of it." if gone else "I haven't got anything saved about that. `/memory show` has the list.")
        match = REMEMBER.fullmatch(said)
        if match and not upset(request):
            try:
                clear = spot(match["what"])
                facts = [f for f, _ in clear] if len(clear) == 1 and len(match["what"].split()) < 9 else [in_third_person(match["what"])]
                saved = [await self._save(message, fact, asked=True, weight=5) for fact in facts]
            except NotSaved as why:
                return Reply(f"I've not saved that: {why}.")
            return Reply("Noted, mate." if any(saved) else "Already had that one.", "-# Remembered: " + "; ".join(s for s in saved if s) if any(saved) else "")
        changed = manners_in(said)
        if changed:
            self.people.set_manners(person, **changed[0])
            return Reply(changed[1])
        return None

    async def _recollect(self, message: discord.Message, request: Request) -> None:
        """Bring back whatever he remembers that bears on this message."""
        person, place, guild = message.author.id, message.channel.id, message.guild.id if message.guild else 0
        request.manners = self.people.manners(person)
        request.cloud_ok = request.manners.cloud
        if not self.people.is_on(person):
            return
        said = without_name(message.content, self._names(message.guild))
        request.memory_question = bool(ASKS_MEMORY.search(said))
        topic = thread(request)
        facts, episodes = self.people.facts(person, place), self.people.episodes(person, guild, place)
        jokes = self.people.jokes(guild, place) if request.manners.banter and small_talk(request, "") else []
        meaning = (await self.meaning.of([topic]))[0] if episodes or jokes or len(facts) > 12 else None
        if len(facts) > 12:
            close = closest(topic, meaning, facts, lambda f: f.text, 8, 0.2)
            facts = [f for f in facts if f in close or f.slot in ("name", "main aircraft", "aircraft", "sim")][:14]
        request.about = [f.text for f in facts]
        near = closest(topic, meaning, episodes, lambda e: f"{e.summary} {e.unfinished}", 4 if request.memory_question else 2, 0.25 if request.memory_question else 0.42)
        if request.memory_question and not near:
            near = episodes[:2]
        for e in near:
            request.past.append(f"{ago(e.when)}: {e.summary}" + (f" Still to do: {e.unfinished}" if e.unfinished else ""))
            if not self.people.cleared("episode", e.id):
                request.home_only.add(request.past[-1])
        for joke in closest(topic, meaning, jokes, lambda j: j.text, 2, 0.42):
            request.in_jokes.append(joke.text)
            if not self.people.cleared("joke", joke.id):
                request.home_only.add(joke.text)
        lately = any(line.speaker == request.speaker and not line.mine for line in request.history)
        if not lately and not request.images and not request.files and len(said.split()) <= 7 and small_talk(request, "") and (left := self.people.loose_end(person, guild, place, request.speaker)):
            request.loose_end = left.unfinished
            if not self.people.cleared("episode", left.id):
                request.home_only.add(left.unfinished)
            self.people.asked_about(left.id)

    async def _take_in(self, message: discord.Message, request: Request, reply: Reply) -> None:
        """After answering: say that he remembers things, pick up anything clear, and look back at the chat later."""
        person = message.author.id
        if not self.people.is_on(person):
            return
        manners = self.people.manners(person)
        extra = ""
        if not manners.told:
            extra = NOTICE
            self.people.set_manners(person, told=True)
        elif reply.withheld and time.time() - manners.hinted > HINT_DAYS * 86400:
            extra = HINT
            self.people.set_manners(person, hinted=time.time())
        if extra and not upset(request):
            reply.footer = f"{reply.footer}\n{extra}" if reply.footer else extra
        if not upset(request) and not request.asked:
            for fact, weight in spot(without_name(message.content, self._names(message.guild))):
                try:
                    await self._save(message, fact, asked=False, weight=weight)
                except NotSaved:
                    pass
        self.keeper.heard(message.channel.id, message.guild.id if message.guild else 0, self.is_open(message.channel), message.id)

    async def _conversation(self, place: int, after: int) -> list[Said] | None:
        """A finished conversation, for the diary. Only people who have been told that he remembers things."""
        channel = self.get_channel(place)
        if channel is None:
            return None
        said = []
        try:
            async for old in channel.history(limit=300, after=discord.Object(after), oldest_first=True):
                mine = old.author.id == self.user.id
                if old.author.bot and not mine or not mine and not self.people.manners(old.author.id).told:
                    continue
                line = self._line(old)
                if line.text and not line.from_memory:
                    said.append(Said(old.id, 0 if mine else old.author.id, line.speaker, line.text))
                if len(said) == AT_ONCE:
                    break
        except discord.HTTPException as error:
            log.info("Couldn't look back at a conversation: %s", error)
            return None
        return said

    def _sign_off(self, message: discord.Message, request: Request, reply: Reply) -> None:
        """A running joke for the few people who have one. Kept off anything serious, sourced or coded."""
        lines = LINES["signoffs"].get(self.people.signoff(message.author.id) or "")
        plain = not (reply.footer or reply.photo or len(reply.text) > 500 or any(mark in reply.text for mark in ("```", "http", "Takeover")))
        if lines and plain and not upset(request):
            turn = self.signed[message.author.id] = self.signed.get(message.author.id, -1) + 1
            reply.text += "\n\n" + lines[turn % len(lines)]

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
            text = re.sub(r"\n-# (?:Sources|Looked up|Figures|Remembered|Couldn't confirm|From memory|By the way|I know a bit).*\Z", "", text, flags=re.S)
            text = re.sub(r"\s?(?:\[\d\])+", "", text)
        elif message.guild and message.guild.me:
            text = re.sub(rf"^@{re.escape(message.guild.me.display_name)}\s*", "", text)
        if any(self._is_picture(a) for a in message.attachments):
            text = (text + " [picture attached]").strip()
        for attachment in message.attachments:
            if files.readable(attachment.filename):
                text = (text + f" [posted a file: {files.scrub(attachment.filename)[:60]}]").strip()
        return text

    def _line(self, message: discord.Message) -> Line:
        speaker = re.sub(r"[\r\n:\[\]]+", " ", message.author.display_name).strip()[:32] or "Someone"
        mine = message.author.id == self.user.id
        return Line(speaker, self._clean(message), mine, mine and FROM_MEMORY in message.content)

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
        text = re.sub(r"\s*\[(?:picture attached|posted a file: [^\]]*)\]", "", current.text).strip()
        if owners.get(current.speaker, message.author.id) != message.author.id:
            current.speaker += f" ({message.author.name})"
        images, mine = await self._pictures(picture_from)
        note = ""
        if mine:
            note = f"The program has checked the picture, and it's one of your own photos: {mine.about}. React as yourself."
        elif images and re.search(r"\b(?:you|u|your|who|dave|harry|recogni[sz]e|familiar)\b", text, re.I):
            note = "The program has checked the picture, and it is not one of your own photos, so don't say it's you or Harry."
        posted, problem = await self._files(message, original, text)
        if problem:
            note = CANT_READ + problem
        if images:
            text += "\n(Look at the attached picture.)"
        trusted = bool(getattr(getattr(message.author, "guild_permissions", None), "manage_guild", False))
        return Request(history, current.speaker, text or ("(posted a file)" if posted else "(called your name)"), quoted, images,
                       speaker_id=message.author.id, files=posted, note=note, is_him=bool(mine), trusted=trusted,
                       asked=bool(re.search(r"\b(?:remember|don'?t forget|make a note)\b", text, re.I)), place=message.channel.id, open=self.is_open(message.channel))

    async def _files(self, message: discord.Message, original, text: str) -> tuple[list[files.Posted], str]:
        """The files this message is about: attached to it, to the one it replies to, or just posted by the same person."""
        def documents(source) -> list:
            return [a for a in source.attachments if not self._is_picture(a) and files.extension(a.filename)]

        found = documents(message) or (documents(original) if isinstance(original, discord.Message) else [])
        if not found and ABOUT_A_FILE.search(text):
            async for old in message.channel.history(limit=12, before=message):
                if (message.created_at - old.created_at).total_seconds() > FILE_SECONDS:
                    break
                if old.author.id == message.author.id and documents(old):
                    found = documents(old)
                    break
        posted, problems = [], []
        for attachment in found[:3]:
            if attachment.id in self.opened:
                posted.append(self.opened[attachment.id])
                continue
            try:
                if attachment.size > files.BIGGEST:
                    raise files.Unreadable("it's over 15 MB")
                if not files.readable(attachment.filename):
                    raise files.Unreadable("it isn't a type I can read. PDF, Word, Excel, CSV, code, text and logs are fine")
                file = await asyncio.to_thread(files.read, attachment.filename, await attachment.read())
            except files.Unreadable as error:
                problems.append(f"I can't read {files.scrub(attachment.filename)[:80]}: {error}.")
                continue
            except discord.HTTPException:
                problems.append(f"I couldn't download {attachment.filename[:80]} from Discord. Try posting it again.")
                continue
            if len(self.opened) >= 20:
                self.opened.pop(next(iter(self.opened)))
            self.opened[attachment.id] = file
            posted.append(file)
        # Only worth a mention when it was attached to this very message and there's nothing else to go on.
        return posted, " ".join(problems) if problems and not posted and documents(message) else ""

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

    @note.command(name="pending", description="Corrections that people have suggested, waiting for your OK")
    async def note_pending(interaction: discord.Interaction):
        rows = [f"**{i}** {t} ({a})" for i, a, t in bot.people.suggestions()]
        await interaction.response.send_message((split_message("\n".join(rows)) or ["Nothing waiting."])[0], **quiet)

    @note.command(name="approve", description="Teach Dave a suggested correction, for everyone")
    async def note_approve(interaction: discord.Interaction, number: int):
        row = bot.people.settle(number)
        if row:
            await asyncio.to_thread(bot.library.add_note, row[1], row[0])
        await interaction.response.send_message(f"Taught him: {row[1]}" if row else "There's no suggestion with that number.", **quiet)

    @note.command(name="reject", description="Throw away a suggested correction")
    async def note_reject(interaction: discord.Interaction, number: int):
        await interaction.response.send_message("Binned." if bot.people.settle(number) else "There's no suggestion with that number.", **quiet)

    @note.command(name="remove", description="Make Dave forget a note")
    async def note_remove(interaction: discord.Interaction, number: int):
        done = await asyncio.to_thread(bot.library.remove_note, number)
        await interaction.response.send_message(f"Forgotten note {number}." if done else "There's no note with that number.", **quiet)

    memory = app_commands.Group(name="memory", description="What Dave remembers about you (only you can see this)", guild_only=True)

    @memory.command(name="show", description="See everything Dave remembers about you")
    async def memory_show(interaction: discord.Interaction):
        person = interaction.user.id
        facts, manners = bot.people.facts(person), bot.people.manners(person)
        lines = [f"**{f.id}** {f.text}" + ("" if f.open else " *(from a private chat, so only used there)*") for f in facts]
        lines += [f"**{i}** Someone else told me: {t}" for i, _, t in bot.people.said_about(person)]
        chats = bot.people.episodes(person, interaction.guild_id or 0, interaction.channel_id or 0, 5)
        lines += [""] + [f"{ago(e.when)}: {e.summary}" for e in chats] if chats else []
        state = "on" if bot.people.is_on(person) else "OFF, so nothing is used or saved"
        lines += ["", f"Memory is {state}. It's kept on our own server"
                  + (", and you've let my online brain use it." if manners.cloud else ", and my online brain never sees it. `/memory cloud` changes that.")]
        await interaction.response.send_message(split_message("\n".join(lines))[0], **quiet)
        bot.people.set_manners(person, told=True)

    @memory.command(name="correct", description="Fix something Dave has got wrong about you")
    @app_commands.describe(number="The number from /memory show", text="What it should say, like: flies the PMDG 737")
    async def memory_correct(interaction: discord.Interaction, number: int, text: app_commands.Range[str, 3, 160]):
        try:
            done = bot.people.correct(interaction.user.id, number, in_third_person(text))
        except NotSaved as why:
            await interaction.response.send_message(f"I've not saved that: {why}.", **quiet)
            return
        await interaction.response.send_message(f"Fixed: {done}" if done else "I haven't got one of yours with that number.", **quiet)

    @memory.command(name="forget", description="Make Dave forget one thing about you, or everything")
    @app_commands.describe(number="The number from /memory show. Leave both out to forget everything, conversations included.", about="Or a word or two, like: Malta trip")
    async def memory_forget(interaction: discord.Interaction, number: int | None = None, about: app_commands.Range[str, 3, 100] | None = None):
        gone = bot.people.forget(interaction.user.id, about, number) or (number is not None and bot.people.unlink(interaction.user.id, number))
        await interaction.response.send_message("Forgotten." if gone else "There was nothing to forget.", **quiet)

    @memory.command(name="off", description="Stop Dave using or saving anything about you")
    async def memory_off(interaction: discord.Interaction):
        bot.people.switch(interaction.user.id, False)
        await interaction.response.send_message("Memory's off for you. What I already had is kept but not used. `/memory forget` deletes it.", **quiet)

    @memory.command(name="on", description="Let Dave remember things about you again")
    async def memory_on(interaction: discord.Interaction):
        bot.people.switch(interaction.user.id, True)
        await interaction.response.send_message("Memory's on for you.", **quiet)

    @memory.command(name="cloud", description="Choose whether Dave's online brain may use what he remembers about you")
    @app_commands.choices(allow=[app_commands.Choice(name="Yes, it can use my memories", value=1), app_commands.Choice(name="No, keep them at home", value=0)])
    async def memory_cloud(interaction: discord.Interaction, allow: app_commands.Choice[int]):
        bot.people.set_manners(interaction.user.id, cloud=bool(allow.value))
        await interaction.response.send_message(
            "Done. When a question goes to the online model, what I remember about you goes with it. The free model's provider logs what it's sent. `/memory cloud` turns this back off."
            if allow.value else "Done. What I remember about you stays on our own server.", **quiet)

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

    signoff = app_commands.Group(name="signoff", description="Dave's running-joke sign-offs", guild_only=True)

    @signoff.command(name="set", description="Give someone a running-joke sign-off (server managers only)")
    @app_commands.choices(style=[app_commands.Choice(name="Royal: 'As you wish, Your Majesty.'", value="royal"),
                                 app_commands.Choice(name="Charmer: 'Smooth as a freshly polished runway.'", value="charmer"),
                                 app_commands.Choice(name="None", value="none")])
    async def signoff_set(interaction: discord.Interaction, person: discord.Member, style: app_commands.Choice[str]):
        if not interaction.permissions.manage_guild:
            await interaction.response.send_message("Only people who manage the server can do that.", **quiet)
            return
        done = bot.people.set_signoff(person.id, None if style.value == "none" else style.value)
        await interaction.response.send_message(f"Done for {person.display_name}." if done else f"{person.display_name} has asked not to have one.", **quiet)

    @signoff.command(name="stop", description="Stop Dave using a sign-off with you")
    async def signoff_stop(interaction: discord.Interaction):
        bot.people.stop_signoff(interaction.user.id, True)
        await interaction.response.send_message("Fair enough, I'll behave.", **quiet)

    @signoff.command(name="allow", description="Let Dave use a sign-off with you again")
    async def signoff_allow(interaction: discord.Interaction):
        bot.people.stop_signoff(interaction.user.id, False)
        await interaction.response.send_message("Back in the good books.", **quiet)

    tree.add_command(signoff)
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
