"""Which language something is in, and what its words mean, before any model is asked.

Asked about one line of Icelandic, the home model called it Norwegian, Danish and nothing at all, and made up four different meanings. It isn't told which language it's looking at, and it doesn't know
the rarer words. So a small table counts letter patterns to name the language, in about a thousandth of a second, and the words are looked up in Wiktionary, which is free and has the rude ones too.

The table is from py3langid 0.4.0 (Marco Lui, Adrien Barbaresi, BSD 3-Clause), cut down to the languages below and laid out so that only the parts in use are ever in memory:

    python -m captain.languages /opt/language
"""
from __future__ import annotations

import asyncio
import html
import json
import logging
import math
import os
import re
import sys
import unicodedata
import urllib.parse
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

log = logging.getLogger(__name__)
FOLDER = Path(os.environ.get("LANGUAGE_DIR", "/opt/language"))      # put there when the image is built

NAMES = dict(pair.split(":") for pair in (
    "en:English de:German fr:French es:Spanish it:Italian pt:Portuguese nl:Dutch af:Afrikaans sv:Swedish no:Norwegian nn:Norwegian da:Danish is:Icelandic fo:Faroese fi:Finnish et:Estonian lv:Latvian lt:Lithuanian pl:Polish "
    "cs:Czech sk:Slovak sl:Slovenian hr:Croatian sr:Serbian bs:Bosnian bg:Bulgarian mk:Macedonian ro:Romanian hu:Hungarian sq:Albanian el:Greek tr:Turkish az:Azerbaijani ru:Russian uk:Ukrainian be:Belarusian kk:Kazakh "
    "ka:Georgian hy:Armenian he:Hebrew ar:Arabic fa:Persian ur:Urdu hi:Hindi bn:Bengali ta:Tamil te:Telugu mr:Marathi gu:Gujarati pa:Punjabi ne:Nepali si:Sinhala th:Thai km:Khmer vi:Vietnamese id:Indonesian ms:Malay "
    "tl:Filipino ja:Japanese ko:Korean zh:Chinese sw:Swahili cy:Welsh ga:Irish gd:Gaelic eu:Basque ca:Catalan gl:Galician mt:Maltese lb:Luxembourgish la:Latin").split())
# Told apart by a word or two in a whole page, so a short line could be either. People call them by the first name.
CLOSE_KIN = ({"no", "nn", "da"}, {"hr", "sr", "bs"}, {"id", "ms"}, {"cs", "sk"}, {"es", "gl"}, {"ru", "be"}, {"bg", "mk"})
AT_HOME = frozenset(("de", "fr", "es", "it", "pt", "nl"))           # the ones Gemma turned into English reliably. See docs/ASSESSMENT.md
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")


def build(folder: Path) -> None:
    """Cuts the table down and lays it out. Run once, when the image is built."""
    import numpy
    from py3langid import langid
    whole = langid._load_identifier()
    keep = [i for i, code in enumerate(whole.nb_classes) if code in NAMES]
    folder.mkdir(parents=True, exist_ok=True)
    for name, part in (("weights", whole.nb_ptc[:, keep]), ("start", whole.nb_pc[keep]), ("moves", whole.tk_nextmove), ("rows", numpy.asarray(whole.tk_row)), ("found", numpy.asarray(whole.tk_output))):
        numpy.save(folder / f"{name}.npy", numpy.ascontiguousarray(part))
    (folder / "codes.json").write_text(json.dumps([str(whole.nb_classes[i]) for i in keep]))


class Table:
    def __init__(self, folder: Path = FOLDER):
        self.folder, self.parts, self.codes = folder, {}, []

    def there(self) -> bool:
        return (self.folder / "codes.json").is_file()

    def likely(self, text: str) -> dict[str, float]:
        """{language: how likely}, adding up to 1, or nothing if there's nothing to go on."""
        import numpy
        if not self.parts:
            if not self.there():
                return {}
            self.parts = {name: numpy.load(self.folder / f"{name}.npy", mmap_mode="r") for name in ("weights", "start", "moves", "rows", "found")}
            self.codes = json.loads((self.folder / "codes.json").read_text())
        moves, rows, found = self.parts["moves"], self.parts["rows"], self.parts["found"]
        data, state, seen = unicodedata.normalize("NFC", text.lower() if text.isupper() else text)[:400].encode("utf-8", "replace"), 0, []
        for letter in data:
            state = int(moves[(int(rows[state]) << 8) + letter])
            if (feature := int(found[state])) >= 0:
                seen.append(feature)
        if not seen:
            return {}
        counts = Counter(seen)
        score = numpy.log1p(numpy.fromiter(counts.values(), numpy.float32, len(counts))) @ self.parts["weights"][numpy.fromiter(counts, numpy.intp, len(counts))].astype(numpy.float32) + self.parts["start"]
        score = score / math.sqrt(len(data))                      # so that a short line isn't treated as a certainty
        share = numpy.exp(score - score.max())
        total: dict[str, float] = {}
        for code, part in zip(self.codes, (share / share.sum()).tolist()):
            total[code] = total.get(code, 0.0) + part
        return total


TABLE = Table()


@dataclass(frozen=True)
class Foreign:
    """Something said in another language."""
    text: str
    code: str
    sure: float

    @property
    def name(self) -> str:
        return NAMES[self.code]


@lru_cache(maxsize=1)
def _english() -> frozenset[str]:
    """Words that turn up in English, from the little model that finds memories. It has some short foreign ones too, so it's only ever a hint."""
    try:
        pieces = json.loads((Path(os.environ.get("MEANING_DIR", "/opt/meaning")) / "tokenizer.json").read_text("utf-8"))["model"]["vocab"]
        return frozenset(w for w in pieces if len(w) > 1 and w.isalpha() and w.isascii())
    except (OSError, ValueError, KeyError):
        return frozenset()


def _spelt_english(words: list[str]) -> float:
    """The share of these that English has."""
    known = _english()
    return sum(w.lower().replace("’", "'").split("'")[0] in known for w in words) / len(words) if known and words else 0.5


def look(text: str, asked: bool = False) -> Foreign | None:
    """This, if it's in another language. Mates spell English badly, so unless they've `asked` what something means, it takes more than a hint."""
    text = re.sub(r"https?://\S+|<[^>]*>|@\w+", " ", text).strip()
    words = _WORD.findall(text)
    letters = sum(map(len, words))
    if letters < (2 if asked else 6) or _CODE.search(text):
        return None
    likely = TABLE.likely(" ".join(words))
    if not likely:
        return None
    strange = sum(not c.isascii() and c.isalpha() and "LATIN" not in unicodedata.name(c, "LATIN") for c in text) / max(1, letters)
    kin = lambda code: sum(likely.get(k, 0.0) for k in next((group for group in CLOSE_KIN if code in group), {code}))
    best = max(likely, key=likely.get)
    if strange > 0.5:
        return Foreign(text, best, likely[best]) if best != "en" else None
    english, spelt = likely.get("en", 0.0), _spelt_english(words)
    accents = any(not c.isascii() for word in words for c in word if c not in "’éè")
    if best == "en" or english > 0.3 or english > 0.5 * likely[best]:
        return None
    if asked:                                                       # they've said it's something that needs explaining, so the only question is which language
        return Foreign(text, best, likely[best]) if kin(best) >= (0.6 if len(words) == 1 and not accents else 0.24) and (spelt < 1 or accents or kin(best) >= 0.6) else None
    # Badly spelt English has English words round it. Three or four short words with none is something else.
    enough = 0.5 if accents and spelt < 0.5 else 0.35 if len(words) >= 3 and spelt <= 0.34 and english < 0.05 else 0.6
    if kin(best) < enough or english > 0.12 or not accents and (spelt > 0.75 or len(words) < 3 and kin(best) < 0.9 or len(words) < 6 and spelt >= 0.6 and kin(best) < 0.85):
        return None
    return Foreign(text, best, likely[best])


_CODE = re.compile(r"\w\(\w*[,)]|[{}=;]|\bdef \w|</|\w+\.\w+\(")
_ASKS = re.compile(r"\btranslat\w*|\b(?:in|into|to) english\b|\bwhat(?:'?s| is| does| do| did| was)?\b(?:(?!\bi mean\b).){0,80}\b(?:mean(?:s|ing)?|say(?:ing)?|english)\b|\bwhat (?:language|lingo)\b|\bwhich language\b|\bwhat'?s that\b", re.I)
_QUOTED = re.compile(r"[\"“”„«»]([^\"“”„«»]{2,}?)[\"“”„«»]|(?<!\w)['‘]([^'‘’]{2,}(?:['’]\w[^'‘’]*)*)['’](?!\w)|\*\*?([^*]{3,})\*\*?|`([^`]{3,})`")
# The English round the edges of "what does X mean mate". These come off both ends, but never out of the middle.
_ENDS = frozenset("what whats what's does do did is it its it's that thats that's this the a an i my me to in into english mean means meaning say says said saying translate translated translation please pls mate dave captain skipper for of and or "
                  "actually even like language which lingo tell us you know he she they at on keep keeps shouted shouting just was with word phrase sign reads can could how so hey oi alright from".split())


def asks_for_english(text: str) -> bool:
    """Whether they want to know what something means, in whatever words."""
    return bool(_ASKS.search(text))


def spot(text: str) -> Foreign | None:
    """The part of this that's in another language, if any of it is. "What does 'Jeg gider ikke' mean" is mostly English, so the bit they're asking about is looked at by itself."""
    asked = asks_for_english(text)
    for found in _QUOTED.finditer(text):
        if part := look(next(g for g in found.groups() if g), asked=True):
            return part
    for piece in re.split(r"\n+", text):
        if ":" in piece and asked and (part := look(piece.split(":", 1)[1], asked=True)):
            return part
    words = list(re.finditer(r"\S+", text))
    plain = [w[0].strip(".,!?:;()\"'’").lower().replace("’", "'") for w in words]
    first, last = 0, len(words)
    while asked and first < last and plain[first] in _ENDS:
        first += 1
    while asked and last > first and plain[last - 1] in _ENDS:
        last -= 1
    if (whole := look(text[words[first].start():words[last - 1].end()] if last > first else "", asked)) and (not asked or whole.sure >= 0.5 or last - first <= 4):
        return whole
    if not 3 <= len(words) <= 60:
        return None
    # The run of words that's least like English
    odd, best, most = [not _spelt_english(_WORD.findall(w[0]) or ["a"]) for w in words], None, 0.0
    for start in range(len(words)):
        for end in range(len(words), start + 1, -1):
            if plain[start] in _ENDS or plain[end - 1] in _ENDS or not (odd[start] or odd[end - 1]) or end - start > 30:
                continue
            part = look(text[words[start].start():words[end - 1].end()], asked)
            if part and (worth := part.sure * math.sqrt(end - start)) > most:
                best, most = part, worth
    return best


# The dictionary ----------------------------------------------------------------------------------------------------
_KEYS = {"no": ("nb", "no", "nn"), "nn": ("nn", "nb", "no"), "hr": ("sh",), "sr": ("sh",), "bs": ("sh",), "tl": ("tl", "fil")}
_UNSPACED = frozenset(("ja", "zh", "th", "km", "lo", "my"))          # no gaps between words, so there's nothing to look up one at a time
_LEMMA = re.compile(r'form-of-definition-link.*?href="/wiki/([^"#]+)', re.S)


def worth_looking_up(foreign: Foreign, most: int = 8) -> list[str]:
    """The words that carry the meaning: the longer ones, in the order they were said. Short lines are looked up whole as well, because a saying isn't the sum of its words."""
    text = foreign.text.strip(" .,!?:;¿¡\"“”„'‘’()")
    words = [w for w in dict.fromkeys(_WORD.findall(text)) if len(w) > 2 or not w.isascii()]
    if foreign.code in _UNSPACED:
        return [text] if len(text) <= 12 else []
    longest = set(sorted(words, key=len, reverse=True)[:most])
    whole = [text] if 2 <= len(text.split()) <= 5 else []
    return whole + [w for w in words if w in longest]


def meanings(page: dict, code: str) -> tuple[list[str], str]:
    """From a Wiktionary page: what the word means in this language, and the word it's a form of, if it's only a form of another."""
    entries = next((page[key] for key in _KEYS.get(code, (code,)) if page.get(key)), None) or [e for e in page.get("other", []) if e.get("language") == NAMES[code]]
    found, lemma = [], ""
    for entry in entries:
        for definition in entry.get("definitions", []):
            raw = definition.get("definition", "")
            if link := _LEMMA.search(raw):
                lemma = lemma or urllib.parse.unquote(link[1]).replace("_", " ")
                continue
            plain = re.sub(r"\s+", " ", html.unescape(re.sub(r"<style.*?</style>|<[^>]+>", "", raw, flags=re.S))).strip(" .:;")
            if plain and plain not in found:
                found.append(plain[:90])
    return found[:3], lemma


async def look_up(foreign: Foreign, define) -> str:
    """What the dictionary says about the words in this, on one line. `define(word)` fetches a page, or None."""
    async def one(word: str) -> tuple[str, list[str]]:
        for form in dict.fromkeys((word, word.lower(), word.capitalize() if foreign.code == "de" else word)):
            if page := await define(form):
                found, lemma = meanings(page, foreign.code)
                if not found and lemma and (page := await define(lemma)):
                    found, _ = meanings(page, foreign.code)
                if found:
                    return word, found
        return word, []

    found = await asyncio.gather(*(one(word) for word in worth_looking_up(foreign)))
    return "; ".join(f"{word} = {', '.join(said)}" for word, said in found if said)


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else FOLDER)
