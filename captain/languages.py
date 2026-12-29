"""Which language something is in, and what its words mean, before any model is asked.

Asked about one line of Icelandic, the home model called it Norwegian, Danish and nothing at all, and made up four different meanings. It isn't told which language it's looking at, and it doesn't know
the rarer words. So a small table counts letter patterns to name the language, in about a thousandth of a second, and the words are looked up in Wiktionary, which is free and has the rude ones too.

The table is from py3langid 0.4.0 (Marco Lui, Adrien Barbaresi, BSD 3-Clause), cut down to the languages below and laid out so that only the parts in use are ever in memory:

    python -m captain.languages /opt/language
"""
from __future__ import annotations

import html
import json
import logging
import math
import os
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, replace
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
# The ones the home model mostly gets right by herself, from 60 everyday lines. The rest, such as Welsh, Irish, Hungarian, Romanian and Croatian, she makes up without a blink. See docs/ASSESSMENT.md
AT_HOME = frozenset("de fr es it pt nl no nn pl cs tr ru uk ja ko zh ar hi vi tl id ms ca gl af".split())
_LETTER = r"(?:[^\W\d_]|[\u0300-\u036f\u0591-\u05c7\u064b-\u065f\u0670\u0900-\u0903\u093a-\u094f\u0951-\u0957\u0962\u0963\u0981-\u0983\u09bc-\u09cd\u0a3c-\u0a4d\u0abc-\u0acd\u0b82-\u0bcd\u0c3e-\u0c56\u0d3e-\u0d4d\u0dca-\u0ddf\u0e31-\u0e3a\u0e47-\u0e4e\u17b4-\u17d3])"
_WORD = re.compile(rf"{_LETTER}+(?:['’]{_LETTER}+)*")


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
    others: tuple[str, ...] = ()            # what else it could be, likeliest first

    @property
    def name(self) -> str:
        """What to call it. A short line of Danish could as easily be Norwegian, so it's called both."""
        kin = next((group for group in CLOSE_KIN if self.code in group), set())
        other = next((code for code in self.others if code in kin and NAMES[code] != NAMES[self.code]), "")
        return f"{NAMES[self.code]} or {NAMES[other]}" if other and self.sure < 0.55 else NAMES[self.code]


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


@lru_cache(maxsize=4096)
def _nearly_english(word: str) -> bool:
    """Whether it's one letter out from a word that English has, like "shud", "wot" and "jumpa"."""
    known, word = _english(), word.lower()
    cuts = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    return any(a + b[1:] in known or a + c + b[1:] in known or a + c + b in known for a, b in cuts for c in ("", *"abcdefghijklmnopqrstuvwxyz"))


def _badly_spelt(words: list[str]) -> bool:
    """Whether it's English with the odd word spelt wrong. "What shud i pack" was taken for Danish, and he told somebody what it meant."""
    right = [w.lower() in ("i", "a") or _spelt_english([w]) == 1 for w in words]
    return bool(words) and sum(right) >= 0.5 * len(words) and bool(_ENGLISH_BONES.search(" ".join(words))) and all(ok or _nearly_english(w) for ok, w in zip(right, words))


_ENDINGS = re.compile(r"(?:'s|s|es|ed|er|ers|ing|ings|ly|y)$")


def _passes_for_english(found: Foreign, all_of_it: bool = False) -> bool:
    """Whether this could just as well be a few words of the English round it. They've asked "what's that" about something else: "nose keeps wagging side to side, whats that" was read as Dutch, and translated."""
    words, known = [w.lower().replace("’", "'") for w in _WORD.findall(found.text)], _english()
    if not known or found.sure >= 0.9 or any(not c.isascii() for w in words for c in w if c not in "’'"):
        return False
    stem = lambda w: _ENDINGS.sub("", w)
    right = [w in ("i", "a") or w.split("'")[0] in known or len(stem(w)) > 2 and any(s in known for s in (stem(w), stem(w) + "e", stem(w)[:-1])) for w in words]
    if all_of_it or sum(right) < 0.5 * len(words):                 # when it's all they've asked about, it takes nothing but English words to say that it isn't foreign
        return all(right)
    return found.sure < 0.6 or all(ok or _nearly_english(w) or _nearly_english(stem(w)) for ok, w in zip(right, words))


def look(text: str, asked: bool = False) -> Foreign | None:
    """This, if it's in another language. Mates spell English badly, so unless they've `asked` what something means, it takes more than a hint."""
    text = re.sub(r"https?://\S+|<[^>]*>|@\w+", " ", text).strip(" ,;:")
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
    others = tuple(code for code in sorted(likely, key=likely.get, reverse=True)[:8] if code not in (best, "en") and likely[code] >= 0.015)
    if strange > 0.5:
        return Foreign(text, best, likely[best], others) if best != "en" else None
    english, spelt = likely.get("en", 0.0), _spelt_english(words)
    accents = any(not c.isascii() for word in words for c in word if c not in "’éè")
    if best == "en" or english > 0.3 or english > 0.5 * likely[best]:
        return None
    if asked:                                                       # they've said it's something that needs explaining, so the only question is which language
        return Foreign(text, best, likely[best], others) if kin(best) >= (0.6 if len(words) == 1 and not accents else 0.24) and (spelt < 1 or accents or kin(best) >= 0.6) else None
    # Badly spelt English has English words round it. Three or four short words with none is something else.
    enough = 0.5 if accents and spelt < 0.5 else 0.35 if len(words) >= 3 and spelt <= 0.34 and english < 0.05 else 0.6
    if kin(best) < enough or english > 0.12 or not accents and (spelt > 0.75 or len(words) < 3 and kin(best) < 0.9 or len(words) < 6 and spelt >= 0.6 and kin(best) < 0.85):
        return None
    return Foreign(text, best, likely[best], others)


_ENGLISH_BONES = re.compile(r"\b(?:the|what|wot|how|my|you|this|where|when|who|why|its|it|does|can|to)\b|\b(?:\w*ud|should|could|would|do|did|am|if|have|than|shall) i\b|^i\b", re.I)         # not any old "i", which is "in" from Norway to Italy
_CODE = re.compile(r"\w\(\w*[,)]|[{}=;]|\bdef \w|</|\w+\.\w+\(")
_ASKS = re.compile(r"\btranslat\w*|\b(?:in|into|to) english\b|\bwhat(?:'?s| is| does| do| did| was)?\b(?:(?!\bi mean\b).){0,80}\b(?:mean(?:s|ing)?|say(?:ing)?|english)\b|\bwhat (?:language|lingo)\b|\bwhich language\b|\bwhat'?s that\b|\bwhat(?:'?s| is| are|s)? (?:he|she|they|it|that|this|all that) (?:on|going on|banging on|wittering) about\b|^\W*(?:\w+\W+)?what(?:'?s| is)\s+[\"“'‘][^\"”’']{2,}[\"”’']", re.I)
_QUOTED = re.compile(r"[\"“”„«»]([^\"“”„«»]{2,}?)[\"“”„«»]|(?<!\w)['‘]([^'‘’]{2,}(?:['’]\w[^'‘’]*)*)['’](?!\w)|\*\*?([^*]{3,})\*\*?|`([^`]{3,})`")
# The English round the edges of "what does X mean mate". These come off both ends, but never out of the middle.
_ENDS = frozenset("what whats what's does do did is it its it's that thats that's this the a an i my me to in into english mean means meaning say says said saying translate translated translation please pls mate dave captain skipper for of and or "
                  "actually even like language which lingo tell us you know he she they at on keep keeps shouted shouting just was with word phrase sign reads can could how so hey oi alright from".split())


def _trimmed(found: Foreign, asked: bool) -> Foreign:
    """ "nan keeps saying nie mam pojęcia": the English comes off the front for as long as that makes it plainer which language it is."""
    pieces = found.text.split()
    while len(pieces) > 2:
        part = look(" ".join(pieces[1:]), asked)
        if not part or part.code != found.code or part.sure < found.sure + (-0.02 if _spelt_english(_WORD.findall(pieces[0]) or ["a"]) and pieces[0].isascii() and found.sure < 0.9 else 0.01):
            break
        found, pieces = part, pieces[1:]
    while asked and len(pieces) > 1 and pieces[-1].isascii() and _spelt_english(_WORD.findall(pieces[-1]) or ["a"]):          # and off the end: "Bóg zapłać on the card"
        part = look(" ".join(pieces[:-1]), asked)
        if not part or part.code != found.code or part.sure < found.sure - 0.02:
            break
        found, pieces = part, pieces[:-1]
    return found


def asks_for_english(text: str) -> bool:
    """Whether they want to know what something means, in whatever words."""
    return bool(_ASKS.search(text))


def points_back(text: str) -> bool:
    """ "translate that", "what's he saying": they want something further up put into English. "What's that noise?" isn't that."""
    return len(text.split()) <= 12 and bool(re.search(r"\btranslat\w*|\b(?:in|into|to) english\b|\bwhat (?:language|lingo)\b|\bwhat(?:'?s| is| does| did| was)? (?:that|this|it|he|she|they|all that)\b.{0,12}\b(?:mean\w*|say(?:ing|s)?|said)\b", text, re.I))


def spot(text: str) -> Foreign | None:
    """The part of this that's in another language, if any of it is. "What does 'Jeg gider ikke' mean" is mostly English, so the bit they're asking about is looked at by itself."""
    asked = asks_for_english(text)
    for found in _QUOTED.finditer(text):
        if part := look(next(g for g in found.groups() if g), asked=True):
            return part
    for piece in re.split(r"\n+", text):
        if ":" in piece and asked and (part := look(piece.split(":", 1)[1], asked=True)):
            return part
    if not asked and _badly_spelt(_WORD.findall(text)):
        return None
    words = list(re.finditer(r"\S+", text))
    plain = [w[0].strip(".,!?:;()\"'’").lower().replace("’", "'") for w in words]
    first, last = 0, len(words)
    while asked and first < last and plain[first] in _ENDS:
        first += 1
    while asked and last > first and plain[last - 1] in _ENDS:
        last -= 1
    if (whole := look(text[words[first].start():words[last - 1].end()] if last > first else "", asked)) and (not asked or whole.sure >= 0.5 or last - first <= 4) and not (asked and _passes_for_english(whole, True)):
        return _trimmed(whole, asked) if asked else whole
    if not 3 <= len(words) <= 60:
        return None
    # The run of words that's least like English
    odd, best, most = [not _spelt_english(_WORD.findall(w[0]) or ["a"]) for w in words], None, 0.0
    for start in range(len(words)):
        for end in range(len(words), start + 1, -1):
            if plain[start] in _ENDS or plain[end - 1] in _ENDS or not (odd[start] or odd[end - 1]) or end - start > 30:
                continue
            part = look(text[words[start].start():words[end - 1].end()], asked)
            if part and asked and _passes_for_english(part, end - start >= 0.7 * (last - first)):
                continue
            if part and (worth := part.sure * math.sqrt(end - start)) > most:
                best, most = part, worth
    if best and not asked and len(best.text.split()) >= 0.5 * len(words):       # they've switched language, so it's all of it and not only the most telling half
        return replace(best, text=text.strip())
    return _trimmed(best, asked) if best else None


# The dictionary ----------------------------------------------------------------------------------------------------
_CALLED = {"no": ("Norwegian Bokmål", "Norwegian Nynorsk", "Norwegian"), "nn": ("Norwegian Nynorsk", "Norwegian Bokmål"), "hr": ("Serbo-Croatian",), "sr": ("Serbo-Croatian",), "bs": ("Serbo-Croatian",), "tl": ("Tagalog", "Filipino"),
           "ga": ("Irish",), "gd": ("Scottish Gaelic",), "pa": ("Punjabi",), "ms": ("Malay",)}
_UNSPACED = frozenset(("ja", "zh", "th", "km"))                     # no gaps between words, so there's nothing to look up one at a time
_FORM_OF = re.compile(r"(?:^|[ -])(?:of|form|syn of|synof)$|\bform of\b|\b(?:infl|alt|plural|participle|syn|dim|abbr|clipping)\w* of\b")
WORD, SAYING = "word", "saying"


def _said(foreign: Foreign) -> tuple[str, list[str]]:
    text = re.sub(r"\s+", " ", foreign.text.strip(" .,!?:;¿¡\"“”„'‘’()…"))
    return text, [w for w in dict.fromkeys(_WORD.findall(text)) if len(w) > 2 or not w.isascii()]


def titles(foreign: Foreign) -> list[str]:
    """The pages worth asking for: each word, and the whole thing, because a saying isn't the sum of its words."""
    text, words = _said(foreign)
    if foreign.code in _UNSPACED:
        return [text] if len(text) <= 12 else []
    return list(dict.fromkeys(t for w in (text, *words[:14]) for t in (w, w.lower())))[:40]


def searches(foreign: Foreign) -> list[str]:
    """What to search for, to find a saying written another way: "no me jodas" is under "joder"."""
    text, words = _said(foreign)
    if foreign.code in _UNSPACED or len(words) < 2 or len(text.split()) > 12:
        return []
    weighty = " ".join(w for w in words if w in sorted(words, key=len, reverse=True)[:3])
    return list(dict.fromkeys((text, weighty)))


def _plain(line: str) -> tuple[str, str]:
    """A definition without its wiki markup, and the word it's a form of, if that's all it says."""
    lemma = ""

    def template(found: re.Match) -> str:
        nonlocal lemma
        parts = [re.sub(r"<[^>]*>", "", p).strip() for p in found[1].split("|")]
        name, given = parts[0].lower(), [p for p in parts[1:] if "=" not in p]
        if name in ("lb", "lbl", "label", "term-label", "tlb"):
            kept = [w for w in given[1:] if w in ("vulgar", "slang", "idiomatic", "informal", "offensive", "derogatory", "colloquial", "figurative", "figuratively", "literally", "sarcastic", "ironic", "humorous")]
            return f"({', '.join(kept)}) " if kept else ""
        if name in ("gloss", "gl", "q", "qual", "qualifier", "i"):
            return f"({', '.join(given)})" if len(" ".join(given)) < 60 else ""
        if name in ("non-gloss definition", "non-gloss", "n-g", "ngd", "ng", "n-g-lite"):
            return given[0] if given else ""
        if name in ("l", "m", "ll", "link", "mention", "l-lite", "m-lite"):
            return (given[2] if len(given) > 2 and given[2] else given[1]) if len(given) > 1 else ""
        if name in ("w", "wp", "pedlink"):
            return given[-1] if given else ""
        if _FORM_OF.search(name) and given:
            lemma = lemma or (given[1] if len(given) > 1 and re.fullmatch(r"[a-z]{2,3}(?:-[a-z]+)?", given[0]) else given[0])
            return given[3] if len(given) > 3 and len(given[3]) > 2 and name in ("form of", "syn of", "synonym of") else ""
        return ""

    line = re.sub(r"<ref[^>]*>.*?</ref>|<ref[^>]*/>|<!--.*?-->", "", line)
    for _ in range(4):
        line, changed = re.subn(r"\{\{([^{}]*)\}\}", template, line)
        if not changed:
            break
    line = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]|]*)\]\]", r"\1", line)
    line = re.sub(r"'{2,}|<[^>]+>|\{\{.*|\}\}", "", html.unescape(line))
    return re.sub(r"\s+([,;:.)])", r"\1", re.sub(r"\s+", " ", line)).strip(" .:;,"), lemma


def meanings(page: str, code: str, most: int = 3) -> tuple[list[str], str]:
    """From the text of a Wiktionary page: what it means in this language, and the word it's a form of, if it's only a form of another."""
    found, lemma = [], ""
    for name in _CALLED.get(code, (NAMES[code],)):
        section = re.search(rf"^==\s*{re.escape(name)}\s*==\s*$(.*?)(?=^==[^=]|\Z)", page, re.M | re.S)
        for row in re.findall(r"^# *([^#:*\s][^\n]*)", section[1], re.M) if section else []:
            text, other = _plain(row)
            lemma = lemma or other
            if re.search(r"\w{2}|^[a-z]$", re.sub(r"\([^)]*\)", "", text)) and text not in found:
                found.append(text[:80] if len(text) <= 80 else text[:80].rsplit(" ", 1)[0])
        if found or lemma:
            break
    return found[:most], lemma


def _same_saying(title: str, foreign: Foreign) -> bool:
    """Whether a page found by searching is what they said, give or take a "to have" on the end."""
    parts, said = ([w.lower() for w in _WORD.findall(t)] for t in (title, foreign.text))
    if bool(_NOT & set(parts)) != bool(_NOT & set(said)):           # "the coast is clear" isn't what somebody means by "the coast isn't clear"
        return False
    alike = lambda a, b: a == b or len(a) > 3 and len(b) > 3 and a[:max(3, min(len(a), len(b)) - 2)] == b[:max(3, min(len(a), len(b)) - 2)]
    shared = [w for w in parts if any(alike(w, s) for s in said)]
    if parts and max(parts, key=len) not in shared:                 # the word that carries it has to be there: "nie chce mi się" isn't "wierzyć się nie chce"
        return False
    return len(parts) > 1 and len(shared) >= max(2, 0.7 * len(parts)) and any(len(w) > 3 for w in shared)


def _settled(foreign: Foreign, known: dict[str, str]) -> Foreign:
    """Which language it is, now that the words have been looked up. Three words of Croatian look a lot like Albanian, until it turns out that Albanian hasn't got two of them."""
    text, words = _said(foreign)
    pages = [known.get(text) or known.get(text.lower()) or ""] * 2 + [(known.get(w) or "") + "\n" + (known.get(w.lower()) or "") for w in words]          # the whole line counts double
    has = lambda code: sum(any(re.search(rf"^==\s*{re.escape(name)}\s*==\s*$", page, re.M) for name in _CALLED.get(code, (NAMES[code],))) for page in pages)
    here = has(foreign.code)
    best = max(foreign.others, key=has, default="")
    kin = next((group for group in CLOSE_KIN if foreign.code in group), {foreign.code})
    return replace(foreign, code=best) if best and best not in kin and has(best) > here + (foreign.sure > 0.6) else foreign


_NOT = frozenset("no not nicht kein keine nie ne pas non não nao niet geen ikke inte ingen ei ekki не ни nem nu nie nav ne ddim ní değil δεν μην".split())
_EMPTY = re.compile(r"(?:not|no|ego|self|i|me|my|you|he|she|it|this|that|am|is|are|to be|to have|the|hello|of me|on me|used|forms?|indicat\w*|expresses|marks)\b", re.I)


@dataclass(frozen=True)
class Entry:
    """What the dictionary had to say."""
    foreign: Foreign                        # with the language put right, if the words settled it
    whole: str = ""                         # what all of it means, when all of it is in there
    about: str = ""                         # or how it's used, when that's all the dictionary says
    sayings: tuple[tuple[str, str], ...] = ()               # (as it's written, what it means)
    words: tuple[tuple[str, str], ...] = ()

    def line(self) -> str:
        return "; ".join(f'"{said}" means {meaning}' for said, meaning in (*self.sayings, *self.words))


async def look_up(foreign: Foreign, pages, words_only: bool = False) -> Entry:
    """What the dictionary says about this. `pages(titles, search)` fetches {title: text}. With `words_only`, the line itself is never sent, only the separate words in alphabetical order."""
    text, words = _said(foreign)
    wanted = sorted(t for t in titles(foreign) if len(t.split()) == 1) if words_only else titles(foreign)
    known = await pages(wanted, "") if wanted else {}
    foreign = _settled(foreign, known)
    told: dict[str, list[str]] = {}
    more: dict[str, str] = {}
    count: dict[str, int] = {}                                      # how many meanings each has

    def note(said: str, title: str) -> bool:
        found, lemma = meanings(known.get(title, ""), foreign.code, 9)
        if found:
            told[said], count[said] = found, len(found) + 3 * bool(lemma)            # something else as well as a form of another word, so there's no telling which
        elif lemma:
            more[said] = lemma
        return bool(found or lemma)

    whole = any(note(text, title) for title in (text, text.lower()) if title in known) if len(text.split()) > 1 or foreign.code in _UNSPACED else False
    if not whole and not words_only:
        for search in searches(foreign):
            found = await pages([], search)
            known.update(found)
            alike = [title for title in found if _same_saying(title, foreign)]
            if alike and not any(meanings(found[title], foreign.code)[0] or meanings(found[title], foreign.code)[1] for title in alike):         # it's a saying, only not in the language we thought
                foreign = next((replace(foreign, code=code) for code in foreign.others for title in alike if meanings(found[title], code)[0]), foreign)
            if any([note(title, title) for title in alike]):
                break
    for word in words:
        any(note(word, title) for title in dict.fromkeys((word if foreign.code == "de" else word.lower(), word, word.lower())) if title in known)
    if more:                                                        # "Tassen" only says that it's more than one "Tasse", so that's looked up as well
        known.update(await pages([title for title in dict.fromkeys(more.values()) if title not in known], "") if any(title not in known for title in more.values()) else {})
        for said, lemma in list(more.items()):
            if said not in told and (found := meanings(known.get(lemma, ""), foreign.code, 9)[0]):
                told[said], count[said] = found, len(found)
    brief = lambda said: " / ".join(m for m in map(_short, told[said][:2]) if m)
    sayings = [said for said in told if len(said.split()) > 1 or said == text][:2]
    share = lambda said: sum(any(w.lower()[:3] == v.lower()[:3] for v in _WORD.findall(said)) for w in _WORD.findall(text)) / max(1, len(_WORD.findall(text)))
    if sayings and (text in told or share(sayings[0]) >= 0.7):     # the dictionary has all of it, so there's nothing left for a model to get wrong
        said = text if text in told else sayings[0]
        meaning = re.sub(r"^\([^)]*\)\s*", "", _short(told[said][0]))
        usage = bool(re.match(r"(?:literally|expresses|used (?:to|for|when|as|in)|an? (?:expression|intensifier|exclamation)|indicates|alternative)\b", meaning, re.I))
        if len(meaning) > 1:
            return Entry(foreign, "" if usage else meaning, meaning if usage else "", ((said, brief(said)),))
    covered = {w.lower() for said in sayings for w in _WORD.findall(said)}
    # The home model knows the everyday words of the languages she's good at, and being told that "tô" can mean "hello" only puts her off. In the others, it's the rare and rude ones with one plain meaning that she guesses at.
    rest = [] if foreign.code in AT_HOME else sorted((w for w in told if w not in sayings and w.lower() not in covered and not _EMPTY.match(brief(w))
                                                      and (len(w) > 3 and count.get(w, 9) <= 3 or _RUDE.search(" ".join(told[w])))), key=lambda w: (bool(_RUDE.search(" ".join(told[w]))), len(w)), reverse=True)[:1 if sayings else 3]
    return Entry(foreign, "", "", tuple((said, brief(said)) for said in sayings), tuple((w, brief(w)) for w in words if w in rest))


_WRITTEN_AS = {"Norwegian": ("nb", "no", "nn"), "Croatian": ("sh", "hr"), "Mandarin": ("cmn",), "Chinese": ("cmn",), "Latin": ("la",), "Gaelic": ("gd", "ga"), "Scottish Gaelic": ("gd",)}
_SAID_ALONE = re.compile(r"(?:an? |informal: |formal: )*(?:interjection|expression|toast|farewell|greeting|polite|request|response|answer|exclamation|used (?:to|as|when))\b", re.I)
_GENDER = {"m": "masculine", "f": "feminine"}


def translations(page: str, language: str) -> list[tuple[str, bool, list[str]]]:
    """What an English page in the dictionary gives for a word in this language: (which meaning, whether it's something you'd say by itself, the words)."""
    codes = _WRITTEN_AS.get(language) or tuple(code for code, name in NAMES.items() if name == language)
    found, words, said_alone = [], None, False
    for line in page.split("\n"):
        if heading := re.match(r"^=+\s*([^=]+?)\s*=+\s*$", line):
            said_alone = heading[1] in ("Interjection", "Phrase") if heading[1] not in ("Translations", "Synonyms", "Derived terms") else said_alone
        elif top := re.match(r"\{\{trans-top(?:-see|-also)?\|(.*?)\}\}(?:\s*$|\s*\{\{multitrans)", line):
            about = [part for part in re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]|\{\{[^{}]*\}\}", r"\1", top[1]).split("|") if not re.match(r"\w+=", part)]
            words = []
            found.append((about[0].strip() if about else "", said_alone or bool(about and _SAID_ALONE.match(about[0])), words))
        elif line.startswith(("{{trans-bottom", "{{checktrans-top")):
            words = None
        elif words is not None:
            for given in re.finditer(r"\{\{tt?\+?\|((?:[^{}]|\{\{[^{}]*\}\})*)\}\}", line):
                parts = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", given[1]).split("|")
                named = dict(part.split("=", 1) for part in parts if re.match(r"\w+=", part))
                plain = [part for part in parts if not re.match(r"\w+=", part)]
                if len(plain) > 1 and plain[0] in codes and (word := named.get("alt") or plain[1]):
                    words.append((word.strip(), named.get("tr", ""), plain[2] if len(plain) > 2 else ""))
    tidy = []
    for about, alone, given in found:
        both = {gender for _, _, gender in given if gender in _GENDER} == {"m", "f"}
        words = [word + (f" ({how})" if how and how != "-" else "") + (f" ({_GENDER[gender]})" if both and gender in _GENDER else "") for word, how, gender in given]
        if words:
            tidy.append((about, alone, list(dict.fromkeys(words))))
    return tidy


async def look_up_in(words: str, language: str, pages) -> list[tuple[str, bool, list[str]]]:
    """How to say a word or a set phrase in another language, from its page in the dictionary. A small model is at its worst with these, because there's nothing round them to go by."""
    said = words.strip(" .!?").lower()
    for _ in range(2):
        known = await pages([said, f"{said}/translations"], "")
        if found := [entry for title in (said, f"{said}/translations") for entry in translations(known.get(title, ""), language)]:
            return sorted(found, key=lambda entry: not entry[1])       # what you'd say comes before what you'd say it about
        said = meanings(known.get(said, ""), "en")[1].lower()          # "goodnight" only says that it's another way to write "good night"
        if not said:
            break
    return []


_RUDE = re.compile(r"\((?:[^)]*\b)?(?:vulgar|slang|informal|colloquial|offensive|derogatory|idiomatic)\b")


def _short(meaning: str) -> str:
    """Without a bracket that never closes, and without the lecture."""
    meaning = re.sub(r"(?<=\w) \([^()]{25,}\)", "", meaning)
    return re.sub(r"\s*\([^()]*$", "", meaning).strip(" ,;")


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else FOLDER)
