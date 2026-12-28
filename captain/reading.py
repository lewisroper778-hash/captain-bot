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

SURE = 0.5                                  # how much more likely than not it has to be, after everything else it might be has had its share
_NICE = re.compile(r"\b(?:lovely|great|brilliant|fantastic|perfect|wonderful|delightful|smashing|joy|fun|treat|best|lucky|love|glad|enjoy\w*|well|nice|relaxing|good|thanks|thank)\b", re.I)
_NASTY = re.compile(r"\b(?:lost|broke\w*|fire|flood\w*|fell|again|late|delay\w*|queue|ill|poison\w*|cold|stuck|bill|clamped|locked|rain\w*|wet|leak\w*|hours?|crash\w*|died|burnt|only)\b", re.I)


def signs(text: str) -> list[float]:
    return [float(bool(found)) for found in (
        re.search(r"\b(?:harry|husband|married|marry)\b", text, re.I), re.search(r"\b(?:you|u|ya|your|ur|you'?re)\b", text, re.I), "?" in text or re.match(r"\W*(?:who|what|why|when|how|do|does|is|are|did|can)\b", text, re.I),
        _NICE.search(text), _NASTY.search(text), _NICE.search(text) and _NASTY.search(text), re.match(r"\W*(?:he|she|they|his|her)\b", text, re.I), re.search(r"\b(?:i|i'?m|my|me)\b", text, re.I), re.search(r"\b(?:said|says|asked|asks|told|keeps)\b", text, re.I),
        re.search(r"[😏😉🍆🍑😜💋]|\bwink\b|\booh\b", text, re.I), len(text.split()) <= 4)]


def kind_of(text: str, vector) -> tuple[str, float]:
    """What sort of thing it is, and how sure that is. '' for something that means what it says."""
    found = learned.scores("reading", vector, signs(text))
    if not found:
        return "", 0.0
    best = max(found, key=found.get)
    return ("", found[best]) if best == "plain" or found[best] < SURE else (best, found[best])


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


@dataclass(frozen=True)
class Reading:
    kind: str = ""
    sure: float = 0.0

    def note(self, who: str) -> str:
        return SAYS[self.kind].format(who=who) if self.kind else ""
