"""Reading the room: who is talking to whom, what somebody means by it, and when it isn't Dave's turn.

Plain rules, so they cost nothing and give the same result every time. A small model is good at being funny once it knows what's going on and poor at working out what's going on, so the
program does the second part and says it in a sentence. Each rule here is for something the real Gemma got wrong without it.

It works from what's on the screen. It doesn't keep anything about anybody.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass

from . import human, plans
from .names import read as read_name
from .reading import GENTLE, Reading, about_harry
from .character import disagrees
from .index import words
from .recall import MOODS, joking

GREETING = (r"(?:(?:hey|hi|hiya|hello|oi|ok|okay|yo|so|right|al{1,2}right|all\s+right|alrite|now\s+then|ey\s+up|wotcha|sup|how\s+do"
            r"|(?:good\s+)?(?:morning|afternoon|evening|night)|evenin|mornin|cheers|ta|thanks|thank\s+you|nice\s+one|welcome\s+back)[\s,]+)?")
EXCLAIMS = r"(?:oh\s+\w+|well\s+done|brilliant|lovely|great|superb|perfect|no|nope|yes|yeah|yep|nah|come\s+on|good\s+(?:job|one|lad)|bloody\s+hell|fuck(?:ing)?\s+(?:hell|off|sake)|piss\s+off|give\s+over|behave|sorry|please|listen|honestly)"
QUOTE = re.compile(r"^(?:\s*>[^\n]*\n)+(?=\s*\S)")         # lines quoted at the top of a message, before what somebody actually says
_PARTING = r"(?:cheers|thanks|thank you|ta|good ?night|night(?: night)?|morning|afternoon|evening|hi|hiya|hello|hey|alright|sorry|welcome back|nice one|well done|good luck|happy birthday|see (?:you|ya)(?: later| tomorrow)?|bye|love (?:you|ya)|miss(?:ed)? (?:you|ya)|(?:hope|glad) (?:he|she|they|it|you|everyone|everything)(?:'?s|'?re| is| are|'?ll be)? (?:ok|okay|alright|all right|fine|better|good|well)(?: soon)?)"


# Who is it for? --------------------------------------------------------------------------------------------------
def _either(names) -> str:
    return "|".join(sorted(map(re.escape, names), key=len, reverse=True)) or r"(?!)"


def called_by_name(text: str, names: set[str], others=()) -> bool:
    """Whether they're talking to him, however they've spelled his name. "The captain said" isn't."""
    return read_name(QUOTE.sub("", text).strip(), names, others).how == "to"


def asked_about(text: str, names: set[str]) -> bool:
    """Somebody has turned to him without talking to him: "ask Dave", "Dave'll know". Only by his own name, since "ask the captain" could be any captain."""
    his = _either({n for n in names if n.casefold() not in ("captain", "skipper")})
    return bool(re.search(rf"\b(?:(?:ask|let'?s ask) (?:{his})\b(?! out\b)|get (?:{his}) (?:in here|on this|to)\b)|\bwhat (?:does|would|will|about) (?:{his})\b(?:\W*$| (?:think|say|reckon|make)\b)|"
                          rf"\b(?:{his})(?:['’]?ll| will| would| might|['’]d) (?:know|have an opinion|love (?:this|that|it)|hate (?:this|that|it)|agree|back me)\b|\bwhere(?:['’]?s| is) (?:{his})\b|\bis (?:{his}) (?:alive|awake|there|about|around|online|asleep|broken)\b", text, re.I))


# Names that are ordinary words too, so that "will you be on later?" isn't taken as being for somebody called Will. They need a comma.
_WORDS = frozenset("will mark grace may hope art bill rich max guy drew chase pat rob sue dot faith joy rose summer ace king queen angel sunny sky ray frank grant miles dale glen lance nick pip sandy jay jack mate".split())
_ASKED = (r"(?:\s*[,:!?]|\s+(?:you|u|ya|your|ur|mate|(?:are|can|could|do|did|have|will|would|were|don'?t|fancy) (?:you|u|ya|we|i)|(?:what|when|where|why|how|who)(?:'?s|'?re)? |come on|get (?:on|in|off)|give (?:me|it|us)|tell (?:me|us)|shut|stop|please|fancy|want|wanna)\b)")


def meant_for(text: str, people) -> str:
    """The one of these people this is said to, going by their name, or ''. "Ben, you on tonight?" is for Ben, and "Ben's got a new car" isn't."""
    text = QUOTE.sub("", text).strip()
    for shown in sorted(people, key=len, reverse=True):
        for name in dict.fromkeys((shown, shown.split(" ")[0])):
            if len(name) < 2:
                continue
            either, common = re.escape(name), name.casefold() in _WORDS
            if re.match(rf"{GREETING}(?:{EXCLAIMS},?\s+)?@?{either}{r'\s*[,:!]' if common else _ASKED}", text, re.I) or re.search(rf"(?:,\s*{'' if common else rf'|\b{_PARTING}\s+'}){either}\W*$", text, re.I):
                return shown
    return ""


# "Gaz what do you get at yours?", when nobody called Gaz has said anything yet. A capital letter at the front, and then something you'd only say to a person.
_STARTERS = frozenset("what when where why who whose how which is are am was were do does did can could would will should shall have has had if so right ok okay yeah yes no nah nope oh ah aw hey hi hello hiya yo oi morning evening afternoon mate lads lad guys everyone everybody anyone anybody someone somebody "
                      "boys girls folks people chat honestly seriously sorry please thanks cheers also and but or then well wow god jesus christ bloody fuck shit tell give show help happy good maybe actually anyway apparently basically hopefully airbus boeing question quick today tonight tomorrow yesterday "
                      "monday tuesday wednesday thursday friday saturday sunday discord google windows pilots captain just really because since while after before once until although though great brilliant lovely nice perfect cool awesome".split())
_TO_A_PERSON = re.compile(r"^\W*(?:(?:hey|hi|oi|yo|ok|so|right|and|thanks|cheers|morning|sorry)\s+)?(?P<name>[A-Z][a-z]{2,14})(?:,?\s+(?:you|u|ya|(?:are|can|could|do|did|have|will|would|were) (?:you|u|ya|we)|(?:what|when|where|why|how|who)(?:'?s|'?re)? (?:do |did |are |is |time |was |were )?(?:you|u|ya|your|the|time)|did (?:you|it)|shall we|fancy|come on|get)\b|,\s[^.!\n]*\b(?:you|u|ya|your|ur)\b)")


def for_somebody(text: str) -> str:
    """The name of somebody this is said to, whoever they are, or ''."""
    found = _TO_A_PERSON.match(QUOTE.sub("", text).strip())
    return found["name"] if found and found["name"].casefold() not in _STARTERS else ""


# "Cheers" from somebody who has just had an answer is the end of it. A nod will do.
THANKS = re.compile(r"\W*(?:(?:ok(?:ay)?|ah|oh|yeah|right|brilliant|lovely|perfect|great|nice)\W+)?(?:(?:many |a million )?thanks?(?: you)?(?: (?:so much|a lot|very much|for (?:that|this)))?|cheers(?: (?:for (?:that|this)))?|ta(?: very much)?|nice one|much appreciated|legend|good (?:shout|lad|man)|fair (?:enough|play)|will do|sorted|got it|makes sense)"
                    r"(?:\W+(?:mate|pal|babe|skip(?:per)?|dave|captain|cap|dodgy dave|legend|mush|lad))*\W*", re.I)
NODS = ("👍", "🫡", "💜", "✈️")


# What do they mean by it? ------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Mood:
    name: str                       # for the tests and the log. Never anything that was said
    note: str                       # said to the model after the message
    joking: bool = True             # whether winding them up would be welcome
    gentle: bool = False            # a joke's fine, a wind-up isn't
    to: str = ""                    # somebody other than the speaker that the answer should be said to
    brief: bool = False             # a line is plenty


_THEIRS = r"(?:landings?|flying|jokes?|hair(?:cut|line)?|chain|cooking|singing|driving|parking|taste|music|face|hoodie|jacket|dancing|aim|wi-?fi|uniform|earrings?|eyebrows?|house|kids?|car|advice|memory|brain)"
_RUDE = (r"(?:useless|thick|dense|old|ancient|slow|ugly|shit|crap|rubbish|awful|terrible|boring|blind|deaf|lazy|fat|bald|soft|wet|mental|daft|sad|tragic|embarrassing|clueless|hopeless|overpaid|past it|washed up|shocking|pathetic|cheap|"
         r"(?:an? |such an? |the )(?:\w+ ){0,2}(?:muppet|melon|weapon|clown|donut|doughnut|spanner|fraud|liar|has-been|toaster|(?:bus|taxi) driver|idiot|wanker|dickhead|bellend|plonker|git|twat|cunt|prat|numpty|dinosaur|embarrassment|disgrace|joke|state|fossil|bot|robot))")
_TEASE = re.compile(rf"\b(?:you(?:'?re|r| are| look| sound| smell)?|ur|u r)\b(?:(?!\bnot\b|n't\b|\?)[^.!]){{0,40}}\b{_RUDE}\b|\bas (?:much use|useful|sharp|bright|smooth|graceful|funny|subtle) as\b|\byour {_THEIRS}\b.{{0,40}}\b(?:are|is|was|were|look|sound|smell|belong|need|show|make)s?\b|"
                    r"\byou (?:absolute|total|utter|complete|massive|big|daft|useless|soppy|cheeky|right) \w+\W*$|\b(?:more|better|smarter|funnier|cleverer|nicer|quicker|\w+ier)\b.{0,25} than (?:you|dave)\b|\bcall yourself a\b|\bshut up\b|\bok(?:ay)? (?:boomer|grandad)\b|\bnobody asked\b|\bwho asked you\b|\bbet you (?:can'?t|couldn'?t|cried|crashed|still)\b|\byou (?:couldn'?t|can'?t) (?:land|fly|park|drive|cook|count|find|hit)\b", re.I)
_SERIOUS = re.compile(r"\b(?:being serious|be serious|serious(?:ly)? (?:question|though|now|for a)|(?:in |in all )seriousness|no jokes?|not joking|i'?m (?:not kidding|serious)|genuine(?:ly)? (?:question|asking|need|want)|honest (?:advice|opinion|answer)|(?:can|could) i (?:ask|talk to) you (?:about )?(?:something|summat)|need (?:some |your )?(?:proper )?advice)\b", re.I)
_WRONG = re.compile(r"^\W*(?:(?:dave|mate|er+|um+|hang on|hold on|no|nah|nope|but)\b[\s,.!]*){0,3}(?:(?:that|this)(?:'?s| is) (?:wrong|not (?:right|true|it)|incorrect|rubbish|bollocks|bullshit|nonsense)|(?:that|this) isn'?t (?:right|true|it)|you(?:'?re| are|r) wrong|you(?:'ve)? got (?:that|it) wrong|wrong\b|"
                    r"(?:it|he|she|that)(?:'?s| is) (?:not|actually)\b|(?:it|he|she) isn'?t\b|actually\b.{0,12}\b(?:it|he|she|that)(?:'?s| is)\b|i (?:never )?said\b|i didn'?t say)", re.I)
_SIDES = re.compile(r"\bwho(?:'?s| is| was| do you (?:reckon|think) (?:is|was))? (?:right|wrong|in the right|winning|won (?:that|this))\b|\bwho (?:wins|won)\b(?=.{0,12}\b(?:argument|this|that|it|one)\b|\W*$)|\bsettle (?:this|it|an? argument)\b|\bwhose side\b|\bwhich (?:one )?of (?:them|us|these two|the two)\b|\b(?:me|\w+) or (?:me|him|her)\b|\bback me up\b|\bam i (?:right|wrong)\b", re.I)
_AGREE = re.compile(r"\b(?:agree(?:d)?|don'?t you (?:think|agree|reckon)|right|innit|yeah)\s*\?+\s*$|\b(?:do|don'?t) you agree\b|\bi (?:reckon|think)\b.*\?\s*$", re.I)
_TELL = re.compile(r"(?<!\bi )(?<!\bwe )(?<!\byou )(?<!\bto )(?<!n't )(?<!\bhe )(?<!\bshe )(?<!'ll )(?<!\bthey )(?<!gonna )\b(?:tell|remind|warn|ask|slap|sort) (?P<who>him|her|them|(?:this|that) (?:lad|one|guy|girl|idiot|clown|fella|bloke|muppet|man|woman))\b", re.I)
_THIRD = re.compile(r"\b(?P<who>him|her|he|she|(?:this|that) (?:lad|guy|girl|idiot|clown|fella|bloke|muppet|man|woman))\b(?:'s)?", re.I)
_THEM = re.compile(r"\b(?:which|who|either|neither|both) (?:one )?of (?P<who>them|these two|the two|this lot)\b", re.I)
_LOW = re.compile(r"\b(?:(?:bad|rough|shit|shite|crap|awful|horrible|long old|rubbish) (?:day|week|night|time|one)(?! of (?:them|my|your|the))|not (?:(?:been )?a (?:great|good) (?:day|week|night|one)|great|good|too good|feeling (?:great|it))(?! (?:at|for|enough|with)\b)|been better|feeling (?:down|low|rough|shit|crap|sorry for myself)|miss (?:him|her|them|home|my \w+)|gutted|feel(?:ing)? (?:like )?(?:shit|crap)|i(?:'?m| am)?(?: just)? feel(?:ing)? (?:a (?:bit|little|lot) |really |so |proper |pretty |well |right |dead )?(?:rubbish|rough|low|down|poorly|awful|terrible|sad|lonely|horrible|drained)|can'?t be bothered with (?:anything|life|people)|nobody (?:thought|asked|invited|cares|remembered|turned up|came)\b|(?:been |feel(?:ing)? )?left out|(?:on my own|by myself) (?:again|tonight)|didn'?t get (?:the job|it|in|picked)|turned (?:me )?down again|let (?:him|her|them|everyone|everybody) down)\b", re.I)
_GLAD = re.compile(r"\b(?:yess+|get in|woo+(?:hoo)?|omg|oh my god|can'?t wait|buzzing|so (?:excited|happy|chuffed)|guess what|finally|we won|i won|i passed|got (?:the|my) \w+(?!.*\b(?:on|next|at|this|tomorrow|tonight|in|out|off|for)\b)|it (?:worked|works)|best (?:day|night|week) ever)\b", re.I)
_ROAST = re.compile(r"\b(?:roast|insult|slag (?:me |us )?off|take the (?:piss|mick) (?:out of|with)|mock|do your worst (?:on|to|with)) ?(?:me|us|my \w+)?\b(?=\W*$|.{0,20}\b(?:me|please|then|go on)\b)", re.I)
_FUNNY = re.compile(r"\b(?:tell|give|say) (?:me|us) (?:something|summat) (?:funny|daft|stupid|silly|good)\b|\b(?:make|cheer) (?:me|us) (?:laugh|smile|up)\b|\b(?:tell|give|got) (?:(?:me|us) )?(?:a|any|some|another|your best|one more) (?:\w+ )?(?:story|stories|jokes?)\b|\bentertain (?:me|us)\b", re.I)
_SHOWING = re.compile(r"\b(?:excuses?|believe|heard|hear|see|seen|look at|(?:the )?state of|get a load|listen to|what (?:is|has|did) (?:he|she) (?:like|done|do))\b", re.I)
_AT_HOME = ("Harry", "Harry", "Chardonnay", "Kevin McNugget", "Barry Biscuit")
_INVOLVING = ("the washing machine", "a wheelie bin", "the school run", "next door's cat", "the hoover", "a paddling pool", "the airing cupboard", "a multipack of crisps", "the smart speaker", "your good hoodie", "the car wash", "a tin of paint", "the self-checkout",
              "the loft", "a bath toy", "your captain's hat", "the parents' evening", "a trampoline", "the wi-fi", "a birthday cake", "the bus", "a traffic cone", "the air fryer", "a school play", "the garden hose")
_HOW_ON_EARTH = re.compile(r"\bhow (?:do|does|can|did|the (?:hell|fuck) (?:do|does|did)|on earth (?:do|does|did)) (?:you|anyone|anybody|someone|he|she|they) (?:even |actually |manage to |somehow )*(?P<did>(?:burn|lose|crash|break|fail|forget|miss|mess|cock|fuck|ruin|drop|get lost|fall)\b[^.?!\n]{0,60})", re.I)
_BYE = re.compile(r"(?<!say )(?<!saying )(?<!said )\b(?:good ?night|night night|nighty night|(?:off|going|heading|time) (?:to|for) bed|bed ?time|(?:gotta|got to|have to) (?:go now|shoot|run)|i'?m (?:off(?= (?:now|then|out)\b|\W*$|[,.!])|going now)|see (?:you|ya) (?:later|tomorrow|soon)|speak (?:later|tomorrow)|catch (?:you|ya) later|laters?|bye)\b|\bnight,? (?:dave|mate|all|lads|everyone|skip(?:per)?)\W*$", re.I)
_BOAST = re.compile(r"\b(?:smug|unlike some|jealous|beat that|read it and weep|easy (?:peasy|life)|as per usual|natural(?:ly)? (?:talented|gifted)|i'?m (?:just )?(?:that good|the best|a legend|a genius)|genius,? me)\b", re.I)


def _last_words(history, who: str, most: int = 90) -> str:
    """What somebody has just said that says the most, for a model that can't be trusted to match people to lines."""
    lines = [line.text for line in history[-10:] if line.speaker == who and not line.mine and not line.private and line.text]
    best = max(lines, key=lambda t: len(words(t)), default="")            # the first of them, if there's nothing in it
    best = re.sub(r"\s+", " ", re.split(r"(?<=[.!?])\s", best)[0]).strip(' "')
    return best if len(best) <= most else best[:most].rsplit(" ", 1)[0]


def _quoted(history, people) -> str:
    return " ".join(f'{who} said "{said}".' for who in people if (said := _last_words(history, who)))


@dataclass(frozen=True)
class Who:
    word: str = ""                  # "him"
    people: tuple[str, ...] = ()    # who that is, or who it might be
    sure: bool = False
    outside: str = ""               # "his new girlfriend", when it's somebody who has been mentioned and isn't in the chat


# Somebody who has been talked about and isn't here.
_ELSEWHERE = re.compile(r"(?<!like )(?<!than )\b(?P<whose>my|his|her|their|our|your|the|some|this|that|a|an|\w+'s) (?P<who>(?:\w+ ){0,2}?(?:boss|manager|mum|mam|dad|nan|gran|grandad|brother|sister|son|daughter|kid|wife|husband|girlfriend|boyfriend|missus|partner|fianc\w+|ex|cousin|uncle|aunt|auntie|nephew|niece|neighbour|"
                        r"landlord|landlady|teacher|instructor|driver|doctor|dentist|mechanic|plumber|builder|colleague|flatmate|housemate|mate|friend|lad|bloke|fella|man|woman|guy|girl|boy|customer|passenger|referee|ref|copper|postman|waiter|waitress))\b(?! (?:said|says) (?:you|dave))", re.I)


# "Leo's late again, tell him": a name that nobody in the chat has. A capital at the start of a message only counts if it's followed by something a person does.
_NOT_NAMES = frozenset("monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december christmas easter discord ryanair boeing airbus english british".split())
_NAMED = re.compile(r"(?:(?<=[a-z,;] )(?P<mid>[A-Z][a-z]{2,})\b|^\W*(?P<first>[A-Z][a-z]{2,})(?='s\b| (?:is|was|has|had|keeps?|says?|said|thinks?|reckons?|won't|will|can't|got|wants|and)\b))")


def _somebody_else(text: str, here) -> str:
    """Somebody in this text who isn't in the chat: "my boss", or a name."""
    if found := _ELSEWHERE.search(text):
        return found[0]
    first = {n.split(" ")[0].casefold() for n in here} | _NOT_NAMES
    return next((name for m in _NAMED.finditer(text) if (name := m["mid"] or m["first"]).casefold() not in first), "")


def about_whom(text: str, speaker: str, history) -> Who:
    """What "him" or "them" stands for here. The last person to speak is only one guess among several, and where two are about as likely he says so instead of picking one."""
    lines = [line for line in history[-8:] if not line.mine]
    here = list(dict.fromkeys(line.speaker for line in lines if line.speaker != speaker))
    said = re.sub(r"^\W*(?:(?:hey|oi|right|so|ok)\W+)?(?:dave|captain|skipper)\W*", "", text, flags=re.I)
    if them := _THEM.search(said):
        return Who(them["who"], tuple(here), them["who"].lower() == "this lot" or len(here) == 2) if len(here) > 1 else Who()
    one = _TELL.search(said) or _THIRD.search(said)
    if not one or one["who"].lower() == "them" and len(here) != 1:
        return Who()
    word, pointing = one["who"], bool(re.match(r"this |that ", one["who"], re.I))
    before, after = said[:one.start("who")], said[one.end("who"):]
    if named := next((n for n in here if re.search(rf"\b{re.escape(n.split(' ')[0])}\b", before, re.I)), ""):
        return Who(word, (named,), True)
    if pointing and re.match(r" (?:at|from|in|on|who|i (?:know|met|work))\b", after, re.I):                # "this lad at work"
        return Who(word, (), True, word + re.match(r" \w+(?: \w+)?", after)[0])
    if other := _somebody_else(before, [*here, speaker]):
        return Who(word, (), True, other)
    # Nobody named in the same breath, so weigh up everybody it could be.
    about = words(said) - words(word)
    score: dict[str, float] = dict.fromkeys(here, 0.0)
    for age, line in enumerate(reversed(lines)):
        if line.speaker in score:
            score[line.speaker] += 1.0 * (age == 0) + 0.5 * (age == 1) + 1.0 * bool(about & words(line.text)) + 2.0 * (line.to == speaker)
        else:                                               # who the speaker has been talking to, or about
            for name in here:
                score[name] += 2.0 * bool(line.to == name or re.search(rf"\b{re.escape(name.split(' ')[0])}\b", line.text, re.I))
    away = ""
    if not pointing:                                        # "this lad" is somebody here. "Him" may well not be
        for age, line in enumerate(reversed(lines[-4:])):
            if other := _somebody_else(line.text, [*here, speaker]):
                away = other
                score["\0"] = 3.0 - 0.4 * age + 1.0 * (line.speaker == speaker)
                break
    said_something = {line.speaker for line in lines if len(words(line.text)) > 1}
    ranked = sorted(((name, value) for name, value in score.items() if name == "\0" or name in said_something or value >= 2 or not said_something & set(here)), key=lambda item: -item[1])      # "evening all" makes nobody the subject
    if not ranked:
        return Who()
    likely = [name for name, value in ranked if ranked[0][1] - value < 1.0]
    if len(likely) == 1:
        return Who(word, (), True, away) if likely == ["\0"] else Who(word, tuple(likely), True)
    return Who(word, tuple(name for name in likely if name != "\0"), False, away if "\0" in likely else "")


# Does he mean it? ----------------------------------------------------------------------------------------------------
_NASTY = re.compile(r"\b(?:i (?:actually |genuinely |really |fucking )*(?:hate|despise|can'?t stand) (?:you|him|her|them|this bot)|(?:nobody|no ?one|none of us) (?:likes|wants|can stand|asked for) (?:you|him|her|them)|(?:absolute |fucking |total )*(?:piece of shit|waste of (?:space|oxygen|skin)|pathetic excuse)|"
                    r"worthless|vile|disgusting (?:person|human|excuse)|shut the fuck up|get (?:the fuck )?out(?: of here)?\W*$|(?:i'?m )?(?:done|finished) with (?:you|him|her|them)|sick (?:to death )?of (?:you|him|her|them)\b|don'?t (?:ever )?(?:talk|speak) to me|leave me alone|"
                    r"i'?ll (?:kick|smash|punch|knock) (?:your|his|her)|go (?:and )?(?:die|fuck yourself)|k ?y ?s|(?:go )?kill (?:your|him|her)self)\b", re.I)
_ROUGH = re.compile(r"\b(?:fuck off|fuck you|piss off|shut up|stupid (?:bot|thing|idiot)|useless (?:bot|thing|idiot)|dickhead|prick|wanker|bellend|you(?:'?re| are) (?:shit|useless|pathetic)|do one)\b", re.I)
_PLAYFUL = re.compile(r"\b(?:lo+l+|lma?o+|ha(?:ha)+|mate|babe|love you|pal|mush|you (?:absolute|daft|big|silly) \w+|muppet|melon|donut|doughnut|spanner|plonker|numpty|wally|weapon|as (?:much use|useful|sharp|bright|smooth|graceful|subtle) as|like a \w+ (?:in|on|with|of)|richter|you old)\b|[😂🤣😜😝😉😘❤💜]|\bx+\W*$", re.I)


def meant(text: str, speaker: str, history=()) -> str:
    """"hostile", "unsure" or "" for the sort of rudeness friends go in for. Swearing isn't the sign: in Britain that's most of the banter. Saying you hate somebody, with nothing in it to soften it, is."""
    lately = [line.text for line in list(history)[-8:] if line.speaker == speaker and not line.mine][-2:]
    cross = lambda t: bool(_NASTY.search(t) or _ROUGH.search(t)) and not _PLAYFUL.search(t)
    score = 2.0 * bool(_NASTY.search(text)) + 1.0 * bool(_ROUGH.search(text)) - 1.5 * bool(_PLAYFUL.search(text))
    if score == 0 and _MEANT_IT.search(text) and any(map(cross, lately)):               # "get him out of here, I mean it"
        score = 1.0
    if not score > 0:
        return ""
    score += 0.5 * bool(re.search(r"\b(?:actually|genuinely|seriously|i mean it|for once|every (?:single )?time)\b", text, re.I)) + 0.5 * bool(re.search(r"\b[A-Z]{3,}\b(?:\W+\b[A-Z]{2,}\b)+", text))
    score += 0.5 * sum(map(cross, lately)) - 1.0 * any(_PLAYFUL.search(t) or joking(t) for t in lately)
    return "hostile" if score >= 1.5 else "unsure" if score > 0 else ""


_MISSED = re.compile(r"\b(?:(?:it|that|this) (?:was|is) (?:a |just a |clearly a |obviously a )?(?:joke|wind[- ]?up|banter|sarcasm)|(?:it|that)'?s (?:a joke|the joke|called sarcasm|sarcasm)|i(?:'?m| was) (?:only |just |clearly |obviously )?(?:joking|kidding|messing|being sarcastic|taking the (?:piss|mick)|pulling your leg|winding you up|having (?:you on|a laugh))|"
                     r"you(?:'?ve)? (?:completely |totally )?missed (?:the|my) (?:joke|point)|wh?oo+sh|(?:went |gone |flew )?(?:right |straight )?over your head|(?:just|only) (?:joking|kidding|messing)|sarcasm,? (?:mate|dave))\b", re.I)
_MEANT_IT = re.compile(r"\b(?:i(?:'?m| was)(?:n'?t| not) (?:joking|kidding|messing|being funny)|(?:it|that) (?:wasn'?t|isn'?t|was not) (?:a joke|funny)|(?:it|that)'?s not (?:a joke|funny)|i (?:actually |do )?mean(?:t)? it|i was being serious|i'?m being serious)\b", re.I)


# Words that say nothing by themselves. "Sort that out" needs something to be sorted.
_VAGUE = frozenset(w for v in ("sort fix do done doing finish change move check try look send start stop go first next last better best worse worst right wrong enough thing things stuff one ones usual normal same remind time set off ready yet good bad okay much many long which way idea "
                               "whos whats wheres hows will would could should shall can please need want get got make mate dave going happen happened know think reckon say said tell help".split()) for w in words(v) | {v})


def nothing_in_it(text: str) -> bool:
    """A question or an order that could be about anything."""
    said = re.sub(r"\bdave\b", " ", text, flags=re.I)
    asks = "?" in said or re.match(r"\W*(?:(?:so|and|but|right|ok|hey|oi|mate|can you|could you|will you|please)\W+)*(?:who|what|which|when|where|why|how|is|are|do|did|have|should|sort|fix|do|finish|change|move|check|try|send|start|stop|remind)\b", said, re.I)
    return bool(asks) and len(said.split()) <= 10 and not words(said) - _VAGUE and bool(re.search(r"\b(?:it|that|this|them|those|one|thing|usual|better|best|first|enough|should i)\b", said, re.I)) and not human.is_hello(said) and not re.search(r"\byou\b.{0,8}(?:ok|okay|good|doing|been|think|know)|\bhow(?:'?s| is) (?:it|things)|what'?s (?:up|wrong|that)|what (?:time|day|date|year) is it", said, re.I)


_WANTS = re.compile(r"^\W*(?:(?:right|ok|so|go on|dave|captain|skipper)\W+)*(?:rate|rank|name (?:me|us|a|an|my|our|your|this|three|five)|pick|choose|suggest|guess|describe|sum up|give (?:me|us) (?:a|an|some|your)|think of|come up with)\b|\b(?:go|your go|what have you got|any ideas)\W*$|\bneed (?:a|some) (?:name|ideas?|title|excuse)s?\b", re.I)
_OLD_TIMES = re.compile(r"\b(?:we(?:'?ve| have) been through|(?:like|good) old times|old(?:est)? (?:mates?|friends?|pals?)|(?:known|knew) (?:you|me|each other) (?:for )?(?:years|ages|forever|since)|back in the day|all these years|last time|(?:after )?all we'?ve)\b", re.I)


def _said_before(history, who: str) -> str:
    """What they said that he answered."""
    lines, seen = list(history)[-10:], False
    for line in reversed(lines):
        if line.mine:
            seen = True
        elif seen and line.speaker == who and not line.private:
            return re.sub(r"\s+", " ", line.text).strip(' "')[:110]
    return ""


def read(text: str, speaker: str, history=(), meant_by: Reading = Reading()) -> Mood | None:
    """The one thing about this message that most changes how a friend would answer it. `history` is the chat before it, oldest first, and `meant_by` is what it seems to be getting at."""
    history, who = list(history), speaker
    before = next((line for line in reversed(history[-4:]) if line.mine), None)
    him = about_whom(text, who, history)
    known = list(him.people) if him.sure else []
    called = f'"{him.word[:1].upper() + him.word[1:]}"'
    pointing = (f'{called} means {" and ".join(known)}. {_quoted(history, known)} ' if known else f'{called} means "{him.outside}", who has been talked about and isn\'t in this chat. ' if him.sure and him.outside else "")
    if before and (_MEANT_IT.search(text) or _MISSED.search(text)):
        earlier = _said_before(history, who)
        quote = f' "{earlier}"' if earlier else " that"
        if _MEANT_IT.search(text):
            return Mood("meant it", f"{who} meant it when {who} said{quote}, and you made a joke of it. Say sorry in a few words, then answer it properly", joking=False)
        return Mood("missed it", f"{who} didn't mean it when {who} said{quote}. It was a joke, and you took it seriously. Start by admitting it went over your head, then laugh at yourself for it", brief=True)
    if temper := meant(text, who, history):
        if temper == "unsure":
            return Mood("unsure", f"You can't tell whether {who} means that. Keep it light, and don't bite back hard", gentle=True, brief=True)
        at = next((n for n in dict.fromkeys(line.speaker for line in history[-8:] if not line.mine and line.speaker != who) if re.search(rf"\b{re.escape(n.split(' ')[0])}\b", text, re.I)), known[0] if known else "")
        return Mood("hostile", f"{who} is really angry with {at}, and it isn't banter. Don't join in, pass it on, take sides or joke about it. Say you can see {who} has had enough, and ask what happened" if at
                    else f"{who} is really angry with you, and it isn't banter. Don't insult {who} back or make a joke of it. Say something short and calm, and ask what's up", joking=False, brief=True)
    if _SERIOUS.search(text):
        return Mood("serious", f"{pointing}{who} means this seriously, so no jokes and no wind-ups. Say what you honestly think {who} should do and why, like a good friend would. Don't bring up any plans or talks from before, or make out you know more about it than {who} has said", joking=False)
    if before and _WRONG.search(text) and not joking(text):
        right = True if re.search(r"\bi (?:never |didn'?t )?(?:said|say|meant|mean|told you)\b", text, re.I) else plans.right_about(text)         # nobody knows better what they said
        verdict = {True: f"{who} is right and you got it wrong. Own up in a few words, laugh at yourself, and say it right", False: f"{who} has got that wrong, so put them right, kindly"}.get(right) or (
            f"{who} is putting you right. Unless you're certain {who} is wrong, admit it in a few words, laugh at yourself, and say the right answer. Never just repeat what you said before")
        return Mood("corrected", verdict, joking=False, brief=True)
    if told := human.frustrated(text):
        return Mood("frustrated", told, joking=False)
    if note := next((note for pattern, note in MOODS if pattern.search(text)), ""):
        return Mood("mood", note, joking="nervous" not in note, gentle="pleased" not in note and "bored" not in note)
    if _SIDES.search(text) or _THEM.search(text):
        sides = known or [n for n in dict.fromkeys(line.speaker for line in history[-8:] if not line.mine) if n == who or re.search(rf"\b{re.escape(n.split(' ')[0])}\b", text, re.I) or re.search(r"\bus\b|settle", text, re.I)][-3:]
        if len(sides) < 2:                                  # "who wins this one?" is about whoever has been at it
            sides = list(dict.fromkeys(line.speaker for line in history[-8:] if not line.mine))[-3:]
        heard = [n for n in sides if len(words(_last_words(history, n))) >= 2]
        if len(heard) < 2:                                  # nothing to judge, and a small model makes an argument up
            return Mood("no idea", (f"You've only heard {heard[0]}'s side of this: {_quoted(history, heard)} Say so, and ask for the other side" if heard else f"You don't know what this is about, because nobody has said. Ask {who} what it is") + " before you pick anybody. Don't make anything up", brief=True)
        return Mood("sides", f"{pointing if known else _quoted(history, sides) + ' '}They want you to choose, so pick one by name and give one good reason. Don't sit on the fence".strip())
    if _TELL.search(text) and him.word and not him.sure and (him.people or him.outside):
        might = [*him.people, *([f'"{him.outside}"'] if him.outside else [])]
        return Mood("which one", f"You can't tell who {called.lower()} is: it could be {' or '.join(might)}. Ask {who} which, in a few words. Don't guess", brief=True)
    if _TELL.search(text) and him.sure and him.outside:
        return Mood("telling", f"{pointing}Say what you'd tell them if they were here")
    if known and _TELL.search(text):
        message = re.search(rf"\b{re.escape(him.word)}\s+(?:to|that|he'?s|she'?s|they'?re)\b.{{2,80}}", text, re.I)
        message = re.sub(r"[?!.\s]+$", "", re.sub(rf"^{re.escape(him.word)}\s+", "", message[0], flags=re.I)) if message else ""
        return Mood("telling", pointing + (f"Turn to {known[0]} and tell {known[0]} {message}, in your own words" if message else f"{_quoted(history, [who])} Turn to {known[0]} and take {who}'s side".strip()) + f'. Start with "{known[0]},"', to=known[0], brief=True)
    if _ROAST.search(text):
        return Mood("roast", f"{who} has asked for it, so take the mick out of {who}, about something in the chat or in these brackets. If there's nothing, go for the sort of person who asks a pilot to insult them. Don't make up anything {who} did or owns")
    if _FUNNY.search(text):
        # The two things in it are picked here, or it's always Chardonnay teaching Kevin something. What happens is up to him.
        return Mood("funny", f"Tell {who} something daft that has just happened at home with {random.choice(_AT_HOME)} and {random.choice(_INVOLVING)}: what happened, then the funny bit last")
    if _HOW_ON_EARTH.search(text) and (others := [n for n in dict.fromkeys(line.speaker for line in reversed(history[-6:]) if not line.mine and line.speaker != who)]):
        return Mood("laughing at", f"Take the mick out of {others[0]}, who has managed to {_HOW_ON_EARTH.search(text)['did'].strip(' ?!.')}. Say it to both of them")
    just_now = " ".join(line.text for line in history[-3:] if line.speaker == who and not line.mine) if len(text.split()) <= 4 and not (history and history[-1].mine) else ""        # "nobody asked me out", then "anyway. alright Dave"
    if _LOW.search(text) or _LOW.search(just_now):
        return Mood("low", f"{who} sounds a bit low. Be kind. You don't know anything about it, so don't guess: ask {who} one thing about it", joking=False, brief=True)
    if _BYE.search(text) and len(text.split()) <= 14 and "?" not in text:
        return Mood("leaving", f"{who} is off now, so say bye in a few words and don't ask anything", brief=True)
    if (harry := about_harry(text, meant_by)) and not human.about_his_mind(text):
        return Mood("harry", harry.format(who=who), brief=True)
    if meant_by.kind in ("innuendo", "flirting") and not human.about_his_mind(text):       # "you can land on my runway any time" has the look of a wind-up
        return Mood("getting at", meant_by.note(who, text), brief=True)
    if _TEASE.search(text) and not human.about_his_mind(text):
        return Mood("teasing", f"That's a friendly wind-up, and it's about you. Give it back: one quick comeback about {who}, picking up on the words {who} just used. Don't agree with it, explain it or be nice about it", brief=True)
    if view := disagrees(text):
        return Mood("disagrees", f"You don't agree: {view}. Tell {who} so, with one reason, and don't give way")
    if meant_by.kind and not human.about_his_mind(text):
        return Mood("getting at", pointing + meant_by.note(who, text), joking=meant_by.kind not in GENTLE, gentle=meant_by.kind in GENTLE, brief=True)
    if human.probably_sarcastic(text):
        return Mood("moaning", f"{who} is moaning about that, so moan along about that exact thing")
    if _AGREE.search(text):
        return Mood("agree?", f"{pointing}Say whether you really agree, and give one reason. Don't agree just to be nice")
    if _GLAD.search(text) or re.search(r"!{2,}\s*$", text) and "?" not in text:
        return Mood("glad", f"{who} is pleased about this. Be pleased for them first, then be cheeky")
    if joking(text):
        return Mood("joking", f"{pointing}{who} is having a laugh, so play along with it")
    if _BOAST.search(text):
        return Mood("boasting", f"{who} is showing off, so bring them down a peg")
    if not any(len(words(line.text) - _VAGUE) for line in history[-6:]) and nothing_in_it(text):
        return Mood("what", f"You don't know what {who} means, because nobody has said. Ask {who} what, in a few words, and be cheeky about it. Don't pretend to know", brief=True)
    if _WANTS.search(text):
        return Mood("wants something", f"{who} wants you to come up with something, so give an actual answer, straight off, and make it a daft one")
    if _OLD_TIMES.search(text):
        return Mood("old times", f"{who} is on about old times. You've got no memory of any, so play along without saying anything that happened")
    if pointing:
        return Mood("pointing", pointing.strip() + (f" Take the mick out of {known[0]} for it" if len(known) == 1 and _SHOWING.search(text) else ""))
    return None
