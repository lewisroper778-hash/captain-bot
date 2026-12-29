"""Decides whether a message is for him, or worth joining in with, before any model that writes is asked anything.

Everything here happens on the server in a few thousandths of a second. The rules are plain, and the one thing they can't do, telling a question he could help with from one meant for the
people in the room, is a few hundred numbers applied to what the message means. Each answer comes with its reason, so that "why did he say nothing?" can be looked up.

What was said lately is kept in memory to make sense of the next message, never written down, and gone when he restarts.
"""
from __future__ import annotations

import re
import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass, field

from . import learned

LEVELS = {"called": "Only when called", "normal": "Normal", "join": "Joins in", "home": "His channel"}
SENSITIVITY = {"low": "Low", "normal": "Normal", "high": "High"}
HIM = -1                                    # who a line is for, when it's for Dave


@dataclass(frozen=True)
class Setting:
    """How a channel is set. `picked` is whether somebody chose it, which matters in a channel that not everybody can see."""
    level: str = "normal"
    sensitivity: str = "normal"
    cooldown: int = 5                       # minutes between times he joins in without being asked
    picked: bool = False


@dataclass
class Heard:
    person: int
    at: float
    text: str
    mine: bool = False
    to: int = 0                             # who it was for, if that was clear


@dataclass
class Talk:
    """A conversation he's in, in one channel."""
    people: dict[int, float] = field(default_factory=dict)      # everybody he has been talking with, and when they last were
    spoke: float = 0.0                      # when he last said something
    last: str = ""                          # what it was
    busy: int = 0                           # answers he's still working on
    elsewhere: dict[int, float] = field(default_factory=dict)       # who has since turned to somebody else, and when


@dataclass(frozen=True)
class Decision:
    speak: bool
    why: str
    score: float = 0.0
    signs: tuple[str, ...] = ()
    wait: float = 0.0                       # seconds to give somebody else the chance to answer first
    invited: bool = True                    # whether anybody asked him


# How long a conversation lasts without his name, and how much it takes to count as part of it.
LASTS = {"low": 120, "normal": 300, "high": 600}
NEEDED = {"low": 0.65, "normal": 0.5, "high": 0.38}
INVITING = {"low": 0.8, "normal": 0.65, "high": 0.5}
ANSWERABLE = 0.7                             # how sure to be that there's a proper answer to it, before it counts as a question whatever way it's put
ALONE = 600                                 # with nobody else about for this long, a question is as good as put to him
WAIT = 45                                   # how long the others get to answer first
MOVED_ON = 8                                # this many lines without him, and they're talking among themselves

REACTION = re.compile(r"(?:lo+l+|lmf?ao+|ha(?:ha)+h?|he(?:he)+|ok(?:ay)?|k+|yes+|yeah+|yep|yup|no+|nope|nah|nice|cool|brb|gg|same|true|wow|omg|oof|ouch|aw+|mm+|hm+|ah+|oh+|yikes|\W+)(?:[\s!.,]+(?:mate|lol|haha+|then|yeah))*[\s!.]*", re.I)
YES_NO = re.compile(r"\W*(?:ye(?:s+|ah+|p|a)|yup|no+(?:pe)?|nah|go on(?: then)?|ok(?:ay)?|sure|please|maybe|not really|a bit|both|neither|either|dunno|why not)\b", re.I)
QUESTION = re.compile(r"\?|^\W*(?:(?:and|but|so|ok|oh|no|well|then|right|wait|yeah)\W+)?(?:what|whats|why|how|hows|when|where|wheres|who|whos|which|can|could|does|do|did|is|are|was|were|should|would|will|has|have|isn'?t|aren'?t|don'?t|any(?:one|body)?)\b|\b(?:do|did|would|could|can|are|have) (?:you|u|ya)\b[^.!]*$", re.I)
YOU = re.compile(r"\b(?:you|u|ya|yours?|ur|yourself|you'?(?:re|ve|d|ll))\b", re.I)
CARRIES_ON = re.compile(r"\W*(?:and|but|so|or|then|also|why|how come|really|what about|how about|what if|even if|though|because|cos|still|same|not even|fair|true|seriously|which one|like what|is that|does that|that'?s|it'?s|in that case|go on)\b|\bthough\W*$", re.I)
TO_ALL = re.compile(r"\b(?:any(?:one|body)|every(?:one|body)|some(?:one|body)|you (?:lot|all|guys)|yous|all of you|lads|guys|folks|people|chat|does no ?one)\b", re.I)
SHRUG = re.compile(r"\W*(?:no idea|dunno|don'?t know|idk|not a clue|no clue|not sure|same|good question|haven'?t a clue|wish i knew|me neither|beats me)\b.{0,25}", re.I)
_ASKS_FOR = re.compile(r"^\W*(?:please |can (?:you|u|someone) |could (?:you|someone) )?(?:tell|give|show|explain|help|write|recommend|suggest|name|translate|work out|calculate|remind|sing|roast|describe)\b", re.I)
_LOOKING_UP = re.compile(r"^\W*(?:what(?:'?s| is| are| was| were| does| do)|how (?:do|does|did|many|much|far|long|big|old|tall|fast)|why (?:do|does|is|are|did)|who (?:was|is|invented|wrote|won)|when (?:did|was|is)|where (?:is|was)|which|is it true|difference between)\b", re.I)
_PLANS = re.compile(r"\b(?:later|tonight|tomorrow|coming|playing|on for|fancy|up for|free|pick(?:ing)? (?:me|you)|lift|meet(?:ing)?|pub|round mine|see you|on my way|be there|bring|picked up|train|home|shift|finish(?:ed|ing)? work)\b", re.I)
_MINE = re.compile(r"^\W*(?:i|i'?m|i'?ve|i'?ll|my|we|we'?re|we'?ve|just|been|got|gonna|going)\b", re.I)


def signs(text: str) -> list[float]:
    """What the word lists make of it, to go with what it means."""
    return [float(bool(found)) for found in (QUESTION.search(text), YOU.search(text), TO_ALL.search(text), _ASKS_FOR.search(text), _LOOKING_UP.search(text), _PLANS.search(text), _MINE.search(text), len(text.split()) <= 3)]


def inviting(text: str, vector) -> float:
    """From 0 to 1, how much this wants an answer that he could give, whoever it was put to."""
    return learned.score("inviting", vector, signs(text))


class Attention:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.lines: dict[int, deque[Heard]] = defaultdict(lambda: deque(maxlen=16))
        self.talks: dict[int, Talk] = defaultdict(Talk)
        self.joined: dict[int, float] = {}                      # when he last joined in without being asked
        self.known: set[int] = set()                            # channels where he knows what was said before now
        self.decisions: deque[tuple[int, int, float, Decision]] = deque(maxlen=500)       # (message, channel, when, what he decided). Never what was said

    # What has been going on -------------------------------------------------------------------------------------
    def heard(self, place: int, person: int, text: str, to: int = 0, at: float | None = None) -> Heard:
        line = Heard(person, self.clock() if at is None else at, text, to=to)
        self.lines[place].append(line)
        return line

    def answering(self, place: int, person: int) -> None:
        """He has started on an answer. On a home processor that can take half a minute, and people don't stop typing."""
        talk = self.talks[place]
        talk.busy += 1
        talk.people[person] = self.clock()
        talk.elsewhere.pop(person, None)

    def said(self, place: int, person: int, text: str, at: float | None = None) -> None:
        talk, now = self.talks[place], self.clock() if at is None else at
        talk.people[person], talk.spoke, talk.last = now, now, text
        self.lines[place].append(Heard(0, now, text, mine=True, to=person))

    def finished(self, place: int) -> None:
        self.talks[place].busy = max(0, self.talks[place].busy - 1)

    def turned_away(self, place: int, person: int) -> None:
        """They're talking to somebody else now."""
        self.talks[place].people.pop(person, None)
        self.talks[place].elsewhere[person] = self.clock()

    def note(self, message: int, place: int, decision: Decision) -> Decision:
        self.decisions.append((message, place, time.time(), decision))
        if decision.speak and not decision.invited:
            self.joined[place] = self.clock()
        return decision

    def why(self, message: int) -> Decision | None:
        return next((d for ident, _, _, d in reversed(self.decisions) if ident == message), None)

    # Working it out ------------------------------------------------------------------------------------------------
    def _since_him(self, place: int, this: Heard | None) -> list[Heard]:
        """What everybody has said since he last did, up to `this`."""
        found = []
        for line in reversed(self.lines[place]):
            if line.mine:
                break
            found.append(line)
        found = found[::-1]
        return found[:next((i for i, line in enumerate(found) if line is this), len(found))]

    def carrying_on(self, place: int, person: int, text: str, alike: float, sensitivity: str = "normal", this: Heard | None = None, wanted: float = 0.0) -> tuple[float, tuple[str, ...]]:
        """How likely it is that this is part of a conversation with him. `alike` is how close it is in meaning to what he last said, and `wanted` how much it wants an answer that he could give, both from 0 to 1."""
        talk, now, lasts = self.talks.get(place), self.clock(), LASTS[sensitivity]
        if not talk or not (talk.spoke or talk.busy):
            return 0.0, ()
        since = 0.0 if talk.busy else now - talk.spoke
        after = self._since_him(place, this)
        if since > lasts:
            return 0.0, (f"nothing said to him for {since / 60:.0f} minutes",)
        if len(after) >= MOVED_ON:
            return 0.0, ("they've been talking among themselves",)
        others = [line for line in after if line.person != person]
        theirs = person in talk.people and now - talk.people[person] <= 2 * lasts
        question = bool(QUESTION.search(text)) or wanted >= ANSWERABLE
        if REACTION.fullmatch(text.strip()) and not (theirs and not others and talk.last.rstrip().endswith("?") and YES_NO.match(text)):
            return 0.0, ("only a reaction",)
        if theirs and not others:
            score, found = 0.9, ["they were talking to him, and nobody has spoken since"]
        elif theirs:
            score, found = 0.42 - 0.04 * (len(others) - 1), ["they were talking to him"]
        elif since <= 90 and len(after) <= 4:
            score, found = 0.3, ["he's in a conversation here"]
        else:
            score, found = 0.1, []
        for right, worth, name in (
                (question, 0.15, "a question"), (YOU.search(text) and not TO_ALL.search(text), 0.12, "says you"), (CARRIES_ON.match(text), 0.15, "carries on from something"),
                (alike >= 0.4, 0.25, "about what he said"), (0.28 <= alike < 0.4, 0.12, "close to what he said"),
                (talk.last.rstrip().endswith("?") and theirs and not question, 0.15, "he'd asked them something"),
                (theirs and others and wanted >= ANSWERABLE, 0.35, "something he could answer")):          # Neil chipped in, and Gemma has gone back to asking him about shoes
            if right:
                score += worth
                found.append(name)
        last = others[-1] if others else None
        if last and now - last.at < 90 and (last.to == person or QUESTION.search(last.text) and not question):
            score -= 0.35
            found.append("answers somebody else")
        if person in talk.elsewhere and alike < 0.4 and any(line.at >= talk.elsewhere[person] for line in others):             # "Marta what time's your train", "ten past six", "do you want picking up"
            score -= 0.35
            found.append("they're talking to somebody else")
        if not theirs and TO_ALL.search(text) and alike < 0.28:
            score -= 0.15
            found.append("asked everybody")
        return score - 0.25 * since / lasts, tuple(found)

    def in_touch(self, place: int, sensitivity: str = "normal") -> bool:
        """Whether there's a conversation with him that this could be part of."""
        talk = self.talks.get(place)
        return bool(talk and (talk.busy or talk.spoke and self.clock() - talk.spoke <= LASTS[sensitivity]))

    def alone(self, place: int, person: int) -> bool:
        """Whether nobody else has been about."""
        now = self.clock()
        return not any(not line.mine and line.person != person and now - line.at < ALONE for line in self.lines[place])

    def join_in(self, place: int, person: int, text: str, wanted: float, setting: Setting, open: bool) -> Decision:
        """Nobody has called him and he isn't in the conversation. `wanted` is from `inviting`."""
        now, others = self.clock(), [line for line in self.lines[place] if not line.mine and line.person != person]
        text = text.strip()
        no = lambda why, *found: Decision(False, why, wanted, found, invited=False)
        if setting.level == "called":
            return no("this channel is set to only when he's called")
        if not open and not setting.picked:
            return no("it's a private channel, and nobody has asked for him to join in here")
        enough, alone = INVITING[setting.sensitivity], self.alone(place, person)
        if wanted < enough:
            return no("nothing in it for him to answer")
        if now - self.joined.get(place, -1e9) < setting.cooldown * 60:
            return no(f"he joined in less than {setting.cooldown} minutes ago")
        if alone:
            return Decision(True, "a question with nobody else about to answer it", wanted, invited=False)
        if setting.level != "join":
            return no("other people are talking, and nobody has asked for him to join in here")
        lately = list(self.lines[place])[-10:]
        if sum(line.mine for line in lately) > 0.4 * len(lately):
            return no("he has said plenty already")
        if YOU.search(text) and not TO_ALL.search(text) and others and now - others[-1].at < 120:
            return no("it's for whoever they're talking to")
        return Decision(False, "waiting to see whether anybody else answers", wanted, wait=WAIT, invited=False)

    def still_waiting(self, place: int, person: int, at: float) -> bool:
        """Whether nobody has answered since then. "No idea, sorry" isn't an answer."""
        return not any(line.at > at and line.person != person and not SHRUG.fullmatch(line.text.strip()) for line in self.lines[place])
