"""What's true about Dave and his family, and whether something that has been said fits it.

The facts are in `character`, once. This works out how any two of the family are related from those, reads what a message or an answer makes out about them, and compares the two. It's used three
ways: to tell the model the facts when somebody gets them wrong or asks something short like "Wife?", to check an answer before anybody sees it, and to keep mistakes out of his memory.
Nothing here is a reply. It only knows who is who.

Someone else's family is their own business: "my wife Chardonnay" from Tom is about Tom's wife, so it's never corrected.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace

from .character import DAVE

ME, HIM, KIDS = DAVE.name, DAVE.husband, tuple(kid.name for kid in DAVE.children)
FAMILY = (ME, HIM, *KIDS)
SEX = {ME: "m", HIM: "m", **{kid.name: kid.sex for kid in DAVE.children}}
WORD = {("couple", "m"): "husband", ("couple", "f"): "wife", ("child", "m"): "son", ("child", "f"): "daughter", ("child", ""): "child", ("parent", "m"): "dad", ("parent", "f"): "mum",
        ("sibling", "m"): "brother", ("sibling", "f"): "sister"}

# How people say it: (the tie, whether the word is for a man or a woman)
_TIES = {
    ("couple", "m"): "husband|hubby|hubbie|other half|better half",
    ("couple", "f"): "wife|wifey|wifie|missus|misses|mrs|trouble and strife",
    ("couple", ""): "spouse|partner",
    ("dating", "m"): "boyfriend|bf|fella|fiance|bloke",
    ("dating", "f"): "girlfriend|gf|bird|fiancee|fiancée",
    ("dating", ""): "date|lover",
    ("ex", "m"): "ex[- ]?husband|ex[- ]?boyfriend", ("ex", "f"): "ex[- ]?wife|ex[- ]?girlfriend|ex[- ]?missus", ("ex", ""): "ex",
    ("child", "f"): "daughter|little girl", ("child", "m"): "son|little boy|lad", ("child", ""): "kid|child|eldest|oldest|youngest|firstborn|offspring|little one|middle one",
    ("parent", "f"): "mum|mom|mam|mother|mummy", ("parent", "m"): "dad|father|daddy|old man", ("parent", ""): "parent",
    ("sibling", "f"): "sister|sis", ("sibling", "m"): "brother|bro|brov", ("sibling", ""): "sibling|twin",
    ("kin", "f"): "niece|aunt|auntie|aunty|nan|gran|granny|grandma|granddaughter|mother[- ]in[- ]law|sister[- ]in[- ]law|daughter[- ]in[- ]law|step[- ]?daughter|step[- ]?mum|step[- ]?sister|god[- ]?daughter",
    ("kin", "m"): "nephew|uncle|grandad|grandpa|granddad|grandson|father[- ]in[- ]law|brother[- ]in[- ]law|son[- ]in[- ]law|step[- ]?son|step[- ]?dad|step[- ]?brother|god[- ]?son", ("kin", ""): "cousin|grandchild|step[- ]?child",
    ("other", "f"): "landlady|babysitter|nanny|au pair", ("other", "m"): "landlord|gaffer",
    ("other", ""): "friend|best mate|pal|lodger|flat ?mate|house ?mate|room ?mate|boss|colleague|workmate|co[- ]?pilot|first officer|neighbour|dog|cat|pet|cleaner|assistant|apprentice|enemy",
}
_REL = "(?:" + "|".join(sorted((w for words in _TIES.values() for w in words.split("|")), key=len, reverse=True)) + ")"


def _tie(word: str) -> tuple[str, str]:
    return next(tie for tie, words in _TIES.items() if re.fullmatch(words, word, re.I))


_NAMES = {ME: r"captain dave|dodgy dave|dave", HIM: r"harry", **{kid.name: "|".join(dict.fromkeys([re.escape(kid.name), re.escape(kid.name.split()[0])])).lower() for kid in DAVE.children}}
_OURS = "(?:" + "|".join(sorted((p for ps in _NAMES.values() for p in ps.split("|")), key=len, reverse=True)) + ")"
_NOT_A_NAME = r"(?!(?:She|He|They|That|This|It|You|What|Who|How|When|Where|Why|Which|The|And|But|Yeah|Yes|Nah|Nope|Not|Is|Are|Was|Were|Does|Did|Has|Have|Your|His|Her|Our|Their|My|Its|If|Just|Only|Well|Wait|With|Me|Always|Never|Then|There|Here)\b)"
_SOMEONE = rf"(?:(?i:{_OURS})|{_NOT_A_NAME}[A-Z][a-z]{{2,}})"          # one of his, or anybody with a capital
_POSS = rf"(?:(?i:my|your|yer|ur|ya|our|his|her|their|the)|{_SOMEONE}(?:'s|s'|s)?)"
_ADJ = r"(?:(?!(?:my|your|our|his|her|their|the)\b)(?:\w+(?:ed|y|ful|ous|est|ing|al)|little|own|old|poor|dear|new|first|real|actual|second|third|late|long[- ]suffering|big|only|other|gay|bloody|fucking|absolute|supposed) ){0,3}"
_COPULA = r"(?:(?:is|are|was|were|am|be|being|been|becomes?|became)(?:n't| not)?|isnt|ain'?t|'s|'re|'m|’s)"
_FILL = r"(?:(?:just|really|actually|also|still|like|basically|definitely|probably|obviously|not|now|secretly|always|never|so|then|only|meant to be|supposed to be|as well|too) ){0,3}"
_YES = re.compile(r"^\W*(?:(?:oh|well|ha|aye|erm?|um|look|right|mate)\W+)*(?:yeah|yes|yep|yup|aye|yeh|ye|course|of course|correct|that'?s right|spot on|too right|sure is|(?:she|he) (?:is|sure is|certainly is|was)\b(?! (?:not|my|our|a|the|just|\w+ing|\w+ed))|(?:she|he|they)(?:'s| is) (?:mine|that)|guilty|indeed|damn right|obviously|absolutely|always has been|bang on|you know it)\b", re.I)
_NO = re.compile(r"^\W*(?:(?:oh|well|ha|erm?|um|look|mate|\w+\?)\W+)*(?:no|nah|nope|naw|never|not (?:likely|quite|a chance|on your life)|behave|do one|get lost|bollocks|wrong|god no|christ no|hell no|is (?:she|he) (?:hell|heck)|piss off|absolutely not|definitely not|give over|leave it out|don'?t be daft|you(?:'re| are) (?:having a laugh|joking))\b", re.I)
# "If she was my wife", "you think she's my wife": said, and not meant as so
_UNREAL = re.compile(r"\b(?:if|as if|imagine|unless|wish(?:es|ed)?|would(?:n't)?|'d|could(?:n't)? be|might|like (?:she|he|they|i|you|we)(?:'re|'s| was| were| is)?|like (?:my|your|an? )|pretend\w*|thinks?|thought|reckons?|reckoned|"
                     r"assum\w+|says?|said|saying|told|tell(?:ing|s)?|call(?:s|ing|ed)? (?:me|her|him|us)|heard|joke|mistook|mistak\w+|confus\w+|mixed|mixing|stop|instead of|rather than|more like|practically|might as well|basically)\b", re.I)
_NUMBERS = {w: n for n, w in enumerate("no one two three four five six seven eight nine ten eleven twelve".split())} | {"a couple of": 2, "both": 2, "a dozen": 12}
_KIDS = r"(?:kids|children|little ones|sprogs|offspring|nippers|rugrats|bairns)"


@dataclass(frozen=True)
class Claim:
    """`who` is the `tie` of `whose`, such as ("Chardonnay", "couple", "f", "Dave") for "Chardonnay is your wife". '' for who means "somebody", and "~Tom" is somebody who isn't in the family."""
    who: str
    tie: str
    sex: str = ""
    whose: str = ME
    no: bool = False                # "isn't"
    either: bool = False            # it wasn't said whose, so it could be his or Harry's
    figure: int = 0                 # how many, or how old


@dataclass
class Heard:
    """What one message makes out about his family."""
    claims: list[Claim] = field(default_factory=list)
    names: list[str] = field(default_factory=list)      # which of them it mentions, or points back at
    asks: bool = False
    short: bool = False                                  # it only makes sense after what was said before
    theirs: bool = False                                 # it's about somebody else's family

    @property
    def wrong(self) -> list[Claim]:
        return [c for c in self.claims if true(c) is False]

    @property
    def right(self) -> list[Claim]:
        return [c for c in self.claims if true(c)]


# ---------------------------------------------------------------- how they're really related
def tie_of(who: str, whose: str) -> str:
    """What `who` is to `whose`, for any two of the family: "couple", "child", "parent" or "sibling"."""
    parents = (ME, HIM)
    if who == whose or who not in FAMILY or whose not in FAMILY:
        return ""
    return "couple" if who in parents and whose in parents else "child" if whose in parents else "parent" if who in parents else "sibling"


def true(claim: Claim) -> bool | None:
    """Whether it fits, or None if his story doesn't say."""
    if claim.either:
        both = [true(replace(claim, whose=whose, either=False)) for whose in (ME, HIM) if whose != claim.who]
        return True if True in both else False if False in both else None
    found = _true(claim)
    return found if found is None or not claim.no else not found


def _true(c: Claim) -> bool | None:
    if c.tie == "age":
        return c.figure == DAVE.age if c.whose == ME else None
    if c.tie == "kids":
        return c.figure == len(KIDS) if c.whose in (ME, HIM) else None
    if c.tie == "single":
        return False if c.whose in (ME, HIM) else None
    if c.tie == "related":                                   # "are you two related"
        return {"couple": None}.get(tie_of(c.who, c.whose), True) if tie_of(c.who, c.whose) else None
    if c.whose not in FAMILY:
        return None
    if not c.who:                                            # "your wife", with no name
        if c.whose in (ME, HIM):
            return {"couple": c.sex != "f", "dating": None, "child": True}.get(c.tie)
        return c.sex != "f" if c.tie == "parent" else None if c.tie not in ("couple", "dating", "child") else False
    if c.who not in FAMILY:                                  # he has one husband and three kids, and nobody else can be one
        return False if c.whose in (ME, HIM) and c.tie in ("couple", "dating") else None
    real = tie_of(c.who, c.whose)
    if not real:
        return None
    if c.tie in ("friend", "other"):
        return None if real == "couple" and c.tie == "friend" else False
    if c.tie == "dating" and real == "couple":
        return None                                          # near enough, and he can say it's more than that
    return c.tie == real and (not c.sex or not SEX[c.who] or c.sex == SEX[c.who])


# ---------------------------------------------------------------- saying so
def fact(name: str, you: bool = True) -> str:
    """'Chardonnay is your daughter, yours and Harry's', or the same about "my"."""
    your, yours = ("your", "yours") if you else ("my", "mine")
    if name == ME:
        return f"{'You are' if you else 'I am'} married to {HIM}"
    if name == HIM:
        return f"{HIM} is {your} husband"
    return f"{name} is {your} {WORD['child', SEX[name]]}, {yours} and {HIM}'s"


def everyone(you: bool = True) -> str:
    return f"{'You have' if you else 'I have'} {next((w for w, n in _NUMBERS.items() if n == len(KIDS)), len(KIDS))} kids with {HIM}: {', '.join(KIDS[:-1])} and {KIDS[-1]}"


def _about(claim: Claim, you: bool) -> list[str]:
    """What's really so, where this claim has it wrong."""
    if claim.tie == "age":
        return [f"{'You are' if you else 'I am'} {DAVE.age}"]
    if claim.tie == "kids":
        return [everyone(you)]
    found = [fact(name, you) for name in (claim.who, claim.whose) if name in FAMILY and name != ME]
    if claim.tie in ("couple", "dating", "single", "ex") and claim.whose in (ME, HIM):
        found.append(fact(HIM, you) + (", and always has been: you never split up" if you and claim.tie in ("ex", "single") else ""))
        if claim.sex == "f" and not claim.who:
            found.append("You haven't got a wife" if you else "I haven't got a wife")
    return found


def facts(heard: Heard, you: bool = True) -> list[str]:
    """Everything that settles what they said, with nothing twice."""
    found = [f for c in heard.wrong for f in _about(c, you)] or [fact(n, you) for n in heard.names if n != ME]
    longer = [f for f in dict.fromkeys(found) if not any(f != other and other.startswith(f) for other in found)]
    return longer[:3]


def plainly(heard: Heard) -> str:
    """The same said by him, for when a model has had two goes and still can't get it right."""
    return ". ".join(f[:1].upper() + f[1:] for f in facts(heard, you=False)).replace("I am", "I'm").replace("I have", "I've got").replace("I haven't got", "I haven't got") + "."


# ---------------------------------------------------------------- reading it
def _who(name: str) -> str:
    name = re.sub(r"(?:'s|’s|s')$", "", name.strip())
    return next((who for who, pattern in _NAMES.items() if re.fullmatch(pattern, name, re.I)), "~" + name)


def _tidy(text: str) -> str:
    text = re.sub(r"\s+", " ", text.replace("’", "'").replace("‘", "'")).strip()
    return re.sub(r"\b(chardonnay|harry|kevin|barry)s\b(?!')", r"\1's", text, flags=re.I)         # "Chardonnays your sister right" got "yeah, she is"


def mentioned(text: str) -> list[str]:
    """Which of his family this names, in order, leaving out anybody it names as somebody else's: "my brother Harry" isn't his Harry."""
    return list(dict.fromkeys(_who(m[0]) for m in re.finditer(rf"\b{_OURS}\b", text, re.I) if _who(m[0]) != ME))


def _subject(line: str) -> tuple[str, str]:
    """(who a line is about, or '', and 'm' or 'f' if it only says he or she). "She's Harry's eldest" is about her, not about Harry."""
    names = [m for m in re.finditer(rf"\b{_OURS}\b(?!'s (?:{_ADJ})?{_REL}\b)", line, re.I) if _who(m[0]) != ME]
    pronoun = re.search(r"\b(he|she|him|her)\b", line, re.I)
    if pronoun and (not names or pronoun.start() < names[0].start()):
        return "", "m" if pronoun[1].lower() in ("he", "him") else "f"
    return (_who(names[0][0]), "") if names else ("", "")


def on_about(text: str, before: Iterable[tuple[str, bool]]) -> str:
    """Which of his family "she", "that" or nobody at all points back at. `before` is what was just said between the two of them, newest first, as (text, whether it was Dave's)."""
    sex = {"he": "m", "him": "m", "his": "m", "she": "f", "her": "f", "hers": "f"}.get((re.search(r"\b(he|him|his|she|hers?)\b", text, re.I) or [""])[0].lower(), "")
    for line, his in before:
        line = _tidy(line)
        who, clue = _subject(line)
        if who:
            return who if not sex or SEX[who] in ("", sex) else ""
        if not his and re.search(rf"\b(?i:my|our) {_ADJ}{_REL}\b|\b(?:baby|newborn|toddler|little (?:one|un))\b", line):              # they've moved on to somebody of their own
            return ""
        sex = sex or clue
    return ""


def _claims(text: str, me: str, you: str, focus: str) -> tuple[list[Claim], bool]:
    """Everything a sentence makes out about who is whose. `me` and `you` are who "my" and "your" belong to. Also whether it's about somebody else's family."""
    found, theirs, asks = [], False, text.rstrip().endswith("?") or bool(re.match(r"\W*(?:(?:so|and|but|ok|right|wait|hang on|dave|captain|skipper)\W+)*(?:is|are|was|were|isn'?t|aren'?t|who|what|how|when|where|why|which|do|does|did|has|have)\b", text, re.I))
    spans: list[tuple[int, int]] = []

    def owner(word: str) -> str:
        word = word.lower()
        if word == "my":
            return me
        if word in ("your", "yer", "ur", "ya"):
            return you
        if word == "our":
            return me
        if word == "the":
            return you if asks else me
        if word in ("his", "her", "their"):
            return focus if focus and SEX[focus] in ("", {"his": "m", "her": "f"}.get(word, "")) else "~" + word
        return _who(word)

    def subject(word: str) -> str:
        low = re.sub(r"'(?:s|re|m)$", "", word.lower())
        if low in ("i", "me"):
            return me
        if low in ("you", "u", "ya"):
            return you
        if low in ("she", "he", "they", "that", "this", "it", "her", "him"):
            return focus if focus and SEX[focus] in ("", {"she": "f", "her": "f", "he": "m", "him": "m"}.get(low, SEX[focus])) else "~" + low
        return _who(word)

    def add(who: str, tie: str, sex: str, whose: str, no: bool = False, **more) -> None:
        nonlocal theirs
        if whose not in FAMILY:
            theirs = theirs or whose.startswith("~")
            return
        if who != whose:
            found.append(Claim(who, tie, sex, whose, no, **more))

    said = rf"(?P<who>(?i:she|he|they|that|this|it|you|u|i)|{_SOMEONE})"
    noun = rf"(?P<poss>{_POSS}) (?:{_ADJ})(?P<rel>(?i:{_REL}))\b"
    for m in re.finditer(noun, text):
        poss, rel = m["poss"], m["rel"].lower()
        if not re.fullmatch(r"(?i:my|your|yer|ur|ya|our|his|her|their|the)", poss) and not re.search(r"s'?$|'s$", poss):
            continue                                         # "Harry son": not whose
        tie, sex = _tie(rel)
        whose, before, after = owner(poss), text[:m.start()], text[m.end():]
        if poss.lower() == "the" and tie not in ("couple", "child"):
            continue
        no = False
        if sub := re.search(rf"\b{said} ?(?P<verb>{_COPULA}) ?(?P<fill>{_FILL})$", before):                             # "Chardonnay is your wife"
            who, no = subject(sub["who"]), bool(re.search(r"n't|not|never|ain'?t|isnt", sub["verb"] + " " + sub["fill"], re.I))
        elif sub := re.search(rf"\b(?i:is|was|are|were|isn'?t|wasn'?t) {said}(?: (?i:really|still|actually|just|not|also|then))* $", before):                 # "is she your wife"
            who = subject(sub["who"])
        elif sub := re.match(rf",? ?(?:(?i:is|was|'s)? ?(?i:called|named) |(?i:is|was) |'s )?(?P<who>{_SOMEONE})(?!'s)\b", after):         # "your wife Chardonnay", "your wife's called Chardonnay"
            who = subject(sub["who"])
            if who.startswith("~") and not re.search(r"called|named|is|was|'s", sub[0]) and who[1:].lower() in ("dave", "captain", "skipper"):
                who = ""
        elif sub := re.search(rf"\b(?P<who>{_SOMEONE}),? $", before):                                                  # "Chardonnay, your wife"
            who = subject(sub["who"])
        elif re.search(r"\b(?i:as|being) $", before) and whose != you and re.search(r"\b(?i:you)\b", text):             # "as Harry's dad you must worry"
            who = you
        elif re.search(r"\b(?i:is|was) (?i:that|this|it|she|he)$|^\W*$", before.rstrip()) and not after.strip(" ?!.,") and focus:
            who = focus
        elif re.search(r"\b(?i:no|not|n't|haven't|never|never had|without|isn't)\b[^,.;]{0,20}$", before):                    # "I haven't got a wife"
            who, no = "", True
        else:
            who = ""
        spans.append(m.span())
        if whose not in FAMILY and who in FAMILY:            # "my husband Harry": somebody else's Harry
            theirs = True
            continue
        add(who, tie, sex, whose, no)
    loose = "".join(ch if not any(a <= i < b for a, b in spans) else " " for i, ch in enumerate(text))
    for m in re.finditer(rf"\b(?P<a>(?i:you|u|i))(?i:'ve| have| haven'?t| don'?t have)?(?P<no> (?i:not|never))?(?: (?i:got|had|have))? (?i:a|an|any|no) (?:{_ADJ})(?P<rel>(?i:{_REL}))\b", loose):                 # "have you got a wife", "I've got a wife"
        if re.search(r"\b(?:got|ha(?:ve|d))\b|'ve", m[0], re.I) and (subject(m["a"]) == ME) and _tie(m["rel"])[0] in ("couple", "child"):
            add("", *_tie(m["rel"]), ME, bool(re.search(r"n't|\bnot\b|\bnever\b|\bno\b|\bany\b", m[0], re.I)) and not asks)
    # A relation with nobody's name on it: "Wife?", "so she's a sister then", "a daughter?"
    bare = re.fullmatch(rf"\W*(?:(?i:so|and|but|or|ok|oh|wait|then|is|was|she|he|that|it|she'?s|he'?s|that'?s|it'?s|like|as in|what|your|dave|aw+|not) ?,? )*(?:(?i:a|an|the|another|his|her|your) )?(?:{_ADJ})(?P<rel>(?i:{_REL}))(?:,? (?i:then|yeah|right|dave|is (?:it|she|he)|or what|mate|innit|is that))*\W*", text)
    if bare and focus and not found and not theirs and len(text.split()) <= 7:
        tie, sex = _tie(bare["rel"])
        found.append(Claim(focus, tie, sex, ME, bool(re.search(r"\bnot\b", text, re.I)), either=True))
    if focus and re.fullmatch(r"\W*(?:(?i:so|and|is (?:she|he|that)|(?:she|he|that)'?s|both|all) )*(?i:yours|ours|mine|yours and harry'?s|harry'?s)(?: (?i:then|dave|too|as well|and harry'?s))*\W*", text) and focus in KIDS:
        found.append(Claim(focus, "child", "", ME))
    # Married, divorced, single
    pair = rf"(?P<a>(?i:you|u|i|me|we)|{_SOMEONE}) (?i:and|&) (?P<b>(?i:you|me|i)|{_SOMEONE})"
    wed = r"(?i:married|engaged|wed|hitched|a couple|an item|together|dating|going out|seeing each other|divorced|split up|separated|broken up|broke up|getting (?:married|divorced)|(?:on )?(?:your |the )?(?:honeymoon|wedding(?: day)?|anniversary)|related|siblings|brothers|brother and sister|cousins|best mates|just friends)"
    state = {"divorced": "single", "split up": "single", "separated": "single", "broken up": "single", "broke up": "single", "getting divorced": "single", "related": "related", "siblings": "sibling", "brothers": "sibling", "brother and sister": "sibling", "cousins": "kin",
             "best mates": "friend", "just friends": "other"}
    for m in re.finditer(rf"\b{pair}\b(?P<gap>[^.!?]{{0,45}}?)\b(?P<how>{wed})\b", text):
        a, b, how = subject(m["a"]), subject(m["b"]), state.get(m["how"].lower(), "couple")
        no = bool(re.search(r"n't\b|\bnot\b|\bnever\b", m["gap"], re.I))
        if a in FAMILY and b in FAMILY and how != "single":
            add(a, how, "", b, no)
        elif how == "single" and {a, b} == {ME, HIM}:
            add("", "single", "", ME, no)
        elif ME in (a, b) and how == "couple":
            add(next(n for n in (a, b) if n != ME), "couple", "", ME, no)
    for m in re.finditer(rf"(?P<a>\b(?i:you|u|i|she|he)|{_SOMEONE})?(?:'re|'s|'m)? ?(?P<gap>[^.!?,]{{0,18}}?)\b(?P<how>(?i:married|engaged|wed|hitched|related|divorced|separated|split up)) (?i:to|from|with) (?P<b>(?i:you|me|that|her|him)(?: [A-Z][a-z]+)?|{_SOMEONE})", text):
        a = subject(m["a"]) if m["a"] else you if asks else me
        b = subject(m["b"].split(" ", 1)[1] if " " in m["b"] and m["b"].split(" ")[0].lower() == "that" else m["b"])
        how, no = m["how"].lower(), bool(re.search(r"n't\b|\bnot\b|\bnever\b", m["gap"], re.I))
        if b == ME:
            a, b = b, a
        if a in FAMILY:
            if how in ("divorced", "separated", "split up"):
                if b == HIM or a == HIM:
                    add("", "single", "", ME, no)
            else:
                add(b, "related" if how == "related" else "couple", "", a, no)
    left = (rf"\b(?i:you|u|i)\b(?:'re|'ve|'m)?(?P<gap> [^.!?]{{0,25}}?)?\b(?i:divorced?|left|leave|leaving|dumped?|split (?:up )?(?:with|from)|broke up with|finished with|walked out on) {_NAMES[HIM]}\b"
            rf"|\b{_NAMES[HIM]}\b(?P<gap2>[^.!?]{{0,25}}?)\b(?i:divorced?|left|leave|leaving|dumped?|kicked) (?i:you|u|me)\b(?! (?i:a|an|the|some|with|to|in)\b)")
    if (m := re.search(left, text, re.I)) and ME in (me, you) and not re.search(r"\b(?:would|if|never|n't|ever|not)\b", (m["gap"] or m["gap2"] or ""), re.I):
        add("", "single", "", ME)
    alone = re.search(r"\b(?P<a>you(?:'re| are)|are you|u r|i'?m|i am|you|i|being)\b(?P<gap>[^.!?,]{0,14}?)\b(?P<how>single|divorced|a bachelor|unmarried|widowed|a widower|separated|not married|never (?:got |been )?married|straight)\b(?! (?:to|from|with|malt|ticket|engine|runway|pilot|player|file|line|out|up|on|away|after|home|back|through|down|in|at|for|and narrow|answer|thing)\b)|\bsingle life\b|\bbeing (?:single|a bachelor)\b", text, re.I)
    if alone and (alone["a"] is None or (subject(re.sub(r"(?:'re|'m| are| am)$|^are ", "", alone["a"], flags=re.I)) == ME) or alone["a"].lower() == "being") and ME in (me, you):
        if alone["a"] is not None or you == ME:
            if (alone["how"] or "").lower() != "straight":
                add("", "single", "", ME, bool(re.search(r"n't\b|\bnot\b", alone["gap"] or "", re.I)))
    if re.search(r"\b(?:how'?s|enjoying|like(?:s)?|love|back to|living the|miss(?:ing)?|life as|being)\b.{0,12}\b(?:single|bachelor|unmarried)\b(?: life)?|\b(?:single|bachelor) life (?:treating|suits?|going)\b", text, re.I):          # "how's single life treating you"
        if you == ME and re.search(r"\b(?:you|your|u|ya)\b|^\W*(?:how|enjoying|miss)", text, re.I) and not re.search(r"\bi'?m\b|\bmy\b", text, re.I):
            add("", "single", "", ME)
    # How many kids, and how old
    if m := re.search(rf"\b(?P<n>\d{{1,2}}|{'|'.join(_NUMBERS)})(?: (?:of|other|more|of (?:your|my|the)|(?:little|lovely|gorgeous|young) ))* ?(?:(?:your|my|our|the) )?(?:{_ADJ}){_KIDS}\b", text, re.I):
        whose = you if you == ME and not re.search(r"\b(?:i|i've|my|we)\b", text[:m.start()], re.I) else me
        number = m["n"].lower()
        if whose == ME and (you == ME or re.search(r"\b(?:i|i'?ve|my|we|we'?ve|our)\b[^,.;]{0,14}$", text[:m.start()], re.I) or re.match(r"(?:my|our)\b", m[0].split(" ", 1)[-1], re.I)) and not re.search(r"\b(?:more|other|of the|one of)\b", m[0], re.I) and (you != ME or re.search(r"\b(?:you|your|u|ur)\b", text, re.I)):
            add("", "kids", "", ME, figure=int(number) if number.isdigit() else _NUMBERS[number])
    if ME in (me, you) and re.search(rf"\b(?:not (?:having|got|got any|had)|haven'?t got(?: any)?|don'?t have(?: any)?|without(?: any)?|never had|hasn'?t got(?: any)?)(?: any)? {_KIDS}\b|\bchildless\b", text, re.I) and (you == ME and not re.search(r"\b(?:i|we|i've|i'm)\b", text, re.I) or me == ME and re.search(r"\bi\b", text, re.I)):
        add("", "kids", "", ME, figure=0)
    mine = "you" if you == ME else "i"
    age = (r"\b(?:you(?:'re| are|r| must be|'ll be| will be| look| turn| turned|'re nearly)|aren'?t you|are you|happy|u r|ur)\b" if mine == "you" else r"\b(?:i(?:'m| am|'ll be| will be| turn| turned))\b") + r"(?: (?:about|nearly|only|just|really|what|like|over|still|already|around|a|going to be|gonna be|turning))* (?P<n>[1-9]\d)(?:th|st|nd|rd)?\b(?! ?(?:%|percent|minutes?|mins?|hours?|miles?|nm|feet|ft|knots|kts|stone|kg|quid|pounds?|seconds?|days?|weeks?|months?|points?|times|out|in the|years (?:in|into|late|older|younger|of)|messages|percent|/|:|\.\d))"
    if m := re.search(age, text, re.I):
        if not re.match(r"happy", m[0], re.I) or re.search(r"birthday|bday|for (?:next|this|to)|\dth", text, re.I):
            add("", "age", "", ME, figure=int(m["n"]))
    return found, theirs


_SENTENCE = re.compile(r"(?<=[.!?\n])\s+|\n+|\s+-\s+")


_POINTS = re.compile(rf"\b(?:she|he|her|him|hers|his|they|them|that|yours|ours|{_REL})\b|^\W*(?:who|married|single|how old|which one)\W*$", re.I)       # "what's 13 squared" isn't about Harry, whoever was mentioned last


def hear(text: str, before: Iterable[tuple[str, bool]] = ()) -> Heard:
    """What somebody has just said to him about his family, or seems to be asking. `before` is what the two of them just said, newest first."""
    text = _tidy(re.sub(r"(?m)^\s*>.*$", "", text))
    text = re.sub(r"^\W*(?:(?:hey|hi|oi|ok|so|right|alright)\W+)?(?:dave|captain dave|captain|skipper|cap)\b(?!'s)[\s,.!:-]*(?=\S)|,?\s+(?:dave|captain|skipper)(?=\W*$)", "", text, flags=re.I)
    text = re.sub(rf"^\W*(?:so|ah+|oh+|right|wait|hang on|ok(?:ay)?|er+m?|um+|is that)\b[\s,.:]+(?=(?:your|ur|yer) (?:{_ADJ})?{_REL}\W*$)", "", text, flags=re.I)          # "so your nephew" is "your nephew?"
    names, heard = mentioned(text), Heard(asks="?" in text)
    owners_only = all(re.match(rf"'s (?:{_ADJ})?{_REL}\b", text[m.end():], re.I) for m in re.finditer(rf"\b{_OURS}\b", text, re.I))             # "Harry's wife?" doesn't say who
    points = owners_only and (len(text.split()) <= 7 or bool(re.search(r"\b(?:she|he|her|him|hers|his|that|they)\b", text, re.I)))
    focus = on_about(text, before) if points else names[0] if len(names) == 1 else ""
    for sentence in _SENTENCE.split(text):
        claims, theirs = _claims(sentence, "~them", ME, focus)
        heard.claims += claims
        heard.theirs = heard.theirs or theirs
    heard.claims = list(dict.fromkeys(heard.claims))
    if points and focus and len(heard.claims) == 1 and not heard.claims[0].who and re.match(rf"\W*(?:your|ur|yer) (?!(?:\w+ )?(?:dog|cat|pet|puppy|kitten|hamster|goldfish|rabbit)\b)(?:{_ADJ})?{_REL}\b", text, re.I):          # "your flatmate sounds fun", straight after he'd mentioned Harry
        heard.claims = [replace(heard.claims[0], who=focus)]
    if heard.theirs and not heard.claims:                    # "my brother Harry"
        names, focus = [], ""
    heard.short = bool(points and focus and heard.claims)
    heard.names = list(dict.fromkeys([*([focus] if focus and (heard.claims or points and len(text.split()) <= 7 and _POINTS.search(text)) else []), *names, *(n for c in heard.claims for n in (c.who, c.whose) if n in FAMILY and n != ME)]))
    return heard


def slips(answer: str, asked: Heard | None = None, focus: str = "") -> list[Claim]:
    """What one of his own answers gets wrong about them. Questions, what-ifs and what other people think don't count, and neither does anybody else's family."""
    asked, text = asked or Heard(), _tidy(re.sub(r"\"[^\"]*\"|“[^”]*”", " ", answer))
    about = focus or (asked.names[0] if asked.names else "")
    wrong, right, sentences = [], [], [s for s in _SENTENCE.split(text) if s.strip()]
    for sentence in sentences:
        if names := mentioned(sentence):
            who, _ = _subject(sentence)
            about = who or about or names[0]
        if sentence.rstrip().endswith("?"):
            continue
        if unreal := _UNREAL.search(sentence):                      # "if she was my wife" isn't a claim, but "my wife thinks I land like a legend" is one, and a what-if after it doesn't change that
            sentence = sentence[:unreal.start()]
        claims, _ = _claims(sentence, ME, "~you", about)
        for claim in claims:
            if claim.tie in ("other", "friend") or claim.either:
                continue
            (wrong if true(claim) is False else right if true(claim) else []).append(claim)
    if both := re.search(rf"\b(?i:my) (?P<a>(?i:{_REL}))(?:'s| is|'re| are) (?:\w+ )?my (?P<b>(?i:{_REL}))\b", text):          # "my dad is my husband"
        a, b = _tie(both["a"].lower()), _tie(both["b"].lower())
        if a[0] != b[0] and "other" not in (a[0], b[0]):
            wrong = [Claim(HIM, *tie, ME) for tie in (a, b) if tie[0] != "couple"]
    if not wrong and asked.wrong:
        flat = re.sub(rf"^\W*(?:\w+\W+){{0,3}}?{_REL}\?\s*", "", text, flags=re.I)          # "Wife? Yeah, ..."
        yes = re.match(rf"\W*(?:(?:yeah|yes|yep|yup|aye|sure|course|of course|too right|correct|exactly|that'?s right)\W+)+(?:she|he|it|that|they|we|i)(?:'s| is| are|'re| am| was| do| have)\b(?! not\b|n't)|\W*(?:(?:yeah|yes|yep|aye)\W+)*your {_REL}\b", flat, re.I)
        if (yes or not right and _YES.search(flat)) and not _NO.search(flat[:yes.end() + 12] if yes else flat):         # "Yeah, she is. Harry's my husband, by the way" still said yes
            wrong = list(asked.wrong)
    if not wrong and asked.right and not asked.wrong and _NO.search(text) and not right and re.search(r"\b(?:isn'?t|not|ain'?t|never)\b", text, re.I):
        wrong = [replace(c, no=not c.no) for c in asked.right]
    return list(dict.fromkeys(wrong))


def let_stand(answer: str, asked: Heard) -> bool:
    """Whether they had it wrong and he said nothing about it either way."""
    if not asked.wrong:
        return False
    text = _tidy(answer)
    fixed = {WORD.get((tie_of(n, ME), SEX[n]), "") for n in asked.names if n in FAMILY and n != ME} | {"husband", "hubby", "three", str(DAVE.age), "dad", "kid", "kids"} if asked.wrong else set()
    return not (_NO.search(text) or re.search(r"\b(?:" + "|".join(sorted(f for f in fixed if f)) + r")\b", text, re.I) or re.search(r"\b(?:isn'?t|ain'?t|not|never|wrong|haven'?t)\b", text, re.I))


def mended(answer: str, asked: Heard | None = None) -> str:
    """One of his answers with whatever it gets wrong about them taken out, and what's really so in its place. For when a model has had two goes, so it's plain."""
    wrong = slips(answer, asked)
    if not wrong:
        return answer
    truth = plainly(Heard(claims=wrong))
    agreed = bool(asked and set(wrong) <= set(asked.wrong) and not slips(answer))            # "Yeah, she is. Always has been." is wrong all the way through
    kept = [] if agreed else [s for s in _SENTENCE.split(answer.strip()) if s.strip() and not slips(s, None, wrong[0].who if wrong[0].who in FAMILY else "")]
    return " ".join([truth, *kept])


def look_back(lines: list[tuple[str, bool]]) -> list[str]:
    """What's left of each line of a chat, oldest first, once anything he got wrong about his family is taken out. A small model believes whatever it said last."""
    left, before = [], []
    for text, his in lines:
        kept = text
        if his and (wrong := slips(text, hear(before[0][0], before[1:]) if before and not before[0][1] else None)):
            about = wrong[0].who if wrong[0].who in FAMILY else ""
            kept = "" if not slips(text, None, about) else " ".join(s for s in _SENTENCE.split(text.strip()) if s.strip() and not slips(s, None, about))
        left.append(kept)
        before.insert(0, (kept or text, his))
    return left


def false_about_him(text: str) -> bool:
    """Whether something from his memory, written in the third person, has his own story wrong: "Dave's wife", "Dave said that Chardonnay is his wife"."""
    text = _tidy(text)
    if not re.search(rf"\b{_OURS}\b", text, re.I):
        return False
    for sentence in _SENTENCE.split(text):
        about = ME if re.match(r"\W*(?:captain |dodgy )?dave\b", sentence, re.I) else ""         # "Lewis told Dave that his wife is ill" is about Lewis's
        claims, _ = _claims(sentence, "~them", "~you", about)
        named, _ = _claims(sentence, "~them", "~you", next(iter(mentioned(sentence)), ""))
        for claim in (*claims, *named):
            if true(claim) is False and claim.tie not in ("other", "friend") and (ME in (claim.who, claim.whose) or claim.who in FAMILY and claim.whose in FAMILY):
                return True
    return False
