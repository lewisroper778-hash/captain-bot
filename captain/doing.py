"""Works out whether somebody wants something done, or only wants to talk about it, and what.

"Enhance this", "it's well dark, that" and "make it bigger for my telly" all want a picture changed. "What plane's this?" wants one looked at. "How does upscaling work?" wants a chat. The words overlap
too much for a list of them to tell these apart, so the little model that finds memories compares what was said with written examples of each (evaluation/what_they_want.py). Only details with one
right reading, like 4K or 90 degrees, are read by rules.

It also knows what he can really do. He's told, and what he says he has done is checked against what he did.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from . import learned
from .pictures import Step

SURE, FAIR = 0.6, 0.42
PICTURE = re.compile(r"\b(?:pic(?:ture)?s?|photo(?:s|graphs?)?|images?|img|selfies?|screenshots?|screen ?grabs?|snaps?|pics|wallpaper|logo|scan)\b", re.I)
POINTS = re.compile(r"\b(?:this|that|it|these|those|them|one|last)\b", re.I)
_HINTS = {
    "enhance": r"\benhanc\w*|inhanc\w*|\bimprov\w*|\bbetter\b|\bnicer\b|\bquality\b|\bhd\b|\bpolish|\btouch \w+ up|\bpop\b|\brescue\b|\bsave this photo", "size": r"\b(?:up|down)?scal\w*|\bresolution\b|\bres\b|\b(?:big|large|small)\w*|\benlarg\w*|\bblow \w+ up|\b\d{3,4} ?(?:p|px|x)|\b[248]k\b|\bresiz\w*|\bdouble\b|\btwice\b|\bfull hd\b|\bpixels?\b",
    "sharper": r"\bsharp\w*|\bblurr?\w*|\bfocus\b|\bfuzz\w*|\bcrisp\w*|\bsoft\b|\bclearer\b|\bunblur|\bdeblur", "cleaner": r"\bgrain\w*|\bnois[ey]\w*|\bspeck\w*|\bblock\w*|\bblotch\w*|\bdenois\w*|\bcompression\b", "brighter": r"\bbright\w*|\blight(?:en\w*|er)\b|\bdark\b|\bunder-?expos\w*|\bexposure up|\bgloomy\b|\bmurky\b|\b(?:so|too|how|bit|really|very|dead|well) dim\b|\bcan'?t see\b",
    "darker": r"\bdark(?:en\w*|er)\b|\btoo bright\b|\bover-?expos\w*|\bblown out\b|\bdim (?:it|this|that|the)\b", "contrast": r"\bcontrast\b|\bflat\b|\bwashed out\b|\bhaz[ey]\w*|\bpunch\w*|\bfaded\b", "softer": r"\bless contrast\b|\bharsh\b|\bstark\b|\bcontrasty\b", "balance": r"\btint\b|\bwhite balance\b|\bcolou?rs? (?:look|are|is) (?:off|wrong)|\b(?:gone|all|too|looks?) (?:orange|yellow|green|blue)\b|\bcorrect\b|\bnatural\b",
    "warmer": r"\bwarm\w*|\bcos(?:y|ier)\b|\bgolden\b", "cooler": r"\bcool\w*|\bcold\w*|\bicy\b|\bbluer\b", "colour": r"\bcolou?r\w*|\bsaturat\w*|\bvibran\w*|\bvivid\b|\bdull\b|\bdrab\b", "muted": r"\bless (?:satur|colou?r)\w*|\bmut(?:e|ed)\b|\bdesaturat\w*|\bgarish\b|\btone\b.{0,20}\bdown\b", "grey": r"\bblack (?:and|&|n) white\b|\bb ?(?:&|n|and) ?w\b|\bgr[ea]y ?scale\b|\bmonochrome\b",
    "sepia": r"\bsepia\b|\bvintage\b|\bold[- ]?tim\w+|\b19[0-4]\ds\b|\bold photo\b", "blur": r"\bblur\b", "restore": r"\brestor\w*|\bold\b|\brepair\b|\b19\d\d\b|\bfaded\b|\bback to life\b", "crop": r"\bcrop\w*|\bsquare\b|\b\d{1,2}:\d{1,2}\b|\btrim\b|\bcut\b|\bchop\b|\bzoom\b|\bhalf\b|\bmiddle\b|\bside off\b", "turn": r"\brotat\w*|\bsideways\b|\bupside down\b|\bright way up\b|\bclockwise\b|\bdegrees\b|\bon its side\b|\bturn\b",
    "flip": r"\bflip\w*|\bmirror\w*|\bbackwards\b|\bback to front\b|\breverse\b", "words": r"\bcaption\b|\btext\b|\bwrite\b|\bwords?\b|\bmeme\b|\bsay(?:s|ing)\b|[\"“”]", "format": r"\b(?:png|jpe?g|webp)\b", "lighter file": r"\b\d+ ?[mk]b\b|\bfile size\b|\bcompress\b|\bsmaller\b|\btoo big\b|\bsquash\b"}
_HINTS = {k: re.compile(v, re.I) for k, v in _HINTS.items()}
_NEEDS_A_PAINTER = re.compile(r"\b(?:remov\w*|erase|get rid of|take (?:the|that|him|her|them|my|out)|photoshop|replace|swap|add(?!\s+(?:some |more |a bit of |a )?(?:contrast|colou?r|text|caption|words?|light))|put (?:me|him|her|us|them|harry|a|an)|cut (?:me|him|her|us) out|colou?ri[sz]e|turn (?:this|it|me|him|her) into|animat\w*|cartoon|background|beard|smile|watermark|teeth|spots)\b", re.I)
_FROM_NOTHING = re.compile(r"\b(?:draw|paint|sketch|generate|design|imagine|knock (?:me )?up)\b|\b(?:make|create|do|want)\b.{0,12}\b(?:a|an|some|me)\b.{0,25}\b(?:picture|image|logo|avatar|poster|banner|drawing|art|cartoon|wallpaper)\b", re.I)
_ASKS = re.compile(r"\?|^\W*(?:what|whats|which|who|where|why|how|is|are|does|do|did|has|any idea|thoughts|rate|describe|tell me)\b", re.I)
_CAN_YOU = re.compile(r"^\W*(?:dave\W+)?(?:can|could|do|are|if|would) (?:you|u|i)\b|\byou (?:able|capable|any good)\b|\bwhat (?:can|could|are|else) (?:you|u|your)\b", re.I)
_THIS = re.compile(r"\b(?:this|that|it|these|my|the)\b", re.I)
_OUT_THERE = re.compile(r"^\W*(?:(?:can|could|will|would) (?:you|u) |please |just |go and |pls )?(?:remind|set|wake|give me a shout|order|book|email|e-mail|text|ring|phone|call|play|join|come in|ban|unban|kick|boot|mute|unmute|time \w+ out|delete|clear|pin|make (?:me an? (?:admin|mod)|a (?:new )?(?:channel|poll|role))|change (?:my|the) (?:nick\w*|name|server|channel)|rename|lock|turn (?:the|my|on|off)|switch|"
                        r"restart|reboot|shut|start (?:a|the|my)|stop the|install|download|update|buy|pay|transfer|post|tweet|upload|print|record|stream|save (?:this|that|it) to|log in|open (?:the|my|up|spotify|chrome)|skip|send|message|tell every\w+|ping|let me know when|invite|add (?:it|that|\w+) to|put (?:it|that|a) \w+ ?in|check my|move (?:us|them|him))\b", re.I)


# What a whole picture has. Anything else that somebody wants something done to, such as a lamp post or a hat, is in the picture, and would have to be painted.
_WHOLE = frozenset("""picture pic photo photograph image screenshot selfie shot snap one thing lot whole colour color colours colors contrast brightness exposure saturation grain noise blur light lights lighting shadow shadows dark size
    resolution res quality edges edge side sides left right top bottom middle centre half corner detail details tint temperature balance focus sharpness file format version caption text words word bit bits way same original old new yellow
    orange blue green red speckles dots blotches artefacts compression haze highlights blacks whites white black crop square mirror wallpaper png jpg jpeg webp favour hand minute sec second go try touch lift boost look pop punch
    glow makeover once over little tiny lot tad smidge fraction bigger smaller brighter darker better nicer lighter sharper clearer warmer cooler wash works telly tv monitor screen wall desktop phone discord instagram profile print poster
    writing flash sun res pixels degrees clockwise fuzz fuzziness softness gloom murk sepia vintage monochrome greyscale grayscale bw hd uhd enhancer enhance enhancement treatment magic""".split())
_AIMED = re.compile(r"\b(?:the|his|her|my|their|our|its|a|an|that|some|him|them|another)\s+((?:\w+\s+){0,2}?\w+)", re.I)
_MADE_INTO = re.compile(r"\b(?:in)?to an? (?!square|png|jpe?g|webp|mirror|\d)\w+|\bas an? (?!png|jpe?g|webp|file)\w+|\blike an? (?!mirror|old|proper)\w+|\b(?:make|give|turn|get|put|do) (?:me|him|her|us|them|harry)\b", re.I)


def _aims_at_a_thing(text: str) -> bool:
    return any(not {w.lower() for w in found[1].split()} & _WHOLE for found in _AIMED.finditer(text))


def signs(text: str) -> list[float]:
    """What the word lists make of it, as hints to go with what it means."""
    return [float(bool(found)) for found in (PICTURE.search(text), any(h.search(text) for h in _HINTS.values()), _NEEDS_A_PAINTER.search(text), _FROM_NOTHING.search(text), _ASKS.search(text), _CAN_YOU.search(text), _THIS.search(text), _OUT_THERE.search(text), len(text.split()) <= 3, _aims_at_a_thing(text), _MADE_INTO.search(text), _aims_at_a_thing(text) and not _ASKS.search(text) and not re.match(r"\W*(?:i|my|the|our|is|that|this|it|he|she|we|they)\b", text, re.I))]


def hints(text: str) -> list[float]:
    return [float(bool(h.search(text))) for h in _HINTS.values()]


@dataclass(frozen=True)
class Want:
    """What they want. `kind` is change, look, make, cannot, discuss, able, act or talk."""
    kind: str = "talk"
    sure: float = 0.0
    steps: tuple[Step, ...] = ()
    all: dict = field(default_factory=dict, compare=False)

    def chance(self, *kinds: str) -> float:
        return sum(self.all.get(k, 0.0) for k in kinds)


def read(text: str, vector, picture: bool = False) -> Want:
    """`vector` is what the message means, and `picture` is whether there's one there that it could be about. The steps are only worked out when it's a picture they want changed."""
    found = learned.scores("picture" if picture else "wanting", vector, signs(text))
    if not found:
        return Want()
    kind = max(found, key=found.get)
    return Want(kind, found[kind], steps(text, vector) if found.get("change", 0.0) >= 0.2 else (), found)


def steps(text: str, vector) -> tuple[Step, ...]:
    """Everything they want done to it, with how much and how big."""
    much, found = amount(text), []
    likely = {name: 1 / (1 + pow(2.718281828, -total)) for name, total in learned.sums("steps", vector, hints(text)).items()}
    size, shape, angle, words, kind, weight = (f(text) for f in (_size, _shape, _angle, _caption, _format, _file_size))
    told = {"size": size, "crop": shape, "turn": angle, "words": words, "format": kind, "lighter file": weight}
    for name, chance in likely.items():
        if name in ("words", "format") and not told[name]:          # there's nothing to do without the words, or the kind
            continue
        if chance >= (0.35 if told.get(name) else 0.5):
            found.append((chance, Step(name, much, told.get(name) or ())))
    best = max((c for c, _ in found), default=0.0)
    if not found and likely:
        name = max(likely, key=likely.get)
        found = [(likely[name], Step(name, much, told.get(name) or ()))] if likely[name] >= 0.25 and not (name in ("words", "format") and not told[name]) else [(0.0, Step("enhance", much))]
    kept = {step.name: step for chance, step in found if chance >= 0.6 * best or told.get(step.name)}
    for one, other in _EITHER:                                      # it can't be both, so it's the likelier
        if one in kept and other in kept:
            kept.pop(one if likely.get(one, 0) < likely.get(other, 0) else other)
    # Two things in one breath read like whichever is the stronger, so "make it grey and flip it" was only flipped. These can't mean anything else, so they always count.
    plainly = {name for name, sign in _PLAINLY.items() if sign.search(text)}
    if "flip" in plainly and "turn" not in plainly:
        kept.pop("turn", None)
    elif "turn" in plainly and "flip" not in plainly:
        kept.pop("flip", None)
    for name in plainly - set(kept):
        kept[name] = Step(name, much, told.get(name) or ())
    if len(kept) > 1 and "enhance" in kept and not re.search(r"\benhanc\w*|\bimprov\w*|\bas well\b|\band\b", text, re.I):
        kept.pop("enhance")                                         # "make it better, it's too dark" is about the dark
    return tuple(kept.values())


_PLAINLY = {"flip": re.compile(r"\b(?:flip|mirror(?!ed? (?:finish|selfie)))\b(?! phone)", re.I), "turn": re.compile(r"\brotat\w+|\bupside[- ]?down\b|\bsideways\b|\b(?:turn|spin) (?:it|this|that|the \w+) (?:round|around|left|right|clockwise|anti|90|180|to the|the (?:right|other) way)", re.I),
            "grey": re.compile(r"\b(?:black ?(?:and|&|n|'n') ?white|b ?& ?w|gr[ea]y ?scale)\b", re.I), "crop": re.compile(r"\bcrop", re.I)}
_EITHER = (("brighter", "darker"), ("contrast", "softer"), ("warmer", "cooler"), ("colour", "muted"), ("colour", "grey"), ("sharper", "blur"), ("size", "lighter file"), ("balance", "colour"), ("grey", "sepia"), ("turn", "flip"), ("restore", "sepia"), ("restore", "enhance"), ("cleaner", "enhance"), ("sharper", "enhance"), ("brighter", "enhance"))


def amount(text: str) -> float:
    if re.search(r"\b(?:a (?:little|tiny|wee|tad)|(?:tiny|little|wee) bit|slight\w*|(?:just )?a (?:touch|smidge)|subtl\w*|not too much|gently?|bit (?:more|less))\b", text, re.I):
        return 0.55
    return 1.6 if re.search(r"\b(?:a lot|loads|lots|much|way|far|really|proper|massively|tons|as (?:much|bright|sharp) as|full|max(?:imum)?|even)\b", text, re.I) else 1.0


def _number(word: str) -> float:
    return {"two": 2, "twice": 2, "double": 2, "three": 3, "triple": 3, "treble": 3, "four": 4, "half": 0.5}.get(word.lower()) or float(word)


def _size(text: str) -> tuple:
    if found := re.search(r"\b(\d{2,5})\s*(?:x|×|by)\s*(\d{2,5})\b", text, re.I):
        return ("exact", int(found[1]), int(found[2]))
    if re.search(r"\b(?:4k|uhd|2160p?|ultra ?hd|8k)\b", text, re.I):
        return ("4K",)
    if re.search(r"\b(?:2k|qhd|1440p?|quad hd)\b", text, re.I):
        return ("2K",)
    if re.search(r"\b(?:1080p?|full ?hd|fhd)\b", text, re.I):
        return ("1080p",)
    if found := re.search(r"\b(\d{2,5})\s*(?:px|pixels?)?\s*(wide|across|width|tall|high|height)\b", text, re.I):
        return ("wide" if found[2].lower() in ("wide", "across", "width") else "tall", int(found[1]))
    if found := re.search(r"\b(?:x\s?(\d)|(\d(?:\.\d)?)\s?x|(\d(?:\.\d)?|two|three|four)\s+times|(double|twice|triple|treble))\b", text, re.I):
        return ("times", min(8.0, _number(next(g for g in found.groups() if g))))
    if re.search(r"\bhalf (?:the )?(?:size|as big)\b|\bhalve\b", text, re.I):
        return ("times", 0.5)
    if re.search(r"\b(?:smaller|shrink|reduce|scale \w+ down|downscale)\b", text, re.I) and not re.search(r"\b(?:file|[mk]b)\b", text, re.I):
        return ("times", 0.5)
    if re.search(r"\b(?:wallpaper|desktop|background|monitor|screen|poster|print)\b", text, re.I) and re.search(r"\b(?:big|small|size|fit|res)\w*", text, re.I):
        return ("4K",) if re.search(r"\b(?:poster|print)\b", text, re.I) else ("1080p",)
    return ()


def _shape(text: str) -> tuple:
    if found := re.search(r"\b(\d{1,2})\s*(?::|by|x)\s*(\d{1,2})\b", text, re.I):
        return ((int(found[1]), int(found[2])),) if int(found[1]) and int(found[2]) else ()
    if re.search(r"\bsquare\b|\b(?:profile|avatar)\b", text, re.I):
        return ((1, 1),)
    if re.search(r"\bwide ?screen\b", text, re.I):
        return ((16, 9),)
    side = re.search(r"\b(left|right|top|bottom|middle|centre|center)\b", text, re.I)
    if not side:
        return ()
    side = {"centre": "middle", "center": "middle"}.get(side[1].lower(), side[1].lower())
    if side == "middle":
        return ("middle", 0.6)
    half = bool(re.search(r"\bhalf\b", text, re.I))
    goes = re.search(r"\b(?:off|out|remove|lose|get rid of|chop|cut|take|trim|without)\b", text, re.I) and not re.search(r"\b(?:just|only|keep|so it'?s)\b", text, re.I)
    return ({"left": "right", "right": "left", "top": "bottom", "bottom": "top"}[side], 0.5 if half else 0.75) if goes else (side, 0.5)


def _angle(text: str) -> tuple:
    if re.search(r"\bupside[- ]?down\b|\b180\b", text, re.I):
        return (180,)
    back = re.search(r"\b(?:anti|counter)[- ]?clockwise\b|\b(?:to the )?left\b", text, re.I)
    found = re.search(r"\b(90|270)\b", text)
    return ((360 - int(found[1]) if back else int(found[1])) if found else 270,) if found or back else (90,) if re.search(r"\bclockwise\b|\bright\b(?! way)", text, re.I) else ()


def _caption(text: str) -> tuple:
    where = "top" if re.search(r"\b(?:at|on|across|along) the top\b", text, re.I) else "bottom"
    if found := re.search(r"[\"“”]([^\"“”]{1,120})[\"“”]|(?<!\w)['‘]([^'‘’]{2,120}(?:['’]\w[^'‘’]*)*)['’](?!\w)", text):
        return (found[1] or found[2], where)
    found = re.search(r"\b(?:sa(?:y(?:s|ing)?|id)|words?|caption(?: it| this)?|text|write)\b:?\s+(?!on\b|to\b|across\b|it\b|this\b)(.{2,120}?)(?:\s+(?:on|across|at|along) (?:it|this|that|the (?:top|bottom|middle|front))\b.*)?\W*$", text, re.I)
    return (found[1].strip(), where) if found else ()


def _format(text: str) -> tuple:
    found = re.findall(r"\b(png|jpe?g|webp)\b", text, re.I)
    return ({"png": "PNG", "webp": "WEBP"}.get(found[-1].lower(), "JPEG"),) if found else ()


def _file_size(text: str) -> tuple:
    found = re.search(r"\b(?:under|below|less than|down to|to|max(?:imum)?|about)\s+(\d+(?:\.\d+)?)\s*([mk])b?\b", text, re.I)
    return (int(float(found[1]) * (1_000_000 if found[2].lower() == "m" else 1000) * 0.98),) if found else ()


# Going back to a picture he has already done -----------------------------------------------------------------------
_OPPOSITE = {"brighter": "darker", "darker": "brighter", "contrast": "softer", "softer": "contrast", "warmer": "cooler", "cooler": "warmer", "colour": "muted", "muted": "colour", "sharper": "blur", "blur": "sharper"}
_LESS = re.compile(r"\b(?:too much|not (?:that|so|quite) much|less|overdone|over the top|bit much|tone it down|calm it down|half that|worse|unnatural|fake|plastic)\b", re.I)
_MORE = re.compile(r"\b(?:more|again|further|stronger|harder|another|properly|better|still)\b", re.I)
_UNDO = re.compile(r"\b(?:undo|put it back|go back|the original|how it was|before you|take (?:that|it) off)\b", re.I)


def again(before: tuple[Step, ...], new: tuple[Step, ...], text: str) -> tuple[Step, ...]:
    """The whole list of steps for another go, always starting from the picture as it was first posted. "Too bright now" halves the brightening he did. It doesn't darken a picture he has already bleached."""
    steps = {step.name: step for step in before}
    if _LESS.search(text) and not any(step.name not in steps and step.name not in (_OPPOSITE.get(n) for n in steps) for step in new):
        return tuple(replace(step, much=step.much * 0.5) for step in before)
    if not new:
        return tuple(replace(step, much=min(2.0, step.much * 1.5)) for step in before) if _MORE.search(text) or not before else before
    for step in new:
        other = _OPPOSITE.get(step.name)
        if other in steps:
            steps[other] = replace(steps[other], much=steps[other].much * 0.5)
            if steps[other].much < 0.3:
                del steps[other]
        elif step.name in steps and not step.how:
            steps[step.name] = replace(steps[step.name], much=min(2.0, steps[step.name].much * (0.6 if step.much < 1 and re.search(r"\bless\b", text, re.I) else 1.5)))
        else:
            steps[step.name] = step
    return tuple(steps.values())


def undo(text: str) -> bool:
    return bool(_UNDO.search(text))


# What he can do, which is all he's ever told he can do ------------------------------------------------------------
PICTURES = ("change a whole picture: enhance it, make it bigger (up to 4K), sharpen it, clean the grain out, make it lighter or darker, fix the colours, make it black and white, freshen up an old photo, crop it, turn it, mirror it, blur it, "
            "put words on it, or make the file smaller")
NOT_PICTURES = "add, remove, move or replace anything in a picture, change somebody's face, hair or clothes, change the background, colour in a black and white photo, make a cartoon or a video, or draw anything from nothing"
ELSE = ("answer questions, do sums, look things up online and in the group's manuals, read files and look at pictures, get live airport weather, translate, work in codes, remember what people tell you, and send photos of yourself")
NOT_ELSE = ("set alarms, timers or reminders, send messages or emails, ring anybody, play music, join a voice chat, run the server or anybody's computer, ban, kick or mute people, delete or pin messages, order or pay for anything, or do anything at all outside this chat")


def told(want: Want, who: str) -> str:
    """What to tell whoever's answering, when it's something he can't do, or they've asked what he can."""
    if want.kind == "cannot":
        return f"{who} wants something in the picture changed, and you can't do that. You can't {NOT_PICTURES}. Say straight off that you can't, in your own way. Then say what you could do: you can {PICTURES}. Name one or two that would help, not all of them"
    if want.kind == "make":
        return f"{who} wants a picture made, and you can't make pictures. Say straight off that you can't draw or make them, in your own way. If somebody posts one, you can {PICTURES}, but don't list it all"
    if want.kind == "able":
        return f"{who} is asking what you can do. All of it: you can {ELSE}, and {PICTURES}. You can't {NOT_PICTURES}, and you can't {NOT_ELSE}. Answer what they asked, truthfully, and don't claim anything that isn't there"
    if want.kind == "act":
        return f"{who} wants you to do something outside this chat, or to do with the server. You can't {NOT_ELSE}. If that's what they mean, say straight off that you can't, in your own way, and say who or what could. Don't pretend that you have, or that you will"
    return ""


_DID = (r"(?:set|sent|booked|ordered|enhanced|sharpened|upscaled|enlarged|resized|brightened|darkened|edited|cropped|rotated|flipped|restored|retouched|removed|added|attached|uploaded|downloaded|scheduled|emailed|e-mailed|messaged|texted|rung|rang|called|reminded|"
        r"updated|deleted|banned|kicked|muted|unmuted|pinned|saved|posted|created|generated|drawn|drew|made|designed|installed|restarted|rebooted|switched|turned|put|changed|fixed|sorted|cleaned|printed|paid|bought|invited|joined|started|played|recorded)")
_CLAIMS = re.compile(rf"\b(?:i(?:'ve| have|'ve just| just)?(?: just| already| now| gone and| went and)? {_DID}\b(?! (?:off|out|my (?:mind|heart)|you should|to (?:be|have)))|(?:that'?s|it'?s|all) (?:been |all |now )?(?:done|sorted|enhanced|sharpened|upscaled|set|sent|booked|ordered|fixed)\b|"
                     rf"(?:here(?:'s| is)|there(?:'s| is)) (?:your|the|a|that) (?:\w+ ){{0,2}}(?:enhanced|sharpened|upscaled|edited|new|bigger|brighter|finished|picture|image|photo|version|drawing|logo)|(?:consider it|job'?s|all) done\b|^\W*done\b|"
                     r"i(?:'ll| will) (?:have a (?:look|go)|see (?:if|what) i can|try (?:and|to) (?:sort|fix|get|make|tweak)|get (?:it|that|this) (?:\w+ed|\w+nk|done|sorted)|get back to you|let you know)\b|\b(?:give me|gimme|hang on) (?:a |one |two )?(?:sec|second|minute|min|mo|moment|tick)s?\b|\bbear with me\b|\blet me (?:have a (?:look|go)|get (?:it|that|on))\b|"
                     r"i(?:'ll| will|'m going to|'m gonna| am going to) (?:just |now |get )?(?:enhance|sharpen|upscale|edit|crop|remind|set|send|book|order|email|message|text|ring|wake|ban|kick|mute|delete|pin|play|join|draw|generate|create|turn|switch|restart|add|get (?:that|it|right on))\b)", re.I)
_DENIES = re.compile(r"\b(?:can'?t|cannot|can not|couldn'?t|won'?t|not able|unable|no way (?:of|to)|don'?t (?:do|have)|haven'?t got|isn'?t something|not something|beyond me|not my (?:thing|department|job)|wish i could|if i could)\b", re.I)


_LATER = re.compile(r"\bi(?:'ll| will) (?:get|come) back to you\b|\bi(?:'ll| will) (?:let you know|keep you posted|find out (?:and|for)|dig|do some (?:digging|research)|look into (?:it|that))\b|\b(?:give me|gimme) (?:a |one |two )?(?:sec|second|minute|min|mo|moment|tick)s?\b|\bbear with me\b", re.I)


_CHECKING = re.compile(r"\bi(?:'ll| will) (?:just |quickly |go and )?(?:check|look (?:it|that|this) up|look into|see (?:what|if)|have a look|find out)\b", re.I)
_NOTHING_ELSE = re.compile(r"^\W*(?:(?:alright|right|ok|okay|yeah|no worries|no problem|sure|hang on|one sec\w*),? ?(?:mate|lad|love|pal|then)?)\W*$", re.I)


def puts_off(answer: str) -> bool:
    """Whether he says he'll come back with it. He only gets the one reply, so he never does. "I'll check that. It's six" is fine, and "I'll check that for you" with nothing after it isn't."""
    answer = answer.replace("’", "'")
    parts = [p for p in re.split(r"(?<=[.!?])\s+|\n+", re.sub(r"(?m)^-#.*$", "", answer)) if p.strip()]
    return bool(_LATER.search(answer)) or any(_CHECKING.search(p) for p in parts) and all(_CHECKING.search(p) or _NOTHING_ELSE.search(p) for p in parts)


def pretends(answer: str) -> bool:
    """Whether he makes out that he has done something, or is about to, when all he has done is talk. Only asked when he was asked to do something and nothing was done."""
    return any(_CLAIMS.search(part) and not _DENIES.search(part) for part in re.split(r"(?<=[.!?])\s+|\n+", answer.replace("’", "'")))
