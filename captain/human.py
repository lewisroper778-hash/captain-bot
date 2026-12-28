"""Small things that make a chat feel like one: the time of day, not starting every reply the same way, and noticing when somebody isn't themselves."""
from __future__ import annotations

import datetime as dt
import re
from zoneinfo import ZoneInfo

UK = ZoneInfo("Europe/London")
_GREETS = re.compile(r"\b(?:good )?(?P<part>morning|afternoon|evening)\b", re.I)
OPENERS = 8


def part_of_day(hour: int) -> str:
    return "the middle of the night" if hour < 5 else "morning" if hour < 12 else "afternoon" if hour < 17 else "evening" if hour < 22 else "late"


def clock(text: str, now: dt.datetime | None = None) -> str:
    """What the time adds to a hello. "Morning" at half two is a gift, and so is anybody still up at four."""
    now = (now or dt.datetime.now(UK)).astimezone(UK)
    told = now.strftime("%H:%M")
    match = _GREETS.search(text)
    if match and len(text.split()) <= 6:
        said, real = match["part"].lower(), part_of_day(now.hour)
        if said != real and not (said == "evening" and real == "late") and not (said == "morning" and real == "the middle of the night"):
            return f"They said {said}, but it's {told}, so you can pull them up on it."
    if 1 <= now.hour < 5:
        return f"It's {told}, so they're up very late."
    return ""


def is_hello(text: str) -> bool:
    return bool(_GREETS.search(text)) and len(text.split()) <= 6


def openers(lines: list[str]) -> list[str]:
    """How his last few replies began, so that he can begin another way."""
    found = []
    for line in lines[-OPENERS:]:
        start = " ".join(re.findall(r"[\w']+", line)[:2])
        if start and not start[0].isdigit() and start.casefold() not in {f.casefold() for f in found}:
            found.append(start)
    return found


def fresh_start(lines: list[str]) -> str:
    used = openers(lines)
    return "Don't start with " + " or ".join(f'"{u}"' for u in used[-3:]) + "." if used else ""


def shape(text: str, recent: list[str]) -> str:
    """How long a reply this wants."""
    if len(text.split()) <= 4 and "?" not in text:
        return "One short line is plenty."
    if recent and all(len(r.split()) > 25 for r in recent[-2:]):
        return "Keep this one shorter than your last couple."
    return "Two or three short sentences."


FRUSTRATED = re.compile(r"\b(?:for (?:fuck|god|christ)'?s? ?sake|ffs|still (?:not|doesn'?t|won'?t|isn'?t)|again and again|tried everything|nothing works|(?:i )?give up|giving up|waste of time|this is (?:shit|bollocks|ridiculous))\b|\b(?:ugh|argh+)\b|[A-Z]{4,}(?: [A-Z]{2,}){2,}|\?!|!{2,}", re.I)
_SHOUT = re.compile(r"\b[A-Z]{3,}\b(?:\W+\b[A-Z]{2,}\b){2,}")


def unlike_them(texts: list[str], usual_words: float) -> str:
    """`texts` is what they've said lately. Only a gentle nudge, because a guess about somebody's mood is only a guess."""
    if not texts:
        return ""
    last = texts[-1]
    if _SHOUT.search(last) and len(last) < 200 or re.search(FRUSTRATED.pattern.replace(r"|[A-Z]{4,}(?: [A-Z]{2,}){2,}", ""), last, re.I):
        return "They sound frustrated. Skip the wind-up, be on their side, and be useful."
    short = [t for t in texts[-4:] if len(t.split()) <= 2]
    if usual_words >= 8 and len(texts) >= 4 and len(short) == 4:
        return "They're saying a lot less than usual. It may be nothing, so don't assume: go easy, and at most ask once, lightly, if they're alright."
    return ""


# Sarcasm can't be told for certain from text, so he's told it's likely and what the plain meaning would be.
_GLOWING = re.compile(r"\b(?:great|brilliant|fantastic|lovely|wonderful|perfect|love(?:ly)? (?:it|that)|amazing|superb|marvellous|just what i (?:needed|wanted)|living the dream|what a surprise|thanks a (?:lot|bunch)|cheers for that)\b", re.I)
_GRIM = re.compile(r"\b(?:crash\w*|broke\w*|fail\w*|delay\w*|cancel\w*|again|another|rain\w*|update|restart\w*|stuck|lost|late|traffic|monday|queue|error|bill|blue screen|dead|down|hour)\b", re.I)


def probably_sarcastic(text: str) -> bool:
    good = _GLOWING.search(text)
    return bool(good and _GRIM.search(text[:good.start()] + text[good.end():]) and "?" not in text and len(text.split()) <= 30)
