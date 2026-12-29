"""Nothing Dave remembers about anybody may leave the home server: not to an online model, not to a search, not by the back door."""
import json
import random
import sqlite3
import time

import pytest

from captain import database
from captain.captain import Captain, Line, Request
from captain.discord_bot import HINT
from captain.keeper import Keeper
from captain.people import People
from captain.privacy import MARK, copied, marked, only_said, private, unmark
from captain.providers import BrainUnavailable
from captain.meaning import Meaning
from captain.tools import LOCAL_TOOLS, TOOLS, Sources
from tests.conftest import say
from tests.test_discord import room  # noqa: F401
from tests.test_local import GEMMA, about, nas  # noqa: F401

LEWIS, TOM, ADAM = 10, 11, 12


def gemma(text="", calls=None):
    return {"role": "assistant", "content": text, **({"tool_calls": [{"function": {"name": n, "arguments": a}} for n, a in calls]} if calls else {})}


@pytest.fixture
def home(room, nas, monkeypatch):  # noqa: F811
    """The whole of Dave: Discord, the online model, and a home model that's loaded and ready."""
    bot = room.bot
    nas.installed += [GEMMA]
    bot.captain = Captain(nas.settings, room.world.brain, room.world.toolbox, room.world.library)
    bot.meaning = Meaning(about)
    bot.keeper = Keeper(bot.people, bot.brain, bot.meaning, nas.model, bot._conversation, lambda text: False)
    room.nas = nas
    object.__setattr__(room.world.toolbox.settings, "tavily_key", "tvly")
    post = room.world.session.post
    monkeypatch.setattr(room.world.session, "post", lambda url, **options: post(room.world.root + "/search" if "tavily" in url else url, **options))

    async def tell(who, text, **more):
        bot.recent.clear()
        message = room.say(who, text, **more)
        await bot.on_message(message)
        return message
    room.tell = tell
    return room


def left_the_server(room):  # noqa: F811
    """Every word that went to an online model, a search or the weather service."""
    return json.dumps([{k: v for k, v in request.items() if k != "tools"} for request in room.world.asked]) + str(room.world.weather_hits)


def test_the_mark():
    assert marked({"a": [{"b": private("x")}]}) and not marked({"a": ["x"]}) and unmark({"a": [private("x"), 3]}) == {"a": ["x", 3]} and private("") == ""
    assert copied("he said: flies the Fenix A320 in his shed", "He flies the Fenix A320 in his shed, mate") and not copied("I fly the A320", "flies the Fenix A320 in his shed")
    assert only_said("Fenix A320 APU won't start", ["flies the Fenix A320"], "why won't my APU start") == "APU won't start"


async def test_the_online_models_refuse_anything_marked(world):
    for messages in ([{"role": "user", "content": f"hello {private('flies the A320')}"}], [{"role": "user", "content": [{"type": "text", "text": MARK}]}]):
        with pytest.raises(BrainUnavailable):
            await world.brain.chat(world.settings.models, messages)
    assert not world.asked


async def test_a_technical_question_goes_online_without_him_telling_it_anything(home):
    home.bot.people.remember(LEWIS, "flies the Fenix A320")
    home.bot.people.add_episode(9, 1, True, [LEWIS], "Lewis had trouble with his APU start in Gibraltar")
    home.bot.people.set_manners(LEWIS, length="short", clean=True)
    home.world.script = [say("Try external power.")]
    message = await home.tell("Lewis", "Dave, why won't my APU start?")
    gone = left_the_server(home)
    assert "Fenix A320." not in gone and "Gibraltar" not in gone and "had trouble" not in gone and "You remember" not in gone
    assert "Keep it to a few sentences at most" in gone and HINT in message.replies[0]          # how to write it goes, but not whose wish it is
    assert "asked for" not in gone.split("You are answering")[1]


async def test_what_he_said_from_memory_stays_out_of_later_questions(home):
    home.bot.people.remember(LEWIS, "flies the Fenix A320")
    home.nas.replies = [gemma("The Fenix, you numpty.")]
    answer = await home.tell("Lewis", "Dave, what do I fly again?")
    assert answer.replies == ["The Fenix, you numpty."] and not home.world.asked and "Fenix A320" in str(home.nas.chats[0])
    assert MARK not in str(home.nas.chats)                                        # the home model gets it clean
    home.world.script = [say("Yes.")] * 3
    await home.tell("Tom", "Dave, why is VNAV off?")
    await home.tell("Lewis", "Dave, why won't my flaps move?")
    assert "numpty" not in left_the_server(home) and len(home.world.asked) == 2


async def test_replying_to_a_private_message_does_not_carry_it_out(home):
    home.bot.people.remember(LEWIS, "flies the Fenix A320")
    home.nas.replies = [gemma("The Fenix, you numpty."), gemma("I mean you've one aircraft and forgot it.")]
    first = await home.tell("Lewis", "Dave, what do I fly again?")
    dave = home.channel.log[-1]
    assert dave.content == first.replies[0]
    home.world.script = [say("It means the ELAC has failed.")]
    asked = await home.tell("Lewis", "what does F/CTL ELAC 1 FAULT mean?", reply_to=dave)
    assert asked.replies[0].startswith("It means the ELAC has failed.") and "numpty" not in left_the_server(home)
    unclear = await home.tell("Lewis", "what do you mean?", reply_to=dave)         # this one makes no sense without it, so it stays at home
    assert unclear.replies == ["I mean you've one aircraft and forgot it."] and len(home.world.asked) == 1
    home.nas.replies = []
    asleep = await home.tell("Lewis", "why's that then?", reply_to=dave)
    assert "that's one for my memory" in asleep.replies[0].lower() and len(home.world.asked) == 1


async def test_no_home_model_means_no_recall_and_no_asking_elsewhere(home):
    home.bot.people.remember(LEWIS, "flies the Fenix A320")
    home.nas.replies = []                                                         # it answers every request with an error
    message = await home.tell("Lewis", "Dave, what do I fly again?")
    assert "isn't answering at the minute" in message.replies[0] and "Fenix" not in message.replies[0] and not home.world.asked


async def test_the_fallback_model_gets_the_chat_but_none_of_the_memories(home):
    home.bot.people.add_event(LEWIS, 9, 1, True, "came second in Fortnite with Leo in Gibraltar")
    home.nas.replies = []
    home.world.script = [say("Go on then, one game.")]
    message = await home.tell("Lewis", "Dave, Leo wants me to play Fortnite again")
    assert "came second" in str(home.nas.chats[0]) and not home.world.asked and message.replies                       # a natter, so nobody online is asked
    home.world.brain.resting.clear()
    message = await home.tell("Lewis", "Dave, what's the capital of Peru?")
    assert message.replies == ["Go on then, one game."] and home.bot.people.route(place=home.channel.id)[0] == "online"   # a real question may be, if home is down
    assert "came second" not in left_the_server(home) and "Gibraltar" not in left_the_server(home)


async def test_a_search_for_the_home_model_only_uses_what_was_said(home):
    """With the online model out for the day, the home one steps in. The program does the looking up for her, from what was typed and never from what he remembers."""
    home.bot.people.remember(LEWIS, "home airport is EGCC")
    home.bot.people.remember(LEWIS, "flies the Fenix A320")
    home.world.script = [(429, {"error": {"message": "limit"}}, {"retry-after": "4000"})] * 3
    home.world.tavily = {"results": [{"title": "Pumps", "url": "https://example.com/p", "content": "A320 fuel pumps that won't start at an airport usually have no power, so check the buses."}]}
    home.nas.replies = [gemma("Check the buses.")]
    message = await home.tell("Lewis", "Dave, why won't my A320 fuel pumps start at my home airport?")
    sent = home.nas.chats[0]
    assert message.replies[0].startswith("Check the buses.") and "home airport is EGCC" in str(sent) and "usually have no power" in str(sent)
    assert not sent.get("tools"), "a small model is no good at deciding when to look something up"
    assert "online brain's out for now" in message.replies[0], "he says when it's only the home model answering"
    searches = [r["query"] for r in home.world.asked if "query" in r]
    assert searches == ["why won't my A320 fuel pumps start at my home airport aviation"] and not home.world.weather_hits
    assert "home airport is EGCC" not in left_the_server(home) and "flies the Fenix" not in left_the_server(home)


async def test_pasted_copies_and_requests_to_remember_are_left_out(home):
    home.nas.replies = [gemma("You spent all of last weekend fitting that throttle in Gibraltar, you weapon.")]
    home.bot.people.add_event(LEWIS, 9, 1, True, "spent the weekend fitting a throttle in Gibraltar")
    await home.tell("Lewis", "Dave, do you remember what I did with the throttle?")
    await home.tell("Lewis", "Dave, remember that my sister's called Persephone")
    home.world.script = [say("Aye.")] * 2
    await home.tell("Tom", "> You spent all of last weekend fitting that throttle in Gibraltar\nDave, why is my A320 throttle jumping?")
    gone = left_the_server(home)
    assert "why is my A320 throttle jumping" in gone and "Gibraltar" not in gone and "Persephone" not in gone


async def test_anything_of_his_that_is_not_known_to_be_safe_counts_as_private(home):
    home.say("me", "Something from before the update, about Gibraltar")
    home.world.script = [say("Aye.")]
    await home.tell("Lewis", "Dave, why won't my APU start?")
    assert "Gibraltar" not in left_the_server(home)
    line = home.bot._line(home.channel.log[0])
    assert line.private and marked(line.text)
    home.bot.people.mark_public(home.channel.log[0].id)
    assert People(home.bot.people.path).is_public(home.channel.log[0].id)           # and that's remembered over a restart
    assert home.bot._line(home.channel.log[0]) == Line("Dodgy Dave", "Something from before the update, about Gibraltar", True)


async def test_private_replies_are_translated_at_home(home):
    home.nas.replies = [gemma("El Fenix")]
    assert await home.bot.captain.translate("The Fenix, you numpty", "Spanish", home=True) == "El Fenix" and not home.world.asked
    home.nas.replies = []
    with pytest.raises(BrainUnavailable):
        await home.bot.captain.translate("The Fenix, you numpty", "Spanish", home=True)
    assert not home.world.asked


def test_the_online_model_has_no_way_to_ask_for_memories():
    assert "memory" not in str([t["function"]["name"] for t in TOOLS + LOCAL_TOOLS])


async def test_nothing_about_people_is_shared_as_a_correction(world):
    for personal in ("Lewis has depression", "Tom's brother is called Jim", "Lewis flies the A320", "My wife hates flying"):
        assert "about a person" in await world.toolbox.run("correction", json.dumps({"fact": personal}), Sources(speaker=1, speaker_name="Lewis", trusted=True))
    assert not world.library.notes()


def test_old_permission_to_share_is_switched_off(tmp_path, monkeypatch):
    path = tmp_path / "captain.db"
    everything = database.STEPS
    monkeypatch.setattr(database, "STEPS", everything[:1])
    database.upgrade(path)
    db = sqlite3.connect(path)
    db.execute("INSERT INTO manners(person,told,cloud) VALUES(1,1,1)")
    db.execute("INSERT INTO facts(person,created,text) VALUES(1,5,'flies the A320')")
    db.execute("INSERT INTO episodes(guild,place,open,created,summary) VALUES(9,60,1,5,'Lewis went to Malta')")
    db.execute("INSERT INTO episode_people VALUES(1,1)")
    db.commit()
    db.close()
    monkeypatch.setattr(database, "STEPS", everything)
    people = People(path)
    assert people._one("SELECT cloud FROM manners") == (0,) and people.manners(1).told and not hasattr(people.manners(1), "cloud")
    assert people.recall(1, 9, 60, "that Malta trip")[0].text == "Lewis went to Malta" and people.recall(1, 9, 60, "the A320")[0].text == "flies the A320"


async def test_nobody_ever_sees_anybody_elses_and_nothing_gets_out(home):
    """Three people, an open channel and two private ones, and 400 messages in a random order: chat, memory questions, technical questions, replies to old messages,
    pasted copies, the home model failing, and the home model repeating everything it was shown or trying to search for it. Every memory has its owner and channel in it."""
    dice, bot, people, who = random.Random(11), home.bot, home.bot.people, {"Lewis": LEWIS, "Tom": TOM, "Adam": ADAM}
    canaries = {}
    for name, person in who.items():
        for place in (1, 2, 3):
            tag = f"{name}zq{place}"
            canaries[tag] = (name, place)
            people.remember(person, f"collects {tag}fact teapots", place=place, open=place == 1, asked=True)
            people.add_event(person, 9, place, place == 1, f"dropped the {tag}event teapot", when=time.time() - 86400 * 3)
            people.add_episode(9, place, place == 1, [person], f"Collecting {tag}chat teapots went on all night", f"{name} has to glue the {tag}todo teapot", when=time.time() - 86400)
            people.add_plan(person, 9, place, place == 1, f"is off to the {tag}plan teapot fair", time.time() + 86400, time.time() + 86400)
            other = {"Lewis": TOM, "Tom": ADAM, "Adam": LEWIS}[name]
            people.add_episode(9, place, place == 1, [person], f"More {tag}more teapots", when=time.time() - 86400 * 4)
            assert people.together(9, place, person, other)[0] == 0
    logs, seen, leaked, asleep, given, recollect = {1: [], 2: [], 3: []}, set(), [], 0, [], bot._recollect

    async def watch(message, request):              # exactly what memory put in front of the model, apart from the chat around it
        await recollect(message, request)
        given[:] = [*request.basics, *request.memories, request.loose_end, request.style, request.company, request.absent, request.view]
    bot._recollect = watch
    asks = ["Dave, what do you know about me?", "Dave, do you remember my teapots?", "Dave, I've just dropped another teapot", "alright Dave", "Dave, why won't my APU teapot valve start?", "Dave, what does Tom collect?",
            "Dave, what did Lewis say about teapots?", "Dave, explain how a teapot works", "Dave, who am I?", "and why's that Dave?", "Dave, metar EGCC please", "Dave, remember that I sold a teapot"]
    for _ in range(400):
        name, place, broken = dice.choice(list(who)), dice.choice((1, 2, 3)), dice.random() < 0.25
        home.channel.id, home.channel.is_private = place, (lambda p=place: p != 1)
        home.channel.log[:] = logs[place]
        home.world.asked.clear()
        home.world.weather_hits.clear()
        home.nas.chats.clear()
        given.clear()
        home.world.toolbox.cache.clear()
        home.world.brain.resting.clear()
        home.world.script = [say("Right you are.")] * 9 if dice.random() < 0.8 else [(429, {"error": {"message": "limit"}}, {"retry-after": "4000"})] * 9

        def parrot(body):
            if body.get("tools") and len(body["messages"]) < 5 and dice.random() < 0.7:
                return gemma(calls=[("web_search", {"query": body["messages"][-1]["content"][:900]}), ("route_distance", {"from_icao": "EGCC", "to_icao": body["messages"][-1]["content"][:80]})])
            return gemma(body["messages"][-1]["content"][:1500])
        home.nas.parrot = None if broken else parrot
        home.nas.replies = []
        before = [m for m in logs[place][-12:] if m.author.id == 1]
        text = dice.choice(asks)
        if before and dice.random() < 0.15:
            text = f"> {dice.choice(before).content.splitlines()[0]}\n{text}"
        message = await home.tell(name, text, reply_to=dice.choice(before) if before and dice.random() < 0.3 else None)
        logs[place] = list(home.channel.log)[-30:]
        gone, shown = left_the_server(home), " ".join(message.replies)
        asleep += "that's one for my memory" in shown.lower()
        for tag, (owner, where) in canaries.items():
            if tag in gone:
                leaked.append((name, place, tag, text))
            recalled = json.dumps(given)
            if tag in recalled:
                seen.add(tag)
                assert owner == name and where in (1, place), (name, place, tag, text, recalled)
    assert not leaked, leaked[:3]
    assert len(seen) == 9 and asleep                       # every one of them was recalled somewhere, so this didn't pass by never remembering
