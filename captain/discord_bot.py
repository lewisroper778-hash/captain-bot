"""The Discord side: when to speak, who said what, pictures, and the slash commands."""
from __future__ import annotations

import asyncio
import base64
import datetime as dt
import io
import logging
import os
import random
import re
import time
from collections import Counter, defaultdict, deque
from dataclasses import replace
from pathlib import Path

import aiohttp
import discord
from discord import app_commands
from PIL import Image, ImageOps

from . import VERSION, album, codes, doing, family, files, human, jobs, languages, learned, pictures, plans, quality, routing, thinking
from .attention import LEVELS, NEEDED, REACTION, SENSITIVITY, WAIT, Attention, Decision, Heard, Setting, inviting
from .banter import LINES, Banter
from .captain import LOOK_UP, TECH, TROUBLE, UPSET, Captain, Line, Reply, Request, Trace, between, route_of, small_talk, thread, upset, weigh
from .config import Settings
from .database import upgrade
from .exam import QUIET, SIZES, Exam
from .index import EPISODE, EVENT, FACT, PLAN, words
from .jobs import Jobs
from .keeper import AT_ONCE, Keeper, Said
from .learned import plainer
from .library import SUFFIXES, Library
from .meaning import Meaning
from .names import read as read_name
from .people import SENSITIVE, Memory, NotSaved, People
from .privacy import MARK, private
from .providers import TALLY, HomeAsleep, Tally, Brain, BrainUnavailable, TooLarge
from .reading import Reading, young
from .recall import (ALL_ABOUT_ME, ASKS_MEMORY, ASKS_MINE, ENOUGH, EVERYTHING, FORGET, PAST, RELATED, REMEMBER, SURE, TIMELINE, TRIED, WHEN_IS, ago, because, best_first, describe, happened, in_third_person, joking, manners_in, moaning_about, retell, spot, temporary)
from .residence import Residence
from .social import GREETING, NODS, QUOTE, THANKS, asked_about, for_somebody, meant_for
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
HINT = "-# My online brain answers questions like this one, and it isn't allowed to see what I know about you. Mention your aircraft or kit and I can be more exact."
ASK_FIRST = 10                  # forgetting more than this needs an "I'm sure"
PAGE = 20                       # facts on a page of /memory show
SPONTANEOUS = 0.3               # how often a quiet hello gets something from the past
AWAY = 12                       # days without a word before he says he's noticed
PATIENCE = 2.5                  # seconds to wait after a bare "Dave" for the rest of it, and up to four times that while they're still typing
OPENING = re.compile(r"(?:mate|listen|question|quick (?:one|question)|help|guess what|right|so|oi|you there|got a (?:sec|minute|question)|need (?:some |a bit of )?help|can (?:i|you)|\W)*\W*", re.I)
LAUGHS = re.compile(r"\W*(?:lo+l+|lma?f?a+o+|rofl|ha(?:ha)+h?|he(?:he)+|pmsl|that(?:'?s| is) (?:funny|brilliant|gold|class)|brilliant|dead|crying|i'?m (?:dead|crying|dying))\b|^[\s\U0001f602\U0001f923\U0001f480\U0001f62d\U0001f639]+$", re.I)
LAUGHING = {"😂", "🤣", "💀", "😹", "😆"}
HIS_VIEW = re.compile(r"\b(?:what do you (?:think|reckon|make) (?:of|about|to)|(?:do|don'?t) you (?:like|rate|prefer|hate|love|reckon)|(?:what'?s|who'?s|which is|what is) (?:your fav\w*|the best|the worst|better)|are .{2,40} any good|(?:over|under)rated)\b|\bor\b[^?]{2,25}\?\s*$", re.I)
DONE = re.compile(r"\b(?:finally|just|all|now)?\s*(?:fixed|sorted|finished|done|fitted|found|passed|booked|built|installed|completed|replaced|ordered|sent|handed in|put (?:up|in|together))\b", re.I)
SWEARS = re.compile(r"\b(?:\w*fuck\w*|shit\w*|bollocks|bastard\w*|wank\w*|cunt\w*|twat\w*|arse\w*|piss\w*|bloody|bellend\w*|dick\w*)\b", re.I)
QUEUE = 4
CANT_READ = "can't read: "
FILE_SECONDS = 1200
PICTURE_SECONDS = 1800               # how long after posting one "enhance that" can still mean it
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


def without_name(text: str, names: set[str], others=()) -> str:
    """'Dave, decode this' -> 'decode this', and 'what do you reckon dvae?' -> 'what do you reckon?'"""
    either = "|".join(sorted(map(re.escape, names), key=len, reverse=True))
    text = read_name(QUOTE.sub("", text), names, others).text
    text = re.sub(rf"^\s*{GREETING}@?(?:{either})\b[\s,:!]*", "", text, count=1, flags=re.I)
    return read_name(text, names, others).rest


def as_dave(text: str, names: set[str], others=()) -> str:
    """'Good morning skipper' -> 'good morning dave', and 'Captain, roast me' -> 'roast me', to match his own lines."""
    either = "|".join(sorted(map(re.escape, names), key=len, reverse=True))
    text = re.sub(rf"@?\b(?:{either})\b", "dave", read_name(text, names, others).text, flags=re.I).strip()
    return re.sub(r"^dave\b[\s,:!.]*(?=\w)", "", text, count=1, flags=re.I)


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
        self.exam: Exam
        self.last_heard = 0.0
        self.http_session: aiohttp.ClientSession | None = None
        self.started = time.time()
        self.locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
        self.waiting: dict[int, int] = defaultdict(int)
        self.recent: dict[int, deque[float]] = defaultdict(deque)
        self.talking_to: dict[int, tuple[int, float]] = {}
        self.attention = Attention()
        self.hanging: dict[int, tuple[discord.Message, float, float]] = {}       # a question to the room in each channel, when it was asked, and when he'll answer it if nobody else has
        self.around: dict[int, dict[str, int]] = defaultdict(dict)      # who has been talking in each channel, by name. Only in memory, so gone when he restarts
        self.half_said: dict[tuple[int, int], list[discord.Message]] = {}                  # "Dave", waiting for the rest
        self.opened_with: dict[int, list[discord.Message]] = {}
        self.typing_at: dict[tuple[int, int], float] = {}
        self.patience = PATIENCE
        self.which_day: dict[tuple[int, int], tuple[plans.Plan, float]] = {}      # a plan he has asked the date of, by channel and person, until it's answered or they've moved on
        self.gentle: dict[int, float] = {}                              # channels where somebody has just been having a hard time, and since when
        self.jokes_told: dict[int, tuple[int, str, float, set[int], list[tuple[int, int]]]] = {}       # per channel: who his last line was for, what sort it was, when, its messages, and the memories in it
        self.jobs: set[asyncio.Task] = set()
        self.last_want = doing.Want()
        self.opener = ""                                                # how he last handed a picture back
        self.doing = Jobs()                                             # the last thing he did for each person, so that "try again" means something. Only in memory
        self.synced = False
        add_commands(self)

    async def setup_hook(self) -> None:
        self.http_session = aiohttp.ClientSession()
        self.brain = Brain(self.http_session, local_context=self.settings.local_context, local_threads=self.settings.local_threads)
        self.brain.remember_use(self.people.used_today(), self.people.use)
        self.residence = Residence(self.http_session, self.settings, self.brain)
        self.toolbox = Toolbox(self.http_session, self.settings, self.library, self.brain, self.people)
        self.captain = Captain(self.settings, self.brain, self.toolbox, self.library, self.banter)
        self._start(self._watch_manuals())
        self._start(self.residence.run())
        home = next((m for m in (*self.settings.models, *self.settings.vision_models) if m.local), None)
        self.meaning = self.captain.meaning = Meaning.inside()
        self.keeper = Keeper(self.people, self.brain, self.meaning, home, self._conversation, lambda text: bool(UPSET.search(text)),
                             character=self.captain.opening(self.settings.name))
        self.keeper.knowledge = self.toolbox.knowledge
        self._start(self.keeper.run())
        self.exam = Exam(self.people, self.captain, self.meaning, self._busy)
        self._start(self.exam.run())
        self._start(self._keep_tending())

    def _busy(self) -> bool:
        """Whether anybody has needed him in the last couple of minutes."""
        return time.monotonic() - self.last_heard < QUIET or any(self.waiting.values())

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
        await asyncio.to_thread(self.people.settle_servers, {c.id: g.id for g in self.guilds for c in (*g.channels, *g.threads)}, self.guilds[0].id if len(self.guilds) == 1 else 0)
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

    def _others(self, message: discord.Message) -> list[str]:
        """The people who have been about, apart from whoever this is."""
        return [name for name, person in self.around[message.channel.id].items() if person != message.author.id]

    def _said(self, message: discord.Message) -> str:
        """What they said, without his name."""
        return without_name(message.content, self._names(message.guild), self._others(message))

    def setting(self, channel) -> Setting:
        """How much he joins in here. A thread follows its channel."""
        for place in (channel.id, getattr(channel, "parent_id", None)):
            if place and (chosen := self.people.channel(place)):
                return Setting(*chosen, picked=True)
            if place in self.settings.channel_ids:
                return Setting("home", self.settings.sensitivity, self.settings.cooldown, picked=True)
        return Setting(self.settings.level, self.settings.sensitivity, self.settings.cooldown)

    def _plainly(self, message: discord.Message) -> Decision | None:
        """The ones that need no thought. None if it isn't clear."""
        yes, no = (lambda why: Decision(True, why, 1.0)), (lambda why: Decision(False, why))
        if message.author.bot or getattr(message, "webhook_id", None):
            return no("it came from another bot")
        if message.type not in (discord.MessageType.default, discord.MessageType.reply):
            return no("Discord wrote it, not a person")
        text, person, place = CUSTOM_EMOJI.sub("", message.content).strip(), message.author.id, message.channel.id
        reaction = not message.attachments and bool(REACTION.fullmatch(text or "."))
        if message.guild is None:
            if not self.settings.allow_dms:
                return no("direct messages are switched off")
            return no("only a reaction") if reaction and not self.attention.talks[place].last.rstrip().endswith("?") else yes("a direct message")
        if self.user in message.mentions:
            return yes("they mentioned him")
        if (place, person) in self.half_said:
            return yes("the rest of what they were saying to him")
        others = self._others(message)
        name = read_name(QUOTE.sub("", message.content), self._names(message.guild), others)
        shown = name.how == "about" and self._has_picture(message)            # "Dave just wants a little sharpen", with a photo
        called = yes("called by name, with a picture") if shown else yes("called by name" + (f', spelled "{name.typed}"' if name.typed else "")) if name.how == "to" else yes("somebody asked about him") if name.how and asked_about(message.content, self._names(message.guild)) else None
        if message.reference:
            original = message.reference.resolved
            theirs = original.author.id == self.user.id if isinstance(original, discord.Message) else bool(self.people.route(getattr(message.reference, "message_id", None) or 0))
            if theirs:
                return yes("a reply to something he said")
            if isinstance(original, discord.Message):                       # a reply to somebody else is their conversation, unless it names him
                self.attention.turned_away(place, person)
                return called or no("a reply to somebody else")
        if called:
            return called
        if message.mentions or message.role_mentions or message.mention_everyone:
            self.attention.turned_away(place, person)
            return no("it mentions somebody else")
        if other := meant_for(message.content, others) or for_somebody(message.content):
            self.attention.turned_away(place, person)
            return no(f"it's for {other}")                                 # "Ben, you on tonight?", even straight after he has spoken
        if self.setting(message.channel).level == "home":
            return no("only a reaction") if reaction and not self.attention.in_touch(place) else None if reaction else yes("it's his own channel")
        if self.people.manners(person).called_only:
            return no("they've asked him to wait until he's called")
        return None

    def is_for_me(self, message: discord.Message) -> bool:
        """Whether it's plainly for him: his name, a mention, a reply, a direct message or his own channel."""
        return bool((found := self._plainly(message)) and found.speak)

    async def _decide(self, message: discord.Message, this: Heard | None = None) -> Decision:
        """Whether to speak, and why. Nothing here asks a model that writes, at home or online."""
        if found := self._plainly(message):
            return found
        place, person, setting = message.channel.id, message.author.id, self.setting(message.channel)
        text = CUSTOM_EMOJI.sub("", message.content).strip()
        if setting.level == "called":
            return Decision(False, "this channel is set to only when he's called", invited=False)
        await self._catch_up(message)
        talk = self.attention.talks[place]
        meant, his = (await self.meaning.of([plainer(text), plainer(talk.last)[:300]]) if text and self.meaning else (None, None))
        alike = max(0.0, sum(a * b for a, b in zip(meant, his))) if meant and his and talk.last else 0.0
        wanted = await routing.wants_an_answer(plainer(text), self.meaning) if text and self.meaning else 0.0
        if languages.points_back(routing.respelt(text)) and any(languages.look(line.text) for line in list(self.attention.lines[place])[-4:] if not line.mine and line.person != person):
            wanted = 1.0                                            # "wot did she say", straight after somebody's said something in Danish
        score, signs = self.attention.carrying_on(place, person, text, alike, setting.sensitivity, this, wanted)
        if read_name(message.content, self._names(message.guild), self._others(message)).how == "about" and self.attention.in_touch(place):
            score, signs = score + 0.25, (*signs, "talks about him")
        if score >= NEEDED[setting.sensitivity]:
            return Decision(True, "part of a conversation with him", score, signs)
        if not text or UPSET.search(text) or SENSITIVE.search(text):
            return Decision(False, "something personal that wasn't said to him" if text else "a picture that wasn't sent to him", score, signs, invited=False)
        found = self.attention.join_in(place, person, text, inviting(text, meant), setting, self.is_open(message.channel))
        return found if found.speak or found.wait else replace(found, signs=signs)

    async def _catch_up(self, message: discord.Message) -> None:
        """What was going on in a channel before he started up, read once from Discord, so that a restart doesn't end a conversation."""
        place = message.channel.id
        if place in self.attention.known:
            return
        self.attention.known.add(place)
        if len(self.attention.lines[place]) > 1:
            return
        try:
            before = [old async for old in message.channel.history(limit=10, before=message)][::-1]
        except discord.HTTPException:
            return
        now, latest = self.attention.clock(), list(self.attention.lines[place])
        self.attention.lines[place].clear()
        for old in before:
            at = now - max(0.0, (message.created_at - old.created_at).total_seconds())
            if old.author.id == self.user.id:
                to = old.reference.resolved.author.id if old.reference and isinstance(old.reference.resolved, discord.Message) else 0
                self.attention.said(place, to, old.content, at)
            elif not old.author.bot:
                self.attention.heard(place, old.author.id, old.content, at=at)
        self.attention.lines[place].extend(latest)

    async def on_message(self, message: discord.Message) -> None:
        if message.author.id == self.user.id:
            return
        self._notice(message)
        line = None if message.author.bot or getattr(message, "webhook_id", None) else self.attention.heard(message.channel.id, message.author.id, message.content)
        decision = self.attention.note(message.id, message.channel.id, await self._decide(message, line))
        if line and message.guild is not None and not decision.speak and decision.why.startswith("it's for "):
            line.to = self.around[message.channel.id].get(decision.why.removeprefix("it's for "), 0)
        elif line and message.reference and isinstance(message.reference.resolved, discord.Message):
            line.to = message.reference.resolved.author.id
        log.debug("Message %s: %s, because %s (%.2f)", message.id, "answering" if decision.speak else "quiet", decision.why, decision.score)
        if decision.wait:
            self.hanging[message.channel.id] = (message, line.at, self.attention.clock() + decision.wait)
        if decision.speak:
            await self._answer(message, decision)

    async def _tend(self) -> None:
        """Questions nobody has answered. Each is looked at once, when its time is up."""
        for place, (message, asked, due) in list(self.hanging.items()):
            if self.attention.clock() < due:
                continue
            del self.hanging[place]
            if not self.attention.still_waiting(place, message.author.id, asked):
                self.attention.note(message.id, place, Decision(False, "somebody else answered first", invited=False))
            elif not self.attention.talks[place].busy:
                await self._answer(message, self.attention.note(message.id, place, Decision(True, "nobody else had answered", invited=False)))

    async def _keep_tending(self) -> None:
        while True:
            await asyncio.sleep(5)
            try:
                await self._tend()
            except Exception:
                log.exception("Couldn't answer something that was left hanging")

    async def _answer(self, message: discord.Message, decision: Decision) -> None:
        now = self.last_heard = time.monotonic()
        times, place = self.recent[message.author.id], message.channel.id
        while times and now - times[0] > 60:
            times.popleft()
        if len(times) >= self.settings.per_user_per_minute or self.waiting[place] >= QUEUE:
            if decision.invited:
                await self._react(message, "⏳")
            return
        times.append(now)
        self.attention.answering(place, message.author.id)          # from now, not from when he has finished, because people carry on typing
        try:
            if not await self._let_them_finish(message) or await self._nod(message):
                return
            self.waiting[place] += 1
            try:
                async with self.locks[place]:
                    await self._reply_to(message, uninvited=not decision.invited)
            finally:
                self.waiting[place] -= 1
        finally:
            self.attention.finished(place)

    @staticmethod
    async def _react(message: discord.Message, emoji: str) -> bool:
        try:
            await message.add_reaction(emoji)
            return True
        except discord.HTTPException:
            return False

    # Company --------------------------------------------------------------------
    def _notice(self, message: discord.Message) -> None:
        """Who's about, and whether they laughed at what he just said. Nothing they say is kept here."""
        if message.author.bot:
            return
        here = self.around[message.channel.id]
        here[self._called(message.author)] = message.author.id
        if len(here) > 60:
            here.pop(next(iter(here)))
        person, kind, at, _, _ = self.jokes_told.get(message.channel.id, (0, "", 0.0, set(), []))
        original = message.reference.resolved if message.reference else None
        his = isinstance(original, discord.Message) and original.author.id == self.user.id
        if kind and time.monotonic() - at < FOLLOW_UP_SECONDS and (person == message.author.id or his) and LAUGHS.match(message.content.strip()):
            self._laughed(message.author.id, kind, message.channel.id)

    def _laughed(self, person: int, kind: str, place: int) -> None:
        if self.people.is_on(person):
            self.people.laughed(person, kind)
        told = self.jokes_told.get(place)
        if told:
            self.jokes_told[place] = (told[0], "", *told[2:])               # once for each joke, however many people laugh

    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        told = self.jokes_told.get(payload.channel_id)
        if told and told[1] and payload.message_id in told[3] and payload.user_id == told[0] and payload.emoji.name in LAUGHING:
            self._laughed(payload.user_id, told[1], payload.channel_id)

    async def on_raw_typing(self, payload: discord.RawTypingEvent) -> None:
        if (payload.channel_id, payload.user_id) in self.half_said:
            self.typing_at[payload.channel_id, payload.user_id] = time.monotonic()

    async def _let_them_finish(self, message: discord.Message) -> bool:
        """People say "Dave" and then type the question. Waits a moment for it, and answers the two together. False if the rest came, because that message will answer both."""
        who = (message.channel.id, message.author.id)
        if who in self.half_said:
            self.opened_with[message.id] = self.half_said.pop(who)
            return True
        said = self._said(message)
        if message.attachments or message.reference or not self.patience or not OPENING.fullmatch(said):
            return True
        self.half_said[who] = [message]
        began = time.monotonic()
        while who in self.half_said and self.half_said[who][0] is message:
            waited, typing = time.monotonic() - began, time.monotonic() - self.typing_at.get(who, -99.0)
            if waited >= 4 * self.patience or waited >= self.patience and typing > 9:
                self.half_said.pop(who, None)
                self.typing_at.pop(who, None)
                return True
            await asyncio.sleep(min(0.1, self.patience / 5))
        return False

    async def _nod(self, message: discord.Message) -> bool:
        """Thanked for something he's just said, he gives a thumbs up, as anybody would, and doesn't make a conversation of it."""
        person, when = self.talking_to.get(message.channel.id, (0, 0.0))
        if time.monotonic() - self.gentle.get(message.channel.id, -HISTORY_SECONDS) < HISTORY_SECONDS:
            return False                                                    # somebody who has had bad news gets words, not a thumb
        return person == message.author.id and time.monotonic() - when < FOLLOW_UP_SECONDS and not message.attachments and bool(THANKS.fullmatch(message.content.strip())) and await self._react(message, random.choice(NODS))

    async def _reply_to(self, message: discord.Message, uninvited: bool = False) -> None:
        began, tally, meta = time.monotonic(), Tally(), False
        TALLY.set(tally)                                     # everything this answer costs is counted here as it happens
        try:
            async with message.channel.typing():
                request = await self._gather(message)
                request.uninvited = uninvited
                self._last_job(message, request)
                reply = self._about_routing(message)
                meta = bool(reply)
                reply = reply or await self._picture_job(message, request) or await self._about_memory(message, request)
                if not reply:
                    await self.captain.understand(request)
                    await self._recollect(message, request)
                    reply = request.told or await self._live_weather(message) or self._without_ai(message, request, everyday=not self.home_up)
                    try:
                        if not reply:
                            reply = await self.captain.answer(self.settings.name, request)
                            if request.tried and not reply.private:     # added here, after the online model has finished, so it never sees it
                                line = "-# Already tried, from memory: " + "; ".join(request.tried)
                                reply.footer = f"{reply.footer}\n{line}" if reply.footer else line
                    except BrainUnavailable as error:
                        ring = human.urgent(request.text)
                        reply = Reply(ring) if ring else None if uninvited else self._without_ai(message, request)         # one of his own lines beats an apology
                        if not reply:
                            raise
                        reply.trace = Trace("program", "one of his own lines, because no model could answer", fallback=str(error)[:160], seconds=tally.seconds, requests=tally.online)
                    if not upset(request):
                        self._ask_which_day(message, reply)
                    self._sign_off(message, request, reply)
                await self._take_in(message, request, reply)
        except BrainUnavailable as error:
            log.warning("No answer: %s", error)
            if uninvited:                                        # nobody asked, so nobody needs to hear that he couldn't
                return
            reply = Reply(self._apology(error), trace=Trace("program", "an apology, because no model could answer", fallback="; ".join(tally.failed)[:160] or str(error)[:160], seconds=tally.seconds, requests=tally.online))
        except discord.Forbidden:
            log.warning("Missing permissions in channel %s", message.channel.id)
            return
        except Exception:
            log.exception("Couldn't answer a message")
            if uninvited:
                return
            reply = Reply("Something's failed on my side there, not yours. Give it another go in a minute.")
        if uninvited and (reply.text in quality.LOST or reply.text == quality.LOST_ANSWER):
            return
        text, numbers = reply.text + (f"\n{reply.footer}" if reply.footer else ""), []
        self.attention.said(message.channel.id, message.author.id, reply.text)
        if reply.job:
            reply.job.numbers = set()
            self.doing.keep(message.channel.id, message.author.id, reply.job)
        for index, part in enumerate(split_message(text)):
            sent = None
            try:
                if index == 0 and reply.files:
                    try:
                        sent = await message.reply(part, mention_author=False, suppress_embeds=True, files=[discord.File(io.BytesIO(data), filename=name) for name, data in reply.files])
                    except discord.Forbidden:
                        sent = await message.reply("I've done it, but I'm not allowed to post pictures in this channel, so somebody will have to give me permission to attach files.", mention_author=False)
                elif index == 0 and reply.photo:
                    try:
                        sent = await message.reply(part, mention_author=False, file=discord.File(reply.photo.path))
                    except discord.Forbidden:
                        sent = await message.reply("I'd show you, but I'm not allowed to attach files in this channel.", mention_author=False)
                elif index == 0:
                    sent = await message.reply(part, mention_author=False, suppress_embeds=True)
                else:
                    sent = await message.channel.send(part, suppress_embeds=True)
            except discord.NotFound:
                sent = await message.channel.send(part, suppress_embeds=True)
            except discord.HTTPException as error:
                if index == 0 and error.code == 50035:      # the question was deleted meanwhile
                    sent = await message.channel.send(part, suppress_embeds=True)
                else:
                    log.warning("Couldn't send a reply: %s", error)
                    return
            if sent is not None:
                numbers.append(sent.id)
                if reply.job:
                    reply.job.numbers.add(sent.id)
            if not reply.private:
                self._public(sent)
        trace, total = reply.trace or Trace("program", "worked out by the program, with no AI"), time.monotonic() - began
        self.people.add_route(numbers, message.channel.id, trace.went, trace.why, trace.model, trace.fallback, trace.retried, trace.seconds, total, trace.requests, meta, trace.searches)
        log.info("Answered by %s in %.1f s (%.1f s of it the model): %s. Online requests: %s%s%s", trace.model or "the program", total, trace.seconds, trace.why, trace.requests,
                 f". Not as planned: {trace.fallback}" if trace.fallback else "", f". Second go: {trace.retried}" if trace.retried else "")
        self.people.timed({"home": "at home", "online": "online"}.get(trace.went, "no AI"), total * 1000)
        self.talking_to[message.channel.id] = (message.author.id, time.monotonic())
        if upset(request):
            self.gentle[message.channel.id] = time.monotonic()
        elif trace.went == "home":
            self._told_joke(message, request, reply, set(numbers))

    def _last_job(self, message: discord.Message, request: Request) -> None:
        """What "try again" would mean, if they said it now: the thing they've replied to, or whatever he last did for them."""
        place, person = message.channel.id, message.author.id
        job = self.doing.find(place, person, getattr(message.reference, "message_id", None) or 0) if message.reference else self.doing.find(place, person)
        last = request.history[-1] if request.history else None
        if not job and not message.reference and last and last.mine:              # somebody else's question, and it's his answer they're arguing with
            job = self.doing.last_here(place)
        request.job, request.just_now = job, bool(job and self.doing.recent(job) and job.owner == request.speaker)
        between_them = next((line for line in reversed(request.history) if line.mine and line.to in ("", request.speaker) or line.speaker == request.speaker and not line.mine), None)
        request.still_on_it = bool(job and self.doing.recent(job) and between_them and between_them.mine and between_them.number in job.numbers and (message.reference or job.owner == request.speaker))

    # Pictures ----------------------------------------------------------------
    async def _picture_job(self, message: discord.Message, request: Request) -> Reply | None:
        """Works out whether they want a picture changed, and does it. Nothing here asks a model that writes, so he can't say he's done something that he hasn't."""
        said = learned.plainer(re.sub(r"\s*\[(?:picture attached|posted a file: [^\]]*)\]", "", self._said(message)))
        if not said or request.files:
            return None
        here = [a for a in message.attachments if self._is_picture(a)]
        original = message.reference.resolved if message.reference and isinstance(message.reference.resolved, discord.Message) else None
        theirs = [a for a in original.attachments if self._is_picture(a)] if original and not here else []
        job = request.job if request.job and request.job.kind == "picture" and request.job.picture and not here and (not theirs or original.id in request.job.numbers) else None
        vector = (await self.meaning.of([said]))[0]
        want = request.want = self.last_want = doing.read(said, vector, picture=bool(here or theirs))
        if job:
            follow = jobs.follows(said, vector)
            about = max(follow, key=follow.get) if follow else jobs.NEW
            steps = doing.steps(said, vector)
            change = want.chance("change")
            if doing.undo(said) and len(said.split()) <= 8:
                return self._posted(message, request, [pictures.Done(job.picture, job.name, (0, 0), (0, 0), ["put it back how it was"])], (), job)
            if about in (jobs.AGAIN, jobs.WRONG) or change >= 0.45 or about == jobs.CHANGE and (change >= 0.15 or len(said.split()) <= 5):
                new = steps if change >= 0.3 or about == jobs.CHANGE and steps else ()
                return await self._change(message, request, [(job.name, job.picture)], doing.again(job.steps, new, said))
            return None
        found = here or theirs
        if want.kind in ("cannot", "make") and (found or want.sure >= 0.6 and doing.PICTURE.search(said)):
            request.images, request.note = [], ". ".join(p for p in (request.note, doing.told(want, request.speaker)) if p)         # it's what he can do that's being asked about, not what's in it
            return None
        wants = want.chance("change") + (want.chance("able") if found else 0.0)
        if want.kind == "able" or not found and want.kind in ("act", "make"):
            if want.sure >= 0.5 and (want.kind != "act" or not self._has_a_command(said)):
                request.note = ". ".join(p for p in (request.note, doing.told(want, request.speaker)) if p)
            if not (found and wants >= 0.6):
                return None
        if found:
            if want.kind not in ("change", "able") or wants < 0.4:
                request.could_change = want.chance("change") >= 0.3
                return None
        else:
            if want.kind != "change" or want.sure < 0.5 or not (doing.POINTS.search(said) or doing.PICTURE.search(said) or len(said.split()) <= 3):
                return None
            found = await self._their_last_picture(message, anybody=bool(doing.PICTURE.search(said)))
            if not found:
                clear = want.sure >= 0.7 and (doing.PICTURE.search(said) or re.search(r"\b(?:enhanc|upscal|sharpen|deblur|unblur|denois|crop|rotat)\w*", said, re.I))
                return Reply("Which picture? Post it here, or reply to it, and I'll have a go.", trace=Trace("program", "asked which picture they meant")) if clear else None
        taken = []
        for attachment in found[:3]:
            try:
                if attachment.size > 50_000_000:
                    raise pictures.CantDo("That's over 50 MB, which is more than I've room for.")
                taken.append((attachment.filename, await attachment.read()))
            except pictures.CantDo as error:
                return Reply(str(error), trace=Trace("program", "a picture that was too big"))
            except discord.HTTPException:
                return Reply("Discord won't give me that picture. Post it again and I'll have another go.", trace=Trace("program", "a picture that couldn't be fetched"))
        return await self._change(message, request, taken, doing.steps(said, vector))

    @staticmethod
    def _has_a_command(said: str) -> bool:
        """The few things in that list that he really can do, by himself or with a command."""
        return bool(re.search(r"\b(?:remember|forget|translate|weather|metar|taf|look up|selfie|photo of you|joke|story|song|poem|message to|email to my|letter)\b", said, re.I))

    async def _their_last_picture(self, message: discord.Message, anybody: bool) -> list:
        """The last one this person posted, or the last one anybody did if they've said "that photo". Never one of his own."""
        others = []
        async for old in message.channel.history(limit=LONGEST_HISTORY, before=message):
            if (message.created_at - old.created_at).total_seconds() > PICTURE_SECONDS:
                break
            found = [a for a in old.attachments if self._is_picture(a)]
            if found and old.author.id == message.author.id:
                return found
            if found and not old.author.bot:
                others = others or found
        return others if anybody else []

    async def _change(self, message: discord.Message, request: Request, taken: list[tuple[str, bytes]], steps: tuple[pictures.Step, ...]) -> Reply:
        limit = min(int(getattr(message.guild, "filesize_limit", 0) or 10_000_000), 25_000_000) // len(taken)
        if sum(len(data) for _, data in taken) > 1_500_000 or any(step.name in ("enhance", "size", "restore", "cleaner", "sharper") for step in steps):
            await self._react(message, "⏳")
        done = []
        try:
            for name, data in taken:
                done.append(await asyncio.to_thread(pictures.change, data, steps, int(limit * 0.97), name))
        except pictures.CantDo as error:
            return Reply(str(error), trace=Trace("program", "a picture he couldn't change"), job=jobs.Job("picture", request.text, str(error), "program", picture=taken[0][1], name=taken[0][0], steps=steps, owner=request.speaker))
        except Exception:
            log.exception("Couldn't change a picture")
            return Reply("I had a go at that and it's fallen over, so the picture's just as you left it.", trace=Trace("program", "a picture that couldn't be changed"))
        return self._posted(message, request, done, steps, jobs.Job("picture", request.text, picture=taken[0][1], name=taken[0][0], steps=steps))

    def _posted(self, message: discord.Message, request: Request, done: list[pictures.Done], steps, job: jobs.Job) -> Reply:
        """What he says with it: what was really done, from the program's own list, and anything they ought to know."""
        told = []
        for n, one in enumerate(done, 1):
            did = " and ".join([", ".join(one.did[:-1]), one.did[-1]]) if len(one.did) > 1 else one.did[0]
            told.append(f"{f'{n}: ' if len(done) > 1 else ''}{did[:1].upper()}{did[1:]}.")
        opener = random.choice([o for o in ("There you go.", "Sorted.", "Here you are.", "All yours.") if o != self.opener])
        self.opener = opener
        text = f"{opener} " + "\n".join(told)
        footer = "\n".join(f"-# {note}" for note in dict.fromkeys(note for one in done for note in one.notes))
        kept = jobs.Job("picture", request.text, text, "program", picture=job.picture, name=job.name, steps=tuple(steps), owner=request.speaker)
        return Reply(text, footer, files=[(one.name, one.data) for one in done], job=kept, trace=Trace("program", "a picture changed on this server, by ordinary code and a small sharpening network", seconds=0.0))

    def _told_joke(self, message: discord.Message, request: Request, reply: Reply, numbers: set[int]) -> None:
        """Notes what sort of thing he just said, to learn which sorts go down well with whom. Counts only."""
        used = [m for m in request.recalled if (words(m.text) - words(request.text)) & words(reply.text)] if reply.private else []
        mood = request.mood.name if request.mood else ""
        serious = request.mood and not request.mood.joking or request.route and request.route.answer or request.memory_question
        kind = "" if serious else "callback" if used else "comeback" if mood in ("teasing", "boasting") else "story" if re.search(r"\b(?:harry|chardonnay|mcnugget|barry)\b", reply.text, re.I) else "quip"
        if kind and self.people.is_on(message.author.id):
            self.people.tried_joke(message.author.id, kind)
        self.jokes_told[message.channel.id] = (message.author.id, kind, time.monotonic(), numbers, [(m.kind, m.id) for m in used])

    def _about_routing(self, message: discord.Message) -> Reply | None:
        """"What model answered that?", from the record. No model is ever asked, because it would only guess."""
        said = self._said(message)
        if not routing.asks_which_model(said) or self._has_picture(message):             # "what engine's that?", with a photo of one
            return None
        original = message.reference.resolved if message.reference else None
        mine = original.id if isinstance(original, discord.Message) and original.author.id == self.user.id else 0
        row = self.people.route(mine, message.channel.id)
        if not row:
            return Reply("I've got no record for that one. I only started keeping them in version 2.1, and they go after 30 days.")
        went, why, model, fallback, retried, seconds, _, requests, searches = row
        cost = f"{requests} online request{'s' if requests != 1 else ''} out of today's allowance" if requests else "no online requests"
        cost += f", plus {searches} web search{'es' if searches != 1 else ''}" if searches else ""
        if went == "program":
            text = f"No model wrote that. It was {why}." + (f" ({fallback})" if fallback else "")
        else:
            text = f"That was `{model}`, " + ("running on the server at home" if went == "home" else "online") + f". Reason: {why}. It took {seconds:.0f} seconds and {cost}."
            text += f" It wasn't the first choice: {fallback}." if fallback else ""
            text += f" He had a second go at it: {retried}." if retried else ""
        return Reply(text.replace("He had", "I had"), "-# From the program's own record, not from an AI.")

    async def _live_weather(self, message: discord.Message) -> Reply | None:
        """A plain request for the weather at an airport. The figures come straight from the report, so no model can get them wrong."""
        airports = routing.just_weather(self._said(message))
        if not airports:
            return None
        text = await self.toolbox.airport_weather(Sources(), airports, only_found=True)
        if not text or text.startswith("Error"):
            return None
        shown = []
        for report in text.split("\n\n"):
            lines = re.sub(r"\[S\d+\] ", "", report).split("\n")
            raw = [line for line in lines[1:] if re.match(r"(?:METAR|SPECI|TAF) ", line)]
            runways = [line for line in lines if line.startswith("RWY")]
            into = [line for line in runways if "TAILWIND" not in line] or runways
            words = next((line for line in lines if re.match(r"(?:Wind|QNH|temperature|cloud|No current)", line)), "")
            shown.append("\n".join([f"**{lines[0]}**", words, *into[:3], *(f"-# {line}" for line in raw)]))
        return Reply("\n\n".join(shown), "-# Straight from aviationweather.gov, with no AI. It doesn't say which runway is in use.", trace=Trace("program", "live weather, straight from the report"))

    def _without_ai(self, message: discord.Message, request: Request, everyday: bool = True) -> Reply | None:
        """Everything he can answer from code or his own lines: instant, free, and the same whichever model is running."""
        names = self._names(message.guild)
        said = without_name(message.content, names)
        if human.urgent(said):                                      # none of his own one-liners for this
            return None
        exact = codes.answer(said, request.quoted.text if request.quoted else "")
        if exact:
            return Reply(exact)
        if there := thinking.clock_in(said):
            return Reply(there)
        if not request.files and not request.images and (total := thinking.sums(said)):
            return Reply(f"{total}.", job=jobs.Job("sum", said, total, "program", owner=request.speaker))
        his = request.quoted if request.quoted and request.quoted.mine else request.history[-1] if request.history and request.history[-1].mine and request.history[-1].to in ("", request.speaker) else None
        asked = next((line.text for line in reversed(request.history) if not line.mine and line.speaker == request.speaker), "")
        if not request.files and not request.images and (total := thinking.sums_on(said, his.text if his else "", without_name(asked, names))):
            return Reply(f"{total}.", job=jobs.Job("sum", said, total, "program", owner=request.speaker))
        if request.note.startswith(CANT_READ):
            return Reply(request.note.removeprefix(CANT_READ))
        if request.is_him and len(request.text.split("\n")[0].split()) <= 7:
            return Reply(album.THATS_ME)
        if request.images or request.files or upset(request):
            return None
        kind = album.wanted(said)
        if not request.manners.banter:
            return None
        if kind and (photo := self.album.pick(kind)):
            text = album.LOOKS if re.search(r"look\s+like|describe", said, re.I) else photo.says
            return Reply(text, photo=photo)
        line = (self.tame if request.manners.clean else self.banter).reply(as_dave(message.content, names, self._others(message)), message.channel.id, everyday)
        return Reply(line, trace=Trace("program", "one of his own hand-written lines")) if line else None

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

    async def _save(self, message: discord.Message, fact: str, *, asked: bool, weight: int = 3, until: float | None = None) -> str:
        """Raises NotSaved with the reason."""
        person, open = message.author.id, self.is_open(message.channel)
        related = RELATED.match(fact)
        other = self._named(message.guild, related["name"]) if related else None
        if other and other != person and not self.people.is_on(other):
            raise NotSaved("that's about somebody else, so it's theirs to tell me")          # their memory's off, which isn't for anybody else to know
        vector = (await self.meaning.of([fact]))[0]
        saved = await asyncio.to_thread(lambda: self.people.remember(person, fact, asked=asked, weight=weight, place=message.channel.id, open=open, vector=vector, sure=1.0 if asked else 0.9, until=until, guild=message.guild.id if message.guild else 0))
        if saved and other and other != person:
            self.people.link(person, saved, other)
        return saved

    async def _about_memory(self, message: discord.Message, request: Request) -> Reply | None:
        """Remembering, forgetting and "what do you know about me", all done here without any AI."""
        said = self._said(message)
        person, guild = message.author.id, message.guild.id if message.guild else 0
        if ALL_ABOUT_ME.fullmatch(said):
            if not self.people.is_on(person):
                return Reply("Your memory's off, so I'm not keeping anything. `/memory on` changes that.", private=True)
            facts = self.people.facts(person, message.channel.id, limit=12, guild=guild)
            here, all_told = self.people.count(person, message.channel.id, guild), self.people.totals(person)
            if not all_told["facts"]:
                return Reply("Not a lot yet, to be honest. Tell me what you fly.", private=True)
            text = f"Right, {request.speaker}. Here's what's in my head:\n" + "\n".join(f"- {f.text}" for f in facts)
            if here > len(facts):
                text += f"\nAnd {here - len(facts):,} more like that. `/memory show` has the lot."
            if all_told["facts"] > here:
                text += "\nThere's a bit more from a private chat, which stays there. `/memory show` has the lot."
            if all_told["events"] + all_told["conversations"]:
                text += f"\nPlus {all_told['conversations']:,} chats and {all_told['events']:,} things you've got up to."
            return await self._just_for_them(message, text)
        match = FORGET.fullmatch(said)
        if match:
            sure = bool(SURE.search(said))
            about = None if EVERYTHING.fullmatch(match["what"]) or EVERYTHING.fullmatch(SURE.sub("", match["what"]).strip(" ,.!")) else SURE.sub("", match["what"]).strip(" ,.!")
            if about is None or about.lower() not in ("it", "that", "this", ""):
                count = await asyncio.to_thread(self.people.matching, person, about)
                if count > ASK_FIRST and not sure:
                    return Reply(f"That's {count:,} things, and there's no getting them back. If you mean it, say it again with \"I'm sure\" on the end.", private=True)
                gone = await asyncio.to_thread(self.people.forget, person, about)
                if about is None:
                    return Reply("Done. Clean slate. Who are you again?" if gone else "There was nothing in there anyway.", private=True)
                return Reply("Gone. Never heard of it." if gone else "I haven't got anything saved about that. `/memory show` has the list.", private=True)
        if settled := await self._day_settled(message, said):
            return settled
        match = REMEMBER.fullmatch(said)
        if match and not upset(request) and not re.match(r"\W*remember\b.*\?\W*$", said, re.I | re.S):              # "remember that weekend in Whitby?" is a question, not something to write down
            try:
                clear = spot(match["what"])
                facts = [f for f, _ in clear] if len(clear) == 1 and len(match["what"].split()) < 9 else [in_third_person(match["what"])]
                saved = [await self._save(message, fact, asked=True, weight=5) for fact in facts]
            except NotSaved as why:
                return Reply(f"I've not saved that: {why}.", private=True)
            return Reply("Noted, mate." if any(saved) else "Already had that one.", "-# Remembered: " + "; ".join(s for s in saved if s) if any(saved) else "", private=True)
        told = self.jokes_told.get(message.channel.id)
        if ENOUGH.search(said) and told and time.monotonic() - told[2] < FOLLOW_UP_SECONDS * 2:
            self.people.rest(told[4])
            request.note = f"{request.speaker} has heard that joke enough. Say fair enough in a few words and leave it there. Don't defend it."
        changed = manners_in(said)
        if changed:
            self.people.set_manners(person, **changed[0])
            return Reply(changed[1])
        return None

    async def _just_for_them(self, message: discord.Message, text: str) -> Reply:
        """Somebody's saved details never go in a channel, even when they ask there themselves. They go in a direct message."""
        if message.guild is None:
            return Reply(text, private=True)
        try:
            for part in split_message(text):
                await message.author.send(part)
        except discord.HTTPException:
            return Reply("That's your business, not the whole channel's, and I can't message you directly. `/memory show` has it all, and only you can see it.", private=True)
        return Reply("That's your business, not the whole channel's, so I've sent it to you in a message.", private=True)

    async def _recollect(self, message: discord.Message, request: Request) -> None:
        """What this message brings to mind. Everything put on the request here is marked, so it can only go to the home model."""
        person, place, guild = message.author.id, message.channel.id, message.guild.id if message.guild else 0
        request.manners = self.people.manners(person)
        said = self._said(message)
        request.timeline = bool(TIMELINE.search(said))
        his_own = bool(family.hear(said, between(request)).names)       # "remember your daughter's name?" is about him, so it isn't in anybody's memories
        asked = request.memory_question = not his_own and bool(ASKS_MEMORY.search(said)) or bool(ASKS_MINE.search(said)) and not TECH.search(said) or request.timeline
        await weigh(request, self.meaning)
        if request.getting_at.kind in ("innuendo", "flirting"):
            theirs = [said, *(line.text for line in request.history if line.speaker == request.speaker and not line.mine), *(fact.text for fact in await asyncio.to_thread(self.people.facts, person))]
            if young(theirs):
                request.clean, request.getting_at = True, Reading()
        if not self.people.is_on(person):                           # he still has to know that it's a memory question, or he makes the answer up
            return
        chat = small_talk(request)
        basics = await asyncio.to_thread(self.people.essentials, person, place, guild)
        # In a natter only the name matters. Told what somebody flies every time, he'd never stop going on about it.
        plain = chat or route_of(request).where == routing.HOME and not TECH.search(said)      # what they fly has nothing to do with "what's a black hole?"
        request.basics = [private(retell(Memory(FACT, fact.id, fact.text, fact.when, 0), request.speaker)) for fact in basics
                          if (asked or not plain or fact.slot == "name") and not (fact.slot == "name" and fact.text.casefold().endswith(" " + request.speaker.casefold()))]
        if upset(request) and not asked:
            return
        topic = thread(request, home=True)
        found: list[Memory] = []
        if asked or len(words(said)) >= 1:
            meaning = (await self.meaning.of([topic]))[0]
            found = await asyncio.to_thread(lambda: self._sound(self.people.recall(
                person, guild, place, topic, meaning, limit=10 if asked else 4, enough=0.2 if asked else 0.3, past=asked or bool(PAST.search(said)),
                jokes=request.manners.banter and chat, follow=asked)))
            if chat and not asked:                                  # once is funny, every day isn't, unless it's just what they're on about
                fresh = {(m.kind, m.id) for m in self.people.lately(found)}
                found = [m for m in found if m.score >= 0.55 or (m.kind, m.id) in fresh]
        if asked and not found:
            found = [Memory(EPISODE, e.id, e.summary, e.when, 0.2, unfinished=e.unfinished) for e in self.people.episodes(person, guild, place, 2)]
        if not asked:
            found = self.people.not_resting(found)
        lately = any(line.speaker == request.speaker and not line.mine for line in request.history)
        away = await asyncio.to_thread(self.people.seen, person, guild)
        if chat and not lately and len(said.split()) <= 7 and (human.is_hello(said) or len(words(said)) <= 1) and not human.probably_sarcastic(said):
            left = self.people.loose_end(person, guild, place, request.speaker)
            plan = None if left else self.people.worth_asking(person, guild, place)
            if away >= AWAY:
                request.absent = private(f"You haven't heard from {request.speaker} for {'about a fortnight' if away < 18 else f'about {away / 7:.0f} weeks' if away < 60 else 'months'}, so say it's good to see them.")
            if left:
                request.loose_end = private(f"{left.unfinished.rstrip('.')}. Say hello and ask how it went.")
                self.people.asked_about(left.id)
            elif plan:
                request.loose_end = private(f"{retell(plan[0], request.speaker)}. " + ("That's been and gone, so say hello and ask how it went." if plan[1] else "Say hello and mention it in a few words."))
                self.people.told_plan(plan[0].id, plan[1])
            elif not found and request.manners.banter and random.random() < SPONTANEOUS:
                idea = self.people.out_of_the_blue(person, guild, place)
                found = [idea] if idea else []
        if message.guild is not None:                               # health, money and the like can be saved if they ask, but he never says them in front of anybody else
            personal = [m for m in found if SENSITIVE.search(f"{m.text} {m.because}")]
            found = [m for m in found if m not in personal]
            request.basics = [b for b in request.basics if not SENSITIVE.search(b)]
            if asked and personal and not found:
                request.told = await self._just_for_them(message, "\n".join(f"- {describe(m)}" for m in personal))
                return
        found = best_first(found) if chat and not asked else found
        if request.timeline:
            found = sorted(found, key=lambda m: m.when)
        coming = next((m for m in found if m.kind == PLAN), None)
        if asked and coming and WHEN_IS.search(said) and not (message.guild is not None and SENSITIVE.search(coming.text)):
            # Shown "Thursday 7 January", Gemma said "Thursday" three times out of three. A date has to be right, so the program says it.
            first, last = (dt.datetime.fromtimestamp(t, plans.UK).date() for t in (coming.when, coming.ends or coming.when))
            told = plans.exactly(first, last, rough=coming.rough)
            request.told = Reply(f"{told[:1].upper()}{told[1:]}.", private=True, trace=Trace("program", "a date from their own plans, which has to be right"))
            return
        if not chat and not asked and TROUBLE.search(said):
            request.tried = [m.text for m in found if m.kind == EVENT and TRIED.match(m.text) and (m.meaning >= 0.35 or {w for w in words(TRIED.sub("", m.text)) if len(w) > 3} & set(words(said)))][:3]
        if chat and not asked:
            request.company = await self._company(message, request, said, found)
            if message.guild is not None and HIS_VIEW.search(said):
                held = self.people.view_on(guild, place, said, (await self.meaning.of([said]))[0])
                held = "" if held and family.slips(held) else held
                request.view = private(f'You\'ve said what you think of this before: "{held}" Stick to that unless they\'ve given you a good reason not to, and put it in new words.') if held else ""
        if chat:
            theirs = [line.text for line in request.history if line.speaker == request.speaker and not line.mine][-4:] + [said]
            request.unlike = private(human.unlike_them(theirs, self.people.usual_words(person)))
        request.recalled = found
        request.memories = [private(retell(memory, request.speaker, exact=asked)) for memory in found]
        request.style = private(", ".join(w for w in (self.people.style(person), self.people.humour(person)) if w)) if chat else ""

    @staticmethod
    def _sound(found: list[Memory]) -> list[Memory]:
        """Without any that have his own family wrong. They're still there, and still theirs to see and delete, but he never goes by them."""
        return [m for m in found if not family.false_about_him(f"{m.text} {m.unfinished}")]

    async def _company(self, message: discord.Message, request: Request, said: str, found: list[Memory]) -> str:
        """If they've mentioned one of the group, the last thing those two were both there for. Only conversations that person was in and could have read, and only while their memory is on."""
        if message.guild is None:
            return ""
        for name, other in self.around[message.channel.id].items():
            if other in (message.author.id, self.user.id) or not re.search(rf"\b{re.escape(name.split(' ')[0])}\b", said, re.I) or not self.people.is_on(other):
                continue
            count, last = await asyncio.to_thread(self.people.together, message.guild.id, message.channel.id, message.author.id, other)
            chat = Memory(EPISODE, last.id, last.summary, last.when, 0) if last and count >= 2 and not SENSITIVE.search(last.summary) else None
            if chat and not any(m.kind == EPISODE and m.id == chat.id for m in found) and self.people.not_resting(self.people.lately([chat])):
                self.people.bring_up([chat])
                return private(f"{request.speaker} and {name} are often on together. Last time: {retell(chat, request.speaker)}. Only use it if it fits.")
        return ""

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
        used = [m for m in request.recalled if (words(m.text) - words(request.text)) & words(reply.text)]
        if reply.private and used:
            self.people.bring_up(used)
        guild, place, open = message.guild.id if message.guild else 0, message.channel.id, self.is_open(message.channel)
        if not upset(request):
            said = self._said(message)
            self.people.heard_talking(person, len(said.split()), bool(SWEARS.search(said)), bool(joking(said)))
            for fact, weight in [] if request.asked else spot(said):
                try:
                    lasts = temporary(said)
                    await self._save(message, fact, asked=False, weight=weight, until=time.time() + lasts * 86400 if lasts else None)
                except NotSaved:
                    pass
            events = happened(said)
            if moan := moaning_about(said, self.around[place]):
                events.append(moan)
            for event in events:
                try:
                    vector = (await self.meaning.of([event]))[0]
                    await asyncio.to_thread(lambda e=event, v=vector: self.people.add_event(person, guild, place, open, e, vector=v, because=because(said)))
                except NotSaved:
                    pass
            await self._ahead(said, person, guild, place, open, request.speaker)
            await self._keep_view(said, request, reply, guild, place, open)
        self.keeper.heard(message.channel.id, message.guild.id if message.guild else 0, self.is_open(message.channel), message.id)

    async def _ahead(self, said: str, person: int, guild: int, place: int, open: bool, name: str) -> None:
        """What they have coming up, what's been called off, and what they've got done."""
        for plan in plans.coming_up(said):
            if plan.clear:                                          # the rest he asks about, and assumes nothing
                await self._save_plan(plan, person, guild, place, open)
        if plans.called_off(said):
            await asyncio.to_thread(self.people.plan_off, person, guild, place, said, (await self.meaning.of([said]))[0], open)
        elif DONE.search(said) and "?" not in said and not joking(said) and not re.search(r"\b(?:not|never|nearly|almost|haven't|hasn't|still|need|got to|have to|going to|gonna|if|when)\b|n't\b", said, re.I):
            await asyncio.to_thread(self.people.finished, person, guild, place, said, name, open)

    async def _save_plan(self, plan: plans.Plan, person: int, guild: int, place: int, open: bool) -> bool:
        try:
            vector = (await self.meaning.of([plan.what]))[0]
            await asyncio.to_thread(self.people.add_plan, person, guild, place, open, plan.what, *plan.span.times(), vector, plan.span.rough)
            return True
        except NotSaved:
            return False

    def _ask_which_day(self, message: discord.Message, reply: Reply) -> None:
        """Half of people mean this week by "next Friday". He asks, once, and the program words it so that the days are right."""
        person = message.author.id
        plan = next((p for p in plans.coming_up(self._said(message)) if not p.clear), None)
        if not plan or not self.people.is_on(person) or SENSITIVE.search(plan.what):
            return
        self.which_day[message.channel.id, person] = (plan, time.monotonic())
        kept = re.sub(r"(?:^|(?<=[.!?]))\s*[^.!?\n]*\?\s*$", "", reply.text).strip()       # two questions at once is one too many
        reply.text = f"{kept} {plan.question()}".strip()

    async def _day_settled(self, message: discord.Message, said: str) -> Reply | None:
        plan, asked = self.which_day.pop((message.channel.id, message.author.id), (None, 0.0))        # one chance to answer, then he lets it go
        if not plan or time.monotonic() - asked > 2 * FOLLOW_UP_SECONDS or not self.people.is_on(message.author.id) or not (settled := plans.choose(said, plan)):
            return None
        if not await self._save_plan(settled, message.author.id, message.guild.id if message.guild else 0, message.channel.id, self.is_open(message.channel)):
            return None
        span = settled.span
        day = f"{plans.DAYS[span.start.weekday()].title()} the {plans._th(span.start.day)}" if span.end - span.start < dt.timedelta(days=2) else f"{plans.MONTHS[span.start.month - 1].title()} {span.start.year}"
        return Reply(f"Got it, {day}.", private=True, trace=Trace("program", "noting which day they meant"))

    async def _keep_view(self, said: str, request: Request, reply: Reply, guild: int, place: int, open: bool) -> None:
        """His own opinions, so that he doesn't love something on Monday and hate it on Tuesday. Never one that was written with anybody's memories in front of him, or that's about somebody."""
        if not guild or request.memories or request.loose_end or request.company or not HIS_VIEW.search(said) or not (reply.trace and reply.trace.went == "home") or request.mood and request.mood.name in ("sides", "serious", "telling") or not words(said) or quality.unsure(reply.text):
            return
        if SENSITIVE.search(f"{said} {reply.text}") or re.search(r"\b(?:my|our|me|i|i'?m)\b", said, re.I) or any(re.search(rf"\b{re.escape(name.split(' ')[0])}\b", f"{said} {reply.text}", re.I) for name in self.around[place]):
            return
        view = re.sub(r"\s+", " ", reply.text).strip()
        view = view if len(view) <= 200 else view[:200].rsplit(". ", 1)[0]
        await asyncio.to_thread(self.people.add_view, guild, place, open, said, view, (await self.meaning.of([said]))[0])

    def _public(self, sent) -> None:
        """Note that this message of his was written without any memories, so it may be part of what the online model sees."""
        ident = getattr(sent, "id", None) or getattr(sent, "message_id", None)
        if isinstance(ident, int):
            self.people.mark_public(ident)

    @property
    def home_up(self) -> bool:
        """Whether the home model can answer. While it can, even a hello is his own words and not one off a list."""
        home = self.keeper.model
        return bool(home and not self.brain.rest_left(home))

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
                if line.text:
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
        if isinstance(error, HomeAsleep):
            return "Give me a minute, my head's not in gear: the part of me that does the chatting isn't answering. If it's a proper question, say \"look it up\" and I'll ask the online brain."
        wait = error.retry_after
        if wait and wait > 90:
            when = f"<t:{int(time.time() + wait)}:R>"
            return f"I've used up my AI allowance for now. I should be back {when}. `/metar` still works in the meantime."
        if wait:
            return f"Busy on the radio. Ask me again in about {int(wait) + 1} seconds."
        return "I can't reach my AI service at the moment. Try again in a couple of minutes. `/metar` still works."

    # Reading the room --------------------------------------------------------
    def _clean(self, message: discord.Message) -> str:
        text = CUSTOM_EMOJI.sub(r"\1", message.clean_content).replace(MARK, "").strip()
        if message.author.id == self.user.id:
            text = re.sub(r"\n-# (?:Sources|Looked up|Figures|Remembered|Couldn't confirm|From memory|By the way|I know a bit|My online brain|My online brain's|Already tried|Careful|Not sure of that one|From memory, so|From the program|Straight from|Wiktionary|My [A-Z]\w+ is shaky|[A-Z]\w+(?: or [A-Z]\w+)?: \"|\d+x\d+).*\Z", "", text, flags=re.S)
            text = re.sub(r"\s?(?:\[\d\])+", "", text)
        else:
            if message.guild and message.guild.me:
                text = re.sub(rf"^@{re.escape(message.guild.me.display_name)}\s*", "", text)
            text = read_name(text, self._names(message.guild), self._others(message)).text              # "Dvae" is put right before anything else sees it
        if any(self._is_picture(a) for a in message.attachments):
            text = (text + " [picture attached]").strip()
        for attachment in message.attachments:
            if files.readable(attachment.filename):
                text = (text + f" [posted a file: {files.scrub(attachment.filename)[:60]}]").strip()
        return text

    @staticmethod
    def _called(person) -> str:
        return re.sub(r"[\r\n:\[\]]+", " ", person.display_name).strip()[:32] or "Someone"

    def _line(self, message: discord.Message) -> Line:
        speaker = self._called(message.author)
        mine = message.author.id == self.user.id
        text = self._clean(message)
        went = (self.people.route(message.id) or ("",))[0] if mine else ""
        if mine and not self.people.is_public(message.id):
            return Line(speaker, private(text), True, True, went, number=message.id)
        return Line(speaker, text, mine, went=went, number=message.id)

    @staticmethod
    def _is_picture(attachment: discord.Attachment) -> bool:
        return (attachment.content_type or "").split(";")[0] in {"image/png", "image/jpeg", "image/webp", "image/gif"}

    async def _gather(self, message: discord.Message) -> Request:
        history, quoted, picture_from = [], None, message
        owners: dict[str, int] = {}
        original = message.reference.resolved if message.reference else None
        opening = self.opened_with.pop(message.id, [])
        said_by, replying = {}, []
        async for old in message.channel.history(limit=LONGEST_HISTORY + 6, before=message):
            if (message.created_at - old.created_at).total_seconds() > HISTORY_SECONDS:
                break
            if old.author.bot and old.author.id != self.user.id:
                continue
            line = self._line(old)
            if not line.mine and owners.setdefault(line.speaker, old.author.id) != old.author.id:
                line.speaker += f" ({old.author.name})"             # two people using the same display name
            said_by[old.id] = line.speaker
            if any(old.id == part.id for part in opening):
                continue
            if line.text:
                history.append(line)
                if old.reference:
                    replying.append((line, getattr(old.reference, "message_id", None) or getattr(old.reference.resolved, "id", 0)))
            # "What's this?" straight after posting a screenshot
            if (picture_from is message and not self._has_picture(message) and old.author.id == message.author.id
                    and self._has_picture(old) and (message.created_at - old.created_at).total_seconds() < 180):
                picture_from = old
        history.reverse()
        about = {line.speaker for line in history if not line.mine} | {self._called(message.author)}
        for line, target in replying:
            line.to = said_by.get(target, "")
        for line in history:
            if not line.mine:
                line.to = line.to or meant_for(line.text, about - {line.speaker})
                line.to = "" if line.to in (self._called(self.user), line.speaker) else line.to
        if isinstance(original, discord.Message):
            quoted = self._line(original)
            if self._has_picture(original) and not self._has_picture(message):
                picture_from = original
        current = self._line(message)
        text = re.sub(r"\s*\[(?:picture attached|posted a file: [^\]]*)\]", "", current.text).strip()
        text = " ".join([*(self._clean(part) for part in opening), text]).strip() if opening else text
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
        trusted = bool(getattr(getattr(message.author, "guild_permissions", None), "manage_guild", False))
        return Request(history, current.speaker, text or ("(posted a picture)" if images else "(posted a file)" if posted else "(called your name)"), quoted, images,
                       personal=bool(images) and self._is_personal(text, history), speaker_id=message.author.id, files=posted, note=note, is_him=bool(mine), trusted=trusted,
                       asked=bool(re.search(r"\b(?:remember|don'?t forget|make a note)\b", text, re.I)), place=message.channel.id, open=self.is_open(message.channel))

    def _is_personal(self, text: str, history: list[Line]) -> bool:
        """Whether a picture should stay at home. Only one that's clearly about a sim, a computer or a plane goes to the online model, which reads small print better."""
        about = " ".join([text, *(line.text for line in history[-3:] if not line.private)])
        return any(m.local for m in self.settings.vision_models) and not (TECH.search(about) or TROUBLE.search(text) or LOOK_UP.search(text) or re.search(r"\bscreen ?shots?\b", about, re.I))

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


def size_of(count: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if count < 1000 or unit == "GB":
            return f"{count:,.0f} {unit}" if unit in ("bytes", "KB") else f"{count:,.1f} {unit}"
        count /= 1000
    return ""


def memory_report(bot: CaptainBot) -> list[str]:
    """How much he remembers and how much room there is. Totals only, nothing about anyone."""
    have = bot.people.storage()
    lines = [f"Memory: {have['facts']:,} facts about {have['people']:,} people ({have['archived']:,} older versions archived), {have['conversations']:,} conversations, "
             f"{have['events']:,} things that happened, {have['jokes']:,} in-jokes",
             f"Storage: {size_of(have['used'])} used, {size_of(have['backups'])} of backups, {size_of(have['free'])} free. No limit set."]
    if have["free"] < 5e9:
        lines.append("The disk is getting full, so free some space soon.")
    lines.append("Finds memories by " + ("meaning" if bot.meaning.works else "matching words only"))
    pages, due = bot.toolbox.knowledge.count()
    lines.append(f"Public pages kept: {pages:,}" + (f", {due:,} due to be read again when next needed" if due else ""))
    if bot.keeper.trouble:
        lines.append(f"The nightly check found a problem with the database: {bot.keeper.trouble}. Use a backup.")
    times = [f"{kind} {average:.0f} s ({count:,})" for kind, count, average, _ in bot.people.timings()]
    if share := routing_share(bot):
        lines.append(share)
    if caught := bot.captain.caught:
        lines.append("Answers stopped before they were sent, since he started: " + ", ".join(f"{kind} {count}" for kind, count in caught.most_common()))
    if times:
        lines.append("Average answers this week: " + ", ".join(times))
    pace = bot.brain.pace
    if pace.get("write"):
        lines.append(f"Home model speed: reads {pace.get('read', 0):.0f} and writes {pace['write']:.0f} tokens a second")
    return lines


def machine_report(bot: CaptainBot, proc: Path = Path("/proc")) -> list[str]:
    """What he costs the server, measured by the server itself. Anything it won't say is left out."""
    def kilobytes(file: str, name: str) -> float:
        found = re.search(rf"^{name}:\s+(\d+) kB", (proc / file).read_text(), re.M)
        return 1000.0 * int(found[1]) if found else 0.0
    lines, up = [], max(1.0, time.time() - bot.started)
    try:
        lines.append(f"This program: {size_of(kilobytes('self/status', 'VmRSS'))} of memory now, {size_of(kilobytes('self/status', 'VmHWM'))} at most, and {100 * time.process_time() / up:.1f}% of one processor core since he started")
        lines.append(f"The server: {size_of(kilobytes('meminfo', 'MemAvailable'))} of {size_of(kilobytes('meminfo', 'MemTotal'))} memory free, load {(proc / 'loadavg').read_text().split()[0]} on {os.cpu_count()} threads"
                     + (f". Gemma takes {size_of(bot.residence.size)}" if bot.residence.size else ""))
    except (OSError, IndexError):
        pass
    return lines


def describe_setting(setting: Setting) -> str:
    what = {"called": "I only answer when somebody says my name, mentions me or replies to me", "normal": "I answer when I'm called, carry on a conversation without needing my name, and answer a question if nobody else is about",
            "join": f"I also answer questions that nobody else has after {WAIT} seconds", "home": "I answer everything that isn't for somebody else"}[setting.level]
    return f"**{LEVELS[setting.level]}**: {what}. Sensitivity: {SENSITIVITY[setting.sensitivity].lower()}." + (f" At least {setting.cooldown} minutes between times I join in without being asked." if setting.level in ("normal", "join") else "")


def explain(decision: Decision) -> str:
    """In words. The score is there for tuning, and there's never anything in it that was said."""
    detail = "; ".join(decision.signs)
    return decision.why + (f" ({detail})" if detail else "") + (f". Score {decision.score:.2f}" if 0 < decision.score < 1 else "")


def why_report(bot: CaptainBot, place: int, guild: int) -> str:
    here = [(ident, at, d) for ident, where, at, d in reversed(bot.attention.decisions) if where == place][:10]
    lines = [f"- {'💬' if d.speak else '🤐'} <t:{int(at)}:t> https://discord.com/channels/{guild}/{place}/{ident} {explain(d)}" for ident, at, d in here]
    return ("\n".join(lines) or "Nobody has said anything here since I started up.")[:LIMIT]


def spread(seconds: list[float]) -> str:
    """The middle one says more than an average, which one slow answer can ruin."""
    ordered = sorted(seconds)
    return f"{ordered[len(ordered) // 2]:.0f} s as a rule, {ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))]:.0f} s or less nine times in ten, and {ordered[-1]:.0f} s at worst ({len(ordered):,})"


def routing_share(bot: CaptainBot, days: float = 7) -> str:
    rows = bot.people.routed(days)
    if not rows:
        return ""
    part = lambda name: sum(r[0] == name for r in rows)
    return (f"Who answered, last {days:.0f} days ({len(rows):,}): Gemma at home {100 * part('home') / len(rows):.0f}%, no AI at all {100 * part('program') / len(rows):.0f}%, "
            f"online {100 * part('online') / len(rows):.0f}%. Online requests: {sum(r[7] for r in rows):,}. Web searches: {sum(r[9] for r in rows):,}")


def routing_report(bot: CaptainBot) -> str:
    """For /routing. Reasons, models, times and costs, and nothing about who asked or what was said."""
    rows = bot.people.routed()
    if not rows:
        return "Nothing recorded yet. It starts with his next answer."
    online, fell, again = [r for r in rows if r[0] == "online"], Counter(r[3] for r in rows if r[3]), Counter(r[4] for r in rows if r[4])
    lines = [f"**{routing_share(bot)}**"]
    if online:
        lines += ["Why he went online:"] + [f"- {why}: {n} ({sum(r[7] for r in online if r[1] == why)} requests)" for why, n in Counter(r[1] for r in online).most_common(8)]
    for went, name in (("home", "Gemma"), ("online", "Online"), ("program", "No AI")):
        if waits := [r[6] for r in rows if r[0] == went]:                    # from the message arriving to his answer being sent
            lines.append(f"{name}: {spread(waits)}")
    lines.append("Not answered where planned: " + (", ".join(f"{n} × {why}" for why, n in fell.most_common(4)) if fell else "none"))
    lines.append("Second goes: " + (", ".join(f"{n} × {why}" for why, n in again.most_common(4)) if again else "none"))
    lines.append("Last ten:")
    for went, why, model, fallback, retried, seconds, total, requests, when, searches in rows[:10]:
        lines.append(f"- <t:{int(when)}:t> `{model or 'no AI'}`, {total:.0f} s ({seconds:.0f} s model), {requests} online" + (f", {searches} web search" if searches else "") + f": {why}" + (f". Instead of the plan: {fallback}" if fallback else "") + (f". Second go: {retried}" if retried else ""))
    return "\n".join(lines)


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
            bot._public(await interaction.followup.send(part, wait=True))

    @tree.command(name="status", description="How Dave is doing: AI allowance, manuals and version")
    async def status(interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        lines = [f"**{bot.settings.name}** v{VERSION}, "
                 f"on duty since <t:{int(bot.started)}:R>"]
        for model in bot.settings.models:
            rest = bot.brain.rest_left(model)
            state = f"back <t:{int(time.time() + rest)}:R>" if rest else "ready"
            if model.local:
                state = "on the TrueNAS, " + bot.residence.state
                if bot.brain.loads:
                    state += f" (Ollama has had to load it again {bot.brain.loads} time{'s' if bot.brain.loads > 1 else ''}, last <t:{int(bot.brain.last_load)}:R>)"
            lines.append(f"`{model.name}`: {state}, {bot.brain.used[model.label]} requests"
                         + (f" and {bot.brain.tokens[model.label]:,} tokens" if bot.brain.tokens[model.label] else "") + " today")
        if bot.residence.others:
            lines.append(f"Also in Ollama's memory: {', '.join(bot.residence.others)}. Is the original Dave still running?")
        lines += await asyncio.to_thread(machine_report, bot)
        lines += await asyncio.to_thread(memory_report, bot)
        lines.append("Web search: " + ("Tavily" if bot.settings.tavily_key else "Groq browser" if bot.settings.groq_key else "off"))
        lines.append("Pictures: " + ("on" if bot.settings.vision_models and bot.settings.max_images else "off"))
        lines.append(f"Photos of himself: {len(bot.album.photos)}")
        books = bot.library.manuals()
        lines.append(f"Manuals: {sum(not p for *_, p in books)} · Notes: {len(bot.library.notes())}")
        await interaction.followup.send("\n".join(lines)[:LIMIT], **quiet)

    @tree.command(name="routing", description="Which model answered lately, why, how long it took and what it cost")
    @app_commands.default_permissions(manage_guild=True)
    async def routing_command(interaction: discord.Interaction):
        for number, part in enumerate(split_message(await asyncio.to_thread(routing_report, bot))):
            await (interaction.followup.send if number else interaction.response.send_message)(part, **quiet)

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
        bot._public(await interaction.response.send_message(f"Noted ({ident}): {text}"))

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

    @memory.command(name="show", description="See what Dave remembers about you")
    @app_commands.describe(about="Only things about this, like: Malta", page="If there's more than fits, which page")
    async def memory_show(interaction: discord.Interaction, about: app_commands.Range[str, 2, 100] | None = None, page: app_commands.Range[int, 1, 100000] = 1):
        person, guild, place = interaction.user.id, interaction.guild_id or 0, interaction.channel_id or 0
        await interaction.response.defer(ephemeral=True)
        totals = await asyncio.to_thread(bot.people.totals, person)
        lines = []
        if about:
            vector = (await bot.meaning.of([about]))[0]
            found = await asyncio.to_thread(lambda: bot.people.recall(person, guild, place, about, vector, limit=15, enough=0.25, past=True))
            lines = [(f"**{m.id}** " if m.kind == FACT else "- ") + describe(m) for m in found] or ["Nothing about that, or not that I can say in this channel."]
        else:
            facts = await asyncio.to_thread(lambda: bot.people.facts(person, limit=PAGE, offset=(page - 1) * PAGE))
            lines = [f"**{f.id}** {f.text}" + ("" if f.open else " *(from a private chat, so only used there)*") for f in facts]
            pages = max(1, -(-totals["facts"] // PAGE))
            if pages > 1:
                lines.append(f"Page {page} of {pages:,}. `/memory show page:{page + 1}` for more, or `about:` to look for something.")
            if page == 1:
                lines += [f"**{i}** Someone else told me: {t}" for i, _, t in bot.people.said_about(person, guild, place)]
                chats = bot.people.episodes(person, guild, place, 4)
                lines += ["", "Lately:"] + [f"- {ago(e.when)}: {e.summary}" for e in chats] if chats else []
            if page == 1 and (ahead := bot.people.plans(person, guild, place)):
                lines += ["", "Coming up:"] + [f"- {describe(p).removeprefix('coming up: ')}" for p in ahead[:8]]
        state = "on" if bot.people.is_on(person) else "OFF, so nothing is used or saved"
        lines += ["", f"In all: {totals['facts']:,} facts, {totals['archived']:,} old ones that have changed, {totals['conversations']:,} chats, {totals['plans']:,} plans and {totals['events']:,} things you've done. "
                  f"Memory is {state}. It never leaves our own server."]
        for part in split_message("\n".join(lines))[:4]:
            await interaction.followup.send(part, **quiet)
        bot.people.set_manners(person, told=True)

    @memory.command(name="correct", description="Fix something Dave has got wrong about you")
    @app_commands.describe(number="The number from /memory show", text="What it should say, like: flies the PMDG 737")
    async def memory_correct(interaction: discord.Interaction, number: int, text: app_commands.Range[str, 3, 160]):
        try:
            done = bot.people.correct(interaction.user.id, number, in_third_person(text))
        except NotSaved as why:
            await interaction.response.send_message(f"I've not saved that: {why}.", **quiet)
            return
        said_openly = done and bot.people._one("SELECT open FROM facts WHERE id=?", number)[0]
        await interaction.response.send_message(f"Fixed: {done}" + ("\n-# That one was said in the open, so I can use it anywhere on this server." if said_openly else "") if done else "I haven't got one of yours with that number.", **quiet)

    @memory.command(name="forget", description="Make Dave forget one thing about you, or everything")
    @app_commands.describe(number="The number from /memory show. Leave both out to forget everything, conversations included.", about="Or a word or two, like: Malta trip")
    async def memory_forget(interaction: discord.Interaction, number: int | None = None, about: app_commands.Range[str, 3, 100] | None = None):
        await interaction.response.defer(ephemeral=True)
        gone = await asyncio.to_thread(bot.people.forget, interaction.user.id, about, number) or (number is not None and bot.people.unlink(interaction.user.id, number, interaction.guild_id or 0, interaction.channel_id or 0))
        await interaction.followup.send(f"Forgotten: {int(gone):,}." if gone else "There was nothing to forget.", **quiet)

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
        bot._public(await interaction.response.send_message(answer or "I can't tell what that is. Pick the kind and try again."))

    @tree.command(name="encode", description="Turn text into Morse, binary, Base64, a cipher and more")
    @app_commands.describe(text="The text to encode", key="The shift for Caesar, or the key word for Vigenère")
    @app_commands.choices(kind=choices)
    async def encode(interaction: discord.Interaction, text: app_commands.Range[str, 1, 1500], kind: app_commands.Choice[str],
                     key: app_commands.Range[str, 1, 40] = ""):
        bot._public(await interaction.response.send_message(codes.encode(codes.BY_NAME[kind.value], text, key)))

    async def translated(interaction: discord.Interaction, text: str, language: str, only_me: bool, home: bool = False) -> None:
        await interaction.response.defer(thinking=True, ephemeral=only_me)
        try:
            answer = await bot.captain.translate(text, language, home)
        except (BrainUnavailable, TooLarge):
            answer = "I can't get to my translator at the moment. Try again in a minute."
        for part in split_message(answer):
            sent = await interaction.followup.send(part, ephemeral=only_me, wait=True)
            if not (only_me or home):
                bot._public(sent)

    @tree.command(name="translate", description="Translate something into another language")
    @app_commands.describe(text="What to translate", to="The language you want. English if you leave it out.")
    async def translate(interaction: discord.Interaction, text: app_commands.Range[str, 1, 1800], to: app_commands.Range[str, 2, 40] = "English"):
        await translated(interaction, text, re.sub(r"[^\w ()-]", "", to), False)

    @tree.context_menu(name="Translate to English")
    async def translate_message(interaction: discord.Interaction, message: discord.Message):
        if not message.content.strip():
            await interaction.response.send_message("There's no text in that message.", **quiet)
            return
        # Something he said from memory is translated at home or not at all.
        personal = message.author.id == bot.user.id and not bot.people.is_public(message.id)
        await translated(interaction, bot._clean(message) if message.author.id == bot.user.id else message.clean_content, "English", True, personal)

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

    joining = app_commands.Group(name="participation", description="How much Dave joins in, and why he did or didn't answer", guild_only=True)

    @joining.command(name="set", description="Choose how much Dave joins in in this channel")
    @app_commands.describe(level="How much he joins in", sensitivity="How easily he decides that a message is for him", cooldown="Minutes between times he joins in without being asked")
    @app_commands.choices(level=[app_commands.Choice(name=n, value=v) for v, n in (("called", "Only when called: his name, a mention or a reply"), ("normal", "Normal: carries on a conversation, and answers if nobody else is about"),
                                                                                  ("join", "Joins in: also answers questions that nobody else has"), ("home", "His channel: answers everything"))],
                          sensitivity=[app_commands.Choice(name=n, value=v) for v, n in SENSITIVITY.items()])
    async def participation_set(interaction: discord.Interaction, level: app_commands.Choice[str], sensitivity: app_commands.Choice[str] | None = None, cooldown: app_commands.Range[int, 0, 240] | None = None):
        if not interaction.permissions.manage_guild:
            await interaction.response.send_message("Only somebody who can manage the server can change that.", **quiet)
            return
        now = bot.setting(interaction.channel)
        new = Setting(level.value, sensitivity.value if sensitivity else now.sensitivity, now.cooldown if cooldown is None else cooldown, True)
        await asyncio.to_thread(bot.people.set_channel, interaction.channel_id, interaction.guild_id or 0, new.level, new.sensitivity, new.cooldown)
        await interaction.response.send_message("Done. " + describe_setting(new), **quiet)

    @joining.command(name="show", description="How much Dave joins in in this channel")
    async def participation_show(interaction: discord.Interaction):
        await interaction.response.send_message(describe_setting(bot.setting(interaction.channel)) + ("\nYou've asked him to wait until you call him." if bot.people.manners(interaction.user.id).called_only else ""), **quiet)

    @joining.command(name="why", description="Why Dave answered or ignored the last few messages here")
    async def participation_why(interaction: discord.Interaction):
        await interaction.response.send_message(why_report(bot, interaction.channel_id or 0, interaction.guild_id or 0), **quiet)

    @joining.command(name="me", description="Whether Dave can talk to you without you saying his name")
    @app_commands.choices(when=[app_commands.Choice(name="Only when I call him", value=1), app_commands.Choice(name="Whenever it makes sense", value=0)])
    async def participation_me(interaction: discord.Interaction, when: app_commands.Choice[int]):
        bot.people.set_manners(interaction.user.id, called_only=bool(when.value))
        await interaction.response.send_message("Right, I'll wait until you say my name, mention me or reply to me." if when.value else "Lovely. I'll join in when it makes sense.", **quiet)

    tree.add_command(joining)

    @tree.context_menu(name="Why did Dave do that?")
    async def why_this(interaction: discord.Interaction, message: discord.Message):
        decision = bot.attention.why(message.id)
        if message.author.id == bot.user.id and message.reference:              # asked about his answer, so it's about what he was answering
            decision = bot.attention.why(message.reference.message_id or 0)
        await interaction.response.send_message(("He " + ("answered" if decision.speak else "didn't answer") + f", because {explain(decision)}") if decision else "I've no record of that one. I only keep the last few hundred, and lose them when I restart.", **quiet)

    benchmark = app_commands.Group(name="benchmark", description="Test how good Dave is, with questions that have known answers", guild_only=True, default_permissions=discord.Permissions(manage_guild=True))

    @benchmark.command(name="start", description="Start a test. It runs quietly and gives way to people")
    @app_commands.choices(size=[app_commands.Choice(name="Quick: 60 questions, a day or two", value="quick"), app_commands.Choice(name="Full: 1,040 questions, two to three weeks on the free allowance", value="full")])
    async def benchmark_start(interaction: discord.Interaction, size: app_commands.Choice[str]):
        if not interaction.permissions.manage_guild:
            await interaction.response.send_message("Only people who manage the server can do that.", **quiet)
            return
        started = bot.exam.start(size.value)
        await interaction.response.send_message(f"Started: {SIZES[size.value]:,} questions. I'll do them when nobody needs me. `/benchmark results` shows how it's going." if started
                                                else "One's already going. `/benchmark results` shows it, and `/benchmark stop` ends it.", **quiet)

    @benchmark.command(name="stop", description="Stop the test and keep the results so far")
    async def benchmark_stop(interaction: discord.Interaction):
        await interaction.response.send_message("Stopped. What was done is kept." if bot.exam.stop() else "There isn't one going.", **quiet)

    @benchmark.command(name="results", description="How he did, and whether he's better than the last version")
    async def benchmark_results(interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        for part in split_message(await asyncio.to_thread(bot.exam.report)):
            await interaction.followup.send(part, **quiet)

    @benchmark.command(name="jokes", description="What he said to the funny questions, for you to judge")
    async def benchmark_jokes(interaction: discord.Interaction):
        for number, part in enumerate(split_message(bot.exam.jokes())[:3]):
            await (interaction.followup.send if number else interaction.response.send_message)(part, **quiet)

    tree.add_command(benchmark)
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
