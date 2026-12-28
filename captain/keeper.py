"""Remembers conversations once they've gone quiet, and looks after the memory at night.

Only the home model ever reads conversations for this, so nothing personal leaves the server and none of the online allowance is used.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import re
import sqlite3
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from .config import Model
from .database import nightly
from .index import words
from .people import SECRET, SENSITIVE, NotSaved, People
from .providers import Brain, BrainUnavailable, Interrupted
from .meaning import Meaning
from .recall import grounded, joking

log = logging.getLogger(__name__)
QUIET = 300                 # seconds without a message before a conversation counts as finished
AT_ONCE = 40                # messages read in one go
LONGEST_WAIT = 3 * 3600     # when the home model is busy or still loading, how long to keep trying
UK = ZoneInfo("Europe/London")

_WHO = {"who": {"type": "string"}, "what": {"type": "string"}}
SHAPE = {
    "type": "object", "required": ["summary", "unfinished", "in_joke", "facts", "events", "over"],
    "properties": {
        "summary": {"type": "string"}, "unfinished": {"type": "string"}, "in_joke": {"type": "string"},
        "facts": {"type": "array", "maxItems": 6, "items": {
            "type": "object", "required": ["who", "fact", "importance", "serious"],
            "properties": {"who": {"type": "string"}, "fact": {"type": "string"}, "importance": {"type": "integer"}, "serious": {"type": "boolean"}}}},
        "events": {"type": "array", "maxItems": 5, "items": {"type": "object", "required": ["who", "what"], "properties": _WHO}},
        "over": {"type": "array", "maxItems": 3, "items": {"type": "object", "required": ["who", "what"], "properties": _WHO}}}}
TASK = """You keep Dave's diary. Read this group chat and fill in the form.
- summary: one or two plain sentences on what they talked about, how it ended, and the funniest or most telling detail, using people's names. Empty if it was only greetings.
- unfinished: something a person said they still have to do or fix, with their name. Empty if nothing.
- in_joke: a joke this group would find funny again, in a few words. Empty if none.
- facts: lasting things people said about THEMSELVES that a friend would remember: what they fly, their sim, their computer, games, projects, who they play with, likes, dislikes and habits. In the third person, like "flies the Fenix A320".
  who: the exact name of the person who said it. importance: 1 trivial to 5 important. serious: false if they were joking or exaggerating.
- events: things a person said they did, or that happened to them, in the past tense, like "finished five days of flying" or "came second in Fortnite with Leo".
- over: things a person said are NOT true any more, like "uses X-Plane" when they said they've given it up.
Only use what people said. What Dave said is there to make sense of it, and may be about older conversations, so never write it down as new.
Leave out anything about health, money, relationships, religion, politics, where people live, or passwords. Never guess.

The chat:
"""
GONE = re.compile(r"\b(?:not?|never|don'?t|doesn'?t|isn'?t|stopped|quit|gave up|given up|packed in|sold|binned|got rid|no longer|any ?more|used to|instead|ditched|left|finished with|over it|swapped|switched)\b", re.I)


@dataclass(frozen=True)
class Said:
    message: int
    person: int             # 0 for Dave
    name: str
    text: str


class Keeper:
    def __init__(self, people: People, brain: Brain, meaning: Meaning, model: Model | None,
                 fetch: Callable[[int, int], Awaitable[list[Said] | None]], hard: Callable[[str], bool], clock: Callable[[], float] = time.time, character: list[dict] | None = None):
        self.people, self.brain, self.meaning, self.model, self.character = people, brain, meaning, model, character
        self.fetch, self.hard, self.clock = fetch, hard, clock
        self.backed_up = ""
        self.waiting: dict[int, float] = {}
        self.knowledge = None                   # public pages, tidied at night too
        self.trouble = ""                       # what the nightly check found, for /status

    def heard(self, place: int, guild: int, open: bool, message: int) -> None:
        """Somebody is talking to Dave here. Look back at it when it has gone quiet."""
        self.people.mark(place, guild, open, message - 1, self.clock() + QUIET)

    async def run(self) -> None:
        while True:
            await asyncio.sleep(30)
            try:
                await self.catch_up()
                await self.at_night()
            except Exception:
                log.exception("Memory housekeeping hit a problem")

    async def catch_up(self) -> None:
        for place, guild, open, after in self.people.due(self.clock()):
            first = self.waiting.setdefault(place, self.clock())
            if self.model and (self.brain.local_lock.locked() or self.brain.rest_left(self.model)) and self.clock() - first < LONGEST_WAIT:
                self.people.postpone(place, self.clock() + 120)     # people first, diary later
                continue
            self.waiting.pop(place, None)
            self.people.done(place)
            said = await self.fetch(place, after)
            if said:
                try:
                    await self.remember(place, guild, open, said)
                    if len(said) >= AT_ONCE:                        # a long one, so carry on from there next time round
                        self.people.mark(place, guild, open, said[-1].message, self.clock())
                except Interrupted:
                    self.people.mark(place, guild, open, after, self.clock() + QUIET)       # from the same point, later
        for _ in range(20):                                          # up to 640 a time, so a big old database is ready within minutes
            missing = await asyncio.to_thread(self.people.without_meaning)
            vectors = await self.meaning.of([t for *_, t in missing]) if missing else []
            if not any(vectors):
                break
            for (kind, ident, _), vector in zip(missing, vectors):
                if vector:
                    await asyncio.to_thread(self.people.set_meaning, kind, ident, vector)

    async def remember(self, place: int, guild: int, open: bool, said: list[Said]) -> None:
        # Anyone with memory off is left out completely, and so is anyone who was having a hard time.
        off = {p for p in {s.person for s in said if s.person} if not self.people.is_on(p)}
        off |= {s.person for s in said if s.person and self.hard(s.text)}
        lines = [s for s in said if s.person not in off and s.text]
        theirs = [s for s in lines if s.person]
        if not self.model or not any(not s.person for s in lines) or len(theirs) < 2 or sum(len(s.text) for s in theirs) < 60:
            return
        names: dict[str, int] = {}
        for s in theirs:
            names.setdefault(s.name, s.person)
        chat = "\n".join(f"{s.name if s.person else 'Dave'}: {s.text[:400]}" for s in lines)[-6000:]
        try:
            form = await self.brain.form(self.model, TASK + chat, SHAPE)
        except Interrupted:
            raise
        except BrainUnavailable as error:
            log.info("Couldn't look back at a conversation: %s", error)
            return
        everything = " ".join(s.text for s in theirs)
        summary, episode = self._clean(form.get("summary"), 320), None
        # Checked against what people said, not what Dave said, or he'd end up remembering his own memories.
        if not (summary and grounded_enough(summary, " ".join([everything, "dave", *names]))):
            summary = in_their_words(theirs)
        if summary:
            unfinished = self._clean(form.get("unfinished"), 200)
            unfinished = unfinished if grounded_enough(unfinished, everything + " " + " ".join(names)) else ""
            vector = (await self.meaning.of([f"{summary} {unfinished}".strip()]))[0]
            episode = await asyncio.to_thread(lambda: self.people.add_episode(guild, place, open, list(names.values()), summary, unfinished, vector))
        joke = self._clean(form.get("in_joke"), 140)
        if joke and grounded_enough(joke, " ".join(s.text for s in lines) + " " + " ".join(names)):
            self.people.add_joke(guild, place, open, list(names.values()), joke, (await self.meaning.of([joke]))[0])
        for item in form.get("facts") or []:
            await self._fact(item, names, theirs, place, open, episode, guild)
        for item in form.get("events") or []:
            await self._event(item, names, theirs, guild, place, open, episode)
        for item in form.get("over") or []:
            await self._over(item, names, theirs, place, guild, open)
        if self.character:
            try:
                await self.brain.warm(self.model, self.character)   # so the next hello doesn't wait while he reads who he is
            except BrainUnavailable:
                pass                                                # somebody's talking to him, which does the same job

    async def _fact(self, item, names: dict[str, int], theirs: list[Said], place: int, open: bool, episode: int | None = None, guild: int = 0) -> None:
        if not isinstance(item, dict) or item.get("serious") is not True:
            return
        person = names.get(str(item.get("who") or "").strip())
        fact = bare(item.get("fact"), names)
        weight = item.get("importance") if isinstance(item.get("importance"), int) else 2
        if not person or weight < 2:
            return
        # Their own words only, and not the ones said as a joke. This is what stops one person's facts landing on another.
        if not grounded(fact, own_words(person, theirs)):
            return
        vector = (await self.meaning.of([fact]))[0]
        try:
            await asyncio.to_thread(lambda: self.people.remember(person, fact, weight=min(weight, 4), place=place, open=open, vector=vector, episode=episode, sure=0.6, guild=guild))
        except NotSaved:
            log.debug("Left something out")

    async def _event(self, item, names: dict[str, int], theirs: list[Said], guild: int, place: int, open: bool, episode: int | None) -> None:
        person = names.get(str(item.get("who") or "").strip()) if isinstance(item, dict) else None
        event = bare(item.get("what"), names) if person else ""
        if not person or len(event.split()) < 2 or not grounded(event, own_words(person, theirs)):
            return
        vector = (await self.meaning.of([event]))[0]
        try:
            await asyncio.to_thread(lambda: self.people.add_event(person, guild, place, open, event, vector=vector, episode=episode))
        except NotSaved:
            log.debug("Left something out")

    async def _over(self, item, names: dict[str, int], theirs: list[Said], place: int, guild: int = 0, open: bool = False) -> None:
        """They said something has stopped being true. It's archived only if they really said so, about something he really has."""
        person = names.get(str(item.get("who") or "").strip()) if isinstance(item, dict) else None
        what = bare(item.get("what"), names) if person else ""
        need = words(what)
        said = [s.text for s in theirs if s.person == person and GONE.search(s.text) and not joking(s.text) and not s.text.rstrip().endswith("?")]
        if need and any(len(need & words(text)) >= max(1, 0.5 * len(need)) for text in said):
            vector = (await self.meaning.of([what]))[0]
            await asyncio.to_thread(self.people.no_longer, person, what, vector, place, guild, open)

    @staticmethod
    def _clean(text, longest: int) -> str:
        text = re.sub(r"\s+", " ", str(text or "")).strip()
        if len(text) < 8 or SENSITIVE.search(text) or SECRET.search(text) or re.fullmatch(r"(?:none|empty|nothing|n/?a|no .{0,30})\W*", text, re.I):
            return ""
        return text[:longest]

    async def at_night(self) -> None:
        now = dt.datetime.fromtimestamp(self.clock(), UK)
        today = now.strftime("%Y-%m-%d")
        if self.backed_up == today or now.hour != 4:
            return
        self.backed_up = today
        try:
            await asyncio.to_thread(nightly, self.people.path)
        except (OSError, sqlite3.Error):
            log.exception("Tonight's backup didn't work")
        gone = await asyncio.to_thread(self.people.tidy)
        await asyncio.to_thread(self.people.forget_routes)
        self.trouble = await asyncio.to_thread(self.people.healthy)
        if self.trouble:
            log.error("The database check found a problem: %s. The backups are in the backups folder.", self.trouble)
        if self.knowledge:
            await asyncio.to_thread(self.knowledge.tidy)
        log.info("Memory backed up and tidied (%s repeated facts folded together, nothing deleted)", gone)


def bare(text, names) -> str:
    """'Lewis flies the A320' -> 'flies the A320', since who it's about is kept separately."""
    starts = "|".join(["he", "she", "they", *(re.escape(n) for n in names)])
    text = re.sub(rf"^(?:{starts})(?:'s)?\s+(?=[a-z])", "", re.sub(r"\s+", " ", str(text or "")).strip(" ."), flags=re.I)
    return text[:1].lower() + text[1:] if re.match(r"[A-Z][a-z]+(?:s|ed)\b|(?:Got|Put|Went|Came|Won|Bought|Sold|Flew|Broke|Built|Did|Had|Made|Took|Lost|Beat|Ate)\b", text) else text


def own_words(person: int, theirs: list[Said]) -> str:
    """What this person said about themselves, and meant. Checking against it is what stops one person's life landing on another.

    "you put it in the sea last night" is about whoever they were talking to, and "Kit flies like he's delivering eggs" is about Kit."""
    others = {s.name.split(" ")[0].casefold() for s in theirs if s.person != person}
    kept = []
    for said in theirs:
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", said.text) if said.person == person else ():
            mine = re.search(r"\b(?:i|i'?m|i'?ve|i'?d|i'?ll|me|my|mine|we|we'?ve|our|us)\b", sentence, re.I)
            first = (re.findall(r"\w+", sentence.casefold()) or [""])[0]
            if joking(sentence) or not mine and (re.search(r"\b(?:you|your|yours|you're|ur|u)\b", sentence, re.I) or first in others or re.match(r"\W*(?:he|she|they)\b", sentence, re.I)):
                continue
            kept.append(sentence)
    return " ".join(kept)


def in_their_words(theirs: list[Said], most: int = 3) -> str:
    """A summary made of what people actually said, for when the model's own doesn't hold up. It can't be wrong, only plain."""
    worth = [(len(words(s.text)), n, s) for n, s in enumerate(theirs) if len(words(s.text)) >= 3 and not SENSITIVE.search(s.text) and not SECRET.search(s.text) and not joking(s.text)]
    best = sorted(sorted(worth, key=lambda w: (-w[0], w[1]))[:most], key=lambda w: w[1])
    return "; ".join(f'{s.name} said "{s.text[:110].strip()}"' for _, _, s in best)


def grounded_enough(text: str, said: str) -> bool:
    """A summary may rephrase, but most of its longer words should have come up in the chat."""
    need = {w[:5] for w in re.findall(r"[a-z0-9]{5,}", text.lower())} - {w[:5] for w in
            "discussed talked chatted about their asked helped explained mentioned agreed needs still going trying problem issue fixed suggested wanted between other joked group having should would could after before".split()}
    have = {w[:5] for w in re.findall(r"[a-z0-9]{3,}", said.lower())}
    return bool(text) and len(need & have) >= 0.5 * len(need)
