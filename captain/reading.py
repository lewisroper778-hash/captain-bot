"""Works out what somebody is getting at when it isn't what they said: a double meaning, a dig, a hint, a moan dressed up as praise.

The home model is good company and poor at this. Asked outright, it spots most innuendo, and then answers the words anyway. It misses hints and sayings altogether. So the little model that finds
memories compares a message with examples of each kind, and the program tells Gemma which it is before she answers. When it isn't sure, it says nothing, because being told there's a joke where there
isn't one is worse than missing one.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from . import learned

SURE = 0.42                                 # how likely it has to be, when it might be any of fifteen things
PLAIN = 0.35                                # and how likely it can still be to mean just what it says, before a real question gets a joke for an answer
ABOUT_HIM = frozenset(("innuendo", "windup", "flirting", "marriage"))
_NICE = re.compile(r"\b(?:lovely|great|brilliant|fantastic|perfect|wonderful|delightful|smashing|superb|excellent|joy|fun|treat|best|lucky|love|glad|enjoy\w*|thrilled|natural|romance|paradise|dream|well|nice\w*|relaxing|good|pleasure|ideal|promising|cosy|ten out of ten|five star)\b", re.I)
_NASTY = re.compile(r"\b(?:los[et]|broke\w*|fire|flood\w*|fell|fallen|again|late|delay\w*|queue|ill|sick|poison\w*|cold|stuck|bill|fine|clamped|locked|rain\w*|snow|wet|leak\w*|hours?|crash\w*|died?|burn\w*|rat|bins?|flat|ambulance|a and e|toilet|jammed|puddle|pond|floating|gone|off|smash\w*|scratch|hanging|hold|meetings?|traffic|cancelled)\b", re.I)
_PLAYED_DOWN = re.compile(r"\b(?:a? ?(?:bit|touch|little|slight(?:ly)?|small|minor)|only|just|not ideal|at least|apart from|so that'?s)\b", re.I)
_FAINT = re.compile(r"\b(?:brave|bold|different|unusual|interesting|certainly|confidence|energy|filling|trying|project|memorable|sighed|laughed|whistled|praying|clapped|asked if|suddenly|politely)\b", re.I)
_DOUBLE = re.compile(r"\b(?:stiff|hard|tight|firm|deep|big(?:ger|gest)?|massive|huge|long|size|package|sausage|cucumber|melons?|jugs?|pair|knob|hose|pipes?|plumbing|joystick|throttle|cockpit|flaps?|undercarriage|landing gear|runway|ride|bumpy|top|bottom|underneath|on (?:my|your|his|her) knees|bed|trousers|uniform|hands?|rub|grab\w*|pull|push|slip\w*|"
                     r"in and out|went in|go(?:es|ing)? (?:in|down)|get it up|keep it up|finish\w*|bang\w*|lucky|early night|late night|quiet|sleep|netflix|nightcap|coffee|wink|nudge|ooh|matron|full service|a go|help)\b", re.I)
_SULKING = re.compile(r"\b(?:fine|bothered|matter|don'?t mind me|ignore me|used to it|whatever|nobody|without me|on my own|by myself|worr(?:y|ies)|anyway|invite\w*|mentioned)\b", re.I)


def signs(text: str) -> list[float]:
    """Things that can be counted, for the little model to weigh along with what the message is about. None of them settles anything by itself."""
    you, nice, nasty, double = (re.search(p, text, re.I) for p in (r"\b(?:you|u|ya|your|ur|you'?re)\b", _NICE.pattern, _NASTY.pattern, _DOUBLE.pattern))
    harry, asks = re.search(r"\b(?:harry|husband|married|marry)\b", text, re.I), "?" in text or re.match(r"\W*(?:who|what|why|when|how|do|does|is|are|did|can|where|which)\b", text, re.I)
    return [float(bool(found)) for found in (
        harry, you, asks, nice, nasty, nice and nasty, re.match(r"\W*(?:he|she|they|his|her)\b", text, re.I), re.search(r"\b(?:i|i'?m|my|me)\b", text, re.I), re.search(r"\b(?:said|says|asked|asks|told|keeps)\b", text, re.I),
        re.search(r"[😏😉🍆🍑😜💋]|\bwink\b|\booh\b", text, re.I), len(text.split()) <= 4, _PLAYED_DOWN.search(text) and nasty, _FAINT.search(text), double, double and harry, double and you, _SULKING.search(text), re.match(r"\W*(?:how (?:do i|long|many|much|big)|what(?:'s| is) (?:a|the)|where|when|which)\b", text, re.I))]


@dataclass(frozen=True)
class Reading:
    kind: str = ""
    sure: float = 0.0
    plain: float = 1.0              # how likely it is to mean just what it says

    @property
    def joke(self) -> bool:
        """Whether it's clearly enough not a real question, even though it looks like one."""
        return bool(self.kind) and self.plain <= PLAIN

    @property
    def about_him(self) -> bool:
        return self.joke and self.kind in ABOUT_HIM

    def note(self, who: str) -> str:
        return SAYS[self.kind].format(who=who) if self.kind else ""


def of(text: str, vector) -> Reading:
    """What sort of thing it is, or nothing for something that means what it says."""
    found = learned.scores("reading", vector, signs(text))
    if not found:
        return Reading()
    best, plain = max(found, key=found.get), found["plain"]
    if best in ("marriage", "innuendo") and found["innuendo"] >= 0.35 > plain:          # it's about the two of them either way, and one of those is the joke
        best = "innuendo"
    elif best == "plain" or found[best] < SURE:
        best = ""
    return Reading(best, found[best] if best else 0.0, plain)


# What Gemma is told about each. Said as what's going on and what to do about it, never what to say.
SAYS = {
    "innuendo": "That's innuendo, said for a laugh, and you got it straight away. Give back something just as cheeky that keeps the double meaning going. Nothing explicit, and stick to the joke",
    "flirting": "{who} is flirting for a laugh. Enjoy it and be cheeky back, but you're Harry's",
    "marriage": "{who} is teasing you about you and Harry. Answer about the two of you, cheeky and fond, and stick to the joke",
    "windup": "That's a friendly wind-up, and it's about you. Give it back: one quick comeback about {who}, picking up on the words {who} just used. Don't agree with it, explain it or be nice about it",
    "went badly": "{who} is being sarcastic: it went badly. Take {who}'s side and be funny about how bad it was",
    "no good": "What {who} is really saying is that it was terrible, and nobody would say so. React to how bad it must have been",
    "keen": "What {who} is really describing is somebody who fancies them, and they haven't twigged. Point it out, and take the mick",
    "turned down": "What {who} is really saying is that it was a polite no. See through it, commiserate, and be funny about it",
    "in trouble": "What that really means is trouble. Say so, and enjoy it a bit",
    "excuse": "What that really is, is an excuse to get out of something. See through it, and have a laugh about it",
    "not really fine": "{who} says it's fine, and it isn't. Notice that, gently, and ask what's up",
    "no answer wanted": "{who} doesn't want an answer to that. It's a moan, so join in with it",
    "wants to be asked": "{who} wants somebody to ask. So ask, and make a bit of a fuss about it",
    "dig at somebody": "That's a dig at somebody for being slow, lazy, tight or full of themselves. Get it, and pile on in a friendly way",
}
GENTLE = frozenset(("not really fine",))

# Anything about him and Harry gets answered as that. He used to be told to make up what was going on at home, so "is Harry getting lucky tonight?" got a story about a kettle.
HARRY = re.compile(r"\b(?:harry|(?:your|the) (?:husband|hubby|other half)|you two)\b", re.I)
_WHAT_IS_HE_UP_TO = re.compile(r"\b(?:how(?:'?s| is|s)|what(?:'?s| is|s| has|'?ve| have)|where(?:'?s| is|s))\b.{0,25}\b(?:harry|husband|hubby|kids?|chardonnay|kevin|barry|home|family)\b(?=\W*(?:$|today|tonight|doing|up to|been|getting on|then|these days|at the minute|cooking|making|having|at)\b|\W*$)|\bwhat (?:has|have|did) (?:harry|the kids|you and harry|you two|you lot)\b.{0,20}\b(?:do(?:ne|ing)?|up to|been)\b|\banything (?:happening|going on) at home\b", re.I)


def asks_after_home(text: str) -> bool:
    """Whether they want to know what's going on at his, which is the only time he should make something up about it."""
    return bool(_WHAT_IS_HE_UP_TO.search(text))


def about_harry(text: str, reading: Reading) -> str:
    if not HARRY.search(text) or asks_after_home(text):
        return ""
    if reading.kind == "innuendo":
        return SAYS["innuendo"] + ". It's about you and Harry"
    if reading.kind == "flirting":
        return SAYS["flirting"]
    return "That's about you and Harry, so answer exactly that: quick, cheeky and fond of him. If {who} is teasing, tease back. No story about what happened at home"


# Sayings a small model takes at their word. What they mean, and never what to answer.
@lru_cache(maxsize=1)
def _sayings() -> list[tuple[re.Pattern[str], str, str]]:
    try:
        rows = json.loads((Path(__file__).parent / "sayings.json").read_text())
    except (OSError, ValueError):
        return []
    return [(re.compile(rf"\b(?:{pattern})\b", re.I), saying, meaning) for pattern, saying, meaning in rows]


def sayings(text: str, most: int = 2) -> str:
    """'"A right barney" means a loud argument', for any of them in the message."""
    found = [f'"{saying}" means {meaning}' for pattern, saying, meaning in _sayings() if pattern.search(text)]
    return ". ".join(found[:most])
