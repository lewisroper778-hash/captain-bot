"""Dates. Every rule is checked against a plain day-by-day count that shares no code with it, for every day of several years, so that leap years, month ends and new years are all in there."""
import datetime as dt
from calendar import monthrange

import pytest

from captain import plans
from captain.recall import ago, day_of, loosely
from tests.conftest import say  # noqa: F401
from tests.test_discord import room  # noqa: F401
from tests.test_local import nas  # noqa: F401
from tests.test_privacy import LEWIS, gemma, home  # noqa: F401

D, ONE = dt.date, dt.timedelta(days=1)
MONDAY = dt.datetime(2026, 12, 28, 17, 30, tzinfo=plans.UK)
EVERY_DAY = [D(2023, 11, 1) + ONE * n for n in range(1950)]             # to March 2029: two leap years, five new years


def at(day, hour=12):
    return dt.datetime(day.year, day.month, day.day, hour, tzinfo=plans.UK)


def scan(today, wanted, start=0):
    """The first day from `start` days on that fits, found by looking at each in turn."""
    return next(today + ONE * n for n in range(start, 3000) if wanted(today + ONE * n))


def test_every_day_for_five_years():
    for today in EVERY_DAY:
        now, when = at(today), lambda text: plans.when(text, now)        # noqa: B023
        assert when("on the 14th").start == scan(today, lambda d: d.day == 14)
        assert when("on the 31st").start == scan(today, lambda d: d.day == 31)
        assert when("on 30 April").start == scan(today, lambda d: (d.day, d.month) == (30, 4))
        assert when("on New Year's Day").start == scan(today, lambda d: (d.day, d.month) == (1, 1))
        assert when("tomorrow").start == today + ONE and when("two weeks today").start == scan(today, lambda d: (d - today).days == 14)
        friday = scan(today, lambda d: d.weekday() == 4, 1)
        got = when("on Friday")
        assert got.options == (((today, today), (friday, friday)) if today.weekday() == 4 else ()) and (got.options or got.start == friday)
        assert when("this Friday").start == scan(today, lambda d: d.weekday() == 4)                       # today, when today is Friday
        same_week = today.weekday() < 4
        got = when("next Friday")
        assert bool(got.options) == same_week and got.start == friday and (not same_week or got.options[1][0] == friday + 7 * ONE)
        if today.weekday() != 4:
            assert when("a week on Friday").start == when("Friday week").start == friday + 7 * ONE
        saturday = scan(today, lambda d: d.weekday() == 5)
        got = when("this weekend")
        assert (got.start, got.end) == ((today, today) if today.weekday() == 6 else (saturday, saturday + ONE))


def test_months_later_for_five_years():
    for today in EVERY_DAY:
        for months in (1, 2, 6, 12):
            # Counted the long way: walk through that many first-of-the-months, then forward to the day, stopping at the end of the month.
            first = today.replace(day=1)
            for _ in range(months):
                first = scan(first, lambda d: d.day == 1, 1)
            wanted = first
            while wanted.day < today.day and (wanted + ONE).month == first.month:
                wanted += ONE
            assert plans.add_months(today, months) == wanted, (today, months)
        for month, name in enumerate(plans.MONTHS, 1):
            got = plans.when(f"in {name}", at(today))
            wanted = scan(today, lambda d: d.month == month)             # noqa: B023
            assert got.start == wanted and got.end == D(wanted.year, month, monthrange(wanted.year, month)[1])            # real: "in March", said in March, was a year out


@pytest.mark.parametrize("today, text, wanted", [
    (D(2027, 1, 31), "in a month", D(2027, 2, 28)), (D(2028, 1, 31), "in a month", D(2028, 2, 29)), (D(2027, 1, 30), "in two months", D(2027, 3, 30)), (D(2026, 12, 31), "in two months", D(2027, 2, 28)), (D(2027, 8, 31), "in six months", D(2028, 2, 29)),
    (D(2028, 2, 29), "in twelve months", None), (D(2028, 2, 28), "tomorrow", D(2028, 2, 29)), (D(2027, 2, 28), "tomorrow", D(2027, 3, 1)), (D(2026, 12, 31), "tomorrow", D(2027, 1, 1)), (D(2026, 12, 30), "on the 2nd", D(2027, 1, 2)),
    (D(2027, 3, 14), "on 14 March", D(2027, 3, 14)), (D(2027, 3, 15), "on 14 March", D(2028, 3, 14)), (D(2027, 3, 10), "on the 14th", D(2027, 3, 14)), (D(2027, 3, 14), "on the 14th", D(2027, 3, 14)), (D(2027, 3, 14), "on the 14th of next month", D(2027, 4, 14)),
    (D(2028, 1, 5), "on 29 February", D(2028, 2, 29)), (D(2027, 12, 1), "on 29 February", D(2028, 2, 29)), (D(2027, 1, 4), "on 14/3", D(2027, 3, 14)), (D(2027, 1, 4), "on 3/4", D(2027, 4, 3)), (D(2027, 1, 4), "on 3/14", D(2027, 3, 14)),
    (D(2027, 1, 4), "14/3/28", D(2028, 3, 14)), (D(2027, 1, 4), "on Thursday 14 January", D(2027, 1, 14)), (D(2027, 1, 4), "I'm working 24/7", None), (D(2027, 1, 4), "it's the 21st time", None), (D(2026, 12, 28), "off for Christmas", None),
    (D(2027, 4, 5), "a fortnight on Friday", D(2027, 4, 23)), (D(2027, 4, 5), "a week tomorrow", D(2027, 4, 13)), (D(2027, 4, 5), "tomorrow week", D(2027, 4, 13)), (D(2027, 4, 5), "a fortnight today", D(2027, 4, 19))])
def test_the_awkward_ones(today, text, wanted):
    got = plans.when(text, at(today))
    assert (got.start if got else None) == wanted or wanted is None and got is None, got
    assert not got or not got.problem and not got.options


@pytest.mark.parametrize("today, text, says", [
    (D(2027, 1, 4), "my test is on 31 April", "There's no 31st of April."), (D(2027, 1, 4), "my test is on 29 February", "There's no 29th of February in 2027."), (D(2028, 3, 1), "my test is on 29 February", "There's no 29th of February in 2029."),
    (D(2027, 1, 4), "my test is on Friday the 14th", "The 14th of January is a Thursday, not a Friday."), (D(2027, 1, 4), "my test is on Friday 14 January", "The 14th of January is a Thursday, not a Friday."),
    (D(2027, 1, 31), "my test is on the 30th of next month", "There's no 30th next month."), (D(2027, 1, 4), "my test is on 30 February 2027", "There's no 30th of February.")])
def test_days_that_do_not_exist_or_do_not_agree(today, text, says):
    (plan,) = plans.coming_up(text, at(today))
    assert not plan.clear and plan.question() == f"{says} Which day do you mean?"


@pytest.mark.parametrize("today, text, says", [
    (D(2026, 12, 28), "my dentist appointment's next friday", "Is that Friday the 1st or Friday the 8th?"), (D(2027, 1, 1), "I'm off to Leeds on Friday", "or Friday the 8th?"), (D(2026, 12, 28), "I'm off to Leeds next weekend", "Do you mean the weekend of the 2nd or the 9th?"),
    (D(2027, 1, 4), "I'm moving house next March", "March 2027 or 2028?"), (D(2027, 1, 1), "I'm off to Leeds a week on Friday", "Is that Friday the 8th or Friday the 15th?")])
def test_when_people_mean_different_things_he_asks(today, text, says):
    (plan,) = plans.coming_up(text, at(today))
    assert not plan.clear and plan.question().endswith(says), plan.question()


def test_what_they_say_back():
    (plan,) = plans.coming_up("my dentist appointment's next friday", MONDAY)
    settled = lambda text, of=plan: (lambda p: p and p.span.start)(plans.choose(text, of, MONDAY))
    assert settled("the 8th") == settled("the second one") == settled("next week") == settled("8 January") == settled("not this one, the one after") == D(2027, 1, 8)
    assert settled("the 1st") == settled("this week") == settled("this coming one mate") == D(2027, 1, 1)
    assert settled("not sure yet") is None and settled("either") is None and settled("how's Harry") is None and settled("the 12th") is None
    (odd,) = plans.coming_up("my test is on 31 April", MONDAY)
    assert settled("sorry, 30 April", odd) == D(2027, 4, 30) and settled("dunno", odd) is None


def test_clock_changes():
    for change in (D(2027, 3, 28), D(2027, 10, 31), D(2028, 3, 26), D(2028, 10, 29)):
        for day in (change - ONE, change, change + ONE):
            start, end = plans.Span(day, day, "").times()
            assert dt.datetime.fromtimestamp(start, plans.UK).date() == dt.datetime.fromtimestamp(end, plans.UK).date() == day and 22 <= (end - start) / 3600 <= 24
        late = dt.datetime.combine(change - ONE, dt.time(23, 30), plans.UK).timestamp()
        early = dt.datetime.combine(change + ONE, dt.time(0, 30), plans.UK).timestamp()
        assert day_of(early) - day_of(late) == 2 and ago(late, early) == "2 days ago"               # 24 or 26 hours apart, and two days either way
    midnight = dt.datetime(2027, 7, 10, 23, 30, tzinfo=dt.timezone.utc)                         # half past twelve on the 11th in the UK, on a server that keeps UTC
    assert plans.when("tomorrow", midnight).start == D(2027, 7, 12) and plans.when("tonight", midnight).start == D(2027, 7, 11)
    winter = dt.datetime(2027, 1, 10, 23, 30, tzinfo=dt.timezone.utc)
    assert plans.when("tomorrow", winter).start == D(2027, 1, 11)


def test_yesterday_is_a_day_and_not_a_number_of_hours():
    one_in_the_morning = dt.datetime(2027, 1, 5, 1, 0, tzinfo=plans.UK).timestamp()
    assert loosely(one_in_the_morning - 3 * 3600, one_in_the_morning) == "yesterday" and loosely(one_in_the_morning - 1800, one_in_the_morning) == "earlier today"


def test_rough_dates_stay_rough():
    month, week = (plans.when(text, MONDAY) for text in ("in a month", "in two weeks"))
    assert month.rough and week.rough and not plans.when("two weeks today", MONDAY).rough and not plans.when("in 9 days", MONDAY).rough
    assert plans.exactly(week.start, week.end, MONDAY, True) == "around Monday 11 January" and plans.near(month.start, month.end, MONDAY, True) == "in about 4 weeks"


async def test_he_asks_and_then_remembers_the_answer(home, monkeypatch):  # noqa: F811
    monkeypatch.setattr(plans.dt, "datetime", type("Fixed", (dt.datetime,), {"now": classmethod(lambda cls, tz=None: MONDAY.astimezone(tz) if tz else MONDAY.replace(tzinfo=None))}))
    home.nas.replies = [gemma("Rather you than me.")]
    message = await home.tell("Lewis", "Dave, my dentist's next friday")
    assert message.replies == ["Rather you than me. Is that Friday the 1st or Friday the 8th?"] and home.bot.people._one("SELECT count(*) FROM plans")[0] == 0         # nothing assumed
    answer = await home.tell("Lewis", "the 8th")
    assert answer.replies == ["Got it, Friday the 8th."] and len(home.nas.chats) == 1
    starts, text, person = home.bot.people._one("SELECT starts,text,person FROM plans")
    assert dt.datetime.fromtimestamp(starts, plans.UK).date() == D(2027, 1, 8) and text == "has their dentist" and person == LEWIS


async def test_he_does_not_go_on_about_it(home, monkeypatch):  # noqa: F811
    monkeypatch.setattr(plans.dt, "datetime", type("Fixed", (dt.datetime,), {"now": classmethod(lambda cls, tz=None: MONDAY.astimezone(tz) if tz else MONDAY.replace(tzinfo=None))}))
    home.nas.replies = [gemma("Lovely. When's that then?"), gemma("Fair enough."), gemma("Alright.")]
    asked = await home.tell("Lewis", "Dave, I'm off to Leeds next friday")
    assert asked.replies == ["Lovely. Is that Friday the 1st or Friday the 8th?"]                    # his own question makes way for the one with the dates in it
    assert (await home.tell("Lewis", "not sure yet")).replies == ["Fair enough."] and (await home.tell("Lewis", "the 8th was good")).replies == ["Alright."]
    assert home.bot.people._one("SELECT count(*) FROM plans")[0] == 0                                  # asked once, and left there
    home.nas.replies = [gemma("I'm so sorry.")]
    sad = await home.tell("Lewis", "Dave, my nan died last night. I'm off to Leeds next friday")
    assert sad.replies == ["I'm so sorry."]                                                            # not the time
