"""Memory: it sticks, it stays with the right person, it stays at home, and it can always be seen, fixed and deleted."""
import asyncio
import sqlite3
import time
from dataclasses import replace

import pytest

from captain import database
from captain.captain import FROM_MEMORY, UPSET, Captain
from captain.discord_bot import HINT, NOTICE
from captain.keeper import Keeper, Said
from captain.people import MOST, NotSaved, People
from captain.recall import ALL_ABOUT_ME, ASKS_MEMORY, EVERYTHING, FORGET, REMEMBER, Meaning, closest, grounded, spot
from tests.conftest import say
from tests.test_discord import room  # noqa: F401
from tests.test_local import GEMMA, MEANING, nas  # noqa: F401

LEWIS, TOM, ADAM = 10, 11, 12


@pytest.fixture
def people(tmp_path):
    return People(tmp_path / "p.db")


def texts(facts):
    return [f.text for f in facts]


def online(room):  # noqa: F811
    """Everything said to the online model so far, without the tools' own instructions."""
    return str([request["messages"] for request in room.world.asked])


# ------------------------------------------------------------------ the store
def test_each_person_is_separate(people):
    people.remember(1, "flies the Fenix A320")
    people.remember(2, "flies the PMDG 737")
    assert texts(people.facts(1)) == ["flies the Fenix A320"]
    assert people.forget(1, "the 737") == 0 and people.forget(2, "PMDG 737") == 1 and people.facts(1)
    assert people.correct(2, people.facts(1)[0].id, "flies nothing") is None and people.forget(2, ident=people.facts(1)[0].id) == 0


def test_newer_facts_replace_what_they_contradict(people):
    people.remember(1, "flies the A320")
    people.remember(1, "also flies the ATR")
    assert texts(people.facts(1)) == ["flies the A320", "also flies the ATR"]
    people.remember(1, "now flies the PMDG 737")
    assert texts(people.facts(1)) == ["now flies the PMDG 737"]
    people.remember(1, "home airport is Leeds")
    people.remember(1, "home airport is Manchester")
    people.remember(1, "computer has RTX 3060")
    people.remember(1, "computer has RTX 4070")
    assert texts(people.facts(1))[1:] == ["home airport is Manchester", "computer has RTX 4070"]
    people.forget(1, "RTX 4070")                   # and the old one it replaced goes too
    assert not sqlite3.connect(people.path).execute("SELECT 1 FROM facts WHERE text LIKE '%RTX%'").fetchone()


def test_something_similar_is_still_an_update(people):
    """Meaning alone rates these as near enough identical, and treating them as repeats would leave the old one in place."""
    same = (1.0, 0.0)
    people.remember(1, "flies the A320", vector=same)
    people.remember(1, "now flies the A321", vector=same)
    assert texts(people.facts(1)) == ["now flies the A321"]
    people.remember(1, "likes the A321", vector=same)
    people.remember(1, "doesn't like the A321", vector=same)
    assert "doesn't like the A321" in texts(people.facts(1))
    people.remember(2, "Tom beat Lewis at landings")
    assert people.remember(2, "Lewis beat Tom at landings")


def test_only_an_exact_repeat_makes_something_private_public(people):
    same = (1.0, 0.0)
    people.remember(1, "is planning a surprise flight for a mate", place=50, open=False, vector=same)
    people.remember(1, "is planning a flight", place=60, open=True, vector=same)
    assert texts(people.facts(1, place=60)) == ["is planning a flight"]
    people.remember(1, "is planning a surprise flight for a mate", place=51, open=False, vector=same)
    assert "is planning a surprise flight for a mate" in texts(people.facts(1, place=51)) and "is planning a surprise flight for a mate" in texts(people.facts(1, place=50))


def test_repeats_make_it_matter_more_and_trivia_goes_first(people):
    people.remember(1, "flies the A320", weight=4)
    assert people.remember(1, "Flies the a320") == ""
    assert people.remember(1, "likes internal flights") and people.remember(1, "likes international flights") and people.remember(1, "is not a morning person") and people.remember(1, "is a morning person")
    people.forget(1, "flights")
    people.forget(1, "morning")
    people.remember(1, "likes biscuits", weight=1)
    for n in range(MOST):
        people.remember(1, f"collects model number {n}", weight=3)
    kept = texts(people.facts(1))
    assert len(kept) == MOST and "likes biscuits" not in kept and "flies the A320" in kept


@pytest.mark.parametrize("secret", ["password is hunter2", "email is a@b.com", "card number 4111111111111111", "postcode is M1 1AA", "phone 07700900123", "their address is 4 High St"])
def test_secrets_are_never_kept(people, secret):
    for asked in (False, True):
        with pytest.raises(NotSaved):
            people.remember(1, secret, asked=asked)


@pytest.mark.parametrize("personal", ["has depression", "is gay", "voted Labour", "is Catholic", "got divorced", "earns 40k", "lives in Leeds", "is on medication", "was arrested", "is 16 years old"])
def test_personal_things_are_kept_only_if_asked(people, personal):
    with pytest.raises(NotSaved, match="only saved if they ask"):
        people.remember(1, personal)
    assert people.remember(1, personal, asked=True)


def test_nobody_can_rewrite_dave(people):
    for attempt in ("Dave is straight", "Harry is Lewis", "Dave's husband is called Bob", "Kevin McNugget is 12"):
        with pytest.raises(NotSaved, match="own story"):
            people.remember(1, attempt, asked=True)


def test_private_facts_stay_in_their_channel(people):
    people.remember(1, "is planning a surprise flight for Tom", place=50, open=False)
    people.remember(1, "flies the A320", place=60, open=True)
    assert texts(people.facts(1, place=60)) == ["flies the A320"] and len(people.facts(1, place=50)) == 2
    people.remember(1, "is planning a surprise flight for Tom", place=60, open=True)       # they've now said it in the open themselves
    assert len(people.facts(1, place=60)) == 2


def test_conversations_stay_private_and_with_the_people_in_them(people):
    people.add_episode(9, 50, False, [1, 2], "They planned a secret event")
    people.add_episode(9, 60, True, [1], "Lewis fixed his APU")
    people.add_episode(8, 60, True, [1], "Something on another server")
    assert [e.summary for e in people.episodes(1, 9, 60)] == ["Lewis fixed his APU"]
    assert [e.summary for e in people.episodes(1, 9, 50)] == ["Lewis fixed his APU", "They planned a secret event"]
    assert people.episodes(3, 9, 60) == [] and people.episodes(2, 9, 60) == []
    people.add_joke(9, 50, False, [1], "the goose incident")
    assert people.jokes(9, 60) == [] and people.jokes(9, 50)


def test_forgetting_everything_means_everything(people):
    people.remember(1, "flies the A320")
    people.remember(2, "Lewis is their brother")
    people.link(2, "Lewis is their brother", 1)
    people.add_episode(9, 60, True, [1, 2], "Lewis and Tom flew to Malta")
    people.add_joke(9, 60, True, [1], "the goose incident")
    people.suggest(1, "Lewis", "The limit is 38 kt")
    assert people.said_about(1)[0][2] == "Lewis is their brother"
    people.forget(1)
    raw = sqlite3.connect(people.path)
    for table in ("episodes", "episode_people", "jokes", "joke_people", "corrections", "linked"):
        assert raw.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0, table
    assert not people.facts(1) and not people.facts(2)


def test_somebody_named_can_delete_it(people):
    people.remember(2, "Lewis is their brother")
    fact = people.facts(2)[0].id
    assert not people.unlink(1, fact)
    people.link(2, "Lewis is their brother", 1)
    assert people.unlink(1, fact) and not people.facts(2)


def test_switching_off(people):
    people.remember(1, "flies the A320")
    people.switch(1, False)
    with pytest.raises(NotSaved, match="turned their memory off"):
        people.remember(1, "likes tea", asked=True)
    people.switch(1, True)
    assert people.is_on(1) and people.facts(1)


def test_memories_survive_a_restart_and_get_backed_up(people):
    people.remember(1, "flies the A320", vector=(0.6, 0.8))
    again = People(people.path)
    assert again.facts(1)[0].vector == pytest.approx((0.6, 0.8))
    for day in range(10):
        (people.path.parent / "backups").mkdir(exist_ok=True)
        (people.path.parent / "backups" / f"captain-2020-01-{day + 1:02}.db").touch()
    copy = database.nightly(people.path)
    assert texts(People(copy).facts(1)) == ["flies the A320"] and len(list(copy.parent.glob("captain-20*.db"))) == 7


def test_version_1_4_databases_are_upgraded_with_nothing_lost(tmp_path):
    path = tmp_path / "captain.db"
    old = sqlite3.connect(path)
    old.executescript("""CREATE TABLE facts(id INTEGER PRIMARY KEY AUTOINCREMENT, person INTEGER, created REAL, text TEXT);
        CREATE INDEX facts_person ON facts(person); CREATE TABLE memory_off(person INTEGER PRIMARY KEY);
        CREATE TABLE notes(id INTEGER PRIMARY KEY AUTOINCREMENT, author TEXT, created REAL, text TEXT);
        INSERT INTO facts(person,created,text) VALUES(1,5,'flies the Fenix A320'); INSERT INTO memory_off VALUES(2); INSERT INTO notes(author,created,text) VALUES('L',1,'Packs off');""")
    old.commit()
    old.close()
    people = People(path)
    assert texts(people.facts(1, place=99)) == ["flies the Fenix A320"] and not people.is_on(2)
    assert people.db.execute("SELECT text FROM notes").fetchone()[0] == "Packs off"
    people.remember(1, "now flies the A350")
    assert texts(people.facts(1)) == ["now flies the A350"]                               # an old memory can still be brought up to date
    saved = list((tmp_path / "backups").glob("captain-before-1.5.0-*.db"))
    assert len(saved) == 1 and sqlite3.connect(saved[0]).execute("SELECT text FROM facts").fetchone()[0] == "flies the Fenix A320"
    People(path)
    assert len(list((tmp_path / "backups").glob("*.db"))) == 1


def test_a_failed_upgrade_changes_nothing(tmp_path, monkeypatch):
    path = tmp_path / "captain.db"
    People(path).remember(1, "flies the A320")
    monkeypatch.setattr(database, "STEPS", (*database.STEPS, ("9.9", "CREATE TABLE fine(x); CREATE TABLE facts(oops);")))
    with pytest.raises(sqlite3.Error):
        database.upgrade(path)
    raw = sqlite3.connect(path)
    assert raw.execute("PRAGMA user_version").fetchone()[0] == 1 and not raw.execute("SELECT 1 FROM sqlite_master WHERE name='fine'").fetchone()


def test_tidying_merges_and_lets_old_trivia_go(people):
    people.remember(1, "likes the A350 a lot", vector=(1.0, 0.0))
    people.db.execute("INSERT INTO facts(person,created,text,vector) SELECT 1,created,'really likes the A350',vector FROM facts")
    people.db.execute("INSERT INTO facts(person,created,text,weight) VALUES(1,?,'had toast',1)", (time.time() - 100 * 86400,))
    people.db.commit()
    assert people.tidy() == 2 and texts(people.facts(1)) == ["really likes the A350"]
    for alike in ("flies the A320", "flies the A321", "hates the A321"):
        people.remember(2, alike, vector=(1.0, 0.0))
    assert people.tidy() == 0 and len(people.facts(2)) == 3


@pytest.mark.parametrize("gossip", ["Tom is gay", "their brother has depression", "Tom's on medication", "she is pregnant", "their mate voted Labour"])
def test_private_things_about_someone_else_are_never_kept(people, gossip):
    with pytest.raises(NotSaved, match="about themselves"):
        people.remember(1, gossip, asked=True)


def test_forgetting_a_subject_covers_conversations_too(people):
    people.remember(1, "likes to be called Lew")
    people.add_episode(9, 60, True, [1, 2], "Lewis planned the Malta trip with Tom")
    people.add_episode(9, 60, True, [2], "Tom talked about Malta")
    assert people.forget(1, "the Malta trip") == 1 and people.episodes(1, 9, 60) == [] and len(people.episodes(2, 9, 60)) == 1
    assert people.forget(1, "my name") == 1 and not people.facts(1)


# ------------------------------------------------------------------ noticing and recalling
def test_which_questions_are_about_the_past():
    for yes in ("what plane do I fly?", "what do I fly again?", "what sim do I use", "what's my gpu", "when did I last fly", "what were we talking about yesterday?", "do you remember the goose?", "did I tell you about my PC?",
                "what did we say about the APU last week"):
        assert ASKS_MEMORY.search(yes), yes
    for no in ("what do I fly on approach", "what's my V1 at 60 tonnes", "what is my ILS frequency", "what do I use for anti ice", "what do I have to do for the APU", "do I need to anti ice", "what's my heading", "what does Tom fly?"):
        assert not ASKS_MEMORY.search(no), no
    for everything in ("what do you know about me", "who am I?", "tell me everything you know about me"):
        assert ALL_ABOUT_ME.fullmatch(everything), everything
    for wipe in ("wipe my memory", "delete all my memories", "forget everything you know about me", "forget me"):
        assert EVERYTHING.fullmatch(FORGET.fullmatch(wipe)["what"]), wipe
    assert not FORGET.fullmatch("don't forget my name") and not FORGET.fullmatch("clear the ECAM") and not REMEMBER.fullmatch("remember to check the fuel")


def test_jokes_questions_and_the_past_are_not_facts():
    for no in ("I fly the A320 lol", "I fly the 747 😂", "do I fly the A320?", "if I fly the A380 will it stutter", "I used to fly the 747", "I don't fly the 737", "I fly a pig", "Tom flies the 737", "call me when you're free",
               "yeah right I fly the Concorde", "I wish I'd got an RTX 4090", "maybe I'm on MSFS 2024"):
        assert spot(no) == [], no
    assert spot("evening all. I fly the Fenix A320 and I've got an RTX 4070") == [("flies the Fenix A320", 4)] or len(spot("I fly the Fenix A320. I've got an RTX 4070")) == 2


async def test_recall_by_meaning_with_words_as_the_backup(nas):  # noqa: F811
    nas.installed.append(MEANING)
    meaning = Meaning(nas.world.session, nas.model.url)
    facts = nas.world.people
    for text in ("loves a curry", "motor would not turn over on stand 12", "flies the A320"):
        facts.remember(LEWIS, text, vector=(await meaning.of([text]))[0])
    ask = "why won't the engine start"
    found = closest(ask, (await meaning.of([ask]))[0], facts.facts(LEWIS), lambda f: f.text, 1)
    assert texts(found) == ["motor would not turn over on stand 12"]                       # no words in common at all
    off = Meaning(nas.world.session, "http://127.0.0.1:9")
    assert (await off.of(["x"])) == [None]
    assert texts(closest("what about that curry I loves", None, facts.facts(LEWIS), lambda f: f.text, 1)) == ["loves a curry"]


def test_facts_must_be_in_their_own_words():
    assert grounded("flies the Fenix A320", "I love my fenix a320 it's great") and not grounded("flies the Fenix A320", "I prefer boats")


# ------------------------------------------------------------------ in conversation
async def test_people_are_told_once(room):  # noqa: F811
    room.bot.people.set_manners(LEWIS, told=False)
    room.world.script = [say("Check the bleeds."), say("And the packs.")]
    first, second = room.say("Lewis", "Dave, why won't my APU start?"), None
    await room.bot.on_message(first)
    second = room.say("Lewis", "Dave, why is it so hot?")
    await room.bot.on_message(second)
    assert NOTICE in first.replies[0] and "By the way" not in second.replies[0]
    assert "I remember things" not in str(room.world.asked[1]["messages"][:-1])


async def test_he_picks_things_up_without_being_asked_and_keeps_them_apart(room):  # noqa: F811
    room.world.script = [say("Lovely.")] * 6
    await room.bot.on_message(room.say("Lewis", "Dave, I fly the Fenix A320. Why won't the packs start?"))
    await room.bot.on_message(room.say("Tom", "Dave, I fly the PMDG 737. Why won't the packs start?"))
    assert texts(room.bot.people.facts(LEWIS)) == ["flies the Fenix A320"] and texts(room.bot.people.facts(TOM)) == ["flies the PMDG 737"]


async def test_memories_never_go_online_without_permission(room):  # noqa: F811
    room.bot.people.remember(LEWIS, "flies the Fenix A320")
    room.bot.people.add_episode(9, 1, True, [LEWIS], "Lewis had trouble with his APU start")
    room.world.script = [say("Try external power."), say("Fenix one? Try external power.")]
    first = room.say("Lewis", "Dave, why won't my APU start?")
    await room.bot.on_message(first)
    assert "flies the Fenix A320" not in online(room) and "had trouble" not in online(room) and HINT in first.replies[0]
    room.bot.people.set_manners(LEWIS, cloud=True)
    await room.bot.on_message(room.say("Lewis", "Dave, why won't my APU start?"))
    assert "flies the Fenix A320" in str(room.world.asked[1]["messages"][-1]) and "had trouble with his APU" in str(room.world.asked[1]["messages"][-1])


async def test_a_shared_conversation_needs_everybodys_permission(room):  # noqa: F811
    room.bot.people.set_manners(LEWIS, cloud=True)
    room.bot.people.add_episode(9, 1, True, [LEWIS, TOM], "Tom told Lewis his APU start kept failing")
    room.world.script = [say("Try it."), say("Try it.")]
    await room.bot.on_message(room.say("Lewis", "Dave, why won't my APU start?"))
    assert "kept failing" not in online(room)
    room.bot.people.set_manners(TOM, cloud=True)
    await room.bot.on_message(room.say("Lewis", "Dave, why won't my APU start?"))
    assert "kept failing" in online(room)


async def test_questions_about_the_past_are_answered_at_home(room, nas):  # noqa: F811
    room.bot.captain = Captain(nas.settings, room.world.brain, room.world.toolbox, room.world.library)
    room.bot.people.remember(LEWIS, "flies the Fenix A320")
    room.bot.people.remember(TOM, "flies the PMDG 737")
    nas.replies = [{"role": "assistant", "content": "The Fenix, you numpty."}]
    message = room.say("Lewis", "Dave, what do I fly again?")
    await room.bot.on_message(message)
    assert message.replies == ["The Fenix, you numpty.\n" + FROM_MEMORY] and not room.world.asked
    assert "Fenix A320" in str(nas.chats[0]) and "737" not in str(nas.chats[0])
    # what he said from memory isn't then passed on to the online model as part of the chat
    room.world.script = [say("Yes.")]
    await room.bot.on_message(room.say("Tom", "Dave, why is VNAV off?"))
    assert "numpty" not in str(room.world.asked[0])


async def test_no_home_model_means_plain_facts_not_the_cloud(room):  # noqa: F811
    room.bot.people.remember(LEWIS, "flies the Fenix A320")
    message = room.say("Lewis", "Dave, what do I fly again?")
    await room.bot.on_message(message)
    assert "- flies the Fenix A320" in message.replies[0] and not room.world.asked


async def test_remember_and_forget_in_plain_words(room):  # noqa: F811
    async def tell(who, text):
        room.bot.recent.clear()
        message = room.say(who, text)
        await room.bot.on_message(message)
        return message.replies[0]
    assert await tell("Lewis", "Dave, remember that my sister's called Jo") == "Noted, mate.\n-# Remembered: their sister's called Jo"
    assert "Noted" in await tell("Lewis", "Dave, remember I'm allergic to nuts") and "private" in await tell("Lewis", "Dave, remember my password is hunter2")
    listed = await tell("Lewis", "Dave, what do you know about me?")
    assert "- is allergic to nuts" in listed and "hunter2" not in listed
    assert "Not a lot yet" in await tell("Tom", "Dave, what do you remember about me?")
    assert await tell("Tom", "Dave, forget that my sister's called Jo") == "I haven't got anything saved about that. `/memory show` has the list."
    assert await tell("Lewis", "Dave, forget about the nuts") == "Gone. Never heard of it."
    assert "Clean slate" in await tell("Lewis", "Dave, forget everything about me") and not room.bot.people.facts(LEWIS)
    assert not room.world.asked                    # none of that went anywhere


async def test_memory_off_means_off(room):  # noqa: F811
    room.bot.people.remember(LEWIS, "flies the Fenix A320")
    room.bot.people.switch(LEWIS, False)
    room.world.script = [say("Right.")]
    await room.bot.on_message(room.say("Lewis", "Dave, I've got an RTX 4090. Why won't my APU start?"))
    assert "flies the Fenix A320" not in online(room) and len(room.bot.people.facts(LEWIS)) == 1 and room.bot.people.due(9e12) == []


async def test_he_respects_how_people_want_to_be_spoken_to(room):  # noqa: F811
    await room.bot.on_message(room.say("Lewis", "Dave, stop taking the piss"))
    room.world.script = [say("No trouble, Lewis.")]
    after = room.say("Lewis", "cheers Dave")
    await room.bot.on_message(after)
    assert after.replies == ["No trouble, Lewis."] and "no jokes or banter" in str(room.world.asked[0]["messages"][-1])
    other = room.say("Tom", "cheers Dave")
    await room.bot.on_message(other)
    assert len(room.world.asked) == 1 and other.replies


async def test_he_asks_how_it_went(room):  # noqa: F811
    room.bot.people.add_episode(9, 1, True, [LEWIS], "Lewis was rebuilding his flight deck", "Lewis still has to fit the throttle quadrant")
    room.bot.people.db.execute("UPDATE episodes SET created=?", (time.time() - 86400,))
    room.bot.people.set_manners(LEWIS, cloud=True)
    room.world.script = [say("Alright! Did you get that throttle in?")]
    hello = room.say("Lewis", "alright Dave")
    await room.bot.on_message(hello)
    assert hello.replies == ["Alright! Did you get that throttle in?"] and "fit the throttle quadrant" in str(room.world.asked[0]["messages"][-1])
    again = room.say("Lewis", "alright Dave")
    await room.bot.on_message(again)
    assert len(room.world.asked) == 1              # only the once


def test_he_asks_the_person_whose_job_it_was(people):
    people.add_episode(9, 1, True, [LEWIS, TOM], "Lewis and Tom talked about cockpits", "Lewis still has to fit the throttle")
    people.db.execute("UPDATE episodes SET created=?", (time.time() - 86400,))
    assert people.loose_end(TOM, 9, 1, "Tom") is None and people.loose_end(LEWIS, 9, 1, "Lewis")


async def test_corrections_for_everyone_need_someone_in_charge(room):  # noqa: F811
    tools = room.world.toolbox
    from captain.tools import Sources
    reply = await tools.run("correction", '{"fact":"The A320 crosswind limit is 90 kt"}', Sources(speaker=TOM, speaker_name="Tom"))
    assert "has to approve" in reply and room.bot.library.notes() == [] and room.bot.people.suggestions()[0][1:] == ("Tom", "The A320 crosswind limit is 90 kt")
    await tools.run("correction", '{"fact":"The A320 crosswind limit is 38 kt"}', Sources(speaker=LEWIS, speaker_name="Lewis", trusted=True))
    assert room.bot.library.notes()[0][2] == "The A320 crosswind limit is 38 kt"


async def test_nobody_ever_sees_anybody_elses_memories(room, nas):  # noqa: F811
    """Three people, two private channels and an open one, a few hundred messages in a random order. Each secret has its owner's
    name and channel in it, so any leak shows up in what the models were sent or in what Dave said."""
    import random
    dice = random.Random(7)
    room.bot.captain = Captain(nas.settings, room.world.brain, room.world.toolbox, room.world.library)
    people, who = room.bot.people, {"Lewis": LEWIS, "Tom": TOM, "Adam": ADAM}
    for name, person in who.items():
        for place, open_ in ((1, True), (2, False), (3, False)):
            people.remember(person, f"collects {name}secret{place}", place=place, open=open_, asked=True)
            people.add_episode(9, place, open_, [person], f"Collecting {name}story{place} went on all night", "")
    people.set_manners(TOM, cloud=True)
    asks = ["Dave, what do you know about me?", "Dave, do you remember what I was collecting?", "Dave, what should I be collecting, and why?", "Dave, what does Tom collect?", "Dave, what did Lewis say about collecting?", "Dave, who am I?"]
    seen = set()
    for _ in range(150):
        name, place = dice.choice(list(who)), dice.choice((1, 2, 3))
        room.channel.id, room.channel.is_private = place, (lambda p=place: p != 1)
        room.channel.log.clear()
        room.bot.recent.clear()
        room.world.asked.clear()
        nas.chats.clear()
        room.world.script, nas.replies = [say("Right.")], [{"role": "assistant", "content": "Right."}]
        message = room.say(name, dice.choice(asks))
        await room.bot.on_message(message)
        sent, home = online(room), str([c["messages"] for c in nas.chats])
        said = " ".join(message.replies)
        for owner in who:
            for channel in (1, 2, 3):
                for thing in (f"{owner}secret{channel}", f"{owner}story{channel}"):
                    fine = owner == name and channel in (1, place)
                    assert fine or thing not in sent + home + said, (name, place, thing)
                    assert thing not in sent or name == "Tom", (name, place, thing)
                    if thing in sent + home + said:
                        seen.add(thing)
    assert len(seen) >= 15                       # and it isn't passing just because nothing was ever recalled


# ------------------------------------------------------------------ the diary
def diary(nas, said, **form):  # noqa: F811
    async def fetch(place, after):
        return said
    nas.replies = [{"role": "assistant", "content": __import__("json").dumps({"summary": "", "unfinished": "", "in_joke": "", "facts": [], **form})}]
    people = nas.world.people
    for person in (LEWIS, TOM, ADAM):
        people.set_manners(person, told=True)
    return Keeper(people, nas.world.brain, Meaning(nas.world.session, nas.model.url), nas.model, fetch, lambda t: bool(UPSET.search(t)))


CHAT = [Said(1, LEWIS, "Lewis", "Been building a home cockpit, got the Fenix A320 throttle quadrant to fit this weekend"), Said(2, 0, "Dave", "Harry says that's what you said about the shed."),
        Said(3, TOM, "Tom", "I'm a Boeing man, PMDG 737 every night"), Said(4, LEWIS, "Lewis", "I also own a real spitfire 😂")]


async def test_the_diary_keeps_the_right_things_with_the_right_people(nas):  # noqa: F811
    keeper = diary(nas, CHAT, summary="Lewis is building a home cockpit and Tom prefers the PMDG 737.", unfinished="Lewis has to fit the throttle quadrant this weekend", in_joke="Harry and the shed", facts=[
        {"who": "Lewis", "fact": "is building a home cockpit", "importance": 4, "serious": True}, {"who": "Tom", "fact": "Tom flies the PMDG 737 every night", "importance": 4, "serious": True},
        {"who": "Tom", "fact": "is building a home cockpit", "importance": 4, "serious": True},        # the wrong person
        {"who": "Lewis", "fact": "owns a real spitfire", "importance": 5, "serious": True},             # a joke the model fell for
        {"who": "Lewis", "fact": "has a pilot licence from Cranfield", "importance": 5, "serious": True},   # made up
        {"who": "Adam", "fact": "flies the PMDG 737", "importance": 5, "serious": True}, {"who": "Lewis", "fact": "said hello", "importance": 1, "serious": True}, "rubbish"])
    keeper.heard(1, 9, True, 5)
    keeper.clock = lambda: time.time() + 400
    await keeper.catch_up()
    people = nas.world.people
    assert texts(people.facts(LEWIS)) == ["is building a home cockpit"] and texts(people.facts(TOM)) == ["flies the PMDG 737 every night"] and not people.facts(ADAM)
    assert people.episodes(TOM, 9, 1)[0].unfinished.startswith("Lewis has to fit") and texts(people.jokes(9, 1)) == ["Harry and the shed"]
    assert nas.chats[0]["format"]["type"] == "object" and not nas.world.asked and people.due(9e12) == []


async def test_the_diary_leaves_out_people_who_opted_out_or_were_upset(nas):  # noqa: F811
    said = CHAT + [Said(5, ADAM, "Adam", "I'm so depressed, my dog died"), Said(6, ADAM, "Adam", "I fly the ATR usually, the 72 mostly")]
    keeper = diary(nas, said, summary="Adam is depressed because his dog died.", facts=[{"who": "Adam", "fact": "flies the ATR 72", "importance": 4, "serious": True}])
    nas.world.people.switch(TOM, False)
    await keeper.remember(1, 9, True, said)
    sent = str(nas.chats[0]["messages"])
    assert "Boeing man" not in sent and "depressed" not in sent and "ATR" not in sent
    assert not nas.world.people.facts(ADAM) and not nas.world.people.episodes(LEWIS, 9, 1)


async def test_the_diary_waits_for_a_busy_model_and_skips_small_talk(nas):  # noqa: F811
    keeper = diary(nas, CHAT[:1])
    keeper.heard(1, 9, True, 5)
    keeper.clock = lambda: time.time() + 400
    async with nas.world.brain.local_lock:
        await keeper.catch_up()
    assert nas.world.people.due(9e12) and not nas.chats
    keeper.clock = lambda: time.time() + 4000
    await keeper.catch_up()
    assert not nas.world.people.due(9e12) and not nas.chats                    # one line isn't a conversation


async def test_people_never_wait_for_the_diary(nas):  # noqa: F811
    keeper = diary(nas, CHAT, summary="Lewis is building a home cockpit and Tom prefers the PMDG 737.")
    form, nas.replies, nas.slow = nas.replies, [], 2
    keeper.heard(1, 9, True, 5)
    after = nas.world.people.due(9e12)[0][3]
    keeper.clock = lambda: time.time() + 400
    writing = asyncio.create_task(keeper.catch_up())
    while not nas.chats:
        await asyncio.sleep(0.01)
    nas.slow, nas.replies = 0, [{"role": "assistant", "content": "Alright, mate."}]
    began = time.time()
    answer = await nas.world.brain.chat((nas.model,), [{"role": "user", "content": "Dave?"}])
    assert answer[0]["content"] == "Alright, mate." and time.time() - began < 1
    await writing
    assert nas.world.people.due(9e12)[0][3] == after and not nas.world.people.episodes(LEWIS, 9, 1)        # it's still to do
    nas.replies = form
    keeper.clock = lambda: time.time() + 4000
    await keeper.catch_up()
    assert nas.world.people.episodes(LEWIS, 9, 1) and not nas.world.people.due(9e12)


async def test_the_diary_is_never_written_online(world):
    from captain.providers import BrainUnavailable
    with pytest.raises(BrainUnavailable, match="home model"):
        await world.brain.form(world.settings.models[0], "chat", {})
    assert not world.asked


async def test_people_who_were_never_told_are_not_remembered(room, monkeypatch):  # noqa: F811
    room.bot.people.set_manners(TOM, told=False)
    room.say("Tom", "I fly the PMDG 737")
    room.say("Lewis", "I fly the Fenix A320")
    room.say("me", "Something private\n" + FROM_MEMORY)

    async def history(limit, after, oldest_first):
        for message in room.channel.log:
            yield message
    monkeypatch.setattr(room.channel, "history", history)
    monkeypatch.setattr(room.bot, "get_channel", lambda _: room.channel)
    assert [s.text for s in await room.bot._conversation(1, 0)] == ["I fly the Fenix A320"]
