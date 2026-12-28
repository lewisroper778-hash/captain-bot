"""Checks an answer before it is sent, by comparing it with what was really looked up. Uses no AI."""
from __future__ import annotations

import re
from dataclasses import dataclass

# unit -> (what it measures, size in the base unit)
UNITS = {
    "kt": ("speed", 1.0), "knots": ("speed", 1.0), "knot": ("speed", 1.0), "kts": ("speed", 1.0), "mph": ("speed", 0.868976), "km/h": ("speed", 0.539957), "kmh": ("speed", 0.539957),
    "ft": ("length", 1.0), "feet": ("length", 1.0), "m": ("length", 3.28084), "metres": ("length", 3.28084), "nm": ("distance", 1.0), "km": ("distance", 0.539957), "miles": ("distance", 0.868976),
    "kg": ("mass", 1.0), "lb": ("mass", 0.453592), "lbs": ("mass", 0.453592), "tonnes": ("mass", 1000.0), "t": ("mass", 1000.0),
    "psi": ("pressure", 68.9476), "hpa": ("pressure", 1.0), "mb": ("pressure", 1.0), "inhg": ("pressure", 33.8639), "bar": ("pressure", 1000.0),
    "fpm": ("rate", 1.0), "ft/min": ("rate", 1.0), "%": ("share", 1.0), "mhz": ("frequency", 1.0), "v": ("volts", 1.0), "volts": ("volts", 1.0), "seconds": ("time", 1.0), "secs": ("time", 1.0),
    "minutes": ("time", 60.0), "mins": ("time", 60.0), "hours": ("time", 3600.0), "°c": ("celsius", 1.0), "°": ("angle", 1.0), "degrees": ("angle", 1.0), "£": ("money", 1.0),
}
UNIT = "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))
NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
FIGURE = re.compile(rf"(?<![\w.,/-])(?P<n>{NUMBER})\s?(?P<u>{UNIT})(?![\w/])", re.I)
ANY_NUMBER = re.compile(rf"(?<![\d.,])(?:{NUMBER})")
YEAR = re.compile(r"\b(?:19|20)\d\d\b")
SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
WORD = re.compile(r"[a-z]{4,}")
DULL = set("""about above after also around because before being below between could does down each even every first from have into just like made make many more most much
must only other over same should some such than that their them then there these they this those through under until very were what when where which while will with would your
limit maximum minimum value figure""".split())


@dataclass(frozen=True)
class Doubt:
    figure: str
    why: str            # for the model, when it is asked to look again


def _value(text: str) -> float:
    return float(text.replace(",", ""))


def _figures(text: str) -> list[tuple[str, str, float]]:
    """(as written, what it measures, size) for every number that has a unit."""
    found = []
    for match in FIGURE.finditer(text):
        kind, scale = UNITS[match["u"].lower()]
        found.append((match[0].strip(), kind, _value(match["n"]) * scale))
    return found


def _near(a: float, b: float) -> bool:
    return abs(a - b) <= max(0.51 if max(abs(a), abs(b)) < 100 else 1.01, 0.012 * max(abs(a), abs(b)))


def _content(text: str) -> set[str]:
    return {w[:6] for w in WORD.findall(text.lower()) if w not in DULL}


def check(answer: str, evidence: dict[str, str], known: str = "") -> list[Doubt]:
    """`evidence` is what was looked up, by source tag. `known` is what people said, which he may repeat freely.

    Only figures with units and years are judged, and only when something was looked up. Without evidence there is
    nothing to compare with, and the reply says so in its own way.
    """
    if not evidence:
        return []
    everything = "\n".join([*evidence.values(), known])
    numbers = {_value(m[0]) for m in ANY_NUMBER.finditer(everything)}
    sized = [(kind, size) for _, kind, size in _figures(everything)]
    doubts: list[Doubt] = []
    said: set[str] = set()
    for sentence in SENTENCE.split(answer):
        for written, kind, size in _figures(sentence):
            if written.lower() in said:
                continue
            said.add(written.lower())
            plain = _value(re.match(NUMBER, written)[0])
            backed = any(_near(plain, n) for n in numbers) or any(k == kind and _near(size, s) for k, s in sized)
            if not backed and plain > 3:                    # "2 minutes" and "3 degrees" are ordinary speech
                doubts.append(Doubt(written, f"'{written}' isn't in anything you looked up"))
                continue
            clash = _clash(sentence, kind, size, evidence)
            if clash:
                doubts.append(Doubt(written, f"you said {written}, but {clash[0]} says {clash[1]} about the same thing. Say that they disagree, or use the better source"))
        if re.search(r"\[S\d", sentence):
            for year in YEAR.findall(sentence):
                if year not in everything and year not in said:
                    said.add(year)
                    doubts.append(Doubt(year, f"the year {year} isn't in anything you looked up"))
    return doubts[:5]


def _clash(sentence: str, kind: str, size: float, evidence: dict[str, str]) -> tuple[str, str] | None:
    """Another source giving a different figure for what is clearly the same thing."""
    about = _content(sentence)
    if len(about) < 3 or kind in ("share", "time", "angle"):
        return None
    supported, against = False, None
    for tag, text in evidence.items():
        for line in SENTENCE.split(text):
            same = [(w, s) for w, k, s in _figures(line) if k == kind]
            if len(same) != 1:                              # a list of figures needs understanding, not arithmetic
                continue
            shared = about & _content(line)
            if len(shared) < 3 or len(shared) < 0.6 * min(len(about), len(_content(line))):
                continue
            if _near(same[0][1], size):
                supported = True
            else:
                against = (tag, same[0][0])
    return against if supported and against else None
