"""What flying words mean, for the home model to read from.

Asked about flying with nothing to go on, she said that TCAS was how you apply to university in Australia, that a go-around was a roundabout for planes, and that you pull back when the stall warning goes off. No way of
asking her put that right, because she doesn't know. So the program looks the words up in flying.json and gives her what they mean along with the question. It's a dictionary, not a list of answers: what he says is still hers."""
import json
import re
from functools import lru_cache
from pathlib import Path

_ABOUT = re.compile(r"\b(?:fly(?:ing|s)?|flew|flight\w*|pilots?|planes?|aircraft|airliners?|airports?|airfields?|cockpit|runway|taxiway|approach\w*|take ?off|take-offs?|land(?:ing|ings|ed)?|touchdown|descen\w+|climb\w*|autopilot|engines?|atc|tower|sim|msfs|x-?plane|airbus|boeing|cessna|"
                    r"a3[1-8]\d\w*|7[0-8]7\w*|e1[79]\d|crj|atr|dash ?8|cruise|altitude|knots|kts|rudder|yoke|sidestick|wings?|nose|tail)\b", re.I)
MOST = 3                                                            # words explained at a time. A small model given more than that answers from the wrong one


@lru_cache(maxsize=1)
def _words() -> list[tuple[re.Pattern, str, str, bool]]:
    entries = json.loads((Path(__file__).parent / "flying.json").read_text("utf-8"))
    found = [(name, entry["what"], bool(entry.get("everyday"))) for entry in entries for name in entry["names"]]
    found.sort(key=lambda entry: -len(entry[0]))                    # "stall warning" before "stall"
    return [(re.compile(rf"(?<![\w-]){re.escape(name)}(?:s|'s)?(?![\w-])", re.I), name, what, everyday or name in ("SID", "STAR", "CRM", "CDU", "MCP", "TOD", "CG", "FMS", "CAT")) for name, what, everyday in found]


def _asks_what(text: str, name: str) -> bool:
    """"What's a go around", "what does flare mean", "why do you flare": asked about the word itself, so it's the flying one, in here."""
    it = re.escape(name)
    return bool(re.search(rf"\b(?:what(?:'?s| is| are| does| do)?|whats|define|explain)\s+(?:an?\s+|the\s+|is\s+an?\s+)?(?:\w+\s+)?{it}(?:s)?\b(?:\s+(?:mean|means|do|for|in flying|again|mate|then))*\W*$|\bwhy (?:do|does|would|should) (?:you|u|we|they|i)\s+(?:\w+\s+){{0,2}}{it}\b|\bhow do (?:you|u|i|we) {it}\b", text, re.I))


def look(text: str) -> list[str]:
    """What the flying words in this mean, at most three of them. Words with an everyday meaning as well only count when it's about flying, or they've asked what it means."""
    about, left, found = bool(_ABOUT.search(text)), text, []
    for pattern, name, what, everyday in _words():
        if len(found) == MOST:
            break
        if (spot := pattern.search(left)) and (not everyday or about or _asks_what(text, name) or name.isupper() and spot[0].isupper() and len(name) > 2):
            left = left[:spot.start()] + " " * len(spot[0]) + left[spot.end():]
            if not any(what in line for line in found):
                found.append(f"{name}: {what}")
    return found


CLOSE, ALIKE = 0.48, 0.06                                           # how near the meaning has to be, and how far behind the best one the second may come
_places: dict[int, list] = {}


async def nearest(text: str, meaning) -> list[str]:
    """What they're describing, when they don't know the word for it: "the nose keeps swinging about" has no "Dutch roll" in it. It's a guess, so she's told that it might be. The first time, it takes about half a second to learn where everything is."""
    if not meaning or not _ABOUT.search(text):
        return []
    entries = json.loads((Path(__file__).parent / "flying.json").read_text("utf-8")) if id(meaning) not in _places else _places[id(meaning)][0]
    if id(meaning) not in _places:
        placed = await meaning.of([entry["what"] for entry in entries] + [f"{entry['names'][0]}: {entry['what']}" for entry in entries])
        if not all(placed):
            return []
        _places[id(meaning)] = [entries, placed]
    placed, asked = _places[id(meaning)][1], (await meaning.of([text]))[0]
    if not asked:
        return []
    near = lambda n: max(sum(a * b for a, b in zip(asked, placed[n])), sum(a * b for a, b in zip(asked, placed[n + len(entries)])))
    best = sorted(((near(n), n) for n in range(len(entries))), reverse=True)[:2]
    return [f"{entries[n]['names'][0]}: {entries[n]['what']}" for score, n in best if score >= CLOSE and score >= best[0][0] - ALIKE]


def enough(text: str) -> bool:
    """Whether the dictionary covers it, so there's no call for an encyclopaedia, whose first ILS is an Integrated Library System. "When was the first bird strike" isn't about what one is."""
    return bool(look(text)) and not re.search(r"\b(?:when|who|whose|how (?:many|much|old)|first|invented|year|died|killed|cost|history)\b", text, re.I)


def asks_meaning(text: str) -> bool:
    """Whether all they want is what one of these is, which the dictionary answers by itself."""
    plain = re.sub(r"^\W*(?:dave|captain|skipper)\W+|\W+(?:dave|captain|skipper|mate)\W*$", "", text, flags=re.I)
    return len(plain.split()) <= 9 and any(_asks_what(plain, line.split(":")[0]) for line in look(plain))
