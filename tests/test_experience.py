"""Things people live through: what they have coming up, how it went, what got finished, and what keeps coming round. All of it theirs to see and delete."""
import datetime as dt
import sqlite3
import time

import pytest

from captain import plans
from captain.index import EVENT, PLAN
from captain.people import NotSaved, People
from captain.recall import moaning_about, retell
from tests.conftest import say
from tests.test_discord import room  # noqa: F401
from tests.test_local import nas  # noqa: F401
from tests.test_privacy import ADAM, LEWIS, TOM, gemma, home, left_the_server  # noqa: F401

DAY = 86400
MONDAY = dt.datetime(2026, 12, 28, 17, 30, tzinfo=plans.UK)


@pytest.mark.parametrize("text, what, first, last", [
    ("Dave, I'm off to Tenerife on Friday, can't wait", "is off to Tenerife", "2027-01-01", "2027-01-01"), ("I've got a job interview tomorrow", "has a job interview", "2026-12-29", "2026-12-29"),
    ("my driving test is on the 14th", "has their driving test", "2027-01-14", "2027-01-14"), ("we're flying to Oslo this weekend", "is flying to Oslo", "2027-01-02", "2027-01-03"), ("I start my new job in two weeks", "starts their new job", "2027-01-11", "2027-01-11"),
    ("got my MOT a week on Tuesday", "has their MOT", "2027-01-05", "2027-01-05"), ("I'm moving house in March", "is moving house", "2027-03-01", "2027-03-31"), ("my exam's on Thursday", "has their exam", "2026-12-31", "2026-12-31"),
    ("I've got 3 days off next week", "has 3 days off", "2027-01-04", "2027-01-10"), ("I'm picking up the new car on 3 January, so excited", "is picking up the new car", "2027-01-03", "2027-01-03"), ("having people over for new year's eve", "is having people over", "2026-12-31", "2026-12-31")])
def test_what_somebody_has_coming_up(text, what, first, last):
    assert [(p.what, str(p.span.start), str(p.span.end)) for p in plans.coming_up(text, MONDAY) if p.clear] == [(what, first, last)]


@pytest.mark.parametrize("text", ["I might go to Spain next week", "are you going out on Friday?", "I went to Leeds last Friday", "I'm working every Saturday", "I'm not going to Tenerife on Friday any more", "I've got a feeling it'll rain tomorrow", "I'm going to bed",
                                  "if I'm going to Rome on Friday I'll need a coat", "I'm off to Mars tomorrow lol", "my cat's sick on Friday nights", "I'd love to be in Rome on Friday", "it's Friday tomorrow"])
def test_anything_vague_is_left_alone(text):
    assert plans.coming_up(text, MONDAY) == []


def test_dates_the_way_people_say_them():
    near = lambda a, b=None: plans.near(dt.date.fromisoformat(a), dt.date.fromisoformat(b or a), MONDAY)
    assert (near("2026-12-29"), near("2027-01-01"), near("2027-01-07"), near("2027-01-25"), near("2027-07-05"), near("2027-01-01", "2027-01-31"), near("2026-12-27"), near("2026-12-24"), near("2026-12-28")) == (
        "tomorrow", "on Friday", "a week on Thursday", "in about 4 weeks", "in July", "in January", "yesterday", "the other day", "today")
    assert plans.past("is off to Tenerife") == "was off to Tenerife" and plans.past("starts their new job") == "was due to start their new job" and plans.past("their new card arrives") == "their new card was due"
    assert plans.calendar("when's Friday again", MONDAY) == "By the calendar, today is Monday 28 December and Friday is 1 January" and plans.calendar("happy friday", MONDAY) == "" and "Monday 28 December" in plans.calendar("what's the date today", MONDAY)


async def test_a_trip_is_mentioned_before_it_and_asked_about_after(home):  # noqa: F811
    people = home.bot.people
    home.nas.replies = [gemma("Lucky sod."), gemma("Morning. Packed yet?"), gemma("Morning."), gemma("Morning. How was Tenerife?"), gemma("Morning.")]
    await home.tell("Lewis", "Dave, I'm off to Tenerife tomorrow")
    assert people._one("SELECT text,person,guild FROM plans") == ("is off to Tenerife", LEWIS, 9)
    home.channel.log.clear()
    await home.tell("Lewis", "morning Dave")
    assert "Lewis is off to Tenerife tomorrow" in home.nas.chats[1]["messages"][-1]["content"]
    home.channel.log.clear()
    await home.tell("Lewis", "morning Dave")
    assert "Tenerife" not in home.nas.chats[2]["messages"][-1]["content"]                       # once is enough
    people.db.execute("UPDATE plans SET starts=?, ends=?", (time.time() - 5 * DAY, time.time() - 4 * DAY))
    home.channel.log.clear()
    await home.tell("Lewis", "morning Dave")
    asked = home.nas.chats[3]["messages"][-1]["content"]
    assert "Lewis was off to Tenerife the other day" in asked and "ask how it went" in asked
    home.channel.log.clear()
    await home.tell("Lewis", "morning Dave")
    assert "Tenerife" not in home.nas.chats[4]["messages"][-1]["content"] and "Tenerife" not in left_the_server(home)


async def test_plans_can_be_asked_about_moved_and_called_off(home):  # noqa: F811
    people = home.bot.people
    home.nas.replies = [gemma("Good luck."), gemma("Fair."), gemma("Shame.")]
    await home.tell("Lewis", "Dave, my driving test is in two weeks")
    message = await home.tell("Lewis", "Dave, when's my driving test?")
    due = dt.datetime.now(plans.UK).date() + dt.timedelta(days=14)
    assert message.replies == [f"Around {due:%A} {due.day} {due:%B}."] and len(home.nas.chats) == 1 and not home.world.asked      # real: Gemma dropped the date, so the program says it
    first = people._one("SELECT starts FROM plans")[0]
    await home.tell("Lewis", "Dave, my driving test is in three weeks now")
    rows = people._all("SELECT starts FROM plans")
    assert len(rows) == 1 and rows[0][0] > first + 6 * DAY                                     # moved, not remembered twice
    await home.tell("Lewis", "Dave, my driving test's been cancelled")
    assert people.plans(LEWIS, 9, 1) == [] and people.worth_asking(LEWIS, 9, 1, time.time() + 25 * DAY) is None


async def test_finished_things_are_not_asked_about_again(home):  # noqa: F811
    people = home.bot.people
    people.add_episode(9, 1, True, [LEWIS], "Lewis was rebuilding his flight deck", "Lewis still has to fit the throttle quadrant", when=time.time() - 2 * DAY)
    home.nas.replies = [gemma("About time."), gemma("Alright.")]
    await home.tell("Lewis", "Dave, finally fitted that throttle quadrant")
    assert people._one("SELECT outcome FROM episodes")[0].startswith("finally fitted")
    assert people.loose_end(LEWIS, 9, 1, "Lewis") is None
    story = next(m for m in people.recall(LEWIS, 9, 1, "flight deck") if m.outcome)
    assert "that's since been sorted" in retell(story, "Lewis") and "still to do" not in retell(story, "Lewis")
    people.add_episode(9, 1, True, [LEWIS], "Lewis was painting", "Lewis still has to paint the shed", when=time.time() - 2 * DAY)
    assert people.finished(LEWIS, 9, 1, "nearly sorted the kitchen", "Lewis") == 0 and people.finished(TOM, 9, 1, "painted the shed", "Tom") == 0      # not that, and not his


async def test_moaning_about_the_same_thing_counts_up(home):  # noqa: F811
    people = home.bot.people
    vector = (await home.bot.meaning.of(["was moaning about the printer"]))[0]
    for age in (17, 10, 3):
        people.add_event(LEWIS, 9, 1, True, "was moaning about the printer", vector=vector, when=time.time() - age * DAY)
    home.nas.replies = [gemma("Fourth time. Put it out of its misery.")]
    await home.tell("Lewis", "Dave, this printer is doing my head in")
    assert "Start by saying this is the fourth time Lewis has moaned about that printer" in home.nas.chats[0]["messages"][-1]["content"]
    assert people._one("SELECT count(*) FROM events WHERE text='was moaning about the printer'")[0] == 4
    for text, wanted in (("Fortnite is a joke", "was moaning about Fortnite"), ("honestly my car's playing up", "was moaning about their car"), ("MSFS has crashed again", "was moaning about MSFS")):
        assert moaning_about(text) == wanted
    for text in ("my boss is doing my head in", "Leo is so shit", "my wife's driving me mad", "he's a joke", "I'm sick of my ex", "it's broken again", "is Fortnite a joke?"):
        assert moaning_about(text, ("Leo",)) == "", text                                       # never about a person


async def test_he_notices_when_somebody_has_been_away(home):  # noqa: F811
    home.nas.replies = [gemma("Look who it is."), gemma("Alright.")]
    home.bot.people._do("INSERT INTO last_seen VALUES(?,9,?)", LEWIS, time.time() - 25 * DAY)
    await home.tell("Lewis", "alright Dave")
    assert "You haven't heard from Lewis for about 4 weeks" in home.nas.chats[0]["messages"][-1]["content"]
    home.channel.log.clear()
    await home.tell("Lewis", "alright Dave")
    assert "haven't heard" not in home.nas.chats[1]["messages"][-1]["content"]


async def test_plans_stay_where_they_were_made(home):  # noqa: F811
    people, soon = home.bot.people, time.time() + DAY
    people.add_plan(LEWIS, 9, 3, False, "is meeting somebody in Leeds", soon, soon)           # said in a private channel
    people.add_plan(LEWIS, 77, 5, True, "is flying to Oslo", soon, soon)                      # said on another server
    people.add_plan(LEWIS, 9, 1, True, "is off to Tenerife", soon, soon)
    assert [p.text for p in people.plans(LEWIS, 9, 1)] == ["is off to Tenerife"] and {p.text for p in people.plans(LEWIS, 9, 3)} == {"is meeting somebody in Leeds", "is off to Tenerife"}
    assert [p.text for p in people.plans(LEWIS, 77, 5)] == ["is flying to Oslo"] and people.plans(TOM, 9, 1) == [] and people.worth_asking(TOM, 9, 1) is None
    assert all(m.text != "is meeting somebody in Leeds" for m in people.recall(LEWIS, 9, 1, "meeting somebody in Leeds"))
    with pytest.raises(NotSaved):
        people.add_plan(LEWIS, 9, 1, True, "has a hospital appointment", soon, soon)           # personal, so only if they ask
    people.switch(LEWIS, False)
    with pytest.raises(NotSaved):
        people.add_plan(LEWIS, 9, 1, True, "is moving house", soon, soon)


def test_forgetting_takes_plans_with_it(world):
    people, soon = world.people, time.time() + DAY
    people.heard_talking(LEWIS, 5, False, False)
    people.add_plan(LEWIS, 9, 1, True, "is off to Tenerife", soon, soon)
    people.add_plan(LEWIS, 9, 1, True, "has their driving test", soon + 9 * DAY, soon + 9 * DAY)
    people.add_plan(TOM, 9, 1, True, "is off to Tenerife", soon, soon)
    assert people.totals(LEWIS)["plans"] == 2 and people.matching(LEWIS, "Tenerife") == 1 and people.forget(LEWIS, "Tenerife") == 1
    assert [p.text for p in people.plans(LEWIS, 9, 1)] == ["has their driving test"] and len(people.plans(TOM, 9, 1)) == 1
    people.tried_joke(LEWIS, "quip")
    people.seen(LEWIS, 9)
    people.forget(LEWIS)
    assert not any(people._one(f"SELECT count(*) FROM {table} WHERE person=?", LEWIS)[0] for table in ("plans", "landed", "last_seen", "style")) and len(people.plans(TOM, 9, 1)) == 1


def test_an_older_version_forgetting_somebody_forgets_these_too(world):
    """2.1.0 doesn't know about plans. It clears `style` when somebody asks it to forget everything, and the database does the rest."""
    people, soon = world.people, time.time() + DAY
    people.heard_talking(LEWIS, 5, False, False)
    people.add_plan(LEWIS, 9, 1, True, "is off to Tenerife", soon, soon)
    people.tried_joke(LEWIS, "quip")
    db = sqlite3.connect(people.path)
    with db:
        db.execute("DELETE FROM style WHERE person=?", (LEWIS,))
    db.close()
    assert people.plans(LEWIS, 9, 1) == [] and people._one("SELECT count(*) FROM landed")[0] == 0


async def test_seeing_what_is_coming_up(home):  # noqa: F811
    people, soon = home.bot.people, time.time() + DAY
    people.add_plan(LEWIS, 9, 1, True, "is off to Tenerife", soon, soon)
    assert people.recall(LEWIS, 9, 1, "Tenerife")[0].kind == PLAN and people.storage()["plans"] == 1
    assert people.recall(ADAM, 9, 1, "Tenerife") == []


async def test_nothing_about_plans_reaches_the_online_model(home):  # noqa: F811
    soon = time.time() + DAY
    vector = (await home.bot.meaning.of(["is flying the A320 to Tenerife"]))[0]
    home.bot.people.add_plan(LEWIS, 9, 1, True, "is flying the A320 to Tenerife", soon, soon, vector)
    home.world.script = [say("Check the bleed.")] * 3
    await home.tell("Lewis", "Dave, why won't the packs start on my A320?")
    assert home.world.asked and "Tenerife" not in left_the_server(home)


def test_lots_of_plans_and_opinions_are_still_quick(world):
    people, now = world.people, time.time()
    vector = tuple([0.1] * 384)
    with people.lock, people.db:
        people.db.executemany("INSERT INTO plans(person,guild,place,open,created,text,key,starts,ends,vec) VALUES(?,9,1,1,?,?,?,?,?,?)",
                              [(LEWIS, now, f"is off to place{i}", f"is off to place{i}", now + i * DAY, now + i * DAY, bytes([i % 100] * 384)) for i in range(2000)])
        people.db.executemany("INSERT INTO views(guild,place,open,created,topic,key,text,vec) VALUES(9,1,1,?,?,?,?,?)", [(now, f"thing{i}", f"thing{i}", "fine", bytes([i % 100] * 384)) for i in range(5000)])
    began = time.monotonic()
    people.plans_about(LEWIS, 9, 1, "place1500", vector)
    people.view_on(9, 1, "what about thing", vector)
    assert time.monotonic() - began < 0.5


def test_a_new_event_still_lands_in_the_old_tables(world):
    world.people.add_event(LEWIS, 9, 1, True, "was moaning about the printer")
    assert world.people.recall(LEWIS, 9, 1, "printer")[0].kind == EVENT
    assert People(world.people.path).healthy() == ""


async def test_two_trips_are_two_trips(home):  # noqa: F811
    people, now = home.bot.people, time.time()
    vector = (await home.bot.meaning.of(["is flying to Oslo"]))[0]                                # as alike as they can be
    for what, day in (("is flying to Oslo", 3), ("is flying to Rome", 4), ("is flying to Rome with Tom", 4), ("is flying to Rome", 9)):
        people.add_plan(LEWIS, 9, 1, True, what, now + day * DAY, now + day * DAY, vector)
    assert [(p.text, round((p.when - now) / DAY)) for p in people.plans(LEWIS, 9, 1)] == [("is flying to Oslo", 3), ("is flying to Rome with Tom", 4), ("is flying to Rome", 9)]
