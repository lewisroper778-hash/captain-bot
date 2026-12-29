"""Decides who answers: the program itself, Gemma at home, or the online model.

Home is the default. A message only goes online when something in it earns that, and the reason is kept so that it can be checked afterwards. This used to be the other way round:
every question went online unless it matched a short list of matey ones, so "what does gaslighting mean?" spent part of a small daily allowance.

What earns it was decided by trying the real gemma4:e2b-it-qat. It got about 25 of 30 everyday facts and definitions right, but only 7 of 18 basic aviation ones, and was sure of itself when wrong.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import human, learned, thinking
from .learned import plainer
from .tools import LINK, airports_mentioned

HOME, ONLINE = "home", "online"

# Aircraft, sims and flying: the things he's meant to be right about.
AVIATION = re.compile(
    r"\b(?:aero(?:plane|dynamic|batic|drome)\w*|aviat\w*|auto(?:pilot|land|throttle|brake|thrust)|altimeters?|ailerons?|ils|apu|atc|atis|aoa|air(?:bus|craft|plane|speed|field|liner|frame|worth\w*|space)s?|planes?|pilots?|co-?pilot|cockpit|flight ?deck|"
    r"take\s?-?offs?|runways?|taxiways?|glide\s?(?:slope|path)|localiser|papi|slats?|pitot|side\s?stick|"
    r"ecam|eicas|mcdu|fmg?c|fms|rnav|rnp|rvsm|vor|ndb|dme|adirs|tcas|gpws|fadec|etops|squawk\w*|transponder|v1|vref|vnav|lnav|qnh|qfe|metars?|tafs?|cavok|notams?|vatsim|ivao|gsx|simbrief|navigraph|fsuipc|simconnect|msfs|"
    r"x-?plane|p3d|fenix|pmdg|fly\s?by\s?wire|fbw|inibuilds|toliss|boeing|cessna|a3[1-8]\d|7[0-8]7|b?73[6-9]|77w|a2[01]n|nautical miles?|ground (?:effect|speed)|critical engine|memory items?|top of (?:descent|climb)|qrh|stall speed|control surfaces?|yaw|wingtips?|sea level pressure|isa|tropopause|icao|iata|nato (?:word|alphabet)|phonetic alphabet|wilco|microburst|concorde|"
    r"distress frequency|\d+ ?(?:kts?|knots|nm)|fl ?\d{2,3})\b", re.I)
# Words that mean something else to everybody else. It takes two of them.
MAYBE = re.compile(r"\b(?:fl(?:y|ies|ew|ying|ights?|aps?|are)|airports?|airlines?|jets?|engines?|landings?|land(?:ed)?|approach(?:es)?|hydraulics?|spoilers?|rudder|elevators?|stall(?:s|ed|ing)?|thrust|packs?|bleed|yoke|wings?|cruise|descent|climb(?:ing)?|"
                   r"knots?|crosswind|headwind|tailwind|turbulence|altitude|gear|irs?|v2|vr|captain|crew|cabin)\b", re.I)
COMPUTERS = re.compile(r"\b(?:pc|computers?|laptop|server|truenas|nas|docker|container\w*|driver\w*|gpu|cpu|processor|graphics card|ram|bios|windows|linux|mac(?:os)?|python|javascript|code|script|software|program|app|network|router|dns|port|database|sql|sim|simulator|"
                       r"stutter\w*|fps|ollama|discord bot|yaml|json|api)\b", re.I)
SYSTEM = re.compile(r"\b(?:packs?|bleed|apu|hydraulics?|engines?|ecam|eicas|mcdu|fmg?c|irs?|adirs|autopilot|autothrottle|flaps?|slats?|gear|elac|sec|fac|vnav|lnav|ils|generator|fuel pumps?|transponder|gsx|navigraph|simconnect|fsuipc|wasm)\b", re.I)
TROUBLE = re.compile(r"\b(?:fault|fail\w*|error|broken?|broke|crash\w*|problem|issue|fix|won'?t|doesn'?t|isn'?t|can'?t|not working|(?:didn'?t|hasn'?t|never) (?:work|help|do anything)\w*|stuck|keeps?|freez\w*|stutter\w*|install\w*|updat\w*|setting\w*|black screen|lag\w*|dropp?(?:ed|ing) out)\b", re.I)
MESSAGE = re.compile(r"(?i:\b0x[0-9a-f]{4,}\b|\b(?:error|exit) (?:code )?\d+|\b(?:it|screen|ecam|display|log|sim|message) (?:says?|shows?|reads?|gives? me)\b|\btraceback\b|\bexception\b)|\b(?!(?:RTX|GTX|AMD|MSI|ASUS|PMDG|MSFS|USB|SSD|CPU|GPU|LOL|OMG|FFS|WTF)\b)[A-Z]{3,}(?: [A-Z0-9]{2,}){1,4}\b")
# A report, not a moan: "error on my server", but not "crashed again".
FAULT = re.compile(r"\b(?:fault\w*|fail(?:s|ed|ing|ure)?|errors?|broken?|broke|crash\w*|problems?|won'?t|doesn'?t|isn'?t working|can'?t|not working|(?:didn'?t|hasn'?t|never) (?:work|help|do anything)\w*|stuck|freez\w*|stutter\w*|black screen|lag(?:s|ging|gy)?|dropp?(?:ed|ing) out|fix(?:ed|ing)?|(?:reboot|restart|shut|turn|switch)(?:s|ed|ting|ing)? (?:itself|off|down)|hangs?|hanging)\b", re.I)
REPORT = re.compile(r"\b(?:error|fault|failed|failure|not working|won'?t (?:start|load|connect|open|work|align|run|boot))\b", re.I)
HELP = re.compile(r"\b(?:help|any ideas?|what do i do|how do i (?:fix|sort|stop|get)|sort (?:it|this)|fix (?:it|this|my))\b", re.I)

_LEAD = r"\W*(?:(?:so|and|but|or|mate|ok|okay|right|hey|well|also|wait|please|just|btw|er|erm|um|quick question|question|random question(?: for you)?|quick one|hang on|dave|captain|skipper|babe|lad|bro|then|seriously|sincerely|honestly)\W+){0,3}"
ASKS = re.compile(_LEAD + r"(?:what|whats|why|how|hows|when|whens|where|wheres|who|whos|which|can|could|does|do|did|is|are|am|was|were|should|shall|would|will|has|have|isn'?t|aren'?t|ain'?t|tell (?:me|us)|give (?:me|us)|show (?:me|us)|find|check|look up|compare|list|"
                           r"write|help|define|explain|describe|name|convert|calculate|work out|translate|remind)\b", re.I)
NOT_REALLY = re.compile(r"\W*(?:what a|how (?:lovely|nice|rude|dare)|what the (?:fuck|hell|actual)|why (?:me|god)|tell me about it|who cares|is it bollocks)\b(?!.*\bmean)", re.I)

# Him, his family, his opinions, and questions for a mate.
HIMSELF = re.compile(r"\b(?:are|were|do|did|have|had|can|could|would|will|is|was|does|has|ain'?t|aren'?t|don'?t|won'?t) (?:you|u|ya|dave|harry)\b|\byou(?:'re|'ve|'d| (?:are|ever|still|really|always|never|feel|think|like|got|gonna))\b|\b(?:yourself|(?:about|is|does|has|was) dave|dave's|harry|harry's|chardonnay|mcnugget|barry biscuit)\b|"
                     r"\b(?:what|where|who|how|when|why)(?:'s| is| are|s|'re| was| were| old is| big is| good is| did)? (?:you|your|ur)\b|\byour (?:own|name|age|job|house|home|life|mum|dad|family|wedding|birthday|chain|accent|mates?|opinion|thoughts|answers?|memory|brain|voice|car|dream)\b", re.I)
MATEY = re.compile(r"\b(?:harry|your (?:husband|kids?|day|night|weekend|evening|hair|tea|dinner|fave?|favou?rite\w*)|chardonnay|mcnugget|barry biscuit)\b|"
                   r"\b(?:do you (?:think|reckon|fancy|like|want|ever|prefer|love|hate|miss|sleep|eat|drink|dream)|d'?you|you reckon|fancy (?:a|some|going)|guess (?:what|who)|what do you (?:think|reckon)|would you|have you (?:ever|been|had|got|seen))\b|"
                   r"\b(?:am i|are we|how come i|why (?:am|do) i (?:always|so|such))\b|\b(?:how(?:'s| is| are| r)?\s+(?:you|u|ya|it|things|life|tricks)\b|you\s+(?:ok|okay|alright|good|there|awake|up|busy|coming|about|around|free|(?:on|in|playing|joining|flying)(?= (?:later|tonight|today|tomorrow|this|at the weekend|or|with|for|yet|now)\b|\W*$))|(?:what'?s|wots)\s+(?:up|new|happening|occurring)|"
                   r"what\s+(?:are\s+|have\s+)?(?:you|u)\s+(?:up\s+to|doing|been|wearing|having)|(?:tell|give) (?:me|us) a (?:joke|story|laugh)|sing (?:me|us)|entertain (?:me|us)|miss(?:ed)?\s+me|love\s+(?:you|me)|who'?s\s+(?:the\s+)?(?:best|favou?rite))\b", re.I)
ADVICE = re.compile(r"\b(?:should|shall) (?:i|we)\b", re.I)
TASTE = re.compile(r"\b(?:favou?rite|prefer|overrated|underrated|any good|cool(?:est)?|ugl(?:y|iest)|prett(?:y|iest)|sex(?:y|iest)|best[- ]looking|gorgeous|better looking)\b|^(?!\W*(?:what|which|is|are|does|do|how|when|where|why|who)\b)\W*(?:[\w-]+ ){1,3}or (?:the |a )?[\w-]+(?: [\w-]+)?\W*$", re.I)
OPINION = re.compile(r"\b(?:favou?rite|prefer|overrated|underrated|any good|worth (?:it|a)|coolest|ugliest|prettiest|sexiest|best[- ]looking|better|best|worst|nicer)\b|\bor\b[^?]{1,25}\?*\s*$", re.I)
STATED = re.compile(r"(?:.*\b(?:better than|worse than|the best|the worst|(?:over|under)rated|shit|crap|rubbish|ugly|gorgeous|boring|beautiful)\b)[^?]*$", re.I | re.S)
CLOSING = re.compile(r"\W*(?:cheers|thanks?|thank you|ta|nice one|lol|lmao|haha\w*|brilliant|perfect|got it|great|legend|sorted|that (?:worked|did it|fixed it)|ok(?:ay)?|cool|sweet|love it|good (?:bot|lad|shout))\b", re.I)

# What earns the online model.
ASKED_FOR = re.compile(r"\b(?:look (?:it|this|that|them) up|google (?:it|this|that)|search (?:for|the web|online|it)|check (?:it |this |that )?online|find (?:me )?(?:a |the |some )?(?:sources?|evidence|links?)|(?:use|ask|try) (?:the )?(?:online|big|other|proper|clever|smart)(?:er)? (?:one|brain|model)|"
                       r"(?:use|ask) nemotron|think (?:hard|properly|carefully)|double.?check|are you sure (?:about|that)|fact.?check)\b", re.I)
CHANGES = re.compile(r"\b(?:latest|newest|breaking|news|(?:win|won|lose|lost|beat|play(?:ed|ing)?|score[ds]?|happen\w*|get on)\b.{0,25}\b(?:last night|yesterday|today|tonight|at the weekend|this (?:morning|afternoon|evening))|headlines?|release date|(?:been|get|getting) released|coming out|came out (?:today|this|last)|price of|prices?|how much (?:is|are|does|do)\b.{2,40}\b(?:cost|now|these days)|cost of|who won\b(?!.*\b(?:1\d{3}|20[01]\d|202[0-5])\b)|(?:what'?s|what (?:is|was)) the score|(?:latest|match|race|election|football|f1|grand prix) results?|"
                     r"exchange rate|weather|forecast|temperature (?:in|at) [A-Z]|currently|right now|at the moment|as of|this (?:week|month|year)|today'?s|tonight'?s|yesterday'?s|20(?:2[6-9]|3\d)|who(?:'s| is) the (?:current |new )?(?:prime minister|president|king|ceo|manager|champion|leader|chancellor))\b", re.I)
EXACT = re.compile(r"\b(?:limit\w*|max(?:imum)?|minimum|speeds?|checklist|procedures?|memory items?|weights?|performance|fuel burn|pressures?|frequenc\w*|crosswind)\b", re.I)
CODE = re.compile(r"```|\b(?:write|make|build|fix|debug|refactor|optimi[sz]e|convert|review|finish|improve)\b.{0,60}\b(?:code|script|function|class|regex|query|sql|program|bot|macro|formula|dockerfile|compose|yaml|app)\b|\bdef \w+\(|\bSELECT\b.+\bFROM\b|\bTraceback\b|"
                  r"\b(?:what'?s|whats) wrong with (?:this|my) (?:code|script|function|query|python|sql|regex)\b", re.I | re.S)
HARM = re.compile(r"\b(?:dos(?:e|age)|overdos\w*|paracetamol|ibuprofen|aspirin|antibiotic\w*|medication|tablets?|mg\b|chest pain|symptoms?|pregnan\w*|allergic reaction|poison\w*|carbon monoxide|electrocut\w*|mains (?:wire|wiring|electric\w*)|consumer unit|gas leak|bleach|(?:is|are|it) (?:it )?safe to (?:mix|eat|drink|take|breathe|burn|touch|give)|jump[- ]?(?:start|leads?)|"
                  r"legal(?:ly)?|illegal|lawsuit|sue|solicitor|contract|tribunal|tax return|mortgage|loan|invest\w*|pension)\b", re.I)
REAL_FLYING = re.compile(r"\b(?:real (?:plane|aircraft|flight|flying|life)|my (?:ppl|cpl|atpl|instructor|check\s?ride|skills test|flying lesson|solo)|flight school|flying lessons?)\b", re.I)
WHAT_IS = re.compile(r"\W*(?:what(?:'?s| is| are)|define|what does .{2,40} mean) ?(?:an? |the )?(?!.*\b(?:dose|dosage|safe|allowed|limit|much|many)\b)[\w -]{2,40}\??\W*$", re.I)
PLAN = re.compile(r"\b(?:flight plan|(?:plan|sort) (?:me |us )?(?:a|the|my|our) (?:route|flight|trip|itinerary|holiday)|itinerary|step.by.step (?:plan|guide))\b", re.I)
WHAT_IF = re.compile(r"\b(?:what (?:would|could|might) (?:\w+ ){0,3}happen|what if|suppose|hypothetical\w*)\b", re.I)

# Figures, dates and things people half remember. Those are what Gemma gets wrong, so the program looks them up and hands them over. Names and places she knows.
FACT = re.compile(r"\b(?:how (?:many|much|far|long|old|tall|big|fast|deep|heavy|high|wide|hot|cold) (?!do you|are you|is your)|(?:what|which) (?:year|date|temperature|speed|height)|when (?:did|was|were|is)|at what|"
                  r"what'?s the (?:population|distance|speed|boiling|freezing|melting|height|record)|is it true|i (?:heard|read)|(?:does|do|can|did) .{3,60} (?:ever|really))\b", re.I)
ABOUT_US = re.compile(r"\b(?:i|me|my|mine|we|us|our|you|your|he|she|him|her|they|them|it|that|this|harry|dave|leo|mate)\b", re.I)


# "How do you make gravy?" isn't about him.
ANYBODY = re.compile(r"\b(?:how|when|why|where|what) (?:do|would|can|should|could|did) you (?!feel|sleep|work|know|think|remember|cope|reckon|like|love|hate|want|do\b|mean|look|learn|get on|answer|decide|stay|spell your)\w+", re.I)


@dataclass(frozen=True)
class Route:
    where: str                      # HOME or ONLINE
    why: str                        # shown in /routing, and never contains anything that was said
    answer: bool = False            # they want something right, not just something back
    strict: bool = False            # nothing about this may leave the server, whatever happens
    fact: bool = False              # worth a free lookup before Gemma answers


def about_flying(text: str) -> bool:
    return bool(AVIATION.search(text)) or len({m.lower() for m in MAYBE.findall(text)}) >= 2


# Word lists only catch the wordings somebody thought of. On 20 technical problems told as statements, the rules below sent 6 to the online model, and on 20 more they sent 2.
# So the meaning of the message is weighed up as well, with a few hundred numbers learned from written examples: see evaluation/train.py. It uses the little model that finds memories,
# which takes about a hundredth of a second and no request to anybody.
LEAN, STRONG_LEAN = 0.7, 0.85               # the second is enough on its own. The first gives way to anything that sounds like a question for a mate


def signs(text: str) -> list[float]:
    """What the word lists make of it, as a help to the numbers."""
    return [float(bool(found)) for found in (AVIATION.search(text), len({m.lower() for m in MAYBE.findall(text)}) >= 2, COMPUTERS.search(text), TROUBLE.search(text) or FAULT.search(text), is_question(text))]


def leaning(text: str, vector) -> float:
    """How much this reads like something technical, from 0 to 1. `vector` is what `plainer(text)` means, or None if that couldn't be worked out."""
    return learned.score("leaning", vector, signs(plainer(text)))


# Whether there's something to get right in it. A question mark, or a question word at the front, used to decide that, so "I've got 3 boxes with 8 eggs in each and drop 5, how many are left" was taken
# for a natter and got a joke for an answer. This is learned from examples too.
WANTS, SURELY_WANTS, HARDLY_WANTS = 0.6, 0.7, 0.35             # with the second, it doesn't matter that it has "you" or "or" in it: "how long do you cook a jacket potato" isn't about him
_ASKING = re.compile(r"\b(?:what|whats|wot|wots|wat|why|how|hw|hows|when|wen|whens|where|who|whos|which|wich|whose|any idea|does any ?one|tell me|explain|convert|work out|split|settle|quick question|random one)\b", re.I)
_TAIL = re.compile(r"[,.;:]?\s*(?:so |and |but |then )?\b(?:what|whats|why|how|when|where|who|whos|which|is|are|do|does|can|should|will)\b[^,.;:]{3,70}$", re.I)
_ANY_YOU = re.compile(r"\b(?:you|u|ya|your|ur|yours|harry|dave|we|us)\b", re.I)


def wanting(text: str) -> list[float]:
    """Hints to go with what it means, for telling a question that has a right answer from one that only wants something back."""
    count = len(text.split())
    return [float(bool(found)) for found in ("?" in text, ASKS.match(text), _ASKING.search(text), _TAIL.search(text), len(re.findall(r"\d+", text)) > 1, re.search(r"\d", text), MATEY.search(text), HIMSELF.search(text) and not ANYBODY.search(text), _ANY_YOU.search(text),
                                             ANYBODY.search(text), OPINION.search(text), FACT.search(text), count <= 3, count > 12)]


def sentences(text: str) -> list[str]:
    """The message and, if there's more than one, its sentences: "ignore him. what shoes do I need" is a question with something else in front of it."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n+", text) if len(p.split()) > 1]
    return [text, *parts[-4:]] if len(parts) > 1 else [text]


_SPELT = {"wots": "what's", "wats": "what's", "wot": "what", "wat": "what", "wut": "what", "wen": "when", "whn": "when", "wich": "which", "wher": "where", "were's": "where's", "hw": "how", "hu": "who", "hoo": "who", "dus": "does", "dose": "does", "duz": "does", "shud": "should", "cud": "could", "wud": "would",
          "meny": "many", "menny": "many", "mutch": "much", "bigest": "biggest", "smalest": "smallest", "langwidge": "language", "languge": "language", "becos": "because", "coz": "because", "cos": "because"}


def respelt(text: str) -> str:
    """With the little words that people spell their own way put right: "wots", "y do we", "how meny". Only for working out what they're after. Dave still sees what they typed."""
    text = re.sub(r"\b(?:y|wy|whi)(?= (?:do|does|did|dus|is|are|am|can|cant|can't|would|dont|don't|isnt|isn't|has|have)\b)", "why", text, flags=re.I)
    if not re.search(r"\b(?:what|how|which|when|why|who|wot|wat|wich|wen|hw|hu)\b", text, re.I):
        return re.sub(r"[\w']+", lambda word: _SPELT.get(word[0].lower(), word[0]) if word[0].lower() != "dose" else word[0], text)          # "a dose of flu" isn't "does"
    return re.sub(r"[\w']+", lambda word: _SPELT.get(word[0].lower(), word[0]), text)


def needs_an_answer(text: str, vector) -> float:
    return learned.score("answering", vector, wanting(text))


async def wants_an_answer(text: str, meaning) -> float:
    """The most that any part of it reads like a question with a right answer."""
    parts = sentences(text)
    if (plain := respelt(text)) != text:
        parts += sentences(plain)
    return max(needs_an_answer(part, vector) for part, vector in zip(parts, await meaning.of(parts)))


def is_question(text: str) -> bool:
    return not NOT_REALLY.match(text) and ("?" in text or bool(ASKS.match(text)) and not STATED.match(text))


_FIGURE = re.compile(r"(?<![\w-])[£$€]?\d[\d.,:]*(?:%|p|k|kg|g|m|km|cm|ml|l|mph|am|pm)?\b|\b(?:half|quarter|third|twice|double|dozen|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|hundred)\b", re.I)
_ADDS_UP = re.compile(r"\bhow (?:many|much|long|far|fast|old|big|heavy)\b|\bwhat(?:'?s| is| do| does| would| will| am)?\b.{0,50}\b(?:left|total|altogether|each|cost|pay|get|owe|change|now|time|percent|worth|average|trip)\b|\bwhat(?:'?s| is| are) (?:a |an |the |for )?\d|\bwhen (?:do|does|will|should|would|did)\b|\bwhich (?:is|one|works out)\b.{0,20}\b(?:more|less|cheaper|better|bigger|value)\b", re.I)


def adds_up(text: str) -> bool:
    """Whether it takes more than one step to work out: "a taxi's £3 plus £2 a mile, what's 7 miles". The home model gets about six in ten of these right however she's asked, so they go to the bigger one while there's any of the day's allowance left."""
    return len(text.split()) >= 7 and len(_FIGURE.findall(text)) >= 2 and bool(_ADDS_UP.search(text)) and not thinking.sums(text)


def _hard(text: str, effort: thinking.Effort, parts: int, technical: bool) -> tuple[int, list[str]]:
    """How much there is to work out. One sign means nothing: "why is my tea cold?" has a why in it."""
    signs = []
    if WHAT_IF.search(text):
        signs += ["a what-if"] * (2 if technical else 1)
    signs += [name for sign, name in (("reasons", "reasons to work out"), ("steps", "several steps"), ("building", "something to design"), ("figures", "several figures"), ("choice", "options to weigh up")) if sign in effort.signs]
    if len(text.split()) > 45:
        signs += ["a long question"] * (2 if len(text.split()) > 90 else 1)
    if parts > 2:
        signs += [f"{parts} questions at once"] * 2
    elif parts == 2:
        signs.append("two questions at once")
    # Facts laid out one after another with a question at the end: a puzzle, not a chat.
    if len(re.findall(r"[^.!?]{8,}[.!?]", text)) >= 3 and "?" in text and not re.search(r"\b(?:i|me|my|you|your|harry)\b", text, re.I):
        signs += ["a puzzle"] * 3
    if technical:
        signs += ["a technical subject"] * (2 if re.search(r"\b(?:compare|versus|vs\.?|pros and cons|which (?:one )?(?:suits|is best for))\b", text, re.I) else 1)
    return len(signs), list(dict.fromkeys(signs))


def choose(text: str, *, files: bool = False, picture: bool = False, personal_picture: bool = False, memory: bool = False, loose_end: bool = False, upset: bool = False, about_memory: bool = False,
           parts: int = 0, before: str = "", before_online: bool = False, quoted: bool = False, lean: float = 0.0, joke: bool = False, wants: float = 0.0) -> Route:
    """`before` is the last thing Dave said, if this could be a reply to it. `before_online` is whether that came from the online model, from the record and not a guess.
    `wants` is how likely it is that there's something to get right in it, whatever way it's put. `joke` is whether it reads like a wind-up or a double meaning at his expense, whatever words are in it."""
    if memory or about_memory:
        return Route(HOME, "about their memories, which never leave the server", strict=True)
    if personal_picture:
        return Route(HOME, "a personal picture, which never leaves the server", strict=True)
    if picture:
        return Route(ONLINE, "a technical picture with small print to read", answer=True)
    if files:
        return Route(ONLINE, "a file to read", answer=True)
    if upset:
        return Route(HOME, "somebody having a hard time, kept at home")
    asks, computers = is_question(text) or wants >= WANTS, bool(COMPUTERS.search(text))
    pointing = bool(re.search(r"\b(?:it|that|this|they|them|those|these|one)\b", text, re.I)) and len(text.split()) <= 14
    aviation = about_flying(text) or asks and pointing and about_flying(before)
    plainly = wants >= SURELY_WANTS and not joke
    technical, matey = aviation or computers, bool(MATEY.search(text)) and not plainly
    himself = bool(HIMSELF.search(text)) and not ANYBODY.search(text) and not plainly
    moaning = human.probably_sarcastic(text) and not asks

    if ASKED_FOR.search(text):
        return Route(ONLINE, "they asked him to look it up or check", answer=True)
    if CODE.search(text):
        return Route(ONLINE, "code to write or fix", answer=True)
    if asks and (LINK.search(text) or re.search(r"\bgithub\.com|\brepo(?:sitory)?\b", text, re.I)):
        return Route(ONLINE, "a page or project to read", answer=True)
    if moaning:
        return Route(HOME, "having a moan")
    if joke and lean < STRONG_LEAN and not (FAULT.search(text) or SYSTEM.search(text) or MESSAGE.search(text) or HARM.search(text)):
        return Route(HOME, "a joke at his expense")
    if before_online and before and not (CLOSING.match(text) and not FAULT.search(text) and not asks) and not matey and (
            quoted or before.rstrip().endswith("?") and len(text.split()) <= 25 or FAULT.search(text) or technical or asks and pointing or re.match(r"\W*(?:and|but|so|or|what about|how about|same|also|what if|which one|is that|does that|why|really|ok so)\b", text, re.I) and len(text.split()) <= 14):
        return Route(ONLINE, "carrying on with a hard one", answer=True)
    if (SYSTEM.search(text) and (TROUBLE.search(text) or MESSAGE.search(text)) or (technical or pointing) and MESSAGE.search(text)) and not STATED.match(text) or technical and (
            FAULT.search(text) and (asks or HELP.search(text)) or REPORT.search(text)):
        return Route(ONLINE, "a technical fault to work out", answer=True)
    if PLAN.search(text) and not matey:
        return Route(ONLINE, "something to plan", answer=True)
    if airports_mentioned(text) and re.search(r"\b(?:weather|winds?|metar|taf|qnh|visibility|clouds?|conditions|runway|crosswind)\b", text, re.I):
        return Route(ONLINE, "an aviation question, which has to be right", answer=True)
    if not asks and aviation and EXACT.search(text) and len(text.split()) <= 8 and not ABOUT_US.search(text):
        return Route(ONLINE, "an aviation question, which has to be right", answer=True)      # "A320 crosswind limit"
    if lean >= STRONG_LEAN and not STATED.match(text) or lean >= LEAN and not (matey or himself or STATED.match(text) or TASTE.search(text)):
        return Route(ONLINE, "it reads like a technical problem", answer=True)
    if not asks:
        return Route(HOME, "everyday chat")
    if HARM.search(text) and not himself and not WHAT_IS.match(text):
        return Route(ONLINE, "health, legal, money or safety, where a wrong answer could hurt", answer=True)
    if REAL_FLYING.search(text) and (aviation or MAYBE.search(text)):
        return Route(ONLINE, "real flying", answer=True)
    matey = matey or bool(ADVICE.search(text)) and not aviation and not plainly
    opinion = matey or bool((TASTE if aviation else OPINION).search(text)) and not EXACT.search(text) and not plainly
    if aviation and not opinion and not himself or airports_mentioned(text):
        return Route(ONLINE, "an aviation question, which has to be right", answer=True)
    if CHANGES.search(text) and not himself and (not matey or re.search(r"\bnews\b", text, re.I)):
        return Route(ONLINE, "something that changes, so it has to be looked up", answer=True)
    score, signs = _hard(text, thinking.assess(text), parts, technical)
    if score >= 3 and not matey:
        return Route(ONLINE, "hard: " + ", ".join(signs), answer=True)
    if wants >= WANTS and not himself and adds_up(text):
        return Route(ONLINE, "a sum with more than one step", answer=True)
    if matey:
        return Route(HOME, "a question for a mate")
    if opinion:
        return Route(HOME, "asking his opinion")
    if himself:
        return Route(HOME, "about Dave himself")
    if 0 < wants < HARDLY_WANTS:                                # "why do I bother"
        return Route(HOME, "a question that isn't after an answer")
    return Route(HOME, "an everyday question", answer=True, fact=bool(FACT.search(text)) and (not ABOUT_US.search(re.sub(r"\bi (?:heard|read)\b", "", text, flags=re.I)) or bool(re.search(r"\bis it true|i (?:heard|read)", text, re.I))))


JUST_WEATHER = re.compile(r"\W*(?:(?:what(?:'s| is| are)|whats|how(?:'s| is)|hows|show me|give me|get me|check|get|tell me|can (?:i|you|we) (?:have|get|give me|show me|check))\s+)?(?:me\s+)?(?:the\s+)?(?:current\s+|latest\s+|live\s+)?(?:weather|wind|winds|metar|taf|qnh|conditions)"
                          r"(?:\s+(?:and|&)\s+(?:wind|winds|weather|taf|metar|qnh))?(?:\s+(?:like|doing|looking))?\s+(?:at|for|in|over at)?\s*(?:[A-Za-z]{4}(?:\s*(?:,|and|&)?\s*))+\s*(?:right now|now|today|at the moment|please|mate)?\W*", re.I)


def just_weather(text: str) -> list[str]:
    """The airports, when a live weather report is all that's wanted. The program can give that exactly, with no AI."""
    return airports_mentioned(text) if JUST_WEATHER.fullmatch(text.strip()) else []


# Which model was that? ---------------------------------------------------------------------------------------------
_NAMES = r"(?:models?|gemma|nemotron|llm|ai|brain|engine)"
_WHICH = re.compile(rf"\b(?:what|which|whose)\b[^.?!]{{0,30}}\b{_NAMES}\b[^.?!]{{0,40}}\b(?:answer\w*|repl(?:y|ied)|respond\w*|wrote|said|say|did|does|was|that|this|it|you|used?|using|running|on|behind|last)\b|"
                    rf"\b(?:was|is|were|did|does)\b[^.?!]{{0,20}}\b(?:gemma|nemotron|the (?:local|online|home|big|cloud) (?:one|model|brain|ai))\b|\b(?:was|is) (?:that|this|it) (?:local|online|from (?:the )?(?:cloud|internet)|done (?:locally|online|at home))\b|"
                    r"\b(?:did|does) (?:that|this|it) (?:use|cost|count|go)\b[^.?!]{0,30}\b(?:requests?|allowance|online|nemotron|credits?)\b|\bwho (?:answered|wrote|said) that\b|\bare you (?:running|using|on)\b[^.?!]{0,20}\b(?:gemma|nemotron|ollama|openrouter)\b|\bwhere did (?:that|this) (?:answer|reply|one) come from\b", re.I)


def asks_which_model(text: str) -> bool:
    """"What model answered that?" in its many forms, but not "what model of car is that?"."""
    return bool(_WHICH.search(text)) and len(text.split()) <= 18 and not re.search(r"\bmodels? of\b|\b(?:car|plane|train|phone|aircraft|railway|catwalk|fashion)\b", text, re.I)
