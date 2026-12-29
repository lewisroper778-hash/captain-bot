"""His name: how people misspell it, and whether they're talking to him or about him.

People put a name anywhere in a message and seldom type the comma. So a name counts as being spoken to unless the words round it say otherwise: "I was talking to Dave", "Dave's got a cold".
It's all plain rules, so it's instant and always gives the same answer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

TITLES = frozenset(("captain", "skipper"))
# What people call him that isn't a spelling mistake.
SHORT = {"davey": "dave", "davy": "dave", "davie": "dave", "davo": "dave", "capt": "captain", "capn": "captain", "captn": "captain", "cptn": "captain", "capitan": "captain", "cap'n": "captain", "cap": "captain", "skip": "skipper"}
_SLANG = ("cap", "skip")                    # "cheers skip" and "cap, quick one", but not "skip the intro"
# One letter away from his name, and something else altogether.
NOT_HIM = frozenset("dove dive date dare dame dale daze dace dane dava daves dives captains captained caption skippers skipped slipper shipper skipping".split())


def _squeezed(word: str) -> str:
    return re.sub(r"(.)\1+", r"\1", word)


def _one_slip(a: str, b: str) -> bool:
    """One letter wrong, missing, extra, or two the wrong way round."""
    if abs(len(a) - len(b)) > 1:
        return False
    first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    x, y = a[first:], b[first:]
    return x[1:] == y[1:] or x[1:] == y or x == y[1:] or len(x) > 1 and len(y) > 1 and x[0] == y[1] and x[1] == y[0] and x[2:] == y[2:]


@lru_cache(maxsize=4096)
def meant(word: str, name: str) -> bool:
    """Whether this word is his name, or was meant to be."""
    word, name = word.lower().replace("’", "'"), name.lower()
    if word == name:
        return True
    if word in SHORT:
        return SHORT[word] == name
    if word in NOT_HIM or len(word) < 3 or len(name) < 4 or not word.isalpha():
        return False
    if _squeezed(word) == _squeezed(name):                                  # "Daaaave"
        return True
    if word[0] != name[0] and word[:2] != name[1::-1]:
        return False
    if name not in ("dave", *TITLES):                                       # nobody has checked what's one letter away from any other name, so only letters the wrong way round count
        return len(word) == len(name) and sorted(word) == sorted(name) and _one_slip(word, name)
    return _one_slip(word, name)


# The words round a name ------------------------------------------------------------------------------------------
_FILLER = frozenset("hey hi hiya hello yo oi ok okay k so right alright alrite all then now well listen look come on mate pal lad babe please pls sorry morning mornin afternoon evening evenin night good cheers thanks thankyou thank you ta and but oh ah aw no nope yes yeah yep nah "
                    "honestly seriously actually anyway anyways fuck fucking hell off piss shut up wake hurry happy birthday merry christmas new year welcome back bloody jesus christ god ffs lol haha er erm um hmm wait hang hold one sec also btw sup wotcha ey how do poor "
                    "well done nice brilliant great perfect wow omg sir dear".split())
_YOU = r"(?:you|u|ya|yer|your|ur|you're|youre|you've|youve|you'll|you'd|yourself)"
_WHO = r"(?:it|that|this|these|those|there|he|she|they|i|we|my|his|our|their|any\w*|every\w*|some\w*|anyone|" + _YOU + ")"
# After his name, these make him the subject: "Dave said", "Dave is".
_HE_DOES = frozenset("is was has had said says thinks thought reckons reckoned did does got went will would can could can't cant doesn't doesnt didn't didnt isn't isnt wasn't wasnt won't wont wouldn't wouldnt couldn't couldnt hasn't hasnt knows knew loves loved hates hated likes liked wants wanted needs needed "
                     "keeps kept told made makes sounds sounded looked looks seems seemed never always and or of from probably definitely might must smells stinks drives flies talks lives works plays goes comes came gets gives gave takes took eats ate drinks cooks sleeps snores owes sucks rocks left won lost broke "
                     "asked answered replied started stopped fell bought sold called rang messaged posted just only still also already".split())
_TURNS_ROUND = frozenset("is was has had did does will would can could can't cant won't wont isn't isnt doesn't doesnt didn't didnt wouldn't wouldnt couldn't couldnt".split())
_MIGHT = frozenset("can could will would should might must can't cant couldn't couldnt won't wont wouldn't wouldnt shouldn't shouldnt".split())
# Before his name, these make him the one it's done to: "I told Dave", "with Dave".
_TO_HIM = frozenset("about with to for from of by than like at vs versus and or & the a an my our his her their another uncle called named love loves loved hate hates hated know knows knew met meet meeting see saw seen seeing ask asks asked asking tell tells told telling blame blames blamed thank thanked let made make "
                    "text texted invite invited trust trusts trusted believe believed miss missed remember remembered reckon reckons think thinks thought heard hear watch watched fancy fancies get gets got help helped is was be it's its that's thats he's not say says said call calls old big little poor "
                    "where's wheres who's whos how's hows what's beat beats against unlike following followed follow".split())
_JOINS = frozenset("if when because cos coz since while until till whether where how why what that unless before after as than did does do is are was were has have had will would can could should".split())
_GAP = re.compile(rf"\b(?:what|who|which|whose)\b.{{0,40}}\b(?:{_YOU}|i|we|they|he|she|it|that|this|to)\b", re.I)
_THINKS = re.compile(rf"\b(?:{_YOU}) (?:\w+ly |really |even |honestly )?(?:think|reckon|mean|say)$", re.I)
_OF_HIM = re.compile(r"\b(?:think|thinks|thought|opinions?|heard|hear|know|knows|say|said|feel|feeling|reckon|make|made|tired|sick|bored) (?:of|about)$|\bwhat (?:about|happened to)$|\bhow about$|\b(?:up|wrong|matter|happening|going on) with$", re.I)
_NOT_ENDS = re.compile(r"\b(?:why|hope|course|probably|maybe|certainly|absolutely|definitely|really|i'?m|its|it's) not$", re.I)
_A_TITLE = frozenset("the a an my our your his her their as is was be been being becoming become made first co vice team ship's senior junior new old by to of from with for sea club airline this that every any called".split())
_WISHES = re.compile(r"\b(?:happy \w+|merry christmas|well done|good luck|welcome back|congrat\w*|thanks|thank you|cheers|good ?(?:night|morning|evening))$", re.I)
_SOMEBODY = re.compile(r"\b(?:my|his|her|our|their|your|a) (?:\w+ )?(?:mate|friend|brother|cousin|uncle|dad|boss|husband|son|neighbour|bloke|man|manager|landlord)$", re.I)
_OTHER_CAPTAINS = frozenset("obvious america marvel kirk hook sparrow picard speaking hindsight sensible birdseye tom of's".split())


@dataclass(frozen=True)
class Named:
    how: str = ""                   # "to" him, "about" him, or "" if he isn't in it
    text: str = ""                  # the message with his name spelled properly wherever he's being spoken to
    rest: str = ""                  # and without it
    typed: str = ""                 # how they spelled it, if it wasn't right


def _last(text: str) -> str:
    found = re.findall(r"[\w'’&]+", text)
    return found[-1].lower().replace("’", "'") if found else ""


def _role(before: str, after: str, title: bool, tagged: bool, whole: str) -> str:
    """Whether this one mention is said to him or about him."""
    if tagged:
        return "to"
    if re.match(r"['’](?:s|ll|d)?\b", after):
        return "about"
    clause = re.split(r"[.!?;:\n]|(?:,|\s[-–—])\s", before)[-1].strip()         # the part of the sentence that his name is in
    comma, b = bool(re.search(r"[,:;.!?\n–—-]\s*$", before)), _last(clause)
    ends = bool(re.match(r"\s*(?:$|[,.!?;:)…\n–—-]|[^\w\s'’])|\s*(?:x+|lol|haha+|mate|pal|lad|babe|man|please|pls|thanks|cheers|ffs)\b\W*$", after, re.I))
    following = re.match(r"\s*([\w'’]+)(?:\s+([\w'’]+))?", after)
    a, a2 = ((w or "").lower().replace("’", "'") for w in following.groups()) if following else ("", "")
    opens = not clause or all(w in _FILLER for w in re.findall(r"[\w']+", clause.lower().replace("’", "'")))
    asks_him = a in _TURNS_ROUND and bool(re.fullmatch(_WHO, a2)) and not (a in ("did", "has", "had", "was", "is") and a2 in ("it", "that", "this") and "?" not in after and not re.match(r"\W*\w+\W+\w+\W+\w+(?:ed|ing|en)?\b", after)) or a in _TURNS_ROUND and whole.rstrip().endswith("?") and opens
    turned = re.match(r"\s*(\w+)\s+[A-Z][a-z]+\s+([\w']+)", after)                 # "Dave does Harry like football", which isn't about Dave doing something to Harry
    if turned and (a in ("can", "could", "will", "would", "should") or a in ("does", "did", "do") and turned[2] not in ("a", "an", "the", "his", "her", "proud", "justice", "some", "and", "better", "best", "well", "badly", "for", "in", "over", "with", "on")
                   or a in ("has", "had", "have") and turned[2] in ("got", "been", "gone", "had", "ever", "seen", "done", "said", "told", "left", "bought", "made", "finished", "thrown", "forgiven")
                   or a == "is" and (re.search(r"(?:ing|ed)$|^(?:on|still|a|the|about|around|coming|better|worse|ok|alright|any|your|yours|our)$", turned[2]) or whole.rstrip().endswith("?"))):
        asks_him = True
    if a in _MIGHT and re.fullmatch(r"an?|the|my|your|our|his|her|their|this|that|these|those|some|any|all|\d+", a2):         # "Dave can a 737 land itself". Nobody can a 737, so it isn't about him
        asks_him = True
    if title and (a in _OTHER_CAPTAINS or b in ("brilliant", "great", "good", "nice", "new", "terrible", "bad") and not comma and not ends or not comma and (b in _A_TITLE or re.search(r"\b(?:a|an|the|my|our|your|his|her) (?:\w+ )?(?:good|great|new|best|worst|real|proper|bad|terrible|decent|brilliant|young|retired|female|training|airline|team|whole)$", clause, re.I))):
        return ""
    if _SOMEBODY.search(clause):
        return "about"
    if re.search(r"(?:^|\W)(?:(?:are |is )?(?:you|u|ya|any ?one) )(?:about|around|there|up)$", clause, re.I):         # "you about Dave?"
        return "to"
    if _WISHES.search(clause):
        return "to"
    if opens and not (comma and b in ("and", "or")):
        if ends or asks_him or a not in _HE_DOES:
            return "about" if title and not ends and not asks_him and a in _HE_DOES else "to"
        if a in ("never", "just", "only") and re.match(r"(?:mind|tell|give|look|shut|stop|answer|do|be|say|go|let|ignore|help|get|leave|listen)\b", a2):
            return "to"
        if a == "got" and a2 == "any" or a in ("got", "and", "or", "of", "from") and re.search(rf"\b{_YOU}\b|\?\s*$", after, re.I):
            return "to"
        return "about"
    if comma and (ends or asks_him or a not in _HE_DOES):
        return "to"
    if ends:
        if b not in _TO_HIM or re.search(r"\blike$", clause) and _GAP.search(clause):
            return "to"
        if _OF_HIM.search(clause):
            return "about"
        if _THINKS.search(clause) or _NOT_ENDS.search(clause) or re.search(r"\b(?:well done|come on|go on)$", clause, re.I):
            return "to"
        return "to" if _GAP.search(clause) and b not in ("is", "was", "it's", "its", "that's", "thats", "he's", "the", "a", "an", "and", "or", "called", "named", "old", "big", "little", "poor", "by", "than") else "about"
    # Somewhere in the middle, with no punctuation to go on.
    if asks_him:
        return "to"
    if b in ("do", "pick", "choose", "go") and a not in _HE_DOES and re.search(rf"\b(?:do|did|would|could|will|should) {_YOU}\b", clause, re.I):             # "what would you do dave if it was you"
        return "to"
    if b in _TO_HIM or b in _JOINS or a in _HE_DOES:
        return "about"
    return "to"


def _aliases(names) -> tuple[list[str], list[str]]:
    """The single words he answers to, and any longer names, which have to be exact. "Dodgy Dave" is just "Dave" here."""
    words = {"dave" if name.lower().endswith(" dave") else name.lower() for name in names if " " not in name or name.lower().endswith(" dave")}
    return sorted(words, key=len, reverse=True), sorted((n for n in names if " " in n and n.split()[-1].lower() not in words), key=len, reverse=True)


def read(text: str, names, others=()) -> Named:
    """Where his name is in a message, and what it's doing there. `others` are the people about, because a friend called Davy isn't a spelling mistake."""
    single, long = _aliases(names)
    theirs = {w.lower() for name in others for w in re.findall(r"\w+", name)}
    spans = [(m.start(), m.end(), name, False, m[0]) for name in long for m in re.finditer(rf"(?<!\w)@?{re.escape(name)}(?!\w)", text, re.I)]
    taken = [(s, e) for s, e, *_ in spans]
    code = [(m.start(), m.end()) for m in re.finditer(r"```.*?(?:```|\Z)|`[^`\n]+`|https?://\S+", text, re.S)]
    for m in re.finditer(r"@?(?<![\w/.-])([A-Za-z][\w'’]*[A-Za-z])(?![\w/]|[.-]\w)", text):
        if any(s <= m.start() < e for s, e in (*taken, *code)):
            continue
        word = re.sub(r"['’](?:s|ll|d)$", "", m[1])
        hit = next((name for name in single if meant(word, name)), "")
        if hit and (word.lower() == hit or word.lower() not in theirs):
            start, end = m.start(), m.start(1) + len(word)
            if spans and spans[-1][2] in TITLES and text[spans[-1][1]:start].strip() == "" and _last(text[:spans[-1][0]]) not in _A_TITLE:          # "Captain Dave" is one name, and "call yourself a captain Dave" isn't
                spans[-1] = (spans[-1][0], end, hit, False, text[spans[-1][0]:end])
            else:
                spans.append((start, end, hit, hit in TITLES, word))
    if not spans:
        return Named("", text, text)
    how, typed, fixed, bare, at = "", "", "", "", 0
    for start, end, name, title, word in sorted(spans):
        role = _role(text[:start], text[end:], title, text[start] == "@", text)
        if word.lower() in _SLANG:
            before = re.findall(r"\w+", text[:start].lower())
            greeted = bool(before) and all(w in _FILLER - {"no"} for w in before)
            role = "to" if re.match(r"\s*[,!?]", text[end:]) and not before or greeted or re.search(r",\s*$", text[:start]) and re.match(r"\W*$", text[end:]) else ""
        between, at = text[at:start], end
        if role != "to":
            how = how or ("about" if role == "about" and not title else "")         # "a good captain" isn't about him either
            fixed, bare = fixed + between + text[start:end], bare + between + text[start:end]
            continue
        how = "to"
        right = word.lower().endswith(name)
        typed = typed or ("" if right else word)
        fixed += between + (text[start:end] if right else name.capitalize())
        left, after = (bare + between).rstrip(" \t"), text[end:]
        left = re.sub(r",$", "", left) if re.match(r"\s*(?:[,.!?]|$)", after) else left
        bare = left + (" " if left and re.match(r"\s+\w", after) else "")
        if not left or re.match(r"\s*\w", after):
            skip = re.match(r"[\s,:!.]*(?=\S)|\s*$" if not left else r"[ \t]*", after).end()
            fixed += after[:skip]
            at = end + skip
    return Named(how, fixed + text[at:], (bare + text[at:]).strip(), typed)
