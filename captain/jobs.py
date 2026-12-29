"""Keeps hold of what he was doing for somebody, so that "try again", "that's wrong" and "in km" are about that, and not about whatever the words happen to match.

This used to be left to the home model, with nothing to say what was being tried again. Asked to have another go at a translation, she picked something up from an earlier chat.

A job is what was asked, what he answered, and what he needed for it: the words to translate, or the picture. It's kept in memory only, for half an hour, and goes when he restarts.
"""
from __future__ import annotations

import re
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field

from . import learned
from .languages import Foreign
from .pictures import Step

LASTS = 1800                                # seconds
MOVED_ON = 420                              # after this long, a loose remark isn't about it any more, though "try again" still is
AGAIN, WRONG, SURE, CHANGE, MORE, DONE, NEW = "again", "wrong", "sure", "change", "more", "done", "new"
REDO = frozenset((AGAIN, WRONG, SURE))
_AGAIN = re.compile(r"\b(?:again|another (?:go|try|attempt|shot|crack)|one more (?:go|time|try)|once more|retry|redo|second (?:go|try)|over again|take two|start over)\b", re.I)
_WRONG = re.compile(r"\b(?:wrong|incorrect|not right|isn'?t right|not what|rubbish|bollocks|nonsense|made (?:that|it) up|way off|misread|mistake|not even close|mixed (?:them|it) up|other way round|didn'?t (?:answer|do)|nothing to do with)\b|^\W*(?:no+|nope|nah|er no|wrong)\b", re.I)
_SURE = re.compile(r"\b(?:sure|certain|positive|really|definitely|double.?check|check (?:that|it|your)|seriously|guessing|bet on|honestly)\b|^\W*is (?:that|it) (?:really )?(?:right|true)", re.I)
_CHANGE = re.compile(r"\b(?:shorter|longer|simpler|simple|plain|more|less|too much|bigger|smaller|brighter|darker|bit|in (?:km|miles|feet|pounds|english|french|spanish|german|metric|kg|litres)|instead|as well|bullet|list|same (?:again|for)|undo|go back|just the|skip|waffle|now)\b", re.I)
_DONE = re.compile(r"^\W*(?:thanks?|cheers|ta|nice one|legend|brilliant|perfect|sorted|lovely|spot on|great|haha\w*|lo+l|lmao|ok(?:ay)?|cool|fair enough|got it|good (?:lad|bot|one)|love it|amazing|wow|bye|night|never ?mind|forget it|kidding|(?:only |just )?joking)\b", re.I)
_ASKS = re.compile(r"\?|^\W*(?:and |but |so |or )?(?:what|which|who|where|when|why|how|is|are|does|do|did|can|could|should|will|would)\b", re.I)
_POINTS = re.compile(r"\b(?:it|that|this|those|them|one|same|other|there)\b", re.I)


def signs(text: str) -> list[float]:
    """Hints to go with what it means. None of them settles it."""
    count = len(text.split())
    return [float(bool(found)) for found in (_AGAIN.search(text), _WRONG.search(text), _SURE.search(text), _CHANGE.search(text), _DONE.search(text), _ASKS.search(text), _POINTS.search(text), count <= 2, 2 < count <= 6, count > 12)]


def follows(text: str, vector) -> dict[str, float]:
    """How likely it is to be each sort of thing people say straight after an answer, or something new."""
    return learned.scores("following", vector, signs(text))


@dataclass
class Job:
    kind: str                               # "answer", "sum" (done by the program), "translation" or "picture"
    asked: str                              # what they said, in their own words
    answer: str = ""                        # what he came back with
    went: str = ""
    private: bool = False                   # there were memories in front of him, so nothing about it goes online
    foreign: Foreign | None = None          # what there was to translate
    into: str = ""                          # and into what, if not English
    picture: bytes = b""                    # the picture as it was first posted, so that changes never pile up on each other
    name: str = ""
    steps: tuple[Step, ...] = ()
    owner: str = ""
    tries: list[str] = field(default_factory=list)          # what he said the times before
    when: float = 0.0
    numbers: set[int] = field(default_factory=set)          # his messages about it


@dataclass(frozen=True)
class Redo:
    """They want him to look at his last answer again."""
    how: str                                # AGAIN, WRONG or SURE
    job: Job


class Jobs:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.latest: OrderedDict[tuple[int, int], Job] = OrderedDict()          # (channel, person): the last thing he did for them

    def keep(self, place: int, person: int, job: Job) -> None:
        job.when = self.clock()
        self.latest[(place, person)] = job
        self.latest.move_to_end((place, person))
        while len(self.latest) > 60:
            self.latest.popitem(last=False)
        held = 0
        for old in reversed(self.latest.values()):          # pictures are big, so only the last few are held on to
            held += len(old.picture)
            if held > 40_000_000 and old is not job:
                old.picture = b""

    def find(self, place: int, person: int, replying_to: int = 0) -> Job | None:
        """What this person's message could be about: whatever they've replied to, whoever it was for, or the last thing he did for them."""
        now = self.clock()
        if replying_to:
            return next((job for (where, _), job in reversed(self.latest.items()) if where == place and replying_to in job.numbers and now - job.when < 24 * 3600), None)
        job = self.latest.get((place, person))
        return job if job and now - job.when < LASTS else None

    def last_here(self, place: int) -> Job | None:
        """The last thing he did for anybody in this channel, for when somebody else says "that's wrong"."""
        job = next((job for (where, _), job in sorted(self.latest.items(), key=lambda kept: -kept[1].when) if where == place), None)
        return job if job and self.clock() - job.when < MOVED_ON else None

    def recent(self, job: Job) -> bool:
        return self.clock() - job.when < MOVED_ON
