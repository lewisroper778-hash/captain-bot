"""What people have coming up: "I'm off to Tenerife on Friday" is remembered with its date, so that he can wish them well before it and ask how it went after.

No AI: a small model gets dates wrong, and a plan on the wrong day is worse than none. Anything vague ("might", "at some point") is left alone.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from .recall import in_third_person, joking

UK = ZoneInfo("Europe/London")
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
_DAY = r"(?:mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:rs?(?:day)?)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)"
_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_COUNT = {"a": 1, "an": 1, "one": 1, "two": 2, "a couple of": 2, "couple of": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_NUMBER = r"(?:\d{1,2}|a couple of|couple of|an?|one|two|three|four|five|six|seven|eight|nine|ten)"
_PART = r"(?: (?:morning|afternoon|evening|night|lunchtime))?"


@dataclass(frozen=True)
class Span:
    start: dt.date
    end: dt.date                    # the last day of it
    said: str                       # the words that gave the date


def _count(text: str) -> int:
    return int(text) if text.isdigit() else _COUNT[text.lower()]


def _month_later(day: dt.date, months: int) -> dt.date:
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return dt.date(year, month + 1, min(day.day, 28))


def _dated(day: int, month: int, today: dt.date, year: int | None = None) -> dt.date | None:
    try:
        found = dt.date(year or today.year, month, day)
        return found if year or found >= today else dt.date(today.year + 1, month, day)
    except ValueError:
        return None


def when(text: str, now: dt.datetime | None = None) -> Span | None:
    """The first date still to come that a sentence gives, or None."""
    today = (now or dt.datetime.now(UK)).astimezone(UK).date()
    one = lambda day, match: Span(day, day, match[0]) if day else None
    if m := re.search(r"\b(?:tonight|this evening)\b", text, re.I):
        return one(today, m)
    if m := re.search(rf"\b(?:the day after tomorrow|(?P<weeks>{_NUMBER}) weeks? (?:tomorrow|today)|tomorrow{_PART}|tmrw|tomoz)\b", text, re.I):
        return one(today + (dt.timedelta(weeks=_count(m["weeks"]), days="tomorrow" in m[0].lower()) if m["weeks"] else dt.timedelta(days=2 if "after" in m[0].lower() else 1)), m)
    if m := re.search(rf"\b(?:on )?(?:the )?(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<m>{_MONTH})\b(?: (?P<y>20\d\d))?|\b(?:on )?(?P<m2>{_MONTH}) (?:the )?(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\b(?!:)", text, re.I):
        month = next(i for i, name in enumerate(MONTHS, 1) if name.startswith((m["m"] or m["m2"]).lower()[:3]))
        return one(_dated(int(m["d"] or m["d2"]), month, today, int(m["y"]) if m["y"] else None), m)
    if m := re.search(r"\b(?:on )?(?P<d>\d{1,2})/(?P<m>\d{1,2})(?:/(?:20)?(?P<y>\d\d))?\b", text):
        return one(_dated(int(m["d"]), int(m["m"]), today, 2000 + int(m["y"]) if m["y"] else None) if 1 <= int(m["m"]) <= 12 else None, m)
    if m := re.search(r"\bon the (?P<d>\d{1,2})(?:st|nd|rd|th)\b", text, re.I):
        for ahead in range(3):
            month = _month_later(today.replace(day=1), ahead)
            found = _dated(int(m["d"]), month.month, today.replace(day=1), month.year)
            if found and found >= today:
                return one(found, m)
        return None
    if m := re.search(rf"\b(?P<weeks>a|{_NUMBER} weeks?) on (?P<day>{_DAY}){_PART}\b", text, re.I):
        weeks = 1 if m["weeks"].lower() == "a" else _count(re.sub(r" weeks?$", "", m["weeks"], flags=re.I))
        return one(_weekday(m["day"], today) + dt.timedelta(weeks=weeks), m)
    if m := re.search(rf"\bnext (?P<day>{_DAY}){_PART}\b", text, re.I):
        day = _weekday(m["day"], today)
        return one(day + dt.timedelta(weeks=1) if day.isocalendar()[:2] == today.isocalendar()[:2] else day, m)       # "next Friday", said on a Monday, is the one after this
    if m := re.search(rf"\b(?:on |this |this coming )(?P<day>{_DAY}){_PART}\b|\b(?P<day2>{'|'.join(DAYS)}){_PART}\b", text, re.I):
        return one(_weekday(m["day"] or m["day2"], today), m)
    if m := re.search(r"\b(?P<next>next|this|this coming|at the|over the) weekend\b", text, re.I):
        saturday = today if today.weekday() == 5 else today - dt.timedelta(days=1) if today.weekday() == 6 else _weekday("saturday", today)
        saturday += dt.timedelta(weeks=1) if m["next"].lower() == "next" else dt.timedelta()
        return Span(saturday, saturday + dt.timedelta(days=1), m[0])
    if m := re.search(rf"\bin (?:about )?(?P<n>{_NUMBER}) (?P<unit>day|week|month)s?(?:'? time)?\b", text, re.I):
        n = _count(m["n"])
        if m["unit"].lower() == "month":
            return one(_month_later(today, n), m)
        day = today + dt.timedelta(days=n * (7 if m["unit"].lower() == "week" else 1))
        return one(day, m)
    if m := re.search(r"\bnext (?P<unit>week|month)\b", text, re.I):
        if m["unit"].lower() == "week":
            monday = today + dt.timedelta(days=7 - today.weekday())
            return Span(monday, monday + dt.timedelta(days=6), m[0])
        first = _month_later(today.replace(day=1), 1)
        return Span(first, _month_later(first, 1) - dt.timedelta(days=1), m[0])
    if m := re.search(r"\b(?:(?:at|for|over|on) )?(?:christmas(?: (?P<day>day|eve))?|boxing day|new year(?:'?s)?(?: (?P<ny>eve|day))?)\b", text, re.I):
        said = m[0].lower()
        month, day = (12, 26) if "boxing" in said else (12, 24 if m["day"] and "eve" in said else 25) if "christmas" in said else (12, 31) if "eve" in said else (1, 1)
        return one(_dated(day, month, today), m)
    if m := re.search(rf"\bin (?P<m>{'|'.join(MONTHS)})\b", text, re.I):
        first = dt.date(today.year, MONTHS.index(m["m"].lower()) + 1, 1)
        first = first if first > today else dt.date(first.year + 1, first.month, 1)
        return Span(first, _month_later(first, 1) - dt.timedelta(days=1), m[0])
    return None


def _weekday(name: str, today: dt.date) -> dt.date:
    """The next one after today."""
    wanted = next(i for i, day in enumerate(DAYS) if day.startswith(name.lower()[:3]))
    return today + dt.timedelta(days=(wanted - today.weekday() - 1) % 7 + 1)


# Something they're doing, not something they'd like to do, always do or have done.
_DOING = (r"(?:off|going|flying|heading|driving|moving|starting|seeing|meeting|getting|having|taking|running|playing|doing|visiting|collecting|picking|hosting|competing|racing|sitting|back|on|away|out|travelling|launching|releasing|leaving|finishing|working|cooking|building|fitting|buying|giving|speaking|marrying|landing)")
_PLAN = re.compile(rf"\b(?:i'?m|im|we'?re|i am|we are) (?:\w+ly |finally |also |then |just )?{_DOING}\b|\b(?:i|we)(?:'?ve| have)? got (?:(?:a|an|my|our|the|another) (?!lot\b|feeling\b|bit\b|problem\b|headache\b|cold\b|plan\b)|tickets|people|friends|\d)|\bi(?:'ve| have) (?:a|an|my) (?!lot\b|feeling\b|bit\b|problem\b|headache\b|cold\b|plan\b)\w+|\b(?:i|we) (?:start|finish|leave|fly|move|get|land|race|sit|have) (?:my |our |the |a |to |out |into |at |in )|"
                   rf"\b(?:my|our) (?:new )?[\w -]{{3,40}}?(?:'s| is| are| starts?| arrives?| comes?| lands?| gets? here| turns? up)\b|^\W*(?:got|off to|(?:flying|going|heading|driving|starting|seeing|meeting|having|moving|picking up|taking|collecting|visiting)(?: to)?) (?:my |a |an |the )?\w+", re.I)
_NOT_A_PLAN = re.compile(r"\?|\b(?:if|might|maybe|perhaps|probably not|thinking (?:of|about)|hoping|hope to|wish|would (?:love|like)|could|should|every|always|usually|not|never|n't|cancel\w*|called off|postponed|last|ago|yesterday|(?:night|morning|evening|afternoon|weekend|(?:mon|tues|wednes|thurs|fri|satur|sun)day)s|was|were|went|had|been|remember when)\b|n't\b", re.I)
_OFF = re.compile(r"\b(?:cancel(?:led|ed)?|called off|postponed|(?:is|'s|are|been) off\b(?! to)|not (?:going|doing|happening|having)|isn'?t happening|fell through|fallen through|(?:changed|change) (?:my|our) minds?)\b", re.I)


def coming_up(text: str, now: dt.datetime | None = None) -> list[tuple[str, dt.date, dt.date]]:
    """(what, first day, last day) for each plan somebody says they have. "I'm off to Tenerife on Friday, can't wait" gives ("is off to Tenerife", Friday, Friday)."""
    if joking(text) or len(text) > 600:
        return []
    found = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+|;|,? but |, (?=can'?t|really|so |which|it'?s|should|not )", text):
        if _NOT_A_PLAN.search(sentence) or not _PLAN.search(sentence):
            continue
        span = when(sentence, now)
        if not span:
            continue
        what = re.sub(r"^\W*(?:(?:dave|captain|skipper|so|right|well|yeah|oh|ooh|hey|guess what|and|also|anyway|finally|mate)\b[\s,.!-]*)+", "", sentence, flags=re.I)
        what = re.sub(r"\s+", " ", what.replace(span.said, " ")).strip(" ,.!-")
        what = re.split(r",? (?:so|because|cos|and (?:i|then|we|it|the)|which)\b", what, maxsplit=1, flags=re.I)[0]
        what = re.sub(r"\s+(?:dave|mate|captain|skipper|on|at|this|in|for|from)$", "", what.strip(" ,.!-"), flags=re.I)
        what = re.sub(r"^(?:we'?re|we are)\b", "I'm", what, flags=re.I)
        what = re.sub(r"^we\b", "I", re.sub(r"^im\b", "I'm", what, flags=re.I), flags=re.I)
        what = re.sub(r"^(?=(?:got)\b)", "I've ", re.sub(r"^(?=(?:off|flying|going|heading|driving|starting|seeing|meeting|having|moving|picking|taking|collecting|visiting)\b)", "I'm ", what, flags=re.I), flags=re.I)
        what = re.sub(r"^I'm finally\b", "I'm", re.sub(r"^I got\b", "I've got", what))
        what = re.sub(r"^(?:my|our) (?P<x>.+?)(?:'s| is| are)$", r"I've got my \g<x>", what, flags=re.I)          # "my exam's on Thursday"
        what = in_third_person(what[:1].upper() + what[1:] if re.match(r"i\b|i'", what, re.I) else what)
        if 2 <= len(what.split()) <= 16:
            found.append((what[:120], span.start, span.end))
    return found[:2]


def called_off(text: str) -> bool:
    return bool(_OFF.search(text)) and "?" not in text and not joking(text)


def near(start: dt.date, end: dt.date, now: dt.datetime | None = None) -> str:
    """How far off it is, the way a person would say it."""
    today = (now or dt.datetime.now(UK)).astimezone(UK).date()
    days = (start - today).days
    if start <= today <= end:
        return "today" if start == end else "around now"
    if days > 0:
        if (end - start).days > 1:
            return f"in {MONTHS[start.month - 1].title()}" if (end - start).days > 8 else "next week" if days < 8 else f"in about {round(days / 7)} weeks"
        return "tomorrow" if days == 1 else f"on {DAYS[start.weekday()].title()}" if days < 7 else f"a week on {DAYS[start.weekday()].title()}" if days < 14 else f"in about {round(days / 7)} weeks" if days < 60 else f"in {MONTHS[start.month - 1].title()}"
    gone = (today - end).days
    return "yesterday" if gone == 1 else "the other day" if gone < 6 else "last week" if gone < 12 else "a couple of weeks back" if gone < 25 else "a while back"


def exactly(start: dt.date, end: dt.date, now: dt.datetime | None = None) -> str:
    """The date itself, for when they ask. Told "a week on Thursday", a small model says "Thursday"."""
    today = (now or dt.datetime.now(UK)).astimezone(UK).date()
    day = lambda d: f"{DAYS[d.weekday()].title()} {d.day} {MONTHS[d.month - 1].title()}"
    if (end - start).days > 8:
        return f"some time in {MONTHS[start.month - 1].title()}"
    away = (start - today).days
    return ("on " + day(start) if start == end else f"from {day(start)} to {day(end)}") + (", which is today" if start <= today <= end else ", which is tomorrow" if away == 1 else f", {away} days from now" if away > 0 else f", {(today - end).days} day{'s' if (today - end).days != 1 else ''} ago")


def past(text: str) -> str:
    """'is off to Tenerife' -> 'was off to Tenerife', once it's over."""
    if due := re.fullmatch(r"(their .+?) (?:starts?|arrives?|comes?|lands?|gets? here|turns? up)", text):
        return f"{due[1]} was due"
    for now_, then in ((r"^is\b", "was"), (r"^has got\b", "had"), (r"^has\b", "had"), (r"^(their .*?)\bis\b", r"\1was"), (r"^(their .*?)\bare\b", r"\1were"), (r"^(\w+)(?:es|s)\b", r"was due to \1")):
        changed = re.sub(now_, then, text, count=1)
        if changed != text:
            return re.sub(r"^was due to (fl)i\b", r"was due to \1y", changed)
    return text


def calendar(text: str, now: dt.datetime | None = None) -> str:
    """The date of any day they mention, because a small model can't count days."""
    today = (now or dt.datetime.now(UK)).astimezone(UK).date()
    if not re.search(r"\bwhen(?:'?s| is)\b|\bwhat(?:'?s| is)?(?: the)? (?:day|date)\b|\bhow (?:many days|long) (?:till|until|to)\b|\b(?:mon|tues|wednes|thurs|fri|satur|sun)day (?:is|the|\d)|\bis (?:it )?(?:a )?(?:mon|tues|wednes|thurs|fri|satur|sun)day\b", text, re.I):
        return ""
    named = list(dict.fromkeys(m.lower() for m in re.findall("|".join(DAYS), text, re.I)))[:2]
    says = [f"{day.title()} is {_weekday(day, today).day} {MONTHS[_weekday(day, today).month - 1].title()}" for day in named if DAYS[today.weekday()] != day]
    if (span := when(text, now)) and not named:
        away = (span.start - today).days
        says.append(f"{span.said.strip()} is {DAYS[span.start.weekday()].title()} {span.start.day} {MONTHS[span.start.month - 1].title()}, {away} day{'s' if away != 1 else ''} away")
    return f"By the calendar, today is {DAYS[today.weekday()].title()} {today.day} {MONTHS[today.month - 1].title()}" + (" and " + " and ".join(says) if says else "") if says or re.search(r"\bwhat(?:'?s the| is the)? (?:day|date)\b", text, re.I) else ""


def right_about(text: str, now: dt.datetime | None = None) -> bool | None:
    """Whether "Friday is the 1st" is true. None when the calendar can't say."""
    today = (now or dt.datetime.now(UK)).astimezone(UK).date()
    match = re.search(rf"\b(?P<day>{'|'.join(DAYS)})(?:'?s| is|,)? (?:the )?(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\b|\bthe (?P<d2>\d{{1,2}})(?:st|nd|rd|th)? (?:is|'?s) (?:a )?(?P<day2>{'|'.join(DAYS)})\b", text, re.I)
    if match:
        coming = _weekday(match["day"] or match["day2"], today)
        right = {coming.day} | ({today.day} if (coming - today).days == 7 else set())
        return int(match["d"] or match["d2"]) in right
    if match := re.search(rf"\b(?:it'?s|today'?s|today is|it is) (?:a )?(?P<day>{'|'.join(DAYS)})\b", text, re.I):
        return DAYS[today.weekday()] == match["day"].lower()
    return None
