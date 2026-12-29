"""Reads his answer before anybody else does, and catches the ones that make no sense.

Everything here is plain rules and one quick comparison of meaning, so it adds next to nothing to the wait. It can spot an answer that repeats itself, talks about its own
instructions, borrows from the examples, answers the wrong person, wanders off the subject or contradicts itself. It can't tell a weak joke from a good one, and a wrong answer that
is well put will get past it: figures are checked separately, in `verify`.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from .index import words
from .thinking import argues_with_itself


@dataclass(frozen=True)
class Problem:
    kind: str               # what /status counts it under
    why: str                # said to the model when it's asked for another go
    bad: bool = True        # bad enough that saying nothing clever is better than sending it


FENCE = re.compile(r"```.*?```", re.S)
BRIEF = re.compile(r"<\|?/?(?:start|end)_of_turn|<\|?(?:im_|channel|turn|think)|\b(?:two or three|one or two) short sentences\b|\bone short line is plenty\b|\bfrom your own life\b|\bstage direction|"
                   r"\bwind \w+ up about it\b|\b(?:the|my|these) (?:brackets|system prompt)\b|\b(?:my|these) instructions\b|\bthe instructions (?:say|said|i(?:'ve| have| was|'m)|you (?:gave|give))\b|\bflying dictionary\b|\bwhat the (?:program|dictionary) (?:says|said|worked)\b|\bas an ai (?:language )?model\b|\bhow (?:can|may) i (?:assist|help) you\b|"
                   r"\b(?:that's|that is|it's|probably|ain't|isn't) (?:just )?(?:probably )?sarcas(?:m|tic)\b|\breply to \w+[.:]|^\W*(?:(?:nah|no|yeah|aye|ah|oh)\W+)?(?:(?:it|that|this)? ?probably means|(?:he|she|they) means?|(?:it|that) means) (?:you|there|that|it|he|she|they)\b", re.I)
THEM = r"(?:is|was|has|does|needs|wants|thinks|means|reckons|said|says|sounds|keeps|still)"
SCRIPT = re.compile(r"[\u0400-\u04ff\u0590-\u06ff\u0900-\u0dff\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")


_STATE = r"(?P<{}>drunk|pissed(?! off)|hung ?over|half[- ](?:cut|drunk|asleep)|wasted|stoned|off (?:my|his) (?:face|head)|after (?:a few|six|ten) pints)"
UNFIT = re.compile(rf"\b(?:fl(?:y|ew|own|ying)|hand-fl\w+|land(?:ed|ing)?|take-?off|cockpit|flight deck|at the controls)\b[^.!?]{{0,40}}\b{_STATE.format('state')}\b", re.I)


def _loops(text: str) -> bool:
    """Stuck in a groove: the same few words over and over."""
    said = re.findall(r"[\w']+", FENCE.sub(" ", text).lower())
    if len(said) < 12:
        return len(said) >= 6 and len(set(said)) == 1 and not re.fullmatch(r"(?:ha|he|lo)+l?", said[0])
    runs = Counter(tuple(said[i:i + 5]) for i in range(len(said) - 4))
    return max(runs.values()) >= 3 and len(set(said)) < 0.6 * len(said) or any(len(set(said[i:i + 12])) <= 3 for i in range(len(said) - 11))


def _garbled(text: str) -> bool:
    plain = re.sub(r"https?://\S+|`[^`]*`", " ", FENCE.sub(" ", text))
    if plain.count("\ufffd") > 1 or re.search(r"<\|[^>]{0,20}>|\b[a-z]+_[a-z_]+\{\w+:", plain):              # half a lookup, written out as if it were the answer: flight_math{inputs:...
        return True
    long = [w for w in re.findall(r"[^\W\d_]{4,}", plain) if w.isascii() and not w.isupper()]
    odd = [w for w in long if not re.search(r"[aeiouy]", w, re.I) or len(w) > 28 or re.search(r"(.)\1{4,}", w) and not re.fullmatch(r"\w*?(\w)\1+\w?", w)]
    return len(long) >= 6 and len(odd) > 0.15 * len(long)


def _strays(answer: str, known: str, house: frozenset[str]) -> list[str]:
    """Things he brings up more than once that nobody had mentioned."""
    counts = Counter(re.sub(r"'s$", "", w) for w in re.findall(r"[a-z][a-z'-]{3,}", answer.lower().replace("’", "'")) if words(w))
    here = words(known) | house
    return [w for w, n in counts.items() if n > 1 and not words(w) & here and w.rstrip("s") not in EVERYDAY]


EVERYDAY = frozenset("alright okay hello morning evening cheers sorry haha yeah aye right laugh laughing kidding joking love darling babe proper mate actually honestly really thing stuff bloody fucking absolute something nothing always never maybe probably sounds look right better good great think need want time today again back "
                     "keep make making going gonna people work working know feel little whole bit lads lad shit daft every bother sort sorted come still even just much more most last first might must there here".split())


def look(answer: str, *, said: str, speaker: str = "", others: Iterable[str] = (), known: str = "", examples: str = "", house: str = "", chat: bool = True, earlier: Iterable[str] = (),
         translating: bool = False) -> list[Problem]:
    """What's wrong with this answer, worst first. `known` is everything that was in front of him, and `house` is his own story, which he may always bring up."""
    text, found = answer.strip(), []
    if not re.search(r"\w", text) and not re.search(r"[\U0001f300-\U0001faff\u2600-\u27bf]", text):
        return [Problem("nonsense", "it was empty")]
    if _loops(text):
        found.append(Problem("nonsense", "it said the same words over and over"))
    if _garbled(text):
        found.append(Problem("nonsense", "it had words in it that aren't words"))
    if not translating and len(SCRIPT.findall(text)) > 3 and not SCRIPT.search(said + known):
        found.append(Problem("nonsense", "it switched to another language"))
    if (leak := BRIEF.search(text)) and leak[0].lower() not in said.lower():
        found.append(Problem("talked about his instructions", "it talked about the directions in the brackets when nobody can see them"))
    if chat and (drunk := UNFIT.search(text)) and not UNFIT.search(said):
        found.append(Problem("out of character", f'you\'re a captain, so you\'d never joke about flying "{drunk["state"]}"'))
    if examples:
        borrowed = (words(examples) - words(f"{said} {known} {house}") - {w[:6] for w in EVERYDAY}) & words(text)
        if len(borrowed) >= 4:
            found.append(Problem("borrowed from an example", f"it was about something that happened to somebody else, not to {speaker or 'them'}"))
    if chat and speaker and (name := re.escape(speaker.split()[0])):
        # "Tell Lewis to..." said to Lewis, or his line written for him.
        if re.search(rf"^\s*(?:{name}|dave)\s*:", text, re.I | re.M) or re.search(rf"\btell(?:ing)? {name}\b|\b{name}(?:'s| {THEM})\b(?! (?:that|this|it)\b)", text, re.I) and not re.search(rf"\b{name}(?:'s| {THEM})\b", said, re.I):
            found.append(Problem("talked about them, not to them", f"it talked about {speaker} when it's {speaker} you're talking to, so say \"you\"", bad=False))
    if chat and (doubts := argues_with_itself(text, list(earlier))):
        found.append(Problem("contradicted himself", doubts[0].why))
    if chat and (stray := _strays(text, f"{said} {known}", frozenset(words(house)))):
        found.append(Problem("wandered off", f"it went on about {stray[0]}, which nobody mentioned", bad=False))
    return sorted(found, key=lambda p: not p.bad)


def off_subject(answer: str, question: str, likeness: float, chat: bool) -> Problem | None:
    """`likeness` is how close the two are in meaning, from 0 to 1. Banter is allowed to be loose, so only something with no connection at all counts there."""
    if len(answer.split()) < 9 or len(words(question)) < (3 if chat else 2) or words(answer) & words(question):
        return None
    return Problem("off the subject", "it had nothing to do with what they said", bad=not chat) if likeness < (0.05 if chat else 0.15) else None


def tidy_end(text: str) -> str:
    """If he ran out of room half way through a sentence, stop at the end of the one before."""
    text = re.sub(r"(?<=\S)\s*\n+\s*[(*](?:i'?m|i am|note|wait|remember|as dave|\w+s|\w+ing)\b[^()\n]*[)*]$", "", text.rstrip(), flags=re.I).rstrip()          # real: "(I'm heading to the shed to see if I can find my old flight manual.)"
    if len(text) < 80 or re.search(r"[.!?…)\]*`\"'’”:|]$|[\U0001f300-\U0001faff\u2600-\u27bf]\W*$", text) or "```" in text or "\n" in text:
        return text
    end = max(text.rfind(mark) for mark in (". ", "! ", "? "))
    return text[:end + 1] if end > 0.4 * len(text) else text


_PROPER = re.compile(r"\b(?:(an? ))?proper (?=[a-z0-9])(?!channels|noun)", re.I)
_MATE = re.compile(r",? (?:mate|innit)(?=[,.!?])")


def fewer_tics(text: str, before: Iterable[str]) -> str:
    """The home model says "proper" in nearly every line, whatever it's told. He gets it once, and not again for a few messages. The same goes for "mate" twice in one breath."""
    lines = [line.lower() for line in before]
    allowed = 0 if any(re.search(r"\bproper\b", line) for line in lines) else 1
    matey = sum(bool(re.search(r"\b(?:mate|innit)\b", line)) for line in lines[-3:])

    def trim(found: re.Match) -> str:
        nonlocal allowed
        allowed -= 1
        if allowed >= 0:
            return found[0]
        after = found.string[found.end():found.end() + 1]
        article = "" if not found[1] else ("An " if found[1][0] == "A" else "an ") if after.lower() in "aeiou" else ("A " if found[1][0] == "A" else "a ")
        return article
    text = _PROPER.sub(trim, text)
    said = list(_MATE.finditer(text))
    for extra in reversed(said if matey >= 2 else said[1:]):                  # a friend doesn't say it three times running
        text = text[:extra.start()] + text[extra.end():]
    return re.sub(r"(^|[.!?] )([a-z])", lambda m: m[1] + m[2].upper(), text)


def same_old(text: str, before: Iterable[str], said: str = "") -> str:
    """A turn of phrase he has already used at least twice lately, or ''. Everybody has favourites, but the third "check the runway for spuds" isn't funny."""
    def runs(line: str) -> set[str]:
        found = re.findall(r"[a-z']+", line.lower().replace("’", "'"))
        return {" ".join(found[i:i + 3]) for i in range(len(found) - 2) if len(words(" ".join(found[i:i + 3])) - _PLAIN) >= 2}
    seen = Counter(run for line in before for run in runs(line))
    theirs = runs(said)
    return next((run for run in sorted(runs(text)) if seen[run] >= 2 and run not in theirs), "")


_PLAIN = frozenset(w[:6] for w in "good morning night evening mate thing things time look take need make sound sounds right better come back long first last".split())


# Said when both goes were no good. Better a plain line than nonsense.
LOST = ("My brain's just stalled on that one. Say it again?", "Nope, lost my thread completely there. Run that by me again?", "I had a line for that and it's fallen apart on me. Try me again.",
        "That came out as absolute gibberish in my head, so I've binned it. Go again?")
NEVER_SAID = ("You've never told me that, so I'm not going to make one up.", "That's a new one on me. You've not said.", "You've kept that one quiet. Not a clue, and I'm not guessing.")
PUZZLED = re.compile(r"\b(?:not (?:\w+ )?sure|don'?t know|no idea|not certain) (?:exactly )?(?:what|which|who|how many)\b.{0,40}\b(?:you(?:'re| are|'ve)? (?:\w+ )?(?:asking|on about|mean\w*|referring|talking|after)|you mean)\b|\b(?:give me|need|got) (?:a (?:bit|little) )?more (?:context|info\w*|detail)|\brephrase\b", re.I)
HELPLINE = "If you're not safe right now, please ring 999. Samaritans are there any time, free, on 116 123."
OFFER = '-# Not sure of that one. Say "look it up" and I\'ll ask the online brain.'
STOOD_IN = "-# My online brain's out for now, so that's off the top of my head. Check it before you rely on it."
UNCHECKED = '-# From memory, so not checked. Say "look it up" and I\'ll ask the online brain.'
UNSURE = re.compile(r"\b(?:not (?:\w+ )?(?:sure|certain)|no idea|don'?t (?:actually |really )?know|dunno|couldn'?t tell you|haven'?t (?:a|the foggiest|got) (?:clue|idea)|ain'?t got|can'?t (?:remember|recall)|beats me|above my pay grade|off the top of my head)\b", re.I)


def unsure(answer: str) -> bool:
    return bool(UNSURE.search(answer.replace("’", "'")))


LISTENING = "I'm here, and I'm listening. Tell me what's going on. If you're not safe right now, please ring 999, or Samaritans on 116 123, free at any time."
LOST_ANSWER = "I had two goes at that and neither made sense, so I'm not going to send you rubbish. Ask it another way, or give me a bit more to go on."
