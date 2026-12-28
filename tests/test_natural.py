"""Sounding like a mate: who answers what, using memories when they fit, leaving them out when they don't, and never making a past up."""
import time

import pytest

from captain.captain import Line, Request, small_talk, stays_home
from captain.index import EPISODE, EVENT, FACT, JOKE
from captain.people import Memory
from captain.persona import EXAMPLE_TEXT as EXAMPLES
from captain.privacy import copied
from captain.recall import best_first, loosely, mood, retell, without_inventions
from tests.conftest import say
from tests.test_discord import room  # noqa: F401
from tests.test_local import nas  # noqa: F401
from tests.test_privacy import LEWIS, gemma, home, left_the_server  # noqa: F401

DAY = 86400


def test_natters_stay_home_and_real_questions_go_to_the_big_model():
    for text in ("Dave, I've just finished another five days of flying.", "Leo wants me to play Fortnite.", "How's Harry?", "Dave, landed like a sack of spuds again", "alright Dave", "Dave, I'm bored", "Dave, fancy a brew?",
                 "my gran's coming for tea tomorrow", "Dave, should I go to bed or have one more game?" and "Dave, should I go to bed or stay up?", "what have you been up to?", "I bloody love the A350", "that new airport is a dump", "me and Tom flew to Oslo last night",
                 "Dave, what do you reckon to my new haircut?", "why am I so tired", "Leo won't shut up"):
        assert small_talk(Request([], "Lewis", text)), text
    for text in ("Dave, why won't the packs start on my A320?", "Dave, why does my game keep stuttering?", "Dave, what's the capital of Peru?", "Dave, A320 crosswind limit", "metar EGCC", "what does ELAC 1 FAULT mean?", "Dave, what's 15*3",
                 "explain VNAV to me", "my APU has failed", "Dave, translate good morning into French", "how do I fix my GPU driver", "why is VNAV off?", "Dave, what's the weather at Leeds", "who won the 1966 world cup?"):
        assert not small_talk(Request([], "Lewis", text)), text


def test_the_middle_of_a_problem_stays_with_the_big_model():
    asked = Line("Dave", "Which aircraft, and what does the ECAM say?", mine=True)
    assert not small_talk(Request([asked], "Lewis", "the Fenix, says it's all fine")) and not small_talk(Request([], "Lewis", "cheers, didn't work though", quoted=Line("Dave", "Reset the FMGC.", mine=True)))
    chat = Line("Dave", "Another five days of flying? How's the bed?", mine=True, private=True)
    assert small_talk(Request([chat], "Lewis", "it's lovely thanks")) and stays_home(Request([chat], "Lewis", "what do you mean?", quoted=chat)) and not stays_home(Request([chat], "Lewis", "what does ELAC mean?", quoted=chat))


async def test_a_memory_that_fits_is_put_in_front_of_him(home):  # noqa: F811
    people = home.bot.people
    vector = (await home.bot.meaning.of(["flying plane fly"]))[0]
    for age in (60, 40, 20):
        people.add_event(LEWIS, 9, 1, True, "finished five days of flying", vector=vector, when=time.time() - age * DAY)
    people.add_episode(9, 1, True, [LEWIS], "Lewis got in after five days of flying, swore at everybody and fell asleep mid-sentence", "", vector, when=time.time() - 40 * DAY)
    home.nas.replies = [gemma("Another five? Last time you swore at everybody and fell asleep mid-sentence. Food, then bed.")]
    message = await home.tell("Lewis", "Dave, I've just finished another five days of flying.")
    sent = home.nas.chats[0]["messages"][-1]["content"]
    assert "fell asleep mid-sentence" in sent and "at least" in sent and "They sound worn out" in sent and sent.index("Lewis: Dave, I've just") < sent.index("(You remember")
    assert home.nas.chats[0]["options"]["temperature"] == 0.8 and not home.world.asked
    assert message.replies == ["Another five? Last time you swore at everybody and fell asleep mid-sentence. Food, then bed."]          # no footer to spoil it
    # and what he's just been told is itself remembered for next time
    assert people._one("SELECT count(*) FROM events WHERE text='finished another five days of flying'")[0] == 1


async def test_memories_are_left_out_when_they_have_nothing_to_do_with_it(home):  # noqa: F811
    home.bot.people.remember(LEWIS, "flies the Fenix A320")
    home.bot.people.remember(LEWIS, "graphics card is a RTX 4070")
    home.nas.replies = [gemma("Go on, two sugars.")]
    await home.tell("Lewis", "Dave, fancy a brew with your biscuits?")
    assert "Fenix" not in str(home.nas.chats) and "RTX" not in str(home.nas.chats) and "remember" not in home.nas.chats[0]["messages"][-1]["content"]


async def test_he_does_not_harp_on(home):  # noqa: F811
    people = home.bot.people
    people.add_event(LEWIS, 9, 1, True, "burnt a curry so badly the alarm went off", when=time.time() - 9 * DAY)
    memory = people.recall(LEWIS, 9, 1, "curry alarm")[0]
    people.bring_up([memory])
    assert people.lately([memory]) == [] and people.lately([memory], days=0) == [memory]


async def test_hello_is_his_own_words_and_he_asks_when_there_is_something_to_ask(home):  # noqa: F811
    home.nas.replies = [gemma("Alright, trouble.")]
    message = await home.tell("Lewis", "alright Dave")
    assert message.replies == ["Alright, trouble."] and not home.world.asked                     # written for him then, not picked off a list
    home.nas.chats.clear()
    home.channel.log.clear()
    home.nas.replies = []
    message = await home.tell("Lewis", "alright Dave")
    assert message.replies and "AI service" not in message.replies[0]                             # the list is still there for when no model can answer
    home.nas.chats.clear()
    home.world.brain.resting.clear()
    home.channel.log.clear()
    home.bot.people.add_episode(9, 1, True, [LEWIS], "Lewis was rebuilding his flight deck", "Lewis still has to fit the throttle quadrant", when=time.time() - DAY)
    home.nas.replies = [gemma("Alright! Did you get that throttle in?")]
    message = await home.tell("Lewis", "alright Dave")
    assert message.replies == ["Alright! Did you get that throttle in?"] and "fit the throttle quadrant" in str(home.nas.chats[0]) and "ask how it went" in str(home.nas.chats[0])
    home.channel.log.clear()
    home.nas.replies = [gemma("Alright again.")]
    await home.tell("Lewis", "alright Dave")
    assert len(home.nas.chats) == 2 and "You both know about this" not in str(home.nas.chats[1]) and "throttle" not in left_the_server(home)                 # only the once


async def test_his_own_lines_step_in_when_no_model_can_answer(home):  # noqa: F811
    home.bot.people.add_event(LEWIS, 9, 1, True, "lost six games of Fortnite in a row", when=time.time() - DAY)
    home.nas.replies, home.world.script = [], [(500, {}, {})] * 9
    message = await home.tell("Lewis", "Dave, I lost again in Fortnite")
    assert message.replies and "AI service" not in message.replies[0]


async def test_reciting_an_example_gets_written_again(home):  # noqa: F811
    home.nas.replies = [gemma("Check the fridge for your phone, then food, shower, bed."), gemma("Two keyboards, one brain cell.")]
    message = await home.tell("Lewis", "Dave, I've bought a new keyboard mate")
    assert message.replies == ["Two keyboards, one brain cell."]
    assert "Fortnite" not in EXAMPLES and "twelve" not in EXAMPLES and not copied("Five days on the bounce again, Lewis?", EXAMPLES, 4)


def test_a_shared_past_is_never_made_up():
    real = "a few weeks back Lewis got in after five days of flying, swore at everybody"
    reply = "Five days? Last time you did that you swore at the kettle. Get some food in you."
    assert without_inventions(reply, real) == reply
    assert without_inventions(reply, "") == "Five days? Get some food in you."
    assert without_inventions("Remember when we went to Benidorm? Carnage. Put the kettle on.", "Lewis flies the A320") == "Carnage. Put the kettle on."
    assert without_inventions("Relax, mate. Just remember what we said before.", "Lewis is nervous") == "Relax, mate." and without_inventions("Nah, don't be daft. Stick with the plan we made. You've got this.", "") == "Nah, don't be daft. You've got this."      # both real
    assert without_inventions("Stick to the plan we made about the shed.", "a few weeks back Lewis planned to paint the shed") == "Stick to the plan we made about the shed."
    assert without_inventions("Last time I let Harry near the oven we had to move out.", "") == "Last time I let Harry near the oven we had to move out."            # his own life is his to tell


async def test_made_up_history_never_reaches_the_chat(home):  # noqa: F811
    home.nas.replies = [gemma("A new kettle? Last time you melted one in Benidorm. Mind the lead on this one.")]
    message = await home.tell("Lewis", "Dave, I'm getting a new kettle")
    assert message.replies == ["A new kettle? Mind the lead on this one."]


def test_memories_are_told_the_way_a_mate_would():
    now = time.time()
    assert retell(Memory(EVENT, 1, "finished five days of flying", now - 9 * DAY, 1), "Lewis") == "last week Lewis finished five days of flying"
    assert retell(Memory(FACT, 1, "graphics card is a RTX 4070", now, 1), "Lewis") == "Lewis's graphics card is a RTX 4070" and retell(Memory(FACT, 1, "is building a cockpit", now, 1), "Lewis") == "Lewis is building a cockpit"
    assert retell(Memory(FACT, 1, "Tom is their brother", now, 1), "Lewis") == "Tom is Lewis's brother" and retell(Memory(FACT, 1, "their sister's called Jo", now, 1), "Lewis") == "Lewis's sister's called Jo"
    assert loosely(now - 3 * 365.25 * DAY) == "about 3 years ago"
    fact, story, same = Memory(FACT, 1, "plays Fortnite", now, .9, .7), Memory(EPISODE, 2, "Lewis lost", now, .6, .5), Memory(EVENT, 3, "played Fortnite again", now, .95, .9, times=4)
    assert best_first([same, fact, story])[0] is story and story.times == 4 and best_first([fact])[0] is fact and best_first([Memory(JOKE, 1, "the goose", now, .2, .1), fact])[0].kind == JOKE


@pytest.mark.parametrize("text, expect", [("I'm knackered mate", "worn out"), ("this is doing my head in", "fed up"), ("passed my test!", "pleased"), ("bricking it about tomorrow", "nervous"), ("nice weather", "")])
def test_he_reads_the_room(text, expect):
    assert expect in mood(text) and bool(expect) == bool(mood(text))


async def test_he_learns_how_people_talk_without_keeping_what_they_said(home):  # noqa: F811
    for _ in range(20):
        home.bot.people.heard_talking(LEWIS, 4, True, False)
    assert home.bot.people.style(LEWIS) == "swears a lot, so you can too, says things in a few words"
    home.nas.replies = [gemma("Aye.")]
    await home.tell("Lewis", "Dave, I'm bored mate")
    assert "swears a lot" in str(home.nas.chats[0])
    home.world.script = [say("Bleeds.")]
    await home.tell("Lewis", "Dave, why won't my APU start?")
    assert "swears a lot" not in left_the_server(home)


async def test_a_bad_day_gets_no_jokes_and_no_memories(home):  # noqa: F811
    home.bot.people.add_event(LEWIS, 9, 1, True, "crashed into a cow at Leeds", when=time.time() - 9 * DAY)
    home.world.script = [say("I'm so sorry, mate.")]
    message = await home.tell("Lewis", "Dave, my dog died this morning, he crashed out by the fire and that was it")
    assert message.replies[0].startswith("I'm so sorry") and "cow" not in left_the_server(home) + str(home.nas.chats)
    assert home.bot.people._one("SELECT count(*) FROM events")[0] == 1                             # and it isn't stored either


# ---------------------------------------------------------------- no made-up memories
KNOWN = "Kit: my hydraulic pump keeps failing Leo: I've had pizza three nights running"
MADE_UP = ("At least we had a roof over our heads.", "Still got that dodgy radiator in there though.", "Just remember what we said before.", "I saw the receipts.", "Just remember what we learned last time.",                       # these five are real
           "You used to be fun.", "Remember that night in Benidorm?", "I'll never forget you in that hat.", "We nearly got chucked out of that hotel.", "You promised me a pint.", "After what you did to the last one, no chance.",
           "I've seen your search history.", "Like last time then.", "Back in the day we did it properly.", "I still remember you crying over a flat tyre.")
FAIR = ("I've never forgotten a checklist in my life.", "We had pizza too, so join the club.", "You had pizza three nights running, that's a lifestyle.", "I had to land one with no hydraulics in the sim.", "Last time I let Harry near the oven we had to move out.",
        "We were all young once.", "You did well there.", "If we had a pound for every excuse, we'd be rich.", "Still, you got it down in one piece.", "I remember my first solo, sweaty hands and all.", "We went from bad to worse, didn't we.",
        "Remember to check the breaker.", "You said your pump keeps failing, so start there.", "I'd have thought you had better taste.", "Don't forget your keys.")


def test_made_up_memories_are_caught_and_honest_lines_are_not():
    from captain.recall import invented
    assert [t for t in MADE_UP if not invented(t, KNOWN)] == [] and [t for t in FAIR if invented(t, KNOWN)] == []


async def test_a_reply_that_is_nothing_but_a_made_up_memory_goes_back(home):  # noqa: F811
    home.nas.replies = [gemma("At least we had a roof over our heads."), gemma("Bloody hell, that's grim. Is it still leaking?")]
    message = await home.tell("Lewis", "Dave my kitchen's flooded")
    assert message.replies == ["Bloody hell, that's grim. Is it still leaking?"] and len(home.nas.chats) == 2 and "hadn't" in home.nas.chats[1]["messages"][-1]["content"]


async def test_two_made_up_memories_in_a_row_and_he_says_neither(home):  # noqa: F811
    from captain import quality
    home.nas.replies = [gemma("At least we had a roof over our heads."), gemma("You promised me a pint.")]
    message = await home.tell("Lewis", "Dave my kitchen's flooded")
    assert message.replies[0] in quality.LOST and len(home.nas.chats) == 2                                        # never more than one extra go


# ---------------------------------------------------------------- what he remembers has to come out right
async def test_a_name_nobody_has_mentioned_goes_back(home):  # noqa: F811
    home.bot.people.remember(LEWIS, "has two sisters", guild=9, place=1, open=True)
    home.nas.replies = [gemma("They're called Sarah and Emily, yeah."), gemma("Two of them, but you've never told me their names.")]
    message = await home.tell("Lewis", "Dave what are my sisters called")                                           # real: he made two names up
    assert message.replies == ["Two of them, but you've never told me their names."] and "never mentioned Emily" in home.nas.chats[1]["messages"][-1]["content"]


async def test_he_does_not_say_he_forgot_when_it_is_in_front_of_him(home):  # noqa: F811
    home.bot.people.remember(LEWIS, "flies the PMDG 737", guild=9, place=1, open=True)
    home.nas.replies = [gemma("Can't recall the exact models, mate."), gemma("Something with wings.")]
    message = await home.tell("Lewis", "Dave what do I fly these days")                                              # real, on both versions
    assert message.replies[0] == "What I've got is that Lewis flies the PMDG 737." and len(home.nas.chats) == 2      # the program says it, so it's right


async def test_with_nothing_to_go_on_he_says_so(home):  # noqa: F811
    from captain import quality
    home.nas.replies = [gemma("It's called Captain, yeah."), gemma("Polly, I think.")]
    message = await home.tell("Lewis", "Dave what's my parrot called")
    assert message.replies[0] in quality.NEVER_SAID
    home.bot.people.remember(LEWIS, "has a parrot called Keith", guild=9, place=1, open=True)
    home.bot.people.switch(LEWIS, False)
    home.nas.replies = [gemma("You've never told me, mate.")]
    message = await home.tell("Lewis", "Dave what's my parrot called")
    assert message.replies == ["You've never told me, mate."] and "Keith" not in str(home.nas.chats[-1]) and "never told you" in home.nas.chats[-1]["messages"][-1]["content"]


async def test_harry_is_not_everybodys_wife(home):  # noqa: F811
    home.bot.people.remember(LEWIS, "has a wife who's a nurse", guild=9, place=1, open=True)
    home.nas.replies = [gemma("Her name is Harry. Yeah, she's a nurse."), gemma("You've never told me her name.")]
    message = await home.tell("Lewis", "Dave what's my wife's name")                                                  # real
    assert message.replies == ["You've never told me her name."]
