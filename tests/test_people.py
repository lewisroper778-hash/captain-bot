import discord

from tests.conftest import say
from tests.test_discord import png, room  # noqa: F401  (room is a fixture)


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
