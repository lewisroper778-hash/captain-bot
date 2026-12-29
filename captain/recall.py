"""Finding memories by what they mean, and noticing things worth remembering. All of it runs on the home server."""
from __future__ import annotations

import datetime as dt
import logging
import re
import time
from zoneinfo import ZoneInfo

from .index import EPISODE, EVENT, FACT, JOKE, OLD, PLAN, words
from .people import Memory

log = logging.getLogger(__name__)


UK = ZoneInfo("Europe/London")


def day_of(when: float) -> int:
    """Which UK day that was, as a number. Counting in lots of 24 hours goes wrong late at night, and twice a year when the clocks change."""
    return dt.datetime.fromtimestamp(when, UK).toordinal()


def ago(when: float, now: float | None = None) -> str:
    days = day_of(now or time.time()) - day_of(when)
    if days < 14:
        return "earlier today" if days < 1 else "yesterday" if days < 2 else f"{days} days ago"
    if days < 700:
        return f"{days / 7:.0f} weeks ago" if days < 60 else f"{days / 30.4:.0f} months ago"
    return f"about {days / 365.25:.0f} years ago"


def loosely(when: float, now: float | None = None) -> str:
    """How a mate would put it. Nobody says "nine days ago"."""
    days = day_of(now or time.time()) - day_of(when)
    for limit, words_ in ((1, "earlier today"), (2, "yesterday"), (6, "the other day"), (11, "last week"), (25, "a couple of weeks back"), (60, "a few weeks back"), (330, "a few months back"), (700, "last year")):
        if days < limit:
            return words_
    return f"about {days / 365.25:.0f} years ago"


def retell(memory: Memory, name: str, exact: bool = False) -> str:
    """One memory as something Dave was there for, with the name in it, because a small model loses track of who "they" is."""
    if memory.kind == PLAN:
        return coming(memory, name, exact)
    text, when = re.sub(r"\btheir\b", f"{name}'s", memory.text) if memory.kind not in (EPISODE, JOKE) else memory.text, loosely(memory.when)
    if text.startswith(name) or memory.kind in (EPISODE, JOKE) or RELATED.match(memory.text):
        whose = text
    else:                       # "graphics card is a 4070" needs a 's, and "flies the A320" doesn't
        whose = f"{name}'s {text}" if re.match(r"(?!is\b|has\b|was\b)(?:[\w-]+ ){1,3}(?:is|are|has)\b|computer\b|home\b|favou?rite\b", text) else f"{name} {text}"
    if memory.kind == EVENT:
        return f"{when} {whose}" + (f", because {memory.because}" if memory.because else "")
    if memory.kind == EPISODE:
        return f"{when}, {text}" + (f" (still to do: {memory.unfinished})" if memory.unfinished else f" (that's since been sorted: {memory.outcome})" if memory.outcome else "")
    if memory.kind == OLD:
        return f"{whose}: that's how it was before, and it changed {when}"
    return f"the running joke here is {text}" if memory.kind == JOKE else whose if memory.sure >= 0.65 else f"{whose} (you think, but you're not certain)"


def coming(memory: Memory, name: str, exact: bool = False) -> str:
    """'Sam is off to Tenerife on Friday' before it, and 'Sam was off to Tenerife last week' after."""
    from . import plans                                     # it uses this module too
    first, last = (dt.datetime.fromtimestamp(t, plans.UK).date() for t in (memory.when, memory.ends or memory.when))
    text = plans.past(memory.text) if (memory.ends or memory.when) < time.time() else memory.text
    whose = text if text.startswith("their ") else f"{name} {text}"
    return re.sub(r"\btheir\b", f"{name}'s" if whose is text else "their", whose, count=1) + " " + (plans.exactly if exact else plans.near)(first, last, rough=memory.rough)


def best_first(memories: list[Memory]) -> list[Memory]:
    """For a natter, a story makes a better callback than a plain fact, and better still if it isn't just what they've this minute said."""
    lead = [m for m in memories if m.kind != FACT and 0.3 <= m.meaning < 0.75] or [m for m in memories if m.kind != FACT and m.meaning >= 0.3]
    if not lead:
        return memories
    first = lead[0]
    same = [m.times for m in memories if m.kind == EVENT and m.meaning >= 0.6]
    first.times = max([first.times, *same])
    return [first, *(m for m in memories if m is not first)]


def describe(memory: Memory) -> str:
    """One memory in plain words, for the home model."""
    if memory.kind == OLD:
        return f"no longer true, it changed {ago(memory.when)}: {memory.text}"
    if memory.kind == EVENT:
        return f"{ago(memory.when)}: {memory.text}" + (f" (at least {memory.times} times before now, so it's a habit)" if memory.times > 2 else " (twice before now)" if memory.times > 1 else "")
    if memory.kind == EPISODE:
        return f"{ago(memory.when)} you all talked: {memory.text}" + (f". Left to do: {memory.unfinished}" if memory.unfinished else f". Since sorted: {memory.outcome}" if memory.outcome else "")
    if memory.kind == PLAN:
        return ("coming up: " if (memory.ends or memory.when) > time.time() else "") + f"{memory.text} ({dt.datetime.fromtimestamp(memory.when).strftime('%d %B %Y').lstrip('0')})"
    return f"the group's running joke: {memory.text}" if memory.kind == JOKE else memory.text


# ---------------------------------------------------------------- jokes or the truth?
JOKING = re.compile(r"\b(?:lo+l+|lma?o+|rofl|ha(?:ha)+|jk|j/k|just kidding|kidding|joking|only messing|messing with you|as if|yeah right|obviously not|not really|sarcasm)\b|/s\b|[😂🤣😜😝🙃😉]|;\)", re.I)
UNSURE = re.compile(r"^\W*(?:if|when|should|would|could|can|do|does|did|is|are|what|why|how|imagine|pretend|suppose|say|let'?s say|maybe|might|wish|i wish|i used to|used to|in the past|one day)\b|\?\s*$"
                    r"|\b(?:i'?d love to|i want to|i might|i wish|used to|don'?t|never|not)\b", re.I)


def joking(text: str) -> bool:
    return bool(JOKING.search(text))


# ---------------------------------------------------------------- plain statements, spotted without any AI
CRAFT = (r"(?:(?:the|a|an|my)\s+)?(?:(?:fenix|pmdg|fly\s?by\s?wire|fbw|inibuilds|ini|toliss|zibo|leonardo|aerosoft|just ?flight|headwind|captain ?sim|felis|hot ?start|a2a|carenado|black ?square)\s*)?"
         r"(?:a\s?-?3[0-8]\d(?:[\s-]?(?:neo|ceo|\d{3,4}|xlr|lr))?|a220|7[0-8]7(?:[\s-]?(?:max|ng|\d{1,3}(?:er|lr|f)?))?|md-?\d\d|crj[\s-]?\d*|e-?1[79][05]|atr[\s-]?\d*|dash\s?8|q400|bae\s?146|concorde|cessna(?:\s?\d+)?|c1[57]2|"
         r"piper\w*(?: \w+)?|pa-?\d\d|da-?\d\d|tbm(?:\s?\d+)?|king air|spitfire|f-?1[4568]|f-?35|h1[24]5|r[24]4)(?:\s?neo)?")
SIM = r"(?:msfs(?:\s?20(?:20|24))?|microsoft flight sim\w*(?:\s20(?:20|24))?|x-?plane(?:\s?1[12])?|p3d(?:v\d)?|prepar3d|fsx|dcs)"
KIT = r"(?:(?:nvidia |geforce |amd |radeon )*(?:rtx|gtx|rx)\s?\d{3,4}(?:\s?(?:ti|super|xtx|xt))*|(?:amd |intel )?(?:ryzen\s?\d(?:\s?\d{4}\w*)?|i[3579]-?\s?\d{4,5}\w*)|\d+\s?gb (?:of )?(?:ram|memory|ddr\d))"
STATEMENTS: tuple[tuple[re.Pattern[str], str, int], ...] = tuple((re.compile(pattern, re.I), fact, weight) for pattern, fact, weight in (
    (rf"\bi (?P<how>mainly |mostly |usually |only |now |also )?fly (?P<x>{CRAFT})(?: (?:now|these days|as well|too|most of the time))?", "{how}flies {x}", 4),
    (rf"\bi(?:'ve| have) (?:just )?(?:switched|moved|gone|swapped)(?: over)? (?:to|onto) (?P<x>{CRAFT})", "now flies {x}", 4),
    (rf"\bi(?:'ve| have)? (?:just )?(?:switched|moved|gone|swapped|upgraded)(?: over)? to (?P<x>{SIM})", "now uses {x}", 4),
    (rf"\bi (?P<how>mainly |mostly |now |also )?(?:use|run|play|fly on|fly in|am on) (?P<x>{SIM})", "{how}uses {x}", 4),
    (rf"\bi(?:'m| am) on (?P<x>{SIM})", "uses {x}", 4),
    (r"\bmy (?:home|local) (?:airport|base|field) is (?P<x>[\w' ]{3,30})", "home airport is {x}", 4),
    (r"\bi(?:'m| am) based (?:at|out of) (?P<x>[A-Z]{4})\b", "home airport is {x}", 4),
    (rf"\b(?:i(?:'ve| have) (?:just )?(?:got|bought|installed|upgraded to)|my (?:gpu|cpu|graphics card|processor|pc|rig|card) (?:is|has|runs)|i(?:'m| am) (?:running|using)) (?:an? |the )?(?:new )?(?P<x>{KIT})", "computer has {x}", 4),
    (r"\bmy (?:gpu|graphics card) is (?:an? |the )?(?P<x>\d{4}(?:\s?(?:ti|super|xtx|xt))*)\b", "graphics card is a {x}", 4),
    (r"\bmy name(?:'s| is) (?P<x>(?-i:[A-Z])[\w'-]{1,20})\b(?!\s+[a-z])", "goes by {x}", 5),
    (r"\b(?P<n>(?-i:[A-Z])[\w-]{2,20})(?:'s| is) my (?P<x>(?:little |big |older |younger |twin |best )?(?:brother|sister|cousin|mate|friend|flatmate|"
     r"housemate|boss|son|daughter|dad|mum|father|mother|uncle|aunt|nephew|niece|grandad|nan))\b", "{n} is their {x}", 4),
    (r"\b(?:just )?call me (?P<x>(?-i:[A-Z])[\w'-]{1,20})\b(?! (?:when|if|later|back|crazy|old|stupid|an?))", "likes to be called {x}", 5),
    (r"\bmy favou?rite (?P<k>aircraft|plane|airline|airport|game|food|drink|band|music|colou?r|film|football team|team) is (?P<x>(?!not\b)[\w' &-]{2,40})", "favourite {k} is {x}", 3),
    (r"\bi(?:'m| am) (?:learning|training for|studying for|working on|building) (?P<x>(?:my |the |a |an )?[\w' -]{4,60})", "is working on {x}", 3),
))


# Things that happened, kept with their date so that he can notice when they happen again.
_DID = {"done": "did", "flown": "flew", "broken": "broke", "come": "came", "been": "went", "driven": "drove", "written": "wrote", "eaten": "ate", "gone": "went", "beaten": "beat"}
_VERBS_PAST = (r"finished|completed|done|flown|flew|landed|diverted|bought|sold|ordered|passed|failed|crashed|broken|broke|built|fitted|installed|fixed|won|lost|beat|beaten|moved|started|driven|drove|"
               r"cooked|burnt|tried|reinstalled|updated|rolled back|cleared|reset|restarted|replaced|switched|disabled|smashed|greased|butchered|binned|upgraded|painted|written|wrote|eaten|ate|played|watched|finally got|been to|been on|gone to|had|got back from|come back from|worked")
EVENTS = (re.compile(rf"\bi(?:'ve| have)? (?:just |finally |only just |literally |somehow |actually )+(?P<verb>{_VERBS_PAST}) (?P<rest>[^.!?,;\n]{{3,90}})", re.I),
          re.compile(rf"\b(?:i|we) (?P<verb>{_VERBS_PAST}) (?P<rest>[^.!?,;\n]{{3,80}}?\b(?:today|yesterday|last night|tonight|this morning|this week|at the weekend|last week|earlier))\b", re.I))


TRIED = re.compile(r"(?:tried|reinstalled|updated|rolled back|cleared|reset|restarted|replaced|switched|disabled|changed|deleted) ", re.I)
_TRIED = re.compile(r"\bi(?:'ve| have) (?:already |also |even |now )*(?P<verb>tried|reinstalled|updated|rolled back|cleared|reset|restarted|replaced|disabled|changed|deleted) (?P<rest>[^.!?;\n]{3,90})", re.I)


def because(text: str) -> str:
    """The reason somebody gave, in their own words."""
    match = re.search(r"\b(?:because|cos|cause|'cause|thanks to|due to)\b (?:of )?(?P<why>[^.!?\n]{4,80})", text, re.I)
    return in_third_person(match["why"]).strip(" ,") if match and not joking(text) else ""


LASTING = tuple((re.compile(pattern, re.I), days) for pattern, days in (
    (r"\b(?:today|tonight|this (?:morning|afternoon|evening))\b", 1), (r"\b(?:this week|for the week|until (?:the weekend|friday|saturday|sunday|monday))\b", 7), (r"\b(?:this month|for a (?:few|couple of) weeks|for a month)\b", 30),
    (r"\b(?:at the moment|for now|temporarily|just for a bit|on holiday|borrowing|borrowed|while (?:mine|my))\b", 30)))


def temporary(text: str) -> float | None:
    """How many days something will be true for, when somebody says it isn't for good."""
    return next((days for pattern, days in LASTING if pattern.search(text)), None)


def happened(text: str) -> list[str]:
    """'I've just finished another five days of flying' -> 'finished another five days of flying'."""
    if joking(text) or len(text) > 600:
        return []
    found = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+|;|,? but ", text):
        if UNSURE.search(sentence) or re.search(r"\bnot\b|n't\b", sentence, re.I):
            continue
        match = next((m for m in (pattern.search(sentence) for pattern in (*EVENTS, _TRIED)) if m), None)
        if match:
            verb = match["verb"].lower().removeprefix("finally ")
            rest = re.split(r"\s+(?:so|because|cos|which|and (?:i|now|it|the|my))\b", match["rest"], maxsplit=1, flags=re.I)[0]
            rest = re.sub(r"\s*\b(?:today|yesterday|last night|tonight|this morning|this week|at the weekend|last week|earlier|mate|dave)\W*$", "", rest, flags=re.I)
            verb = "went" if verb.startswith("been ") else _DID.get(verb, verb)
            if len(rest) > 2:
                rest = ("to " if verb == "went" and match["verb"].lower() == "been to" else "on " if match["verb"].lower() == "been on" else "") + rest
                found.append(in_third_person(f"{verb} {rest}"))
    return found[:2]


# Moaning about the same thing again. Kept like anything else that happens, so that the fourth time counts as the fourth time.
_GRIPE = (re.compile(r"\b(?:sick (?:and tired )?of|fed up (?:of|with)|had (?:it|enough) (?:of|with)|can'?t stand|bloody hate|fucking hate|really hate) (?P<x>[^.!?,;\n]{2,40})", re.I),
          re.compile(r"(?P<x>[^.!?,;\n]{2,40}?)(?: is| are|'s|'re) (?:still |just |actually |really |now )*(?:doing my (?:head|nut) in|driving me (?:mad|mental|nuts|insane|up the wall|round the bend)|pissing me off|winding me up|"
                     r"(?:(?:an? |so |such |absolute(?:ly)? |utter(?:ly)? |complete(?:ly)? |total(?:ly)? |fucking |bloody )*(?:joke|nightmare|pain in the arse|piece of shit|shambles|shit|shite|rubbish|crap|wank|useless|garbage|broken again|down again|playing up)))\b", re.I),
          re.compile(r"(?P<x>[^.!?,;\n]{2,40}?)(?: has|'s| have)? (?:just )?(?:crashed|frozen|froze|died|failed|broken|broke|stuttered|disconnected) (?:on me )?again\b", re.I))
_NOT_A_THING = re.compile(r"^(?:it|this|that|they|he|she|you|i|we|him|her|them|these|those|dave|harry|which|what|who|there|here)(?:'\w+)?\W*$|^(?:life|every\w+|people|one|thing|stuff|game|lot|idiot|man|woman|lad|guy|bloke)s?\W*$|"
                          r"^(?:(?:my|the|our|this|that|his|her) )?(?:\w+ )?(?:mum|dad|nan|gran|grandad|wife|husband|girlfriend|boyfriend|partner|brother|sister|son|daughter|kid|boss|manager|mate|friend|ex|neighbour|teacher|colleague)s?\b", re.I)


def moaning_about(text: str, people=()) -> str:
    """'this bloody printer is doing my head in' -> 'was moaning about the printer'. Never about a person: that's not his to keep, let alone repeat."""
    if joking(text) or "?" in text or len(text) > 400:
        return ""
    for pattern in _GRIPE:
        if match := pattern.search(text):
            what = re.sub(r"^\W*(?:(?:dave|mate|honestly|seriously|ugh+|and|but|so|god|ffs|for fuck'?s sake|i swear|right|the|this|that|my|these|those|bloody|fucking|stupid|poxy|sodding|flipping|goddamn|absolute(?:ly)?|whole|entire)\b[\s,]*)+", "", match["x"], flags=re.I)
            what = re.split(r"\b(?:because|cos|when|and|that|which|while|always|keeps?)\b", what, maxsplit=1, flags=re.I)[0].strip(" ,.!'")
            if not 1 <= len(what.split()) <= 4 or _NOT_A_THING.match(match["x"].strip()) or _NOT_A_THING.match(what) or any(re.search(rf"\b{re.escape(name.split(' ')[0])}\b", what, re.I) for name in people if name):
                continue
            whose = re.search(r"\b(the|this|that|my|these|those)\b(?!.*\b(?:the|this|that|my|these|those)\b)", match["x"][:len(match["x"]) - len(what)], re.I)
            return f"was moaning about {'their ' if whose and whose[1].lower() == 'my' else 'the ' if whose and what[:1].islower() else ''}{what}"
    return ""


WHEN_IS = re.compile(r"\b(?:when(?:'?s| is| are|'?re| am| do| does)|what (?:day|date)(?:'?s| is)?|how (?:long|many days) (?:till|until|to|before))\b", re.I)
ENOUGH = re.compile(r"\b(?:change the record|give (?:it|that) a rest|(?:heard|had) (?:that|it) (?:one |joke )?(?:already|before|a (?:hundred|thousand|million) times)|(?:you(?:'ve)?|you have) (?:already )?(?:said|told us|told me|used|done) (?:that|it)(?: one| joke)?(?: already| before| yesterday)?\W*$|"
                    r"(?:that|the) joke'?s? (?:is |getting |got )*(?:old|dead|tired|worn out|done)|(?:that|this|it)(?:'s| is) getting old|old joke\W*$|not (?:this|that) (?:one |joke |story )?again|stop (?:going on|banging on|harping on) about|let it go|(?:stop|quit) (?:bringing (?:that|it) up|mentioning (?:that|it)))\b", re.I)


MOODS = tuple((re.compile(pattern, re.I), note) for pattern, note in (
    (r"\b(?:knackered|shattered|exhausted|so tired|bloody tired|wiped out|no sleep|(?:can'?t|couldn'?t) sleep|long (?:day|week|shift)|night shift|\w+ (?:days|nights|shifts) (?:of (?:work|flying|driving|shifts|it)|on the (?:trot|bounce)|in a row|straight))\b",
     "They sound worn out. Take the mick gently if you like, then look after them in a few words."),
    (r"\b(?:fed up|pissed off|fuming|raging|doing my head in|had enough|stressed|sick of|wound up)\b", "They're fed up. Take their side first, then a joke if it'll help."),
    (r"\b(?:chuffed|buzzing|nailed it|smashed it|over the moon|made up|passed my|got the job|promoted|finally (?:did|got|won|finished|passed))\b", "They're pleased. Be properly pleased for them before any cheek."),
    (r"\b(?:nervous|bricking it|worried|dreading|scared)\b", "They're nervous. Be reassuring, and keep any joke small."),
    (r"\b(?:bored|nothing to do)\b", "They're bored, so give them something to bite on.")))


def mood(text: str) -> str:
    return next((note for pattern, note in MOODS if pattern.search(text)), "")


# Claims to share a past with somebody. Fine when it's in his memory or the chat, and made up otherwise.
CLAIMS = re.compile(r"\b(?:(?:what|like|as) we(?:'ve)? (?:said|agreed|discussed|talked about|always say|learn(?:ed|t)|did|tried)|we\b.{0,25} (?:last|that) time|the plan we (?:made|had|agreed)|(?:we|you and me)(?:'ve| have)? (?:talked|spoken|chatted) about (?:this|it)|(?:stick|go) (?:with|to) (?:our|the) plan|last time (?:you|we|u)|remember (?:when|how|that time|the time|last)|you (?:told|said to) me|you (?:said|mentioned) (?:the other|last|before|once)|"
                    r"(?:like|just like|since) (?:when|that time) (?:you|we)|the other (?:day|week|night),? (?:you|we)|(?:you|we)(?:'ve| have)? (?:did|said|had|got|were|flew|crashed|lost) .{0,40}\b(?:last (?:week|month|year|time|night)|the other (?:day|week|night))|"
                    r"you always (?:say|do|tell)|third time (?:this|you)|as you always|"
                    # Things the home model has really come out with, to people it had never spoken to.
                    r"(?<!if )(?<!wish )(?:we|you and me|me and you|(?:the )?two of us) (?:(?:both|all|once|nearly|almost|only|even|really|just) )*(?:used to|had|did|went|were|flew|spent|survived|tried|ended up|got (?:lost|stuck|chucked|thrown|stranded|drunk|kicked)|met|shared|landed|crashed)\b(?!n'?t| (?:a|the) (?:chance|choice|deal)\b| (?:all|from|both) )|"
                    r"you used to|back (?:then|in the day),? (?:when )?(?:we|you)|those days (?:when )?(?:we|you)|that night (?:we|you|in|at)|i (?:still |can still |do |distinctly )?remember (?:you|your|that|when|us|the)|(?:i'll|i will|i'?ve|i have|never|don'?t think i'?ve) (?:never |not )?(?:forget|forgotten|forgot) (?:you|your|that|the (?:day|night|time|look)|when|us)\b|"
                    r"i(?:'ve| have)? (?:still )?(?:saw|seen|got) (?:the|your) (?:receipts?|photos?|pictures?|evidence|video|footage|messages?|search history)|i(?:'ve seen| saw) you\b|(?:you'?ve |you |you'?re )?still (?:got|have|using|wearing|driving) that|you (?:promised|owe me|still owe)|after what (?:you did|happened)|like (?:you did )?last time|"
                    r"you told (?:harry|me|us|him|her|them)|we (?:said|agreed|talked|discussed|spoke))\b", re.I)
_HEARD = re.compile(r"\b(?:i|we)(?:'d| had)? (?:already )?heard about (?:your|you|that|it|this)\b", re.I)            # they've only just said it


_HOME = re.compile(r"\b(?:harry|chardonnay|kevin|mcnugget|barry|biscuit|the kids|my husband|at home)\b", re.I)


def invented(sentence: str, known: str) -> bool:
    """Claims a past with somebody, about something that's nowhere in what he had in front of him. "We had to move out" is his own life when Harry's in the same sentence, and he can say what he likes about that."""
    sentence = sentence.replace("\u2019", "'")
    claim = CLAIMS.search(sentence)
    if claim and _HOME.search(sentence) and not re.search(r"\byou(?:'ve|'re)?\b", sentence, re.I):
        return False
    return bool(_HEARD.search(sentence)) or bool(claim) and not words(CLAIMS.sub(" ", sentence)) & words(known)


def without_inventions(reply: str, known: str) -> str:
    """The reply minus any sentence that claims a shared past he has no record of. `known` is what he had in front of him. It can come back empty."""
    kept = [part for part in re.split(r"(?<=[.!?])(\s+)", reply) if not invented(part, known)]
    return re.sub(r"[ \t]{2,}", " ", "".join(kept)).strip()


NOT_NAMES = {"this", "that", "he", "she", "it", "who", "what", "dave", "harry", "here", "there", "which", "flying", "aviation", "airbus", "boeing", "one", "today"}
RELATED = re.compile(r"^(?P<name>\w[\w-]+) is their (?P<how>.+)$")


def spot(text: str) -> list[tuple[str, int]]:
    """(fact, weight) for clear first-person statements. Fussy on purpose: missing one is fine, inventing one isn't."""
    if joking(text) or len(text) > 600:
        return []
    found = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+|;|,? but ", text):
        if UNSURE.search(sentence):
            continue
        for pattern, template, weight in STATEMENTS:
            match = pattern.search(sentence)
            if match:
                parts = {k: re.sub(r"\s+", " ", v or "").strip(" .,!") for k, v in match.groupdict().items()}
                if template.endswith("{x}") and "how" in parts and parts["how"]:
                    parts["how"] += " "
                x = re.split(r"\b(?:and|because|so|since|which|at the moment|right now)\b", parts["x"])[0].strip()
                x = re.sub(r"^my\s+", "", x)
                if parts.get("n", "").lower() in NOT_NAMES:
                    continue
                if len(x) >= 2:
                    also = " as well" if re.search(r"\b(?:as well|too)\b", sentence, re.I) and "also" not in parts.get("how", "") else ""
                    found.append((template.format(**{**parts, "x": x}).replace("  ", " ") + also, weight))
    return found


_VERBS = {"have": "has", "'ve": "has", "'ve got": "has", "have got": "has", "am": "is", "'m": "is", "do": "does", "go": "goes", "was": "was", "can't": "can't", "can": "can", "don't": "doesn't",
          "didn't": "didn't", "will": "will", "'ll": "will", "won't": "won't", "need": "needs", "used": "used"}


def in_third_person(text: str) -> str:
    """'I hate NDB approaches' -> 'hates NDB approaches', so that a memory reads properly later."""
    text = text.strip(" .!")
    match = re.match(r"i(?P<verb>'ve got|'ve|'m|'ll| have got| \w+(?:'t)?)\b\s*(?P<rest>.*)", text, re.I | re.S)
    if match:
        verb = match["verb"].strip().lower()
        if verb not in _VERBS:
            verb = verb[:-1] + "ies" if re.search(r"[^aeiou]y$", verb) else verb + "es" if re.search(r"(?:s|sh|ch|x|z)$", verb) else verb if verb.endswith("ed") else verb + "s"
        text = f"{_VERBS.get(verb, verb)} {match['rest']}"
    for mine, theirs in ((r"\bmy\b", "their"), (r"\bmyself\b", "themselves"), (r"\bme\b", "them"), (r"\bmine\b", "theirs"), (r"\bi'm\b", "they're"), (r"\bi've\b", "they've"), (r"\bi\b", "they")):
        text = re.sub(mine, theirs, text, flags=re.I)
    return text


REMEMBER = re.compile(r"\W*(?:please |can you |could you |will you )*(?:remember|don'?t forget|make a note|note|bear in mind|keep in mind)(?: (?:that|this|for me|about me))*\s*[:,-]?\s+(?P<what>(?!when\b|what\b|who\b|where\b|how\b|why\b|the time\b|to\b).{4,200})", re.I | re.S)
FORGET = re.compile(r"\W*(?:please |can you |could you )*(?:forget|stop remembering|delete what you know|(?:wipe|clear|delete|erase)(?= (?:my|your|all|every)))(?: (?:that|about|what i (?:said|told you)(?: about)?|the (?:bit|thing|fact) (?:about|that)))*\s+(?P<what>.{2,150})", re.I | re.S)
EVERYTHING = re.compile(r"(?:(?:my|your|all (?:of )?(?:my|your)) memor(?:y|ies)(?: (?:of|about) me)?|everything|all of it|it all|me|all about me|everything (?:about me|you know(?: about me)?|i(?:'ve)? (?:said|told you)))\W*(?:please)?\W*", re.I)


def grounded(fact: str, said: str) -> bool:
    """Whether this person really said it: most of the fact's own words have to be among theirs."""
    need = words(re.sub(r"\b(?:flies|uses|likes|loves|hates|prefers|plays|works?|wants|now|main|mainly|mostly|usually|often|enjoys|is|thinks|working on|currently)\b", " ", fact))
    return bool(need) and len(need & words(said)) >= 0.7 * len(need)


# ---------------------------------------------------------------- what people ask of him
TIMELINE = re.compile(r"\b(?:timeline|in order|from the (?:start|beginning)|history of (?:my|our)|how (?:did|has|have) (?:my|our) .{2,40}\b(?:go|gone|going|come along|coming along)|what (?:happened|have i done) (?:with|to|on) (?:my|our|the))\b", re.I)
SURE = re.compile(r"\b(?:i'?m sure|i mean it|definitely|yes really|do it)\b", re.I)
PAST = re.compile(r"\b(?:used to|before|back (?:in|when)|years? ago|old|previous|originally|last year|first)\b", re.I)
_MINE = (r"\b(?:what|which) (?:[\w-]+ ){0,2}(?:do|did|have) i (?:\w+ )?(?:fly|use|like|hate|love|prefer|drive|play|support|collect|own|got)\b(?! (?:if|when|to|for|with|in case|on (?:approach|final|the)|at)\b)|\bwhere (?:did|do) i (?:say|work|live)\b|\bwhat am i (?:scared|afraid|frightened|allergic|learning|into)\b|"
         r"\bwho(?:'?s| is) my\b|\bwhat(?:'?s| is| are) (?:my|our) [\w' -]{2,30}?(?: called| names?)\b|")
ASKS_MINE = re.compile(r"\bwhat(?:'?s| is) my (?!problem|point|excuse|chance|best|next|move|options?)[\w-]+(?: \w+)?\W*$", re.I)          # unless it's technical, like "what's my ILS frequency"
ASKS_MEMORY = re.compile(_MINE +
    r"\b(?:did|have|had) i (?:just |already |ever )?(?:say|said|tell|told|mention\w*)\b|\b(?:did|have|do) you (?:save|saved|remember|note|noted|keep|kept|store|stored|write down|written down|make a note)\b|\bwhat (?:was|were) my\b.{2,40}\bcalled\b|\bwhat (?:was|is) my \w+(?: \w+)? (?:called|named)\b|"
    r"\bdo you (?:still )?remember\b|^\W*remember\b[^?]*\?\W*$|\bwhat happened (?:last time|before)\b|\bremember (?:when|what|that time|the (?:time|other))\b|\bwhat (?:do|did) i (?:usually |mainly |normally )?(?:fly|use|like|prefer|call|drive|play|run|have|want)\W*(?:again|now|usually|these days|mate|dave)?\W*$|\bwhat did i (?:say|tell|call|do with)\b|\bwhere did i (?:put|leave)\b|"
    r"\bwhat(?:'s| is| was) my (?:favou?rite|home|main|sim|aircraft|plane|pc|gpu|cpu|graphics|name|setup|rig|usual)\b|\bwhat did (?:we|you) (?:say|talk|decide|tell|agree|suggest|recommend)\b|"
    r"\bwhat (?:plane|aircraft|sim|simulator|pc|gpu|cpu|graphics card|yoke|stick|kit|setup|airline) (?:do|did|have) i (?:\w+ )?(?:fly|use|run|have|own|got|like|play)\W*(?:again|now|usually|these days|mate|dave)?\W*$|\bwhen did i last\b|"
    r"\bwhen(?:'?s| is) (?:my|our)\b|\bwhen (?:am|are) (?:i|we)\b|\bwhat(?:'ve| have) (?:i|we) got (?:on|coming up|planned)\b|\bwhat am i (?:doing|up to) (?:on|this|next|tomorrow|at)\b|\blast time (?:we|i|you)\b|\bdid i (?:tell|say|mention)\b|\bwhere (?:did|had) we (?:get to|leave|left|got)\b|\bwhat (?:were|was) (?:we|i) (?:talking|working|saying|doing|on)\b", re.I)
ALL_ABOUT_ME = re.compile(r"\W*(?:so )?(?:who am i|(?:(?:tell me )?what (?:do|can) you (?:know|remember)|what have you (?:got|remembered|saved)|what'?s in your memory|tell me (?:everything|what) you(?: know|'ve got| have)|what have you (?:stored|written down|noted)|what info(?:rmation)? (?:do you have|have you got)|(?:list|show|read out|give me|tell me) (?:me )?(?:everything|all|what) (?:that )?you(?:'ve| have)? (?:know|remember|got|have|saved|stored)|do you (?:know|remember) (?:anything|much|everything)|(?:list|show|read out|give me) (?:me )?(?:everything|all) you know) (?:saved |stored )?(?:about|on) me|(?:list|show|read out|tell|give)(?: me)? (?:all )?my (?:saved |stored )?(?:memories|facts|profile|memory|data|info(?:rmation)?)|what(?:'s| is) (?:in )?my (?:profile|memory|memories|file)(?: say)?)\W*(?:then|mate)?\W*", re.I)
STOP_BANTER = re.compile(r"\b(?:stop (?:joking|taking the (?:piss|mick)|with the (?:jokes|banter)|being (?:funny|a dick)|swearing at me|the (?:jokes|banter))|not in the mood|"
                         r"(?:be|get) serious|(?:no|enough) (?:more )?(?:jokes|banter)|that (?:was|went) too far|leave it out,? (?:dave|mate)|don'?t (?:joke|take the (?:piss|mick)))\b", re.I)
START_BANTER = re.compile(r"\b(?:you can (?:joke|take the (?:piss|mick)|be funny|banter)|(?:banter|jokes)(?:'s| is| are)? (?:fine|ok|okay|back on|allowed)|(?:bring back|start) the (?:banter|jokes)|be yourself again)\b", re.I)
SHORT = re.compile(r"\b(?:keep (?:it|your answers?|answers|replies) short|(?:i (?:like|prefer|want) )?(?:short|shorter|brief) (?:answers|replies)|be (?:brief|concise) with me)\b.*\b(?:always|from now on|with me|please|for me|in future|answers|replies|short)\b", re.I)
LONG = re.compile(r"\b(?:i (?:like|prefer|want) (?:long|longer|detailed|full|in-depth) (?:answers|replies|explanations)|give me (?:more detail|the full detail) (?:from now on|always|in future))\b", re.I)
CLEAN = re.compile(r"\b(?:don'?t|stop|please don'?t|no) swear(?:ing)?(?: (?:at|around|with|to) me)?\b|\bkeep it clean (?:with|for|around) me\b", re.I)
SWEARY = re.compile(r"\b(?:you can swear|swearing(?:'s| is) (?:fine|ok|okay))\b", re.I)


def manners_in(text: str) -> tuple[dict, str] | None:
    """(what to change, what he says) when someone tells him how to talk to them."""
    if len(text.split()) > 20:
        return None
    for pattern, changes, says in (
            (START_BANTER, {"banter": True}, "Oh thank God. Normal service resumes."), (STOP_BANTER, {"banter": False}, "Fair enough, sorry. I'll knock it off. Just say \"you can joke\" when you want it back."),
            (SWEARY, {"clean": False}, "Bloody lovely."), (CLEAN, {"clean": True}, "No problem, I'll keep it clean with you."),
            (SHORT, {"length": "short"}, "Short it is."), (LONG, {"length": "long"}, "Right, you'll get the full version from now on.")):
        if pattern.search(text):
            return changes, says
    return None
