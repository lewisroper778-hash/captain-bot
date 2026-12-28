"""Memory: it sticks, it stays with the right person, it stays at home, and it can always be seen, fixed and deleted."""
import asyncio
import sqlite3
import time
from dataclasses import replace

import pytest

from captain import database
from captain.captain import UPSET, Captain
from captain.discord_bot import HINT, NOTICE
from captain.keeper import Keeper, Said
from captain.index import EPISODE, EVENT, OLD
from captain.people import NotSaved, People
from captain.recall import ALL_ABOUT_ME, ASKS_MEMORY, EVERYTHING, FORGET, REMEMBER, describe, grounded, happened, spot
from tests.conftest import say
from tests.test_discord import room  # noqa: F401
from captain.meaning import Meaning
from tests.test_local import GEMMA, about, nas  # noqa: F401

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
    raw = sqlite3.connect(people.path)
    assert raw.execute("SELECT count(*) FROM facts WHERE ended IS NOT NULL").fetchone()[0] == 4       # what it used to be is archived, not lost
    assert [m.text for m in people.recall(1, 9, 5, "which rtx did I have", past=True) if m.kind == OLD] == ["computer has RTX 3060"]
    assert not [m for m in people.recall(1, 9, 5, "which rtx did I have") if m.kind == OLD]
    people.forget(1, "RTX 4070")                   # and the old one it replaced goes too
    assert not raw.execute("SELECT 1 FROM facts WHERE text LIKE '%RTX%'").fetchone() and not raw.execute("SELECT 1 FROM terms WHERE term='rtx'").fetchone()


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


def test_repeats_make_it_matter_more_and_nothing_is_ever_pushed_out(people):
    people.remember(1, "likes biscuits", weight=1)
    people.remember(1, "flies the A320", weight=4)
    assert people.remember(1, "Flies the a320") == ""
    assert people.remember(1, "likes internal flights") and people.remember(1, "likes international flights") and people.remember(1, "is not a morning person") and people.remember(1, "is a morning person")
    for n in range(500):
        people.remember(1, f"collects model number {n}", weight=3)
    kept = texts(people.facts(1))
    assert len(kept) == 506 and {"likes biscuits", "flies the A320", "collects model number 0"} <= set(kept)
    assert people.facts(1, limit=1)[0].text == "flies the A320"                  # the one that matters most comes first


def test_conversations_and_jokes_have_no_limit_either(people):
    for n in range(2300):
        people.add_episode(9, 60, True, [1], f"Lewis talked about subject number{n}")
        people.add_joke(9, 60, True, [1], f"the business with goose number{n}")
    people.tidy()
    have = people.storage()
    assert have["conversations"] == 2300 and have["jokes"] == 2300 and have["used"] > 0 and have["free"] > 0
    assert people.recall(1, 9, 60, "what was number0 about")[0].text == "Lewis talked about subject number0"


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
    people.add_event(1, 9, 60, True, "finished five days of flying")
    people.heard_talking(1, 5, True, True)
    assert people.said_about(1, 0, 0)[0][2] == "Lewis is their brother"
    people.forget(1)
    raw = sqlite3.connect(people.path)
    for table in ("episodes", "episode_people", "jokes", "joke_people", "corrections", "linked", "events", "style", "meanings", "terms", "prints"):
        assert raw.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0, table
    assert not people.facts(1) and not people.facts(2)


def test_somebody_named_can_delete_it(people):
    people.remember(2, "Lewis is their brother")
    fact = people.facts(2)[0].id
    assert not people.unlink(1, fact, 0, 0)
    people.link(2, "Lewis is their brother", 1)
    assert people.unlink(1, fact, 0, 0) and not people.facts(2)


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
    assert again.recall(1, 9, 5, "zzz", (0.6, 0.8))[0].meaning == pytest.approx(1, abs=0.02)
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
    saved = list((tmp_path / "backups").glob("captain-before-*.db"))
    assert people.recall(1, 9, 99, "that a350")[0].text == "now flies the A350"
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
    assert raw.execute("PRAGMA user_version").fetchone()[0] == len(database.STEPS) - 1 and not raw.execute("SELECT 1 FROM sqlite_master WHERE name='fine'").fetchone()


def test_tidying_folds_repeats_together_and_deletes_nothing(people):
    people.remember(1, "likes the A350 a lot", vector=(1.0, 0.0))
    people.remember(1, "adores the A350", vector=(1.0, 0.0))
    people.remember(1, "had toast", weight=1)
    people.db.execute("UPDATE facts SET created=? WHERE text='had toast'", (time.time() - 4000 * 86400,))
    for alike in ("flies the A320", "flies the A321", "hates the A321"):
        people.remember(2, alike, vector=(1.0, 0.0))
    people.db.commit()
    assert people.tidy() == 1 and texts(people.facts(1)) == ["adores the A350", "had toast"] and len(people.facts(2)) == 3
    assert people.storage()["archived"] == 1 and people.tidy() == 0
    people.forget(1, "A350")
    assert sqlite3.connect(people.path).execute("SELECT count(*) FROM facts WHERE text LIKE '%A350%'").fetchone()[0] == 0        # forgetting takes the folded copy too


@pytest.mark.parametrize("gossip", ["Tom is gay", "their brother has depression", "Tom's on medication", "she is pregnant", "their mate voted Labour"])
def test_private_things_about_someone_else_are_never_kept(people, gossip):
    with pytest.raises(NotSaved, match="about themselves"):
        people.remember(1, gossip, asked=True)


def test_forgetting_a_subject_covers_conversations_too(people):
    people.remember(1, "likes to be called Lew")
    people.add_episode(9, 60, True, [1, 2], "Lewis planned the Malta trip with Tom")
    people.add_episode(9, 60, True, [2], "Tom talked about Malta")
    people.add_joke(9, 60, True, [1], "the Malta trip goose")
    assert people.forget(1, "the Malta trip") == 2 and people.jokes(9, 60) == [] and people.episodes(1, 9, 60) == [] and len(people.episodes(2, 9, 60)) == 1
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
    meaning = Meaning(about)
    people = nas.world.people
    for text in ("loves a curry", "motor would not turn over on stand 12", "flies the A320"):
        people.remember(LEWIS, text, vector=(await meaning.of([text]))[0])
    ask = "why won't the engine start"
    assert people.recall(LEWIS, 9, 1, ask, (await meaning.of([ask]))[0], limit=1)[0].text == "motor would not turn over on stand 12"      # no words in common at all
    def broken(texts):
        raise OSError("no such file")
    off = Meaning(broken)
    assert (await off.of(["x"])) == [None] and not off.works and (await Meaning(None).of(["x"])) == [None]
    assert people.recall(LEWIS, 9, 1, "what about that curry", None, limit=1)[0].text == "loves a curry"


def test_old_memories_are_never_out_of_reach(people):
    people.remember(1, "has a soft spot for Concorde", vector=(1.0, 0.0, 0.0))
    people.db.execute("UPDATE facts SET created=?", (time.time() - 9 * 365 * 86400,))
    for n in range(400):
        people.remember(1, f"mentioned biscuit {n}", vector=(0.0, 1.0, 0.0), weight=5)
    people.db.commit()
    assert people.recall(1, 9, 5, "that supersonic thing", (0.9, 0.0, 0.1))[0].text == "has a soft spot for Concorde"


def test_importance_and_recency_only_settle_the_order(people):
    for text, weight, age in (("is rebuilding a yoke", 1, 900), ("is rebuilding a yoke mount", 5, 900), ("is rebuilding a yoke stand", 5, 1)):
        people.remember(1, text, weight=weight, vector=(1.0, 0.0))
        people.db.execute("UPDATE facts SET created=?, slot='' WHERE text=?", (time.time() - age * 86400, text))
    people.db.execute("UPDATE facts SET ended=NULL")
    people.db.commit()
    people.index.db.execute("UPDATE terms SET kind=0")
    people.index.db.execute("UPDATE prints SET kind=0")
    assert texts(people.recall(1, 9, 5, "the yoke", (1.0, 0.0)))[0] == "is rebuilding a yoke stand"


def test_habits_are_noticed(people):
    day = 86400
    for age in (90, 60, 30, 3):
        people.add_event(1, 9, 60, True, "finished five days of flying", vector=(1.0, 0.0), when=time.time() - age * day)
    assert people.add_event(1, 9, 60, True, "finished five days of flying") != ""
    assert people.add_event(1, 9, 60, True, "finished five days of flying") == ""                # said twice in one evening is still once
    memory = people.recall(1, 9, 60, "just finished another five days of flying", (1.0, 0.0))[0]
    assert memory.kind == EVENT and memory.times >= 4 and "so it's a habit" in describe(memory)


def test_things_that_came_up_together_are_connected(people):
    chat = people.add_episode(9, 60, True, [1], "Lewis told everyone about the cockpit build", "", (1.0, 0.0, 0.0))
    people.add_event(1, 9, 60, True, "drilled through the desk", vector=(0.0, 1.0, 0.0), episode=chat)
    people.add_episode(9, 60, True, [1], "Lewis and Tom argued about crisps", "", (0.0, 0.0, 1.0))
    found = people.recall(1, 9, 60, "how did the cockpit build start", (1.0, 0.0, 0.0), follow=True)
    assert [m.kind for m in found] == [EPISODE, EVENT] and found[1].text == "drilled through the desk"


def test_when_somebody_says_something_is_over(people):
    people.remember(1, "uses a Honeycomb yoke", vector=(1.0, 0.0))
    people.remember(1, "uses Honeycomb", place=50, open=False)
    assert people.no_longer(1, "uses a Honeycomb yoke", (1.0, 0.0), 60, open=True) == "uses a Honeycomb yoke"
    assert texts(people.facts(1)) == ["uses Honeycomb"] and people.no_longer(1, "uses rudder pedals", None, 60) is None


def test_events_are_noticed_and_jokes_are_not():
    for said, kept in (("I've just finished another five days of flying.", ["finished another five days of flying"]), ("we lost 5 games of fortnite last night", ["lost 5 games of fortnite"]),
                       ("I've just been to Tenerife", ["went to Tenerife"]), ("I flew to Oslo with Tom yesterday, it was mint", ["flew to Oslo with Tom"]), ("I've not just finished", []), ("have I just finished?", []),
                       ("I've just bought a real spitfire 😂", []), ("I just can't", [])):
        assert happened(said) == kept, said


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


async def test_remember_and_forget_in_plain_words(room):  # noqa: F811
    async def tell(who, text):
        room.bot.recent.clear()
        message = room.say(who, text)
        await room.bot.on_message(message)
        return message.replies[0]
    assert await tell("Lewis", "Dave, remember that my sister's called Jo") == "Noted, mate.\n-# Remembered: their sister's called Jo"
    assert "Noted" in await tell("Lewis", "Dave, remember I'm allergic to nuts") and "private" in await tell("Lewis", "Dave, remember my password is hunter2")
    listed = await tell("Lewis", "Dave, what do you know about me?")
    assert "nuts" not in listed and "sister" not in listed and "not the whole channel's" in listed        # never in the channel, only to them
    sent = "".join(room.people["Lewis"].told)
    assert "- is allergic to nuts" in sent and "hunter2" not in sent and not room.people["Tom"].told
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
    after = room.say("Lewis", "morning Dave")
    await room.bot.on_message(after)
    assert after.replies == ["No trouble, Lewis."] and "No jokes or banter in this one" in str(room.world.asked[0]["messages"][-1])
    other = room.say("Tom", "morning Dave")
    await room.bot.on_message(other)
    assert len(room.world.asked) == 1 and other.replies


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


# ------------------------------------------------------------------ the diary
def diary(nas, said, **form):  # noqa: F811
    async def fetch(place, after):
        return said
    nas.replies = [{"role": "assistant", "content": __import__("json").dumps({"summary": "", "unfinished": "", "in_joke": "", "facts": [], "events": [], "over": [], **form})}]
    people = nas.world.people
    for person in (LEWIS, TOM, ADAM):
        people.set_manners(person, told=True)
    return Keeper(people, nas.world.brain, Meaning(about), nas.model, fetch, lambda t: bool(UPSET.search(t)))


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


async def test_what_the_real_model_got_wrong(nas):  # noqa: F811
    """Word for word what gemma4:e2b-it-qat wrote about this chat on 28 December 2026. It gave Kit's telling-off to Kit, and took Dave's joke for something that happened."""
    said = [Said(n, *line) for n, line in enumerate((
        (LEWIS, "Sam", "right, binned my old Logitech yoke and got a Honeycomb one"), (0, "Dave", "Another yoke? The last one's still warm."), (LEWIS, "Sam", "this one doesn't squeak. still need to bolt it to the desk though"),
        (TOM, "Kit", "I'm a Boeing man, PMDG 737 every night with a cup of tea"), (LEWIS, "Sam", "Kit flies like he's delivering eggs lol"), (TOM, "Kit", "at least my eggs arrive. you put it in the sea at Malta last night"),
        (LEWIS, "Sam", "that was the autopilot's fault. I also own a real spitfire 😂"), (0, "Dave", "The sea has filed a complaint.")), 1)]
    keeper = diary(nas, said, summary="Sam and Kit discussed their aircraft and a recent flight incident where Kit claimed the sea complained about his eggs.",
                   unfinished="Sam still needs to bolt his new Logitech yoke to the desk.", in_joke="Kit's eggs arrive, even if the sea complains.",
                   facts=[{"who": "Kit", "fact": "Flies PMDG 737 every night with a cup of tea.", "importance": 4, "serious": True}, {"who": "Sam", "fact": "Owns a real Spitfire.", "importance": 2, "serious": False}],
                   events=[{"who": "Sam", "what": "Binned his old Logitech yoke and got a Honeycomb one."}, {"who": "Kit", "what": "Put his eggs in the sea at Malta the night before."}])
    await keeper.remember(1, 9, True, said)
    people = nas.world.people
    assert texts(people.facts(TOM)) == ["flies PMDG 737 every night with a cup of tea"] and texts(people.facts(LEWIS)) == []
    assert people._all("SELECT person,text FROM events") == [(LEWIS, "binned his old Logitech yoke and got a Honeycomb one")]
    summary = people.episodes(TOM, 9, 1)[0].summary
    assert "complain" not in summary and 'Sam said "right, binned my old Logitech yoke' in summary and "Malta" in summary           # so it falls back on what was really said


async def test_the_diary_notices_when_something_is_over(nas):  # noqa: F811
    nas.world.people.remember(LEWIS, "uses X-Plane 12")
    nas.world.people.remember(TOM, "uses X-Plane 12")
    said = [Said(1, LEWIS, "Lewis", "I've packed in X-Plane 12, it's MSFS all the way for me now mate"), Said(2, 0, "Dave", "About time."), Said(3, TOM, "Tom", "I'd never give up X-Plane 12, it's the best one there is by miles")]
    keeper = diary(nas, said, over=[{"who": "Lewis", "what": "uses X-Plane 12"}, {"who": "Adam", "what": "uses X-Plane 12"}])
    await keeper.remember(1, 9, True, said)
    assert texts(nas.world.people.facts(LEWIS)) == [] and texts(nas.world.people.facts(TOM)) == ["uses X-Plane 12"]
    assert nas.world.people.recall(LEWIS, 9, 1, "which x-plane did I use before", past=True)[0].kind == OLD


async def test_the_diary_leaves_out_people_who_opted_out_or_were_upset(nas):  # noqa: F811
    said = CHAT + [Said(5, ADAM, "Adam", "I'm so depressed, my dog died"), Said(6, ADAM, "Adam", "I fly the ATR usually, the 72 mostly")]
    keeper = diary(nas, said, summary="Adam is depressed because his dog died.", facts=[{"who": "Adam", "fact": "flies the ATR 72", "importance": 4, "serious": True}])
    nas.world.people.switch(TOM, False)
    await keeper.remember(1, 9, True, said)
    sent = str(nas.chats[0]["messages"])
    assert "Boeing man" not in sent and "depressed" not in sent and "ATR" not in sent
    assert not nas.world.people.facts(ADAM) and not nas.world.people.episodes(ADAM, 9, 1) and not nas.world.people.episodes(TOM, 9, 1)
    kept = nas.world.people.episodes(LEWIS, 9, 1)[0].summary
    assert "home cockpit" in kept and not any(word in kept for word in ("depress", "dog", "Adam", "ATR", "Boeing", "spitfire"))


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

    async def history(limit, after, oldest_first):
        for message in room.channel.log:
            yield message
    monkeypatch.setattr(room.channel, "history", history)
    monkeypatch.setattr(room.bot, "get_channel", lambda _: room.channel)
    assert [s.text for s in await room.bot._conversation(1, 0)] == ["I fly the Fenix A320"]


# ---------------------------------------------------------------- answers about somebody's own life, which the home model gets wrong
@pytest.mark.parametrize("text", ["what's my dog called", "what do I fly these days", "who's my boss", "what car have I got", "what am I scared of", "what are my sisters called", "what sim do I use now"])
def test_questions_about_their_own_life(text):
    from captain.recall import ASKS_MEMORY
    assert ASKS_MEMORY.search(text), text


@pytest.mark.parametrize("text", ["what's my problem", "what do I use for a crosswind landing", "what's my crosswind limit", "what do I have to do on final", "who's the boss", "what's my best bet"])
def test_questions_that_are_not(text):
    from captain.recall import ASKS_MEMORY
    assert not ASKS_MEMORY.search(text), text
