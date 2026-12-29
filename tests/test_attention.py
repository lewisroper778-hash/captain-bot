"""When he speaks and when he keeps out of it, without asking a model that writes. Whole chats with timings are in evaluation/, and these are the rules one at a time."""
import asyncio
import datetime as dt
from dataclasses import replace

import discord
import pytest

from captain import attention
from captain.attention import Attention, Setting
from captain.discord_bot import explain, why_report
from captain.meaning import Meaning
from tests.conftest import say as api  # noqa: F401
from tests.test_discord import Channel, room  # noqa: F401
from tests.test_local import nas  # noqa: F401
from tests.test_privacy import LEWIS, TOM, gemma, home, left_the_server  # noqa: F401


@pytest.fixture
def chat(home):  # noqa: F811
    """The whole bot, with a clock that can be moved, and a home model that always has something to say."""
    now = [5000.0]
    home.bot.attention.clock, home.now = (lambda: now[0]), now
    home.nas.parrot = lambda body: gemma("Airbus all the way.")
    home.bot.meaning = home.bot.captain.meaning = Meaning(None)                             # so nothing here depends on how alike two sentences are

    async def line(who, text, after=10, **more):
        now[0] += after
        home.bot.recent.clear()
        message = home.say(who, text, **more)
        await home.bot.on_message(message)
        return bool(message.replies)
    home.line = line
    return home


@pytest.fixture
def inviting(monkeypatch):
    """Stands in for what was learned, which needs the real little model."""
    monkeypatch.setattr("captain.discord_bot.inviting", lambda text, vector: 0.9 if "?" in text or text.startswith("tell me") else 0.1)


# ---------------------------------------------------------------- the three things that were wrong in the live version
async def test_somebody_else_speaking_does_not_end_it(chat):
    assert await chat.line("Lewis", "Dave, what do you think of Airbus?")
    assert not await chat.line("Tom", "I had a curry last night")
    assert await chat.line("Lewis", "why though")                                           # real: he'd forgotten Lewis the moment Tom spoke


async def test_nor_does_another_bot(chat):
    assert await chat.line("Lewis", "Dave, what do you think of Airbus?")
    assert not await chat.line("Robot", "Now playing: Sandstorm")
    assert await chat.line("Lewis", "What about Boeing?")
    assert not any("Sandstorm" in line.text for line in chat.bot.attention.lines[1])          # and nothing it says counts as somebody talking


async def test_typing_while_he_is_still_answering(chat):
    chat.nas.slow = 0.2
    first, second = chat.say("Lewis", "Dave which is bigger, the A380 or the 747"), chat.say("Lewis", "and which is faster")
    working = asyncio.create_task(chat.bot.on_message(first))
    await asyncio.sleep(0.05)
    await chat.bot.on_message(second)                                                        # real: dropped, because he only counted a conversation from when he'd finished
    await working
    assert first.replies and second.replies


# ---------------------------------------------------------------- carrying on, and knowing when to stop
async def test_a_conversation_needs_his_name_once(chat):
    assert await chat.line("Lewis", "Dave, what do you think of Airbus?")
    for text in ("What about Boeing?", "I flew one last week", "and the A220"):
        assert await chat.line("Lewis", text, 40), text


async def test_it_ends_when_they_turn_to_somebody_else_or_leave_it(chat):
    assert await chat.line("Lewis", "Dave, what do you think of Airbus?")
    assert not await chat.line("Lewis", "Tom, you on tonight?") and not await chat.line("Lewis", "about eight")
    assert await chat.line("Lewis", "Dave you there") and not await chat.line("Lewis", "just been to the shop", 1200)


async def test_a_chat_with_somebody_else_stays_theirs(chat):
    assert await chat.line("Lewis", "Dave what's the capital of Peru")
    assert not await chat.line("Lewis", "Tom what time's your train", 20) and not await chat.line("Tom", "ten past six", 15)
    assert not await chat.line("Lewis", "do you want picking up", 15)                        # real: found by the locked set
    assert await chat.line("Lewis", "Dave is it far to the station", 10) and await chat.line("Lewis", "is it quicker to walk", 20)


async def test_a_reaction_is_not_a_question(chat):
    assert await chat.line("Lewis", "Dave, what do you think of Airbus?")
    assert not await chat.line("Lewis", "haha") and not await chat.line("Lewis", "yeah")
    assert await chat.line("Lewis", "what about Boeing")                                       # and it doesn't end anything
    chat.nas.parrot = lambda body: gemma("Fancy a quiz?")
    assert await chat.line("Lewis", "I'm bored") and await chat.line("Lewis", "yeah")           # unless he'd asked


async def test_two_people_at_once(chat):
    assert await chat.line("Lewis", "Dave, what do you think of Airbus?") and await chat.line("Tom", "Dave is it raining there")
    assert await chat.line("Lewis", "why though") and await chat.line("Tom", "is it cold as well")


async def test_somebody_new_can_join_in_with_him(chat):
    assert await chat.line("Lewis", "Dave, what do you think of Airbus?")
    assert await chat.line("Tom", "what about you and Boeing though") and not await chat.line("Adam", "I'm off to the shop")


async def test_channels_do_not_get_mixed_up(chat):
    other = Channel(2)
    assert await chat.line("Lewis", "Dave, what do you think of Airbus?")
    message = chat.say("Lewis", "about eight")
    message.channel = other
    other.log.append(message)
    await chat.bot.on_message(message)
    assert not message.replies


def test_a_talk_wears_off():
    now = [1000.0]
    a = Attention(lambda: now[0] + 1000)
    a.said(1, 10, "Airbus all the way.")
    scores = []
    for now[0] in (1005, 1100, 1200, 1290):
        scores.append(a.carrying_on(1, 10, "I flew one last week", 0.0)[0])
    assert scores == sorted(scores, reverse=True) and scores[-1] > attention.NEEDED["normal"]
    now[0] = 1310
    assert a.carrying_on(1, 10, "I flew one last week", 0.0)[0] == 0 and a.carrying_on(1, 10, "I flew one last week", 0.0, "high")[0] > 0.38
    assert a.carrying_on(1, 10, "I flew one last week", 0.0, "low")[0] == 0


def test_it_moves_on_without_him():
    now = [1000.0]
    a = Attention(lambda: now[0])
    a.said(1, 10, "Airbus all the way.")
    for n in range(attention.MOVED_ON - 1):
        a.heard(1, 20 + n % 2, "anybody want a brew")
    assert a.carrying_on(1, 10, "what about you?", 0.0)[0] > 0
    a.heard(1, 20, "go on then")
    assert a.carrying_on(1, 10, "what about you?", 0.0) == (0.0, ("they've been talking among themselves",))


def test_he_knows_who_he_is_answering_before_he_has_answered():
    a = Attention(lambda: 1000.0)
    a.answering(1, 10)
    assert a.carrying_on(1, 10, "I flew one last week", 0.0)[0] > a.carrying_on(1, 11, "I flew one last week", 0.0)[0] + 0.3


def test_he_has_said_plenty():
    now = [5000.0]
    a = Attention(lambda: now[0])
    for n in range(4):
        a.heard(1, 20, "right")
        a.said(1, 20, "Right.")
    now[0] += 200
    a.heard(1, 21, "evening")
    found = a.join_in(1, 20, "who invented the zip?", 0.95, Setting("join", "normal", 0, True), True)
    assert not found.speak and not found.wait and found.why == "he has said plenty already"


# ---------------------------------------------------------------- nobody has called him
async def test_on_their_own_a_question_is_as_good_as_put_to_him(chat, inviting):
    assert await chat.line("Lewis", "how are you today?", 5000) and not await chat.line("Lewis", "just put the bins out", 5000)


async def test_with_others_about_he_keeps_out_of_it(chat, inviting):
    await chat.line("Tom", "back in a bit", 5000)
    assert not await chat.line("Lewis", "does anyone know how to fix this?", 30)
    assert "other people are talking" in chat.bot.attention.decisions[-1][3].why


async def test_joining_in_waits_for_somebody_else_first(chat, inviting):
    chat.bot.people.set_channel(1, 9, "join", "normal", 5)
    await chat.line("Tom", "back in a bit", 5000)
    question = chat.say("Lewis", "does anyone know how to fix this?")
    chat.now[0] += 200
    await chat.bot.on_message(question)
    await chat.bot._tend()
    assert not question.replies
    chat.now[0] += attention.WAIT + 1
    await chat.bot._tend()
    assert question.replies and chat.bot.attention.why(question.id).why == "nobody else had answered"
    await chat.bot._tend()
    assert len(question.replies) == 1


@pytest.mark.parametrize("said, answers", [("try turning it off and on", False), ("no idea sorry", True)])
async def test_if_somebody_answers_he_leaves_it(chat, inviting, said, answers):
    chat.bot.people.set_channel(1, 9, "join", "normal", 5)
    await chat.line("Tom", "back in a bit", 5000)
    question = chat.say("Lewis", "does anyone know how to fix this?")
    chat.now[0] += 200
    await chat.bot.on_message(question)
    await chat.line("Tom", said, 10)
    chat.now[0] += attention.WAIT
    await chat.bot._tend()
    assert bool(question.replies) == answers


async def test_he_does_not_take_over(chat, inviting):
    chat.bot.people.set_channel(1, 9, "join", "normal", 5)
    assert await chat.line("Lewis", "what's the tallest building in the world?", 5000)
    chat.bot.attention.turned_away(1, LEWIS)
    chat.bot.attention.talks.clear()
    assert not await chat.line("Lewis", "who invented the zip?", 60) and "less than 5 minutes ago" in chat.bot.attention.decisions[-1][3].why
    assert await chat.line("Lewis", "who invented the zip?", 400)


async def test_levels(chat, inviting):
    chat.bot.people.set_channel(1, 9, "called", "normal", 5)
    assert not await chat.line("Lewis", "how are you today?", 5000) and await chat.line("Lewis", "Dave how are you today?") and not await chat.line("Lewis", "what about now?")
    chat.bot.people.set_channel(1, 9, "home", "normal", 5)
    assert await chat.line("Lewis", "just put the bins out", 5000) and not await chat.line("Lewis", "lol") and not await chat.line("Robot", "hello everyone")
    assert not await chat.line("Lewis", "Tom, you on tonight?")


async def test_a_private_channel_is_left_alone_unless_somebody_chose(chat, inviting):
    chat.channel.private = True
    assert not await chat.line("Lewis", "how are you today?", 5000) and "private channel" in chat.bot.attention.decisions[-1][3].why
    assert await chat.line("Lewis", "Dave how are you today?") and await chat.line("Lewis", "why's that")             # called, he's as chatty as anywhere
    chat.bot.people.set_channel(1, 9, "normal", "normal", 5)
    assert await chat.line("Lewis", "how are you today?", 5000)


async def test_personal_things_are_not_his_business_unless_said_to_him(chat, inviting):
    chat.bot.people.set_channel(1, 9, "join", "high", 0)
    assert not await chat.line("Lewis", "my dad's in hospital, can anyone cover my shift?", 5000) and "personal" in chat.bot.attention.decisions[-1][3].why


async def test_anybody_can_ask_to_be_left_alone(chat, inviting):
    chat.bot.people.set_manners(LEWIS, called_only=True)
    assert not await chat.line("Lewis", "how are you today?", 5000) and await chat.line("Lewis", "Dave how are you today?")
    chat.bot.people.set_manners(LEWIS, called_only=False)
    assert await chat.line("Lewis", "how are you today?", 5000)


async def test_direct_messages_need_no_name(chat):
    message = chat.say("Lewis", "had a rubbish day")
    message.guild = None
    await chat.bot.on_message(message)
    assert message.replies
    object.__setattr__(chat.bot.settings, "allow_dms", False)
    message = chat.say("Lewis", "hello?")
    message.guild = None
    await chat.bot.on_message(message)
    assert not message.replies


# ---------------------------------------------------------------- what it costs
async def test_deciding_never_asks_a_model_that_writes(chat, inviting):
    await chat.line("Adam", "back in a bit")
    for n, text in enumerate(("how about that then?", "does anyone know?", "I'm off", "what a day", "who's about?") * 4):
        await chat.line(("Tom", "Lewis", "Adam")[n % 3], text, 20)
    assert not chat.world.asked and not chat.nas.chats and "how about that" not in left_the_server(chat)


async def test_joining_in_that_goes_wrong_is_kept_to_himself(chat, inviting):
    chat.nas.parrot = lambda body: gemma("")
    chat.nas.replies = []
    assert not await chat.line("Lewis", "how are you today?", 5000)                          # no apology for something nobody asked for
    assert chat.bot.attention.talks[1].busy == 0


async def test_the_last_of_the_allowance_is_for_people_who_ask(chat, inviting):
    question, captain = "does anyone know what the VLS of an A320 depends on?", chat.bot.captain
    captain.settings = replace(captain.settings, models=tuple(m if m.local else replace(m, name=m.name + ":free") for m in captain.settings.models))
    chat.world.script = [api("Weight, mostly.")] * 6
    chat.bot.brain.used[next(m for m in captain.settings.models if not m.local).label] = 31
    assert not await chat.line("Lewis", question, 5000) and not chat.world.asked
    assert await chat.line("Lewis", "Dave " + question, 5000) and chat.world.asked


# ---------------------------------------------------------------- saying why
async def test_he_can_say_why(chat, inviting):
    await chat.line("Lewis", "Dvae what do you think")
    await chat.line("Tom", "Lewis, you on tonight?")
    await chat.line("Lewis", "secret plans for a surprise party", 5000)
    report = why_report(chat.bot, 1, 9)
    assert 'called by name, spelled "Dvae"' in report and "it's for Lewis" in report and "nothing in it for him to answer" in report and report.count("🤐") == 2
    assert "surprise" not in report and "surprise" not in str(chat.bot.attention.decisions)              # why, and never what
    assert explain(chat.bot.attention.decisions[0][3]).startswith("called by name")


async def test_a_restart_does_not_end_a_conversation(chat, inviting):
    """The channel is read back once, so that he knows who he was talking to."""
    now = discord.utils.utcnow()
    asked = chat.say("Lewis", "Dave, what do you think of Airbus?")
    his = chat.say("me", "Airbus all the way. Why, what have you heard?", reply_to=asked)
    asked.created_at, his.created_at = now - dt.timedelta(seconds=60), now - dt.timedelta(seconds=40)
    message = chat.say("Lewis", "just that they're late again")
    message.created_at = now
    await chat.bot.on_message(message)
    assert message.replies


def test_settings():
    a = Attention(lambda: 1000.0)
    a.heard(1, 10, "x", at=990.0)
    a.heard(1, 11, "y", at=995.0)
    assert not a.alone(1, 10) and a.alone(2, 10)
    assert a.join_in(2, 10, "how are you?", 0.6, Setting(sensitivity="high"), True).speak and not a.join_in(2, 10, "how are you?", 0.6, Setting(), True).speak


def test_somebody_chipping_in_does_not_end_it():
    """Gemma's asking him about running, Neil makes a joke of it, and she goes back to asking. What gives it away is that it's a question he can answer, though it doesn't start with one."""
    now = [100.0]
    a = Attention(lambda: now[0])
    a.heard(1, 10, "how many times a week")
    a.answering(1, 10)
    a.said(1, 10, "Three to start with.")
    a.finished(1)
    now[0] += 25
    a.heard(1, 11, "she'll last a day", to=10)
    now[0] += 25
    line = a.heard(1, 10, "ignore him. what shoes do I need")
    assert a.carrying_on(1, 10, line.text, 0.15, this=line, wanted=0.93)[0] >= 0.5 > a.carrying_on(1, 10, line.text, 0.15, this=line, wanted=0.1)[0]
