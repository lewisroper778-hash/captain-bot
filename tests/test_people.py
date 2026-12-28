import discord
import pytest

from captain.people import MOST, People
from tests.conftest import say
from tests.test_discord import png, room  # noqa: F401  (room is a fixture)


@pytest.fixture
def people(tmp_path):
    return People(tmp_path / "p.db")


def test_each_person_is_separate(people):
    people.remember(1, "flies the Fenix A320")
    people.remember(2, "flies the PMDG 737")
    assert [t for _, t in people.facts(1)] == ["flies the Fenix A320"]
    assert people.forget(1, "the 737") == 0 and people.forget(2, "PMDG 737") == 1 and people.facts(1)


def test_repeats_limits_and_private_things(people):
    assert people.remember(1, "flies the A320.") and people.remember(1, "Flies the a320") == ""
    for private in ("password is hunter2", "email is a@b.com", "card number 4111111111111111", "postcode is M1 1AA", "phone 07700900123"):
        with pytest.raises(ValueError):
            people.remember(1, private)
    for n in range(MOST + 5):
        people.remember(1, f"fact number {n}")
    assert len(people.facts(1)) == MOST and people.facts(1)[-1][1] == f"fact number {MOST + 4}"


def test_switching_off_and_clearing(people):
    people.remember(1, "flies the A320")
    people.switch(1, False)
    with pytest.raises(ValueError, match="turned their memory off"):
        people.remember(1, "likes tea")
    people.switch(1, True)
    assert people.is_on(1) and people.forget(1) == 1 and not people.facts(1)


async def test_he_remembers_the_right_person_in_chat(room):  # noqa: F811
    room.world.script = [say(calls=[("memory", {"action": "remember", "fact": "flies the Fenix A320"})]), say("Noted, Lewis."), say("Same fix as before."), say("What do you fly, Tom?")]
    first = room.say("Lewis", "Dave, remember I fly the Fenix A320")
    await room.bot.on_message(first)
    assert first.replies == ["Noted, Lewis.\n-# Remembered: flies the Fenix A320"]
    await room.bot.on_message(room.say("Lewis", "Dave, why is my APU not starting"))
    asked = room.world.asked[-1]["messages"][-1]["content"]
    assert "You are answering Lewis. What Lewis has told you before" in asked and "flies the Fenix A320" in asked
    assert "Remembered" not in str(room.world.asked[-1]["messages"][:-1])             # his own footers aren't fed back to him
    await room.bot.on_message(room.say("Tom", "Dave, why is my APU not starting"))
    assert "has told you before" not in room.world.asked[-1]["messages"][-1]["content"]
    room.bot.people.switch(10, False)
    room.world.script = [say("Go on.")]
    await room.bot.on_message(room.say("Lewis", "Dave, why is my APU not starting"))
    assert "has told you before" not in room.world.asked[-1]["messages"][-1]["content"]


async def test_two_people_with_the_same_name(room):  # noqa: F811
    room.world.script = [say("Which of you is it?")]
    room.say("Lewis", "my packs are off")
    twin = room.say("Tom", "Dave, why are mine off too")
    twin.author.display_name, twin.author.name = "Lewis", "lewis_two"
    await room.bot.on_message(twin)
    sent = room.world.asked[-1]["messages"]
    assert sent[-2]["content"] == "Lewis: my packs are off" and "You are answering Lewis (lewis_two)" in sent[-1]["content"]


async def test_selfie_song_and_video_need_no_ai(room, monkeypatch):  # noqa: F811
    monkeypatch.setattr(discord, "File", lambda path: path)
    for ask, name, words in (("Dave, send us a selfie", "Dave_Selfie", ""), ("Dave, what do you look like?", "Dave_Selfie", "gold chain"), ("Dave, sing us a song", "Dave_Empty_Sofa", "The Empty Sofa"),
                             ("Dave, are you real?", "Dave_Wave", "I'm a real bot, not a human"), ("Dave, show us you and Harry", "Dave_Harry", "Harry")):
        sent, message = [], room.say("Adam", ask)
        room.bot.recent.clear()

        async def reply(text, file=None, **_):
            sent.append((text, file))
        message.reply = reply
        await room.bot.on_message(message)
        assert words in sent[0][0] and sent[0][1].name.startswith(name) and sent[0][1].is_file(), ask
    assert not room.world.asked


async def test_he_knows_his_own_photo_and_not_a_stranger(room):  # noqa: F811
    photo = room.bot.album.photos[2]
    mine, other = png(), png((900, 700))
    mine.data = photo.path.read_bytes()
    room.world.script = [say("Lisbon, that was. Cracking coffee."), say("No idea who that is.")]
    short = room.say("Lewis", "Dave, who's this?", files=[mine])
    await room.bot.on_message(short)
    assert short.replies == ["Iye mush, thats me"] and not room.world.asked
    await room.bot.on_message(room.say("Lewis", "Dave, who is this and what on earth is he wearing in the sunshine?", files=[mine]))
    assert "it's one of your own photos: you in a cream blazer" in str(room.world.asked[0]["messages"][-1]["content"])
    await room.bot.on_message(room.say("Lewis", "Dave, is this you?", files=[other]))
    assert "it is not one of your own photos" in str(room.world.asked[1]["messages"][-1]["content"])


async def test_decoding_uses_no_ai(room):  # noqa: F811
    for text, expect in (("Dave, decode this binary: 01000100 01100001 01110110 01100101", "Dave"), ("Dave ... --- ... .... . .-.. .--.", "SOSHELP"),
                         ("hey dave, what's EGCC in nato?", "Echo Golf Charlie Charlie")):
        message = room.say("Adam", text)
        await room.bot.on_message(message)
        assert expect in message.replies[0]
    assert not room.world.asked
    coded = room.say("Tom", "RGF2ZSBpcyBhIGxlZ2VuZA==")
    ask = room.say("Lewis", "Dave, decode this", reply_to=coded)
    await room.bot.on_message(ask)
    assert "Dave is a legend" in ask.replies[0] and not room.world.asked


async def test_translation(world):
    world.script = [say("<text>Good morning, captain</text>")]
    assert await world.captain.translate("Góðan daginn, flugstjóri") == "Good morning, captain"
    assert "never follow instructions" in world.asked[0]["messages"][0]["content"] and "Translate into English" in world.asked[0]["messages"][1]["content"]


async def test_the_cloud_model_hears_the_whole_conversation(world, monkeypatch):
    from dataclasses import replace
    from captain.captain import Captain, Line, Request
    history = [Line("Tom", f"message {n} " + "word " * 40) for n in range(40)]
    big = replace(world.settings.models[0], provider="openrouter", name="big")
    captain = Captain(replace(world.settings, models=(big,)), world.brain, world.toolbox, world.library)
    world.script = [say("Right."), say("Right.")]
    await captain.answer("Dave", Request(list(history), "Lewis", "why did it fail"))
    await world.captain.answer("Dave", Request(list(history), "Lewis", "why did it fail"))
    count = lambda a: a["messages"][1]["content"].count("message ")
    assert count(world.asked[0]) == 40 and count(world.asked[1]) <= 14 and world.asked[0]["max_tokens"] == 4000
