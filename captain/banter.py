"""Dave's own voice: his hand-written banter, running jokes and Harry material, carried over from the original.

These lines need no AI at all, so they are instant, free, and the same whichever model is answering.
"""
from __future__ import annotations

import json
import random
import re
import unicodedata
from collections import deque
from pathlib import Path

LINES = json.loads(Path(__file__).with_name("lines.json").read_text(encoding="utf-8"))
MEMORY = 60                    # how many recent lines he avoids repeating, per channel

# Full matches are intentional: "hello, can you explain ..." is normal AI chat.
_GREETING = re.compile(
    r"(?:hi|hiya|hey|hello|alright|alrite|all right|morning|good morning|evening|good evening)"
    r"(?:[ ,]+(?:dave|mate|pal|(?:you |ya )?(?:(?:absolute|dodgy|fucking|bloody) )?"
    r"(?:bastard|toaster|melon|mupp?et|git|wanker|cunt|dickhead|sod|twat|bellend|plonker))){0,3}")
_HOW = re.compile(r"(?:how (?:are|r) (?:you|u|ya)|how(?:'s| is) it going|(?:you|ya|u) (?:alright|alrite)|what(?:'s| is) up|whats up|wot(?:'s|s) up)"
                  r"(?:[ ,]+(?:dave|mate|pal|today)){0,2}")
_DOING = re.compile(r"(?:(?:what|wot) (?:are |r )?(?:you|u|ya) doing|what have you been up to|what are you up to|are you bored)"
                    r"(?:[ ,]+(?:dave|mate)){0,2}")
_INSULT = re.compile(r"(?:you(?:'re| are)?|youre|your|ur|u(?: r)?|ya) (?:an? |such an? )?(?:(?:absolute|dodgy|fucking|bloody|useless|daft|proper|right|massive) ){0,2}"
                     r"(?:toaster|melon|mupp?et|wanker|cunt|dickhead|git|idiot|bastard|sod|twat|bellend|plonker)"
                     r"|(?:you(?:'re| are)|youre|your|ur|u r) (?:about )?as useful as a chocolate teapot")
_LOSS = re.compile(r"(?:i(?:'ve| have)?|we(?:'ve| have)?) (?:just )?lost "
                   r"(?:\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|another|so many) "
                   r"(?:games?|matches)(?: of fortnite| in fortnite)?(?: in a row| again)?"
                   r"|(?:i|we) lost (?:fortnite )?again(?: in fortnite)?|(?:i|we) (?:came|finished|placed) (?:second|2nd)(?: in fortnite)?(?: again)?")
_WIN = re.compile(r"(?:i|we)(?:'ve| have)? (?:just |finally )?won (?:a (?:game|match)(?: of fortnite)?|in fortnite)"
                  r"|(?:i|we) (?:finally |just )?got (?:a |the )?victory royale")
_BYE = re.compile(r"(?:good ?night|night|night night|see you later|bye|i(?:'m| am) (?:off to bed|going to bed))"
                  r"(?:[ ,]+(?:dave|mate|pal)){0,2}")
_THANKS = re.compile(r"(?:thanks|thank you|cheers|ta)(?:[ ,]+(?:dave|mate|pal|for that)){0,2}")
_SECRET = re.compile(r"tell (?:me|us) a secret")
_SMART = re.compile(r"are you (?:intelligent|smart|clever)")

_TOP_BOTTOM = re.compile(
    r"(?:(?:are|r) (?:you|u|ya)\s+|would you (?:rather )?be\s+|"
    r"what are you[:, ]+|do you prefer\s+)?"
    r"(?:a )?(?:top\s+or\s+(?:a )?bottom|bottom\s+or\s+(?:a )?top)"
    r"(?:[, ]+dave)?[.!?]*", re.I)
_INTIMATE = re.compile(r"\b(?:sex life|sex|sexual|intimacy|intimate|bedroom|sleep together|"
                       r"sleep with|in bed|top(?:ping)?|bottom(?:ing)?|vers(?:atile)?|"
                       r"switch|onlyfans|kink|fetish|hook up|make love|who's on top|body count|virgin|nudes|bedroom life|big spoon|little spoon)\b", re.I)
_TARGET = re.compile(r"\b(?:you|your|u|ya|yours|harry|dave|your husband)\b", re.I)
_ORDINARY_TOP = re.compile(r"\b(?:shelf|port|leaderboard|screen|page|list| bunk|drawer|floor|"
                           r"ranking|table|button|window|row|photo|image|shirt|trousers|"
                           r"switch (?:on|off)|light switch|switch models?|switch games?)\b", re.I)
_NON_INTIMATE = re.compile(r"\b(?:decorate|paint|design|furniture|bedroom size|bedroom colour|bedroom color|"
                            r"sleep schedule|sleep routine|sleep quality|what time do you sleep|"
                            r"bedroom door|bedroom window|bedroom wall|how many bedrooms|"
                            r"sexual orientation|sexuality|gender|pronouns|(?:colour|color|size) (?:is|of) (?:your|the) bedroom)\b", re.I)

_ROAST_ME = re.compile(r"(?:please\s+)?(?:roast me|take the piss out of me|give me a (?:good |brutal |proper )?roast|mock my (?:gaming|gameplay|aim|landing))"
                       r"(?:[, ]+(?:please|don.t hold back|go on|harder))?", re.I)
_HARRY_ROAST = re.compile(r"(?:harry[,!: ]+|(?:(?:can|could|would) you )?(?:get|ask|tell|let) harry (?:to )?)(?:please )?"
                          r"(?:absolutely )?(?:roast me|rip into me|take the piss out of me|give me a (?:brutal |proper )?roast)(?:[, ]+(?:please|don't hold back|go on|harder))?", re.I)
_JOKE = re.compile(r"(?:please )?(?:(?:can|could|would|will) you )?(?:tell|give|got|have you got|know)?\s*(?:me |us )?(?:(?:a|an|another|any|some|one more)\s+)?"
                   r"(?P<style>\w+(?: \w+)?\s+)?jokes?(?: (?:please|mate|then|for (?:me|us)))?", re.I)
_STYLES = {"dad": "dad", "terrible": "dad", "bad": "dad", "dark": "dark", "morbid": "dark", "spooky": "dark", "british": "british", "dry": "british",
           "aviation": "aviation", "plane": "aviation", "aircraft": "aviation", "pilot": "aviation", "flying": "aviation", "airline": "aviation",
           "tech": "tech", "computer": "tech", "funny": "any", "silly": "any", "good": "any", "": "any", "decent": "any", "new": "any", "different": "any", "better": "any"}
_DADDY = re.compile(r"\b(?:okay|ok|okey)(?:\s*,\s*|\s+)daddy\b", re.I)
_RUDE = re.compile(r"\b(?:sex|sexy|sexual|s3x|shag(?:ging|ged)?|bonk(?:ing)?|sleep with|slept with|make love|hook up|body count|virgin|kinks?|fetish(?:es)?|"
                   r"horny|nudes?|naked|sexual fantasies|turn[ -]?ons?|smash or pass)\b", re.I)
_AT_HIM = re.compile(r"\b(?:do|did|would|will|have|has|are|were|can|could|what|who|how|tell|show|send|give|rate)\b.{0,120}\b(?:you|your|u|ya|yourself|dave|harry|husband)\b"
                     r"|^smash or pass\b|^i (?:want|would like|wish) to .{0,20}(?:you|dave)\b", re.I)
_NOT_RUDE = re.compile(r"\b(?:explain|define|meaning|mean|medical|health|consent|symptoms?|infection|contraception|orientation|sexuality|pronouns|translate|decode|encode|remember)\b", re.I)
_AIRBUS = re.compile(r"(?:(?:which (?:is better|do you prefer|would you choose|aircraft is better|manufacturer is better)|what (?:do you prefer|would you choose)|do you prefer|"
                     r"would you choose|would you rather fly on|pick one|is)[:, ]+)?(?:airbus (?:or|vs\.?|versus) boeing|boeing (?:or|vs\.?|versus) airbus)"
                     r"(?:[ ,:]+(?:better|which (?:is better|do you prefer|would you choose)|pick one|which one))?", re.I)
_RONNIE = re.compile(r"(?:(?:do|d'|did) you know (?:who )?|(?:have you|you ever) heard of |who(?:'s| is) |you know )ronnie pi[ck]+ering(?: is)?")
_MUFFIN = re.compile(r"(?:(?:do|d'|did) you know (?:who )?|(?:have you|you ever) heard of |who(?:'s| is) |you know )(?:the )?muffin man(?: is)?")

def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    return re.sub(r"\s+", " ", text).strip().strip(".!?, ").strip()


def _ogre(value: str) -> bool:
    value = re.sub(r"[^a-z0-9]+", "", value).replace("shreck", "shrek")
    clause = lambda word: rf"(?:shrek(?:is|iz|s)?{word}|(?:is|iz)shrek{word})"
    return any(re.search(p, value) for p in (clause("love") + "(?:and)?" + clause("life"), clause("life") + "(?:and)?" + clause("love"),
                                             clause("love") + "andlife", clause("life") + "andlove"))


def _about_the_bedroom(value: str) -> bool:
    if len(value) > 250 or _ORDINARY_TOP.search(value) or _NON_INTIMATE.search(value) or _NOT_RUDE.search(value):
        return False
    if re.search(r"\b(?:top|bottom) (?:game|film|favourite|favorite|song|aircraft|plane|food|five|ten|three|pick|choice|speed|score|tier|level|line|half|part|of)\b", value):
        return False
    if re.search(r"\bbedroom\b", value) and not re.search(r"\b(?:goes on|happens|happen|get up to|harry|sex|intimate|antics|between you)\b", value):
        return False
    if re.search(r"\bswitch\b", value) and not re.search(r"\b(?:top|bottom|vers)\b", value):
        return False
    return bool(_TOP_BOTTOM.fullmatch(value) or re.fullmatch(r"who(?:'s| is) (?:the )?(?:top|bottom)|who (?:tops|bottoms)|who(?:'s| is) on top", value)
                or (_INTIMATE.search(value) and _TARGET.search(value) and re.search(r"\b(?:are|do|does|did|is|who|what|how|tell|describe|have|which)\b", value)))


class Banter:
    def __init__(self, swearing: bool = True, choose=random.choice):
        self.swearing, self.choose = swearing, choose
        self.said: dict[int, deque[str]] = {}
        jokes: dict[str, list[str]] = {"dad": list(LINES["jokes"]["dad"])}
        for family in LINES["joke_families"]:
            jokes.setdefault(family["style"], []).extend(f"{start} {end}" for start in family["starts"] for end in family["ends"])
        jokes["any"] = LINES["jokes"]["own"] + [j for style, pool in jokes.items() if style != "dark" for j in pool]
        self.jokes = jokes

    def _pick(self, channel: int, pool: list[str]) -> str:
        said = self.said.setdefault(channel, deque(maxlen=MEMORY))
        fresh = [line for line in pool if line not in said]
        if not fresh:                                   # heard them all: go back to the one used longest ago
            fresh = [min(pool, key=lambda line: list(said).index(line))]
        line = self.choose(fresh)
        said.append(line)
        return line

    def samples(self, channel: int, count: int = 2) -> list[str]:
        """A few of his real lines, to show a model how he sounds. Not marked as used."""
        pool = LINES["banter" if self.swearing else "clean"]
        return [random.choice(pool[kind]) for kind in random.sample(["how", "doing", "comeback", "smart"], count)]

    def reply(self, text: str, channel: int = 0, everyday: bool = True) -> str | None:
        """One of his own lines if this message is a cue for it. Whole messages only, never part of a real question.

        `everyday` is False while the home model is up: then hellos, roasts, comebacks and plain jokes are his own words, and this list is only for when no model can answer. The running jokes
        that people set up themselves, and jokes of a kind they've named, always come from here."""
        if len(text) > 260 or "\n" in text.strip():
            return None
        value = _plain(text)
        if not value:
            return None
        memes = LINES["memes"]
        if _RONNIE.fullmatch(value):
            return memes["ronnie"] if self.swearing else memes["ronnie"].replace("FUCKING ", "")
        if _MUFFIN.fullmatch(value):
            return memes["muffin"]
        if _ogre(value):
            return memes["ogre"]
        harry = LINES["harry"]
        prefix = "**ChatGPT Takeover — Harry:** "
        if _HARRY_ROAST.fullmatch(value):
            return prefix + self._pick(channel, harry["roast" if self.swearing else "roast_clean"])
        if _DADDY.search(value):
            return prefix + self._pick(channel, harry["takeovers" if self.swearing else "takeovers_clean"])
        if _about_the_bedroom(value):
            return LINES["bedroom"]
        if _RUDE.search(value) and _AT_HIM.search(value) and not _NOT_RUDE.search(value):
            return prefix + self._pick(channel, harry["behave" if self.swearing else "behave_clean"])
        if re.fullmatch(r"(?:are you|would you call yourself) (?:a )?friend of dorothy(?:'s)?", value):
            return "Absolutely, mush. Me and Dorothy go way back. Harry's got the matching slippers."
        joke = _JOKE.fullmatch(value)
        if joke:
            style = _STYLES.get((joke["style"] or "").strip().split(" ")[-1])
            # Asked to make up an aviation joke, the home model recites a famous one. Asked for something daft from home it does make something up, so it gets those and this list keeps the rest.
            if style and (everyday or style != "any"):
                return self._pick(channel, self.jokes[style])
        if not everyday:
            return None
        if _AIRBUS.fullmatch(value):
            return "Airbus is the better aircraft, obviously. I'd prefer to get to my destination alive, not in a casket."
        pool = LINES["banter" if self.swearing else "clean"]
        if _ROAST_ME.fullmatch(value):
            return self._pick(channel, pool["roast"] + (LINES["invited_comebacks"] if self.swearing else []))
        for kind, pattern in (("greeting", _GREETING), ("how", _HOW), ("doing", _DOING), ("comeback", _INSULT), ("loss", _LOSS), ("win", _WIN),
                              ("bye", _BYE), ("thanks", _THANKS), ("secret", _SECRET), ("smart", _SMART)):
            if pattern.fullmatch(value):
                return self._pick(channel, pool[kind])
        return None
