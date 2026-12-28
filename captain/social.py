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
from .character import disagrees
from .index import words
from .recall import MOODS, joking

GREETING = (r"(?:(?:hey|hi|hiya|hello|oi|ok|okay|yo|so|right|al{1,2}right|all\s+right|alrite|now\s+then|ey\s+up|wotcha|sup|how\s+do"
            r"|(?:good\s+)?(?:morning|afternoon|evening|night)|evenin|mornin|cheers|ta|thanks|thank\s+you|nice\s+one|welcome\s+back)[\s,]+)?")
EXCLAIMS = r"(?:oh\s+\w+|well\s+done|brilliant|lovely|great|superb|perfect|no|nope|yes|yeah|yep|nah|come\s+on|good\s+(?:job|one|lad)|bloody\s+hell|fuck(?:ing)?\s+(?:hell|off|sake)|piss\s+off|give\s+over|behave|sorry|please|listen|honestly)"
QUOTE = re.compile(r"^(?:\s*>[^\n]*\n)+(?=\s*\S)")         # lines quoted at the top of a message, before what somebody actually says
_PARTING = r"(?:cheers|thanks|thank you|ta|good ?night|night(?: night)?|morning|afternoon|evening|hi|hiya|hello|hey|alright|sorry|welcome back|nice one|well done|good luck|happy birthday|see (?:you|ya)(?: later| tomorrow)?|bye|love (?:you|ya)|miss(?:ed)? (?:you|ya))"


_ABOUT_HIM = frozenset("about with to and for like love loves hate hates is was called named my mate friend the by from of than or at vs versus against tell told ask asked poor old big little uncle our a an another see saw met not as blame blames "
                       "know knows get got let make made if when that's he's it's thank said says say think thinks reckon hear heard meet watch even only just dear hi-viz".split())


# Who is it for? --------------------------------------------------------------------------------------------------
def _either(names) -> str:
    return "|".join(sorted(map(re.escape, names), key=len, reverse=True)) or r"(?!)"


def called_by_name(text: str, names: set[str]) -> bool:
    """'Captain, why...', 'hey cap ...', '..., captain?' or 'right, night Dave', but not 'the captain said'."""
    text, either = QUOTE.sub("", text).strip(), _either(names)
    start = rf"{GREETING}@?(?:{either})\b(?!['’]|\s+(?:of|was|is|had|said|on)\b)"
    if re.match(start, text, re.I) or re.match(rf"{EXCLAIMS},?\s+(?:{either})\s*(?:[,.!?]|$)", text, re.I):
        return True
    if re.search(rf"(?:,\s*|(?<!the )\b{_PARTING}\s+)(?:{either})\s*[?!.\s]*$", text, re.I):
        return True
    # Nobody types the comma in "not a great day today Dave". His own name on the end counts, unless the word before it makes him the subject: "me and Dave", "I blame Dave".
    his = _either({n for n in names if n.casefold() not in ("captain", "skipper")})
    ending = re.search(rf"(?:(?P<before>[\w'’]+)\s+)(?:{his})(?:\s*[?!.\s]*$|,\s+\w|\s+(?:get in|come on|look at (?:this|that)|help)\b)", text, re.I)
    return bool(ending) and ending["before"].casefold().replace("’", "'") not in _ABOUT_HIM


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
                    r"\bcall yourself a\b|\bshut up\b|\bok(?:ay)? (?:boomer|grandad)\b|\bnobody asked\b|\bwho asked you\b|\bbet you (?:can'?t|couldn'?t|cried|crashed|still)\b|\byou (?:couldn'?t|can'?t) (?:land|fly|park|drive|cook|count|find|hit)\b", re.I)
_SERIOUS = re.compile(r"\b(?:being serious|be serious|serious(?:ly)? (?:question|though|now|for a)|(?:in |in all )seriousness|no jokes?|not joking|i'?m (?:not kidding|serious)|genuine(?:ly)? (?:question|asking|need|want)|honest (?:advice|opinion|answer)|(?:can|could) i (?:ask|talk to) you (?:about )?(?:something|summat)|need (?:some |your )?(?:proper )?advice)\b", re.I)
_WRONG = re.compile(r"^\W*(?:(?:dave|mate|er+|um+|hang on|hold on|no|nah|nope|but)\b[\s,.!]*){0,3}(?:(?:that|this)(?:'?s| is) (?:wrong|not (?:right|true|it)|incorrect|rubbish|bollocks|bullshit|nonsense)|(?:that|this) isn'?t (?:right|true|it)|you(?:'?re| are|r) wrong|you(?:'ve)? got (?:that|it) wrong|wrong\b|"
                    r"(?:it|he|she|that)(?:'?s| is) (?:not|actually)\b|(?:it|he|she) isn'?t\b|actually\b.{0,12}\b(?:it|he|she|that)(?:'?s| is)\b|i (?:never )?said\b|i didn'?t say)", re.I)
_SIDES = re.compile(r"\bwho(?:'?s| is| was| do you (?:reckon|think) (?:is|was))? (?:right|wrong|in the right|winning|won (?:that|this))\b|\bwho (?:wins|won)\b(?=.{0,12}\b(?:argument|this|that|it|one)\b|\W*$)|\bsettle (?:this|it|an? argument)\b|\bwhose side\b|\bwhich (?:one )?of (?:them|us|these two|the two)\b|\b(?:me|\w+) or (?:me|him|her)\b|\bback me up\b|\bam i (?:right|wrong)\b", re.I)
_AGREE = re.compile(r"\b(?:agree(?:d)?|don'?t you (?:think|agree|reckon)|right|innit|yeah)\s*\?+\s*$|\b(?:do|don'?t) you agree\b|\bi (?:reckon|think)\b.*\?\s*$", re.I)
_TELL = re.compile(r"\b(?:tell|remind|warn|ask|slap|sort) (?P<who>him|her|them|(?:this|that) (?:lad|one|guy|girl|idiot|clown|fella|bloke|muppet|man|woman))\b", re.I)
_THIRD = re.compile(r"\b(?P<who>him|her|he|she|(?:this|that) (?:lad|guy|girl|idiot|clown|fella|bloke|muppet|man|woman))\b(?:'s)?", re.I)
_THEM = re.compile(r"\b(?:which|who|either|neither|both|one) (?:one )?of (?P<who>them|these two|the two|this lot)\b", re.I)
_LOW = re.compile(r"\b(?:(?:bad|rough|shit|shite|crap|awful|horrible|long old|rubbish) (?:day|week|night|time)|not (?:(?:been )?a (?:great|good) (?:day|week|night|one)|great|good|too good|feeling (?:great|it))(?! (?:at|for|enough|with)\b)|been better|feeling (?:down|low|rough|shit|crap|sorry for myself)|miss (?:him|her|them|home|my \w+)|gutted|feel(?:ing)? (?:like )?(?:shit|crap)|can'?t be bothered with (?:anything|life|people))\b", re.I)
_GLAD = re.compile(r"\b(?:yess+|get in|woo+(?:hoo)?|omg|oh my god|can'?t wait|buzzing|so (?:excited|happy|chuffed)|guess what|finally|we won|i won|i passed|got (?:the|my) \w+|it (?:worked|works)|best (?:day|night|week) ever)\b", re.I)
_ROAST = re.compile(r"\b(?:roast|insult|slag (?:me |us )?off|take the (?:piss|mick) (?:out of|with)|mock|do your worst (?:on|to|with)) ?(?:me|us|my \w+)?\b(?=\W*$|.{0,20}\b(?:me|please|then|go on)\b)", re.I)
_FUNNY = re.compile(r"\b(?:tell|give|say) (?:me|us) (?:something|summat) (?:funny|daft|stupid|silly|good)\b|\b(?:make|cheer) (?:me|us) (?:laugh|smile|up)\b|\b(?:tell|give|got) (?:(?:me|us) )?(?:a|any|some|another|your best|one more) (?:\w+ )?(?:story|stories|jokes?)\b|\bentertain (?:me|us)\b", re.I)
_SHOWING = re.compile(r"\b(?:excuses?|believe|heard|hear|see|seen|look at|(?:the )?state of|get a load|listen to|what (?:is|has|did) (?:he|she) (?:like|done|do))\b", re.I)
_AT_HOME = ("Harry", "Harry", "Chardonnay", "Kevin McNugget", "Barry Biscuit")
_INVOLVING = ("the washing machine", "a wheelie bin", "the school run", "next door's cat", "the hoover", "a paddling pool", "the airing cupboard", "a multipack of crisps", "the smart speaker", "your good hoodie", "the car wash", "a tin of paint", "the self-checkout",
              "the loft", "a bath toy", "your captain's hat", "the parents' evening", "a trampoline", "the wi-fi", "a birthday cake", "the bus", "a traffic cone", "the air fryer", "a school play", "the garden hose")
_HOW_ON_EARTH = re.compile(r"\bhow (?:do|does|can|did|the (?:hell|fuck) (?:do|does|did)|on earth (?:do|does|did)) (?:you|anyone|anybody|someone|he|she|they) (?:even |actually |manage to |somehow )*(?P<did>(?:burn|lose|crash|break|fail|forget|miss|mess|cock|fuck|ruin|drop|get lost|fall)\b[^.?!\n]{0,60})", re.I)
_BYE = re.compile(r"\b(?:good ?night|night night|nighty night|(?:off|going|heading|time) (?:to|for) bed|bed ?time|(?:gotta|got to|have to) (?:go now|shoot|run)|i'?m (?:off(?= (?:now|then|out)\b|\W*$|[,.!])|going now)|see (?:you|ya) (?:later|tomorrow|soon)|speak (?:later|tomorrow)|catch (?:you|ya) later|laters?|bye)\b|\bnight,? (?:dave|mate|all|lads|everyone|skip(?:per)?)\W*$", re.I)
_BOAST = re.compile(r"\b(?:smug|unlike some|jealous|beat that|read it and weep|easy (?:peasy|life)|as per usual|natural(?:ly)? (?:talented|gifted)|i'?m (?:just )?(?:that good|the best|a legend|a genius)|genius,? me)\b", re.I)


def _last_words(history, who: str, most: int = 90) -> str:
    """What somebody has just said that says the most, for a model that can't be trusted to match people to lines."""
    lines = [line.text for line in history[-10:] if line.speaker == who and not line.mine and not line.private and line.text]
    best = max(lines, key=lambda t: len(words(t)), default="")            # the first of them, if there's nothing in it
    best = re.sub(r"\s+", " ", re.split(r"(?<=[.!?])\s", best)[0]).strip(' "')
    return best if len(best) <= most else best[:most].rsplit(" ", 1)[0]


def _quoted(history, people) -> str:
    return " ".join(f'{who} said "{said}".' for who in people if (said := _last_words(history, who)))


def about_whom(text: str, speaker: str, history) -> tuple[str, list[str]]:
    """What "him" or "them" stands for here: (the word used, who it means), from whoever has just been talking."""
    lately = list(dict.fromkeys(line.speaker for line in reversed(history[-8:]) if not line.mine and line.speaker != speaker))
    if (them := _THEM.search(text)) and len(lately) > 1:
        return them["who"], list(reversed(lately[:2])) if them["who"].lower() != "this lot" else list(reversed(lately))
    if (one := _TELL.search(text) or _THIRD.search(text)) and lately and (one["who"].lower() != "them" or len(lately) == 1):
        # Someone named in the same breath is a better guess than whoever spoke last. "Leo's late, tell him" is about Leo.
        named = re.search(r"\b[A-Z][a-z]{2,}\b(?=.{0,60}\b" + re.escape(one["who"]) + r"\b)", re.sub(r"^\W*(?:dave|captain|skipper)\W*", "", text, flags=re.I))
        if not named:
            return one["who"], lately[:1]
    return "", []


def read(text: str, speaker: str, history=()) -> Mood | None:
    """The one thing about this message that most changes how a friend would answer it. `history` is the chat before it, oldest first."""
    history, who = list(history), speaker
    before = next((line for line in reversed(history[-4:]) if line.mine), None)
    word, meant = about_whom(text, who, history)
    pointing = f'"{word[:1].upper() + word[1:]}" means {" and ".join(meant)}. {_quoted(history, meant)} ' if meant else ""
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
        sides = meant or [n for n in dict.fromkeys(line.speaker for line in history[-8:] if not line.mine) if n == who or re.search(rf"\b{re.escape(n.split(' ')[0])}\b", text, re.I) or re.search(r"\bus\b|settle", text, re.I)][-3:]
        if len(sides) < 2:                                  # "who wins this one?" is about whoever has been at it
            sides = list(dict.fromkeys(line.speaker for line in history[-8:] if not line.mine))[-3:]
        return Mood("sides", f"{pointing or _quoted(history, sides) + ' '}They want you to choose, so pick one by name and give one good reason. Don't sit on the fence".strip())
    if meant and _TELL.search(text):
        message = re.search(rf"\b{re.escape(word)}\s+(?:to|that|he'?s|she'?s|they'?re)\b.{{2,80}}", text, re.I)
        message = re.sub(r"[?!.\s]+$", "", re.sub(rf"^{re.escape(word)}\s+", "", message[0], flags=re.I)) if message else ""
        return Mood("telling", pointing + (f"{who} wants you to tell {meant[0]} {message}, so do it in your own words, talking straight to {meant[0]}" if message else f"Take {who}'s side and say it straight to {meant[0]}"), to=meant[0], brief=True)
    if _ROAST.search(text):
        return Mood("roast", f"{who} has asked for it, so take the mick out of {who}, about something in the chat or in these brackets. If there's nothing, go for the sort of person who asks a pilot to insult them. Don't make up anything {who} did or owns")
    if _FUNNY.search(text):
        # The two things in it are picked here, or it's always Chardonnay teaching Kevin something. What happens is up to him.
        return Mood("funny", f"Tell {who} something daft that has just happened at home with {random.choice(_AT_HOME)} and {random.choice(_INVOLVING)}: what happened, then the funny bit last")
    if _HOW_ON_EARTH.search(text) and (others := [n for n in dict.fromkeys(line.speaker for line in reversed(history[-6:]) if not line.mine and line.speaker != who)]):
        return Mood("laughing at", f"Take the mick out of {others[0]}, who has managed to {_HOW_ON_EARTH.search(text)['did'].strip(' ?!.')}. Say it to both of them")
    if _LOW.search(text):
        return Mood("low", f"{who} sounds a bit low. Be kind. You don't know anything about it, so don't guess: ask {who} one thing about it", joking=False, brief=True)
    if _BYE.search(text) and len(text.split()) <= 14 and "?" not in text:
        return Mood("leaving", f"{who} is off now, so say bye in a few words and don't ask anything", brief=True)
    if _TEASE.search(text) and not human.about_his_mind(text):
        return Mood("teasing", f"That's a friendly wind-up, and it's about you. Give it back: one quick comeback about {who}, picking up on the words {who} just used. Don't agree with it, explain it or be nice about it", brief=True)
    if view := disagrees(text):
        return Mood("disagrees", f"You don't agree: {view}. Tell {who} so, with one reason, and don't give way")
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
    if pointing:
        return Mood("pointing", pointing.strip() + (f" Take the mick out of {meant[0]} for it" if len(meant) == 1 and _SHOWING.search(text) else ""))
    return None
