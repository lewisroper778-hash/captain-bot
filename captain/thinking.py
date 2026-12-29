"""Works out how much thought a question needs, and catches an answer that argues with itself. Uses no AI, so it's instant and free."""
from __future__ import annotations

import datetime as dt
import re
import zoneinfo
from dataclasses import dataclass

from . import aero
from .verify import SENTENCE, Doubt, _content, _figures, _near

QUICK, NORMAL, DEEP = "quick", "normal", "deep"

WHY = re.compile(r"\b(?:why|how come|cause[sd]?|explain|work out|figure out|reason|prove|justif\w*|diagnos\w*|troubleshoot\w*)\b", re.I)
WEIGH = re.compile(r"\b(?:compare|versus|vs\.?|better|worse|pros and cons|trade.?offs?|which (?:should|would|is best)|should (?:i|we)|difference between|worth it|best way|recommend)\b", re.I)
WHAT_IF = re.compile(r"\b(?:what (?:would|could|might) (?:\w+ ){0,3}happen|what if|suppose|imagine|hypothetical\w*|if (?:you|i|we|an?|the|both|all) .{3,80}\b(?:would|could|might|happens?))\b", re.I)
BUILD = re.compile(r"\b(?:write|design|plan|build|code|script|function|algorithm|refactor|debug|optimi[sz]e|step.by.step|itinerary|flight plan)\b", re.I)
STEPS = re.compile(r"\b(?:then|after that|given that|assuming|each|total|altogether|remaining|per (?:hour|minute|day)|how (?:long|many|much|far))\b", re.I)
RESEARCH = re.compile(r"\b(?:latest|newest|current(?:ly)?|today|this (?:week|month|year)|news|released?|update[ds]?|still|price|cost|is it true|did .{3,60} really|sources?|evidence|studies|research|according to|look (?:it|this) up)\b", re.I)
CLAIM = re.compile(r"\b(?:i (?:heard|read|thought)|apparently|everyone (?:knows|says)|someone (?:said|told me)|isn'?t it true|you (?:said|told me)|that'?s wrong|you'?re wrong|no,? it'?s|actually it)\b", re.I)


@dataclass(frozen=True)
class Effort:
    level: str
    signs: tuple[str, ...] = ()
    research: bool = False

    @property
    def tokens(self) -> int:
        return {QUICK: 3000, NORMAL: 4000, DEEP: 6000}[self.level]          # its private reasoning counts towards this


def assess(text: str, files: int = 0, parts: int = 0) -> Effort:
    """How much a question deserves. Several signs of difficulty together make it a hard one."""
    signs = [name for name, pattern in (("reasons", WHY), ("choice", WEIGH), ("what if", WHAT_IF), ("building", BUILD), ("steps", STEPS), ("claim", CLAIM)) if pattern.search(text)]
    if len(text.split()) > 45:
        signs.append("long")
    if parts > 1:
        signs.append("several parts")
    if files:
        signs.append("file")
    if len(re.findall(r"\d+(?:\.\d+)?", text)) >= 3:
        signs.append("figures")
    research = bool(RESEARCH.search(text))
    if {"what if", "claim"} & set(signs) or len(signs) >= 2 or research and signs:
        level = DEEP
    else:
        level = QUICK if not signs and not research and len(text.split()) <= 12 else NORMAL
    return Effort(level, tuple(signs), research)


def plan(effort: Effort) -> str:
    """Directions for the online model. Short, because it can already reason: this points it at what tends to go wrong."""
    if effort.level == QUICK:
        return "A simple one, so answer in a sentence or two unless it really needs more."
    if effort.level == NORMAL:
        return ""
    ways = ["This needs proper thought. Privately split it into smaller questions, settle each one, and check that your conclusion follows and that no two parts of your answer disagree before you write. Show only the useful reasoning"]
    if "what if" in effort.signs:
        ways.append("It's hypothetical: accept the premise, say what you're assuming, and keep what would happen apart from what really has")
    if "claim" in effort.signs:
        ways.append("It rests on something somebody believes. Check that first. If it's wrong, say so and give the reason, and if you were the one who was wrong, say that plainly")
    if "choice" in effort.signs:
        ways.append("Pick a side and say what would change your mind")
    if effort.research:
        ways.append("Look it up in more than one independent place. Say how old the information is, and if sources disagree say why: date, version, or who is behind them. A headline isn't evidence, so go by the text underneath")
    ways.append("If a fact you need is missing, name it, say what you assumed instead, and carry on")
    return ". ".join(ways) + "."


_LEAD = r"^[\s'\"]*(?:what(?:'s| is)|whats|wats|wots|wot is|work out|calculate|how much is|do|can you (?:work out|calculate))?\s*"
_N = r"-?[\d,]*\.?\d+"


def sums(text: str) -> str:
    """A plain sum, percentage or conversion, worked out exactly. '' if it's anything more than that."""
    text = re.sub(r"\s+", " ", text).strip(" ?.!=")
    number = lambda s: float(s.replace(",", ""))
    shown = lambda v: f"{v:,.4f}".rstrip("0").rstrip(".")
    match = re.fullmatch(_LEAD + rf"(?P<p>{_N}) ?(?:%|percent) of (?P<unit>[£$€]?)(?P<n>{_N})", text, re.I)
    if match:
        return f"{match['unit']}{shown(number(match['p']) * number(match['n']) / 100)}"
    match = re.fullmatch(_LEAD + rf"(?:convert )?(?P<v>{_N}) ?(?P<a>[a-z°/]+) (?:in|to|into|as) (?P<b>[a-z°/]+)", text, re.I)
    if match:
        units = {"celsius": "c", "fahrenheit": "f", "°c": "c", "°f": "f", "knots": "kt", "feet": "ft", "metres": "m", "meters": "m", "miles": "mi", "pounds": "lb", "kilos": "kg", "kts": "kt", "lbs": "lb"}
        try:
            return aero.convert(number(match["v"]), units.get(match["a"].lower(), match["a"]), units.get(match["b"].lower(), match["b"]))
        except aero.BadInput:
            return ""
    asked, worded = bool(re.match(r"[\s'\"]*(?:what|work|calc|how|can|do)", text, re.I)), bool(re.search(r"[a-z]{4,}", text, re.I))
    text = re.sub(r"(?<=\d) ?(?:x|times|multiplied by) ?(?=[\d(])", "*", re.sub(_LEAD, "", text, flags=re.I), flags=re.I)
    text = re.sub(r" ?divided by ?", "/", re.sub(r" ?plus ?", "+", re.sub(r" ?minus ?", "-", text)))
    if not re.fullmatch(r"[\d\s.,+\-*/^()×÷]+", text) or not re.search(r"\d\)*\s*[+\-*/^×÷]\s*\(*-?\.?\d", text) or re.fullmatch(r"\d{1,4}([-/.])\d{1,2}\1\d{1,4}", text) or not (asked or worded) and re.fullmatch(r"\d+[/-]\d+(?:[/-]\d+)*", text):
        return ""                               # 28/12/2026, 24/7 and 737-800 aren't sums
    try:
        return aero.arithmetic(text).rsplit("= ", 1)[-1]
    except aero.BadInput:
        return ""


_CARRY = re.compile(rf"^\W*(?:ok |right |and |then |now |so |what'?s that |wats that |what about |whats that )*(?:(?P<op>plus|add|minus|less|take(?: away| off)?|subtract|times|multipl(?:y|ied)(?: (?:it|that))? by|divided? (?:it |that )?by|split (?:it |that )?(?:between|by)|\+|-|x|\*|/|÷) ?(?:another )?(?P<n>{_N}) ?(?:%|per ?cent)?(?: (?:to|from|off) (?:it|that))?|take (?P<off>{_N}) ?(?:%|per ?cent)? ?(?:off|away)(?: (?:it|that))?"
                    rf"|(?P<part>half|double|twice|triple|a third of|a quarter of|a tenth of)(?: (?:it|that|of (?:it|that)))?|(?:it|that) (?P<how>doubled|halved|squared|tripled))\W*(?:again|now|then|please|mate|dave)?\W*$", re.I)
_SQUARE = re.compile(rf"^\W*(?:ok |right |and |so |now )*(?:what(?:'?s| is|s)|wats|wots)? ?(?P<n>{_N}) (?P<how>squared|cubed)\W*$", re.I)


def sums_on(text: str, before: str, asked: str = "") -> str:
    """"Minus 60", "half that": a sum that starts from his last answer. Left to it, she made 540 minus 60 into 384. '' unless his last answer had one figure in it and nothing else to mistake for one."""
    shown = lambda v: f"{v:,.4f}".rstrip("0").rstrip(".")
    if (again := re.fullmatch(rf"\W*(?:and|what about|how about|ok and) (?P<n>{_N})\W*", text, re.I)) and (squared := _SQUARE.match(asked)):         # "what's 13 squared", "and 14"
        text = f"{again['n']} {squared['how']}"
    if square := _SQUARE.match(text):
        value = float(square["n"].replace(",", ""))
        return shown(value ** (2 if square["how"].lower() == "squared" else 3)) if abs(value) < 1e6 else ""
    found, had = _CARRY.match(text), re.findall(r"(?<![\w.])[£$€]?\d[\d,]*(?:\.\d+)?(?![\w:]|\.\d)", before)
    if not found or len(set(had)) != 1 or len(before) > 80:
        return ""
    money = lambda v: f"{v:,.2f}".removesuffix(".00") if unit else shown(v)
    unit, last = ("£$€"[["£", "$", "€"].index(had[0][0])] if had[0][0] in "£$€" else ""), float(had[0].lstrip("£$€").replace(",", ""))
    if found["part"] or found["how"]:
        by = {"half": 0.5, "halved": 0.5, "double": 2, "doubled": 2, "twice": 2, "triple": 3, "tripled": 3, "a third of": 1 / 3, "a quarter of": 0.25, "a tenth of": 0.1}.get((found["part"] or found["how"]).lower())
        return unit + money(last * by if by else last * last)
    op, n = (found["op"] or "minus").lower(), float((found["n"] or found["off"]).replace(",", ""))
    if "%" in text or re.search(r"\bper ?cent\b", text, re.I):       # "plus 10%" is a tenth more, not 10 more
        n = last * n / 100
        if op.startswith(("div", "split", "/", "÷", "times", "mult", "x", "*")):
            return ""
    if op.startswith(("div", "split", "/", "÷")):
        return unit + money(last / n) if n else ""
    return unit + money(last + n if op in ("plus", "add", "+") else last * n if op.startswith(("times", "mult", "x", "*")) else last - n)


def clock_in(text: str) -> str:
    """"What time is it in Tokyo?", from the time zone database."""
    match = re.fullmatch(r"\W*(?:so |and )?(?:what(?:'s| is) the time|what time is it|whats the time|time)(?: right now| now)? in ([A-Za-z .'-]{3,30}?)(?: right now| now| atm| at the moment)?\W*", text, re.I)
    if not match:
        return ""
    place = re.sub(r"\s+", "_", match[1].strip()).casefold()
    zone = next((z for z in sorted(zoneinfo.available_timezones()) if z.rsplit("/", 1)[-1].casefold() == place and "/" in z), "")
    if not zone:
        return ""
    now = dt.datetime.now(zoneinfo.ZoneInfo(zone))
    return f"{now:%H:%M} on {now:%A} in {match[1].strip().title()}."


def argues_with_itself(answer: str, before: list[str] = ()) -> list[Doubt]:
    """Two sentences about the same thing with different figures, inside this answer or against what he said a minute ago."""
    seen: list[tuple[set[str], str, float, str, bool]] = []
    doubts = []
    for text, old in [*((b, True) for b in before), (answer, False)]:
        for sentence in SENTENCE.split(text):
            figures, about = _figures(sentence), _content(sentence)
            if len(figures) != 1 or len(about) < 3:
                continue
            written, kind, size = figures[0]
            for other, other_kind, other_size, other_written, was_old in seen:
                shared = about & other
                if kind == other_kind and not _near(size, other_size) and len(shared) >= 3 and len(shared) >= 0.75 * max(len(about), len(other)) and not old:
                    doubts.append(Doubt(written, f"you say {written} here, but {'earlier in the chat' if was_old else 'elsewhere in the same answer'} you said {other_written} about the same thing. "
                                                 + ("If you've changed your mind, say so and say why" if was_old else "Only one can be right")))
                    break
            seen.append((about, kind, size, written, old))
    return doubts[:3]
