"""Remembers conversations once they've gone quiet, and looks after the memory at night.

Only the home model ever reads conversations for this, so nothing personal leaves the server and none of the online allowance is used.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from .config import Model
from .database import nightly
from .people import SECRET, SENSITIVE, NotSaved, People
from .providers import Brain, BrainUnavailable, Interrupted
from .recall import Meaning, grounded, joking

log = logging.getLogger(__name__)
QUIET = 300                 # seconds without a message before a conversation counts as finished
AT_ONCE = 40                # messages read in one go
LONGEST_WAIT = 3 * 3600     # when the home model is busy or still loading, how long to keep trying
UK = ZoneInfo("Europe/London")

SHAPE = {
    "type": "object", "required": ["summary", "unfinished", "in_joke", "facts"],
    "properties": {
        "summary": {"type": "string"}, "unfinished": {"type": "string"}, "in_joke": {"type": "string"},
        "facts": {"type": "array", "maxItems": 6, "items": {
            "type": "object", "required": ["who", "fact", "importance", "serious"],
            "properties": {"who": {"type": "string"}, "fact": {"type": "string"}, "importance": {"type": "integer"}, "serious": {"type": "boolean"}}}}}}
TASK = """You keep Dave's diary. Read this group chat and fill in the form.
- summary: one or two plain sentences on what they talked about and how it ended, using people's names. Empty if it was only greetings or banter.
- unfinished: something a person said they still have to do or fix, with their name. Empty if nothing.
- in_joke: a joke this group would find funny again, in a few words. Empty if none.
- facts: lasting things people said about THEMSELVES that a friend would remember: what they fly, their sim, their computer, projects, likes and dislikes. In the third person, like "flies the Fenix A320".
  who: the exact name of the person who said it. importance: 1 trivial to 5 important. serious: false if they were joking or exaggerating.
Leave out anything about health, money, relationships, religion, politics, where people live, or passwords. Never guess. Never write down what Dave said about himself.

The chat:
"""


@dataclass(frozen=True)
class Said:
    message: int
    person: int             # 0 for Dave
    name: str
    text: str


class Keeper:
    def __init__(self, people: People, brain: Brain, meaning: Meaning, model: Model | None,
                 fetch: Callable[[int, int], Awaitable[list[Said] | None]], hard: Callable[[str], bool], clock: Callable[[], float] = time.time):
        self.people, self.brain, self.meaning, self.model = people, brain, meaning, model
        self.fetch, self.hard, self.clock = fetch, hard, clock
        self.backed_up = ""
        self.waiting: dict[int, float] = {}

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
        missing = self.people.without_meaning()
        if missing:
            for (table, ident, _), vector in zip(missing, await self.meaning.of([t for *_, t in missing])):
                if vector:
                    self.people.set_meaning(table, ident, vector)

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
        summary = self._clean(form.get("summary"), 320)
        if summary and grounded_enough(summary, " ".join([everything, *(s.text for s in lines), *names])):
            unfinished = self._clean(form.get("unfinished"), 200)
            vector = (await self.meaning.of([summary]))[0]
            self.people.add_episode(guild, place, open, list(names.values()), summary, unfinished if grounded_enough(unfinished, everything + " " + " ".join(names)) else "", vector)
        joke = self._clean(form.get("in_joke"), 140)
        if joke and grounded_enough(joke, " ".join(s.text for s in lines) + " " + " ".join(names)):
            self.people.add_joke(guild, place, open, list(names.values()), joke, (await self.meaning.of([joke]))[0])
        for item in form.get("facts") or []:
            await self._fact(item, names, theirs, place, open)

    async def _fact(self, item, names: dict[str, int], theirs: list[Said], place: int, open: bool) -> None:
        if not isinstance(item, dict) or item.get("serious") is not True:
            return
        person = names.get(str(item.get("who") or "").strip())
        fact = re.sub(r"^(?:he|she|they|\w+) (?=(?:flies|uses|likes|loves|hates|has|is|prefers|plays|works|wants)\b)", "", str(item.get("fact") or "").strip(), flags=re.I)
        weight = item.get("importance") if isinstance(item.get("importance"), int) else 2
        if not person or weight < 2:
            return
        # Their own words only, and not the ones said as a joke. This is what stops one person's facts landing on another.
        own = " ".join(s.text for s in theirs if s.person == person and not joking(s.text))
        others = [n for n, p in names.items() if p != person and re.search(rf"\b{re.escape(n)}\b", fact, re.I)]
        if others or not grounded(fact, own):
            return
        try:
            self.people.remember(person, fact, weight=min(weight, 4), place=place, open=open, vector=(await self.meaning.of([fact]))[0])
        except NotSaved as why:
            log.debug("Left something out: %s", why)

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
        await asyncio.to_thread(nightly, self.people.path)
        gone = await asyncio.to_thread(self.people.tidy)
        log.info("Memory backed up and tidied (%s old or repeated things removed)", gone)


def grounded_enough(text: str, said: str) -> bool:
    """A summary may rephrase, but most of its longer words should have come up in the chat."""
    need = {w[:5] for w in re.findall(r"[a-z0-9]{5,}", text.lower())} - {w[:5] for w in
            "discussed talked chatted about their asked helped explained mentioned agreed needs still going trying problem issue fixed suggested wanted between other joked group having should would could after before".split()}
    have = {w[:5] for w in re.findall(r"[a-z0-9]{3,}", said.lower())}
    return bool(text) and len(need & have) >= 0.5 * len(need)
