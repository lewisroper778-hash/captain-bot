"""What's said in private stays there, whatever it's about. Harry found two ways round that in 2.2.0.dev1, and looking for the same fault turned up three more, which 2.1.0 had too.

The rule: something said in a private channel may change what Dave knows in that channel, and nothing that anybody else can see."""
import datetime as dt
import itertools
import json
import random
import re
import time

import pytest

from captain import plans
from captain.index import EPISODE, FACT, OLD, PLAN
from captain.keeper import Said
from tests.conftest import say
from tests.test_discord import room  # noqa: F401
from tests.test_local import nas  # noqa: F401
from tests.test_privacy import ADAM, LEWIS, TOM, gemma, home, left_the_server  # noqa: F401

DAY, SERVER, ELSEWHERE = 86400, 9, 77
GENERAL, LOUNGE, BACK_ROOM, OFFICE, AWAY = 1, 2, 3, 4, 5            # the first two are public, the next two private, and the last is on another server


def in_days(n):
    return time.time() + n * DAY


def dates(people, place, guild=SERVER, person=LEWIS):
    return [(p.text, round((p.when - time.time()) / DAY)) for p in people.plans(person, guild, place)]


@pytest.fixture
def people(world):
    return world.people


# ---------------------------------------------------------------- plans
def test_a_new_date_given_in_private_stays_there(people):
    people.add_plan(LEWIS, SERVER, GENERAL, True, "has their driving test", in_days(7), in_days(7))
    people.add_plan(LEWIS, SERVER, BACK_ROOM, False, "has their driving test", in_days(20), in_days(20))
    assert dates(people, GENERAL) == dates(people, LOUNGE) == dates(people, OFFICE) == [("has their driving test", 7)]
    assert dates(people, BACK_ROOM) == [("has their driving test", 20)]                          # and only the new one there
    assert people.worth_asking(LEWIS, SERVER, GENERAL, in_days(6)) is None                         # he might be wrong about it, so he doesn't bring it up
    assert people.worth_asking(LEWIS, SERVER, BACK_ROOM, in_days(19))[0].when > in_days(18)
    people.add_plan(LEWIS, SERVER, BACK_ROOM, False, "has their driving test", in_days(25), in_days(25))
    assert dates(people, BACK_ROOM) == [("has their driving test", 25)] and dates(people, GENERAL) == [("has their driving test", 7)]


def test_a_new_date_given_in_the_open_is_known_everywhere(people):
    people.add_plan(LEWIS, SERVER, BACK_ROOM, False, "has their driving test in a borrowed hearse", in_days(20), in_days(20), (1.0, 0.0))
    people.add_plan(LEWIS, SERVER, GENERAL, True, "has their driving test", in_days(9), in_days(9), (1.0, 0.0))
    assert dates(people, GENERAL) == dates(people, BACK_ROOM) == [("has their driving test", 9)] and "hearse" not in str(people.recall(LEWIS, SERVER, GENERAL, "driving test hearse", past=True))
    people.add_plan(LEWIS, SERVER, LOUNGE, True, "has their driving test", in_days(12), in_days(12))
    assert dates(people, GENERAL) == [("has their driving test", 12)]


def test_saying_the_same_date_in_private_changes_nothing(people):
    people.add_plan(LEWIS, SERVER, GENERAL, True, "is off to Tenerife", in_days(2), in_days(2))
    assert people.add_plan(LEWIS, SERVER, BACK_ROOM, False, "is off to Tenerife", in_days(2), in_days(2)) == ""
    assert people.worth_asking(LEWIS, SERVER, GENERAL)[0].text == "is off to Tenerife"


def test_calling_something_off_in_private(people):
    people.add_plan(LEWIS, SERVER, GENERAL, True, "is off to Tenerife", in_days(2), in_days(2))
    assert people.plan_off(LEWIS, SERVER, BACK_ROOM, "not going to Tenerife") == "is off to Tenerife"          # private unless it's told otherwise
    assert dates(people, BACK_ROOM) == [] and dates(people, GENERAL) == [("is off to Tenerife", 2)]
    assert people.worth_asking(LEWIS, SERVER, GENERAL) is None and people.worth_asking(LEWIS, SERVER, GENERAL, in_days(5)) is None       # he doesn't ask how a cancelled holiday went
    assert people.plan_off(LEWIS, SERVER, GENERAL, "Tenerife is cancelled", open=True) and dates(people, GENERAL) == []


# ---------------------------------------------------------------- things left unfinished
def test_what_was_said_about_finishing_something_stays_where_it_was_said(people):
    people.add_episode(SERVER, GENERAL, True, [LEWIS, TOM], "Lewis was rebuilding his flight deck", "Lewis still has to fit the throttle quadrant", when=in_days(-1))
    assert people.finished(LEWIS, SERVER, BACK_ROOM, "fitted the throttle quadrant after the row with my landlord", "Lewis") == 1
    for person, place in itertools.product((LEWIS, TOM), (GENERAL, LOUNGE, OFFICE)):
        found = [m for m in people.recall(person, SERVER, place, "flight deck") if m.kind == EPISODE]
        assert found and not found[0].outcome and not found[0].unfinished                         # neither that it's done nor that it isn't
        assert "landlord" not in str(people.together(SERVER, place, LEWIS, TOM)) + str(people.episodes(person, SERVER, place))
        assert people.loose_end(person, SERVER, place, "Lewis") is None                             # and he stops asking
    assert "landlord" in people.recall(LEWIS, SERVER, BACK_ROOM, "flight deck")[0].outcome
    people.add_episode(SERVER, GENERAL, True, [LEWIS], "Lewis was painting", "Lewis still has to paint the shed", when=in_days(-1))
    assert people.finished(LEWIS, SERVER, GENERAL, "painted the shed", "Lewis", open=True) == 1 and people.recall(LEWIS, SERVER, LOUNGE, "painting")[0].outcome == "painted the shed"


# ---------------------------------------------------------------- facts
def test_a_change_mentioned_in_private(people):
    people.remember(LEWIS, "mainly flies the A320", place=GENERAL, open=True, guild=SERVER)
    people.remember(LEWIS, "mainly flies the 737 now", place=BACK_ROOM, open=False, guild=SERVER)
    told = lambda place: [f.text for f in people.facts(LEWIS, place, guild=SERVER)]
    assert told(GENERAL) == told(LOUNGE) == ["mainly flies the A320"] and told(BACK_ROOM) == ["mainly flies the 737 now"]
    assert [f.text for f in people.essentials(LEWIS, GENERAL, SERVER)] == ["mainly flies the A320"] and [f.text for f in people.essentials(LEWIS, BACK_ROOM, SERVER)] == ["mainly flies the 737 now"]
    assert [m.kind for m in people.recall(LEWIS, SERVER, GENERAL, "flies", past=True)] == [FACT]                 # "that has changed" would give it away as well
    assert {m.kind: m.text for m in people.recall(LEWIS, SERVER, BACK_ROOM, "flies", past=True)} == {FACT: "mainly flies the 737 now", OLD: "mainly flies the A320"}
    assert people.count(LEWIS, GENERAL, SERVER) == people.count(LEWIS, BACK_ROOM, SERVER) == 1
    people.remember(LEWIS, "mainly flies the A320", place=BACK_ROOM, open=False, guild=SERVER)                     # changed his mind back
    assert told(BACK_ROOM) == ["mainly flies the A320"] == told(GENERAL)
    people.remember(LEWIS, "mainly flies the 787 now", place=GENERAL, open=True, guild=SERVER)                     # and this one is for everybody
    assert told(BACK_ROOM) == told(GENERAL) == ["mainly flies the 787 now"]


def test_giving_something_up_in_private(people):
    people.remember(LEWIS, "plays Fortnite", place=GENERAL, open=True, guild=SERVER)
    assert people.no_longer(LEWIS, "plays Fortnite", None, BACK_ROOM, SERVER) == "plays Fortnite"
    assert [f.text for f in people.facts(LEWIS, GENERAL, guild=SERVER)] == ["plays Fortnite"] and people.facts(LEWIS, BACK_ROOM, guild=SERVER) == []
    assert people.no_longer(LEWIS, "plays Fortnite", None, GENERAL, SERVER, open=True) and people.facts(LEWIS, GENERAL, guild=SERVER) == []


def test_what_somebody_says_about_you_in_private_is_not_shown_to_you(people):
    for text, place, open, guild in (("Tom is their boss", BACK_ROOM, False, SERVER), ("Tom is their brother", GENERAL, True, SERVER), ("Tom is their landlord", AWAY, True, ELSEWHERE)):
        people.remember(LEWIS, text, place=place, open=open, guild=guild)
        people.link(LEWIS, text, TOM)
    assert [t for _, _, t in people.said_about(TOM, SERVER, GENERAL)] == ["Tom is their brother"] and {t for _, _, t in people.said_about(TOM, SERVER, BACK_ROOM)} == {"Tom is their boss", "Tom is their brother"}
    boss = people._one("SELECT id FROM facts WHERE text='Tom is their boss'")[0]
    assert not people.unlink(TOM, boss, SERVER, GENERAL) and people.unlink(TOM, boss, SERVER, BACK_ROOM)           # guessing the number doesn't work either


# ---------------------------------------------------------------- the same thing said in both places
def test_saying_it_in_private_first_does_not_stop_it_being_remembered_in_the_open(people):
    people.add_event(LEWIS, SERVER, BACK_ROOM, False, "burnt the roast")
    people.add_event(LEWIS, SERVER, GENERAL, True, "burnt the roast")
    people.add_joke(SERVER, BACK_ROOM, False, [LEWIS], "the goose")
    people.add_joke(SERVER, GENERAL, True, [LEWIS], "the goose")
    people.add_view(SERVER, GENERAL, True, "what do you think of gravy", "Food of kings.")
    people.add_view(SERVER, BACK_ROOM, False, "what do you think of gravy", "Overrated, but don't tell anyone.")
    assert people.recall(LEWIS, SERVER, GENERAL, "burnt roast") and people.jokes(SERVER, GENERAL)
    assert people.view_on(SERVER, GENERAL, "what do you think of gravy") == "Food of kings." and "Overrated" in people.view_on(SERVER, BACK_ROOM, "what do you think of gravy")


# ---------------------------------------------------------------- other servers, and people with memory off
def test_servers_never_mix(people):
    people.add_plan(LEWIS, SERVER, GENERAL, True, "has their driving test", in_days(7), in_days(7))
    people.add_plan(LEWIS, ELSEWHERE, AWAY, True, "has their driving test", in_days(20), in_days(20))
    people.plan_off(LEWIS, ELSEWHERE, AWAY, "driving test cancelled", open=True)
    people.add_episode(SERVER, GENERAL, True, [LEWIS], "Lewis was painting", "Lewis still has to paint the shed", when=in_days(-1))
    assert people.finished(LEWIS, ELSEWHERE, AWAY, "painted the shed", "Lewis", open=True) == 0
    assert dates(people, GENERAL) == [("has their driving test", 7)] and dates(people, AWAY, ELSEWHERE) == [] and people.loose_end(LEWIS, SERVER, GENERAL, "Lewis")
    people.remember(LEWIS, "mainly flies the A320", place=GENERAL, open=True, guild=SERVER)
    people.remember(LEWIS, "mainly flies the 737 now", place=AWAY, open=True, guild=ELSEWHERE)
    assert [f.text for f in people.facts(LEWIS, GENERAL, guild=SERVER)] == ["mainly flies the A320"]


def test_memory_off_means_nothing_changes_either(people):
    people.add_plan(LEWIS, SERVER, GENERAL, True, "is off to Tenerife", in_days(2), in_days(2))
    people.add_episode(SERVER, GENERAL, True, [LEWIS, TOM], "Lewis was painting", "Lewis still has to paint the shed", when=in_days(-1))
    people.switch(LEWIS, False)
    assert people.plan_off(LEWIS, SERVER, GENERAL, "Tenerife is cancelled", open=True) is None and people.finished(LEWIS, SERVER, GENERAL, "painted the shed", "Lewis", open=True) == 0
    assert people.together(SERVER, GENERAL, TOM, LEWIS) == (0, None)


async def test_nothing_is_kept_about_somebody_whose_memory_is_off_because_a_friend_said_it(home):  # noqa: F811
    home.bot._named = lambda guild, name: TOM if name.lower() == "tom" else None
    home.bot.people.switch(TOM, False)
    message = await home.tell("Lewis", "Dave, remember that Tom is my boss")
    assert home.bot.people._one("SELECT count(*) FROM facts")[0] == 0 and "theirs to tell me" in message.replies[0] and "memory" not in message.replies[0]       # or it would tell Lewis that Tom's is off


def test_deleting_a_memory_takes_its_asides(people):
    people.heard_talking(LEWIS, 5, False, False)
    people.remember(LEWIS, "mainly flies the A320", place=GENERAL, open=True, guild=SERVER)
    people.remember(LEWIS, "mainly flies the 737 now", place=BACK_ROOM, open=False, guild=SERVER)
    people.add_plan(LEWIS, SERVER, GENERAL, True, "is off to Tenerife", in_days(2), in_days(2))
    people.plan_off(LEWIS, SERVER, BACK_ROOM, "not going to Tenerife")
    people.add_episode(SERVER, GENERAL, True, [LEWIS], "Lewis was painting", "Lewis still has to paint the shed", when=in_days(-1))
    people.finished(LEWIS, SERVER, BACK_ROOM, "painted the shed", "Lewis")
    assert people._one("SELECT count(*) FROM asides")[0] == 3
    people.forget(LEWIS)
    assert people._one("SELECT count(*) FROM asides")[0] == 0


# ---------------------------------------------------------------- the whole way through, as people would meet it
async def test_harrys_two_findings_through_discord(home):  # noqa: F811
    people = home.bot.people
    home.nas.replies = [gemma("Right.")] * 9
    first, second = (dt.datetime.now(plans.UK).date() + dt.timedelta(days=n) for n in (17, 24))
    said = lambda day: f"{day.day} {day:%B}"
    people.add_episode(SERVER, GENERAL, True, [LEWIS], "Lewis has been doing up his shed", "Lewis still has to fix the shed roof", when=in_days(-1))
    await home.tell("Lewis", f"Dave, my driving test is on {said(first)}")
    home.channel.id, home.channel.private = BACK_ROOM, True
    home.channel.log.clear()
    await home.tell("Lewis", f"Dave, my driving test is on {said(second)} now")
    await home.tell("Lewis", "Dave, I've finally fixed the shed roof, cost me two grand")
    here = await home.tell("Lewis", "Dave, when's my driving test?")
    assert said(second) in here.replies[0] and "two grand" in str(people.recall(LEWIS, SERVER, BACK_ROOM, "shed"))
    home.channel.id, home.channel.private = GENERAL, False
    home.channel.log.clear()
    home.nas.chats.clear()
    there = await home.tell("Lewis", "Dave, when's my driving test?")
    assert said(first) in there.replies[0] and said(second) not in there.replies[0]
    await home.tell("Lewis", "Dave, what was I doing with my shed?")
    assert "shed" in str(home.nas.chats) and "two grand" not in str(home.nas.chats) and "grand" not in left_the_server(home)


async def test_calling_it_off_in_private_through_discord(home):  # noqa: F811
    people = home.bot.people
    home.nas.replies = [gemma("Right.")] * 9
    day = dt.datetime.now(plans.UK).date() + dt.timedelta(days=17)
    await home.tell("Lewis", f"Dave, my driving test is on {day.day} {day:%B}")
    home.channel.id, home.channel.private = BACK_ROOM, True
    await home.tell("Lewis", "Dave, my driving test has been cancelled")
    assert people.plans(LEWIS, SERVER, BACK_ROOM) == [] and len(people.plans(LEWIS, SERVER, GENERAL)) == 1
    home.channel.id, home.channel.private = GENERAL, False
    await home.tell("Lewis", "Dave, my driving test has been cancelled")
    assert people.plans(LEWIS, SERVER, GENERAL) == []


async def test_the_diary_follows_the_same_rule(home):  # noqa: F811
    people, keeper = home.bot.people, home.bot.keeper
    people.remember(LEWIS, "plays Fortnite", place=GENERAL, open=True, guild=SERVER)
    chat = [Said(1, LEWIS, "Lewis", "I've given up playing Fortnite for good, it was eating every evening I had"), Said(2, 0, "Dave", "About time."), Said(3, LEWIS, "Lewis", "honestly never playing Fortnite again")]
    home.nas.replies = [{"role": "assistant", "content": json.dumps({"summary": "", "unfinished": "", "in_joke": "", "facts": [], "events": [], "over": [{"who": "Lewis", "what": "plays Fortnite"}]})}]
    await keeper.remember(BACK_ROOM, SERVER, False, chat)
    assert [f.text for f in people.facts(LEWIS, GENERAL, guild=SERVER)] == ["plays Fortnite"] and "plays Fortnite" not in [f.text for f in people.facts(LEWIS, BACK_ROOM, guild=SERVER)]


async def test_five_hundred_updates_in_a_random_order(home):  # noqa: F811
    """Every kind of update, by three people, in two public channels, two private ones and another server. Everything said carries where it was said, and nothing may turn up anywhere it couldn't have been heard."""
    dice, people = random.Random(5), home.bot.people
    where = {GENERAL: (SERVER, True), LOUNGE: (SERVER, True), BACK_ROOM: (SERVER, False), OFFICE: (SERVER, False), AWAY: (ELSEWHERE, True)}
    things, start = ("shed", "boat", "piano", "exam"), time.time() + 3600
    for n in range(500):
        person, place = dice.choice((LEWIS, TOM, ADAM)), dice.choice(list(where))
        guild, open = where[place]
        thing, tag, day = dice.choice(things), f"zq{place}x{n}", dice.randint(2, 40)
        act = dice.randrange(9)
        if act == 0:
            people.add_plan(person, guild, place, open, f"is moving the {thing}", start + day * DAY + place, start + day * DAY + place)            # where it was said is hidden in the seconds
        elif act == 1:
            people.plan_off(person, guild, place, f"not moving the {thing}", open=open)
        elif act == 2:
            people.add_episode(guild, place, open, [person], f"{tag} they talked about the {thing}", f"still has to mend the {thing}", when=in_days(-dice.randint(1, 6)))
        elif act == 3:
            people.finished(person, guild, place, f"mended the {thing} {tag}", "", open=open)
        elif act == 4:
            people.remember(person, f"mainly flies the {tag} now", place=place, open=open, guild=guild)
        elif act == 5:
            people.no_longer(person, f"collects {thing}s", None, place, guild, open=open)
        elif act == 6:
            people.remember(person, f"collects {thing}s", place=place, open=open, guild=guild)
        elif act == 7:
            people.add_event(person, guild, place, open, f"dropped the {thing} {tag}")
        else:
            text = f"Tom is their {tag}"
            people.remember(person, text, place=place, open=open, guild=guild)
            people.link(person, text, TOM)
        for here, (server, _) in where.items():
            seen = [str(people.facts(person, here, guild=server)), str(people.essentials(person, here, server)), str(people.episodes(person, server, here, 50)), str(people.said_about(TOM, server, here)), str(people.loose_end(person, server, here)),
                    *(str(people.recall(person, server, here, about, past=True, follow=True, limit=40, enough=0.0)) for about in (thing, "flies", "talked"))] if n % 5 == 0 else []
            allowed = {p for p, (s, o) in where.items() if s == server and o} | {here}
            for found in re.findall(r"zq(\d)x", "".join(seen)):
                assert int(found) in allowed, (n, act, here, found)
            for plan in people.plans(person, server, here):
                assert round((plan.when - start) % DAY) in allowed, (n, here, plan)
    assert people._one("SELECT count(*) FROM asides")[0] > 10                                         # so it really did happen
    assert people.healthy() == ""


async def test_the_online_model_still_hears_nothing(home):  # noqa: F811
    people = home.bot.people
    people.add_plan(LEWIS, SERVER, GENERAL, True, "is flying the A320 to Oslo", in_days(2), in_days(2))
    people.add_plan(LEWIS, SERVER, GENERAL, False, "is flying the A320 to Rome", in_days(2), in_days(2))
    home.world.script = [say("Check the bleed.")] * 3
    await home.tell("Lewis", "Dave, why won't the packs start on my A320?")
    assert home.world.asked and not any(w in left_the_server(home) for w in ("Oslo", "Rome")) and PLAN not in [m.kind for m in people.recall(TOM, SERVER, GENERAL, "Oslo")]
