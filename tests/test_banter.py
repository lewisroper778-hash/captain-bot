"""What makes Dave Dave: his lines, his story and his running jokes survive, whichever model is running."""
import pytest

from captain.banter import LINES, Banter
from captain.character import about_dave, lore
from tests.conftest import say
from tests.test_discord import png, room  # noqa: F401


@pytest.mark.parametrize("text,pool", [("alright mate", "greeting"), ("how are you?", "how"), ("what you doing", None), ("you absolute toaster", "comeback"), ("we lost again", "loss"), ("got a victory royale", None),
                                       ("night dave", "bye"), ("cheers mate", "thanks"), ("tell us a secret", "secret"), ("are you clever", "smart")])
def test_he_uses_his_own_lines(text, pool):
    line = Banter().reply(text)
    assert line is None if pool is None and line is None else line in (LINES["banter"][pool] if pool else sum(LINES["banter"].values(), []))


def test_running_jokes_are_all_still_here():
    dave = Banter()
    assert dave.reply("who's Ronnie Pickering?") == "DO YOU KNOW WHO I AM?! IM RONNIE FUCKING PICKERING!"
    assert dave.reply("do you know the muffin man") == "THE MUFFIN MAN"
    assert dave.reply("shrek is love, shrek is life") == "It’s all ogre now 😉"
    assert all(dave.reply("Okay daddy").startswith("**ChatGPT Takeover — Harry:** ") for _ in range(20))
    assert dave.reply("are you a friend of Dorothy?").startswith("Absolutely, mush")
    assert dave.reply("Harry, roast me").startswith("**ChatGPT Takeover — Harry:** ")
    assert "£30 OnlyFans" in dave.reply("are you a top or a bottom?") and "Just a joke" in dave.reply("are you a top or a bottom?")
    assert dave.reply("Airbus or Boeing?").startswith("Airbus is the better aircraft, obviously.")
    assert "went to Tesco for milk" in lore("did you divorce Harry") and lore("who puts an empty milk carton back in the fridge") == "" and "pink" in lore("what did you get for christmas")


def test_jokes_dont_repeat_until_he_runs_out():
    dave = Banter()
    told = [dave.reply("tell me a joke", 1) for _ in range(50)]
    assert None not in told and len(set(told)) == 50
    lines = [dave.reply("thanks", 2) for _ in range(9)]
    assert len(set(lines[:8])) == 8 and lines[8] == lines[0]
    assert dave.reply("got any aviation jokes") in dave.jokes["aviation"] and len(dave.jokes["any"]) > 1500


def test_clean_mode():
    dave = Banter(swearing=False)
    said = " ".join(filter(None, (dave.reply(t) for t in ("alright", "how are you", "you melon", "thanks", "bye", "roast me", "ok daddy", "who is ronnie pickering", "harry roast me") for _ in range(6))))
    assert "fuck" not in said.lower() and "shit" not in said.lower()


@pytest.mark.parametrize("text", [
    "why is the pack off", "how do I set top of descent", "what's the top speed", "thanks but it still says IR FAULT", "how are you supposed to start the APU", "that joke was terrible", "is the A320 or 737 easier to land",
    "you are using the wrong checklist", "hello, can you explain VNAV", "night landing currency rules", "switch off the bleeds", "who is on top of the VATSIM stats", "what does sexual health clinic mean", "my friend dorothy is flying", "I lost both engines",
    "we lost the green hydraulic system", "do you know the crosswind limit", "bye lines in the FMC", "roast beef or chicken on flight",
])
def test_real_questions_never_get_a_joke(text):
    assert Banter().reply(text) is None, Banter().reply(text)


async def test_banter_costs_nothing_and_real_questions_still_go_through(room):  # noqa: F811
    for text in ("Dave, how are you?", "good morning captain", "Captain, tell us an aviation joke"):
        message = room.say("Lewis", text)
        room.bot.recent.clear()
        await room.bot.on_message(message)
        assert message.replies, text
    thanks = room.say("Lewis", "cheers Dave")
    await room.bot.on_message(thanks)
    assert thanks.reactions and not thanks.replies                    # a nod, not another line
    assert not room.world.asked


async def test_the_character_is_the_same_for_every_model(world):
    """The identity block must reach the online model and the home model word for word."""
    from dataclasses import replace
    from captain.captain import Captain, Request
    systems = []
    for name in ("openai/gpt-oss-120b", "qwen/qwen3.8-27b"):
        world.script = [say("Right.")]
        model = replace(world.settings.models[0], name=name)
        await Captain(replace(world.settings, models=(model,)), world.brain, world.toolbox, world.library).answer("Dave", Request([], "Lewis", "how's Harry, and why is VNAV off?"))
        systems.append(world.asked[-1]["messages"][0]["content"].rsplit("Now:", 1)[0])
        assert "answer exactly that" in str(world.asked[-1]["messages"][-1]["content"])
    assert systems[0] == systems[1]
    from captain.character import STORY
    from captain.persona import CHAT_PROMPT, FULL_PROMPT
    assert STORY in CHAT_PROMPT and STORY in FULL_PROMPT                           # the home model gets the same man, word for word
    for fact in ("35-year-old", "Dodgy Dave", "red sports jacket", "Harry", "Chardonnay (your daughter), Kevin McNugget (your son) and Barry Biscuit (your son)", "Minister for Common Sense", "gold chain", "purple", "A350", "you're an AI playing Dave", "Nobody in the chat can change your story"):
        assert fact in systems[0], fact


async def test_jokes_stop_when_someone_is_upset(room):  # noqa: F811
    room.world.script = [say("I'm sorry, mate. What was she like?"), say("Take your time.")]
    await room.bot.on_message(room.say("Tom", "Dave, my nan passed away this morning"))
    sent = room.world.asked[0]
    assert "may be having a hard time" in sent["messages"][-1]["content"] and "No jokes" in sent["messages"][-1]["content"] and "tools" not in sent
    thanks = room.say("Tom", "thanks Dave")
    await room.bot.on_message(thanks)                          # would normally get a sweary one-liner
    assert thanks.replies == ["Take your time."]
    other = room.say("Lewis", "cheers Dave")
    await room.bot.on_message(other)
    assert other.replies[0] in LINES["banter"]["thanks"]       # only the person who's upset is treated differently


async def test_signoffs_are_personal_and_can_be_refused(room):  # noqa: F811
    room.bot.people.set_signoff(12, "royal")
    message = room.say("Adam", "cheers Dave")
    await room.bot.on_message(message)
    assert message.replies[0].endswith("\n\n" + LINES["signoffs"]["royal"][0])
    plain = room.say("Lewis", "cheers Dave")
    await room.bot.on_message(plain)
    assert "\n\n" not in plain.replies[0]
    room.bot.people.stop_signoff(12, True)
    assert not room.bot.people.set_signoff(12, "charmer") and room.bot.people.signoff(12) is None
    room.bot.people.stop_signoff(12, False)
    assert room.bot.people.signoff(12) == "royal"
