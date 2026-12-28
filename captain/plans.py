"""What people have coming up: "I'm off to Tenerife on Friday" is remembered with its date, so that he can wish them well before it and ask how it went after.

No AI: a small model gets dates wrong, and a plan on the wrong day is worse than none. Anything vague ("might", "at some point") is left alone.
"""
from __future__ import annotations

import datetime as dt
import re
from calendar import monthrange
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
    rough: bool = False             # "in about a month", and not a day they named
    options: tuple[tuple[dt.date, dt.date], ...] = ()       # it could be any of these, so he should ask
    problem: str = ""               # there's no such day, or it contradicts itself, so he should ask

    def times(self) -> tuple[float, float]:
        """From the start of the first day to eleven at night on the last, UK time, so that a clock change in between can't move either onto another day."""
        return dt.datetime.combine(self.start, dt.time(0), UK).timestamp(), dt.datetime.combine(self.end, dt.time(23), UK).timestamp()


def _count(text: str) -> int:
    return int(text) if text.isdigit() else _COUNT[text.lower()]


def add_months(day: dt.date, months: int) -> dt.date:
    """The same day of the month where there is one, and the last day of the month where there isn't: a month after 31 January is 28 or 29 February."""
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return dt.date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))


def _month_end(day: dt.date) -> dt.date:
    return day.replace(day=monthrange(day.year, day.month)[1])


def _th(day: int) -> str:
    return f"{day}{'th' if 10 < day % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(day % 10, 'th')}"


def _month(name: str) -> int:
    return next(i for i, month in enumerate(MONTHS, 1) if month.startswith(name.lower()[:3]))


def _weekday(name: str, today: dt.date) -> dt.date:
    """The next one after today."""
    wanted = next(i for i, day in enumerate(DAYS) if day.startswith(name.lower()[:3]))
    return today + dt.timedelta(days=(wanted - today.weekday() - 1) % 7 + 1)


def _named(day: int, month: int, year: int | None, today: dt.date, said: str) -> Span:
    """A day and a month. The next one, unless they gave the year. If the next one doesn't exist, like 29 February in most years, that's worth asking about and not a date three years away."""
    if not year:
        year = today.year + ((month, day) < (today.month, today.day))
    if 1 <= day <= monthrange(year, month)[1]:
        found = dt.date(year, month, day)
        return Span(found, found, said)
    return Span(today, today, said, problem=f"There's no {_th(day)} of {MONTHS[month - 1].title()}" + (f" in {year}." if (day, month) == (29, 2) else "."))


def when(text: str, now: dt.datetime | None = None) -> Span | None:
    """The first date still to come that a sentence gives, or None. Where people really do mean different things by the same words, `options` has each of them and nothing is assumed.

    Days are UK days, whichever side of a clock change they're on. Numbers like 3/4 are read the British way round, day first."""
    today = (now or dt.datetime.now(UK)).astimezone(UK).date()
    days = lambda n: today + dt.timedelta(days=n)
    find = lambda pattern: re.search(pattern, text, re.I)
    one = lambda day, match, rough=False: Span(day, day, match[0], rough)
    either = lambda match, *starts: Span(starts[0], starts[0], match[0], options=tuple((d, d) for d in starts))

    # Counted from a day: "two weeks today", "a week on Friday", "Friday week"
    if m := find(rf"\b(?P<n>{_NUMBER} weeks?|a fortnight) (?P<from>today|tomorrow|on (?P<day>{_DAY}){_PART})\b|\b(?P<from2>today|tomorrow|(?P<day2>{'|'.join(DAYS)})) (?P<n2>week|fortnight)\b(?! (?:off|away|long|of|in)\b)"):
        weeks = 2 if "fortnight" in (m["n"] or m["n2"]).lower() else 1 if m["n2"] else _count(re.sub(r" weeks?$", "", m["n"], flags=re.I))
        name = m["day"] or m["day2"]
        if name:
            first = _weekday(name, today)
            return either(m, first + dt.timedelta(weeks=weeks - 1), first + dt.timedelta(weeks=weeks)) if first == days(7) else one(first + dt.timedelta(weeks=weeks), m)
        return one(days(7 * weeks + (1 if "tomorrow" in m[0].lower() else 0)), m)
    if m := find(r"\bthe day after tomorrow\b"):
        return one(days(2), m)
    if m := find(rf"\b(?:tomorrow{_PART}|tmrw|tomoz)\b"):
        return one(days(1), m)
    if m := find(r"\b(?:tonight|today|this (?:morning|afternoon|evening)|later (?:on )?today)\b"):
        return one(today, m)

    # A date, with or without the day of the week in front of it
    if m := find(rf"\b(?:on )?(?:(?P<w>{_DAY}),? )?(?:the )?(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<m>{_MONTH})\b(?:,? (?P<y>20\d\d))?|\b(?:on )?(?:(?P<w2>{_DAY}),? )?(?P<m2>{_MONTH}) (?:the )?(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\b(?!:|\d)(?:,? (?P<y2>20\d\d))?"):
        return _agreeing(_named(int(m["d"] or m["d2"]), _month(m["m"] or m["m2"]), int(m["y"] or m["y2"] or 0) or None, today, m[0]), m["w"] or m["w2"])
    if m := re.search(r"\b(?:on|for|by|till|until|from|is|it's) (?:the )?(?P<d>\d{1,2})/(?P<m>\d{1,2})(?:/(?:20)?(?P<y>\d\d))?\b(?!/)|\b(?P<d2>\d{1,2})/(?P<m2>\d{1,2})/(?:20)?(?P<y2>\d\d)\b", text, re.I):
        day, month, year = int(m["d"] or m["d2"]), int(m["m"] or m["m2"]), m["y"] or m["y2"]
        if month > 12 >= day:                       # 3/14 can only be the American way round
            day, month = month, day
        return _named(day, month, 2000 + int(year) if year else None, today, m[0]) if 1 <= month <= 12 and 1 <= day <= 31 and (day, month) != (24, 7) else None
    if m := find(rf"\b(?:on )?(?:(?P<w>{_DAY}),? )?the (?P<d>\d{{1,2}})(?:st|nd|rd|th)\b(?P<next>(?: of)? next month)?(?! (?:time|birthday|anniversary|floor|place|one|year|week)\b)"):
        day, ahead = int(m["d"]), 1 if m["next"] else 0
        if not 1 <= day <= 31:
            return None
        while True:
            month = add_months(today.replace(day=1), ahead)
            if day <= monthrange(month.year, month.month)[1] and month.replace(day=day) >= today:
                return _agreeing(one(month.replace(day=day), m), m["w"])
            if m["next"]:
                return Span(today, today, m[0], problem=f"There's no {_th(day)} next month.")
            ahead += 1

    # A day of the week
    if m := find(rf"\bnext (?P<day>{_DAY}){_PART}\b"):
        day = _weekday(m["day"], today)             # said on a Monday, half of people mean this week's Friday and half mean next week's
        return either(m, day, day + dt.timedelta(weeks=1)) if day.isocalendar()[:2] == today.isocalendar()[:2] else one(day, m)
    if m := find(rf"\bthis (?P<coming>coming )?(?P<day>{_DAY}){_PART}\b"):
        day = _weekday(m["day"], today)
        return one(today if day == days(7) and not m["coming"] else day, m)        # "this Friday", on a Friday, is today
    if m := find(rf"\bon (?P<day>{_DAY}){_PART}\b|\b(?P<day2>{'|'.join(DAYS)}){_PART}\b"):
        day = _weekday(m["day"] or m["day2"], today)
        return either(m, today, day) if day == days(7) else one(day, m)              # "on Friday", on a Friday, could be either

    # Longer stretches
    if m := find(r"\b(?P<which>next|this|this coming|at the|over the) weekend\b"):
        coming = _weekday("saturday", today)
        now_ = today.weekday() >= 5
        spans = lambda *saturdays: tuple((d, d + dt.timedelta(days=1)) for d in saturdays)
        this = (today, days(1) if today.weekday() == 5 else today)
        which = m["which"].lower()
        if which == "next":
            options = spans(coming) if now_ else spans(coming, coming + dt.timedelta(weeks=1))
        else:
            options = (this,) if now_ and which == "this" else (this, *spans(coming)) if now_ and which != "this coming" else spans(coming)
        return Span(*options[0], m[0], options=options if len(options) > 1 else ())
    if m := find(rf"\bin (?:about |around |roughly )?(?:(?P<n>{_NUMBER}) (?P<unit>day|week|month)s?|(?P<fortnight>a fortnight))(?:'? time)?\b"):
        n, unit = (2, "week") if m["fortnight"] else (_count(m["n"]), m["unit"].lower())
        return one(add_months(today, n) if unit == "month" else days(n * (7 if unit == "week" else 1)), m, rough=unit != "day" or "about" in m[0].lower() or "couple" in m[0].lower())
    if m := find(r"\b(?:at )?the end of (?P<which>the|this|next) month\b"):
        last = _month_end(add_months(today.replace(day=1), m["which"].lower() == "next"))
        return Span(max(today, last - dt.timedelta(days=2)), last, m[0], rough=True)
    if m := find(r"\b(?:later )?(?P<which>next|this) (?P<unit>week|month)\b"):
        ahead, week = m["which"].lower() == "next", m["unit"].lower() == "week"
        first = days(7 - today.weekday()) if week and ahead else add_months(today.replace(day=1), 1) if ahead else today
        return Span(first, first + dt.timedelta(days=6 - first.weekday()) if week else _month_end(first), m[0], rough=True)
    if m := find(r"\b(?:(?:at|for|over|on) )?(?:christmas(?: (?P<day>day|eve))?|boxing day|new year(?:'?s)?(?: (?P<ny>eve|day))?)\b"):
        said = m[0].lower()
        month, day = (12, 26) if "boxing" in said else (12, 24 if m["day"] and "eve" in said else 25) if "christmas" in said else (12, 31) if "eve" in said else (1, 1)
        if "christmas" in said and not m["day"] and today.month == 12 and today.day > 25:
            return None                             # it's still going on, and it isn't a year away
        return _named(day, month, None, today, m[0])
    if m := find(rf"\b(?P<which>in|this|next) (?P<m>{'|'.join(MONTHS)})\b"):
        month = _month(m["m"])
        first = today if month == today.month else dt.date(today.year + (month < today.month), month, 1)
        if m["which"].lower() == "next" and first.year == today.year:
            later = dt.date(today.year + 1, month, 1)
            return Span(first, _month_end(first), m[0], True, options=((first, _month_end(first)), (later, _month_end(later))))
        return Span(first, _month_end(first), m[0], rough=True)
    return None


def _agreeing(span: Span, weekday: str | None) -> Span:
    """"Friday the 14th" when the 14th is a Thursday."""
    if weekday and not span.problem and not DAYS[span.start.weekday()].startswith(weekday.lower()[:3]):
        meant = next(day for day in DAYS if day.startswith(weekday.lower()[:3])).title()
        return Span(span.start, span.end, span.said, problem=f"The {_th(span.start.day)} of {MONTHS[span.start.month - 1].title()} is a {DAYS[span.start.weekday()].title()}, not a {meant}.")
    return span


# Something they're doing, not something they'd like to do, always do or have done.
_DOING = (r"(?:off|going|flying|heading|driving|moving|starting|seeing|meeting|getting|having|taking|running|playing|doing|visiting|collecting|picking|hosting|competing|racing|sitting|back|on|away|out|travelling|launching|releasing|leaving|finishing|working|cooking|building|fitting|buying|giving|speaking|marrying|landing)")
_PLAN = re.compile(rf"\b(?:i'?m|im|we'?re|i am|we are) (?:\w+ly |finally |also |then |just )?{_DOING}\b|\b(?:i|we)(?:'?ve| have)? got (?:(?:a|an|my|our|the|another) (?!lot\b|feeling\b|bit\b|problem\b|headache\b|cold\b|plan\b)|tickets|people|friends|\d)|\bi(?:'ve| have) (?:a|an|my) (?!lot\b|feeling\b|bit\b|problem\b|headache\b|cold\b|plan\b)\w+|\b(?:i|we) (?:start|finish|leave|fly|move|get|land|race|sit|have) (?:my |our |the |a |to |out |into |at |in )|"
                   rf"\b(?:my|our) (?:new )?[\w -]{{3,40}}?(?:'s| is| are| starts?| arrives?| comes?| lands?| gets? here| turns? up)\b|^\W*(?:got|off to|(?:flying|going|heading|driving|starting|seeing|meeting|having|moving|picking up|taking|collecting|visiting)(?: to)?) (?:my |a |an |the )?\w+", re.I)
_NOT_A_PLAN = re.compile(r"\?|\b(?:if|might|maybe|perhaps|probably not|thinking (?:of|about)|hoping|hope to|wish|would (?:love|like)|could|should|every|always|usually|not|never|n't|cancel\w*|called off|postponed|last|ago|yesterday|(?:night|morning|evening|afternoon|weekend|(?:mon|tues|wednes|thurs|fri|satur|sun)day)s|was|were|went|had|been|remember when)\b|n't\b", re.I)
_OFF = re.compile(r"\b(?:cancel(?:led|ed)?|called off|postponed|(?:is|'s|are|been) off\b(?! to)|not (?:going|doing|happening|having)|isn'?t happening|fell through|fallen through|(?:changed|change) (?:my|our) minds?)\b", re.I)


@dataclass(frozen=True)
class Plan:
    what: str                       # "is off to Tenerife"
    span: Span

    @property
    def clear(self) -> bool:
        return not self.span.options and not self.span.problem

    def question(self) -> str:
        """What to ask, with the days spelled out. The program asks it, so that the dates in it are right."""
        if self.span.problem:
            return f"{self.span.problem} Which day do you mean?"
        first, second = self.span.options[:2]
        if first[1] - first[0] > dt.timedelta(days=8):
            return f"{MONTHS[first[0].month - 1].title()} {first[0].year} or {second[0].year}?"
        if first[1] > first[0] or second[1] > second[0]:
            return f"Do you mean the weekend of the {_th(first[0].day)} or the {_th(second[0].day)}?"
        return f"Is that {_day(first[0])} or {_day(second[0])}?"


def _day(day: dt.date) -> str:
    today = dt.datetime.now(UK).date()
    return "today" if day == today else f"{DAYS[day.weekday()].title()} the {_th(day.day)}"


def coming_up(text: str, now: dt.datetime | None = None) -> list[Plan]:
    """Each plan somebody says they have. "I'm off to Tenerife on Friday, can't wait" gives "is off to Tenerife" and that Friday."""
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
        what = re.sub(r"\s+(?:dave|mate|captain|skipper|on|at|this|in|for|from|now|about|around)$", "", what.strip(" ,.!-"), flags=re.I)
        what = re.sub(r"^(?:we'?re|we are)\b", "I'm", what, flags=re.I)
        what = re.sub(r"^we\b", "I", re.sub(r"^im\b", "I'm", what, flags=re.I), flags=re.I)
        what = re.sub(r"^(?=(?:got)\b)", "I've ", re.sub(r"^(?=(?:off|flying|going|heading|driving|starting|seeing|meeting|having|moving|picking|taking|collecting|visiting)\b)", "I'm ", what, flags=re.I), flags=re.I)
        what = re.sub(r"^I'm finally\b", "I'm", re.sub(r"^I got\b", "I've got", what))
        what = re.sub(r"^(?:my|our) (?P<x>.+?)(?:'s| is| are)$", r"I've got my \g<x>", what, flags=re.I)          # "my exam's on Thursday"
        what = in_third_person(what[:1].upper() + what[1:] if re.match(r"i\b|i'", what, re.I) else what)
        if 2 <= len(what.split()) <= 16:
            found.append(Plan(what[:120], span))
    return found[:2]


# "The second one", "next week's" or "the 8th", in answer to which of two days it is.
_FIRST = re.compile(r"\b(?:first|former|earlier|sooner|closer|nearest|this (?:week|one|coming)|(?:yes|yeah|yep),? this)\b", re.I)
_SECOND = re.compile(r"\b(?:second|latter|later|other|after(?: that)?|next week|week after|following)\b", re.I)


def choose(text: str, plan: Plan, now: dt.datetime | None = None) -> Plan | None:
    """The same plan with the day settled, if this settles it."""
    options = plan.span.options
    text = re.sub(r"\bnot (?:this|that|the) \w+", " ", text, flags=re.I)              # "not this one, the one after"
    if len(text.split()) > 14 or re.search(r"\b(?:not sure|dunno|don'?t know|either|neither|might|maybe)\b", text, re.I):
        return None
    picked = {i for i, (start, end) in enumerate(options) for m in re.finditer(r"\b(\d{1,2})(?:st|nd|rd|th)?\b", text) if int(m[1]) in range(start.day, start.day + (end - start).days + 1) or int(m[1]) == end.day}
    if len(picked) != 1 and len(options) == 2:
        first, second = bool(_FIRST.search(text)), bool(_SECOND.search(text))
        picked = {1} if second and not first else {0} if first and not second else {0} if re.search(r"\b(?:today|tonight)\b", text, re.I) and plan.span.start == (now or dt.datetime.now(UK)).astimezone(UK).date() else set()
    if len(picked) == 1:
        start, end = options[picked.pop()]
        return Plan(plan.what, Span(start, end, text, plan.span.rough and end > start))
    span = when(text, now)
    return Plan(plan.what, span) if span and not span.options and not span.problem and (plan.span.problem or not options) else None


def called_off(text: str) -> bool:
    return bool(_OFF.search(text)) and "?" not in text and not joking(text)


def near(start: dt.date, end: dt.date, now: dt.datetime | None = None, rough: bool = False) -> str:
    """How far off it is, the way a person would say it."""
    today = (now or dt.datetime.now(UK)).astimezone(UK).date()
    days = (start - today).days
    if rough and start == end and days > 9:
        return f"in about {round(days / 7)} weeks" if days < 60 else f"in {MONTHS[start.month - 1].title()} or so"
    if start <= today <= end:
        return "today" if start == end else "around now"
    if days > 0:
        if (end - start).days > 1:
            return f"in {MONTHS[start.month - 1].title()}" if (end - start).days > 8 else "next week" if days < 8 else f"in about {round(days / 7)} weeks"
        return "tomorrow" if days == 1 else f"on {DAYS[start.weekday()].title()}" if days < 7 else f"a week on {DAYS[start.weekday()].title()}" if days < 14 else f"in about {round(days / 7)} weeks" if days < 60 else f"in {MONTHS[start.month - 1].title()}"
    gone = (today - end).days
    return "yesterday" if gone == 1 else "the other day" if gone < 6 else "last week" if gone < 12 else "a couple of weeks back" if gone < 25 else "a while back"


def exactly(start: dt.date, end: dt.date, now: dt.datetime | None = None, rough: bool = False) -> str:
    """The date itself, for when they ask. Told "a week on Thursday", a small model says "Thursday"."""
    today = (now or dt.datetime.now(UK)).astimezone(UK).date()
    day = lambda d: f"{DAYS[d.weekday()].title()} {d.day} {MONTHS[d.month - 1].title()}"
    if (end - start).days > 8:
        return f"some time in {MONTHS[start.month - 1].title()}"
    away = (start - today).days
    if rough and start == end:
        return f"around {day(start)}"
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
    said = lambda d: f"{d.day} {MONTHS[d.month - 1].title()}"
    named = list(dict.fromkeys(m.lower() for m in re.findall("|".join(DAYS), text, re.I)))[:2]
    says = [f"{day.title()} is {said(_weekday(day, today))}" for day in named if DAYS[today.weekday()] != day]
    span = when(text, now)
    if span and span.options and span.options[0][0] == span.options[0][1]:
        says = [f"{span.said.strip()} could be {said(span.options[0][0])} or {said(span.options[1][0])}"]
    elif span and span.problem:
        says = [span.problem.rstrip(".")[:1].lower() + span.problem.rstrip(".")[1:]]
    elif span and not named:
        away = (span.start - today).days
        says.append(f"{span.said.strip()} is {DAYS[span.start.weekday()].title()} {said(span.start)}, {away} day{'s' if away != 1 else ''} away")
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
