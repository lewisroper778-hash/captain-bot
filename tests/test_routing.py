"""Version 2.1: who answers what, what it cost, and being able to say so afterwards."""
import re
import time

import pytest

from captain import human, learned, quality, routing, thinking
from captain.captain import Line, Request, parts_of, route_of
from captain.discord_bot import routing_report, routing_share
from captain.providers import TALLY, Tally
from tests.conftest import needs_meaning, say
from tests.everyday import EVERYDAY, HARD
from tests.test_discord import png, room  # noqa: F401
from tests.test_local import GEMMA, nas  # noqa: F401
from tests.test_privacy import LEWIS, TOM, gemma, home, left_the_server  # noqa: F401


def ai(home):
    """What reached the online model, leaving out web searches."""
    return [a for a in home.world.asked if "messages" in a]


def went(text, **given):
    return route_of(Request([], "Lewis", text, **given))


# Who answers ----------------------------------------------------------------------------------------------------------------
def test_home_is_the_default_and_online_is_earned():
    away = [t for t in EVERYDAY if went(t).where != "home"]
    kept = [t for t in HARD if went(t).where != "online"]
    assert len(EVERYDAY) >= 130 and not away and not kept, (away, kept)


def test_something_it_has_never_seen_stays_home():
    """The rule is that nothing goes online without a reason, not that these words are on a list."""
    for text in ("what is a frobnicator?", "why do greebles snood?", "how come the wibble went flump", "explain borogoves", "who is Zebulon Plunkett?", "can a dongle be sad?", "is it bad luck to whistle at a badger?", "asdfgh?", "?"):
        assert went(text).where == "home", text


def test_every_route_has_a_reason_that_gives_nothing_away():
    for text in (*EVERYDAY, *HARD):
        why = went(text).why
        assert why and not set(re.findall(r"[a-z]{6,}", text.lower())) & set(re.findall(r"[a-z]{6,}", why.lower())) - {"technical", "question", "server", "something", "aviation", "health", "several", "online", "hardest", "reasons", "answer"}, (text, why)


def test_aviation_that_matters_is_told_apart_from_chat_about_flying():
    for text in ("which surface controls yaw?", "what colour is the left wingtip light?", "what does RVSM stand for?", "how many minutes to fly 900 nm at 450 kt?", "what's the ICAO code for Leeds?"):
        assert went(text).where == "online", text
    for text in ("do you like flying?", "Airbus or Boeing?", "I flew to Malta", "best chicken wings in Leeds?", "what's the best approach to asking her out?", "how do elevators work?", "is there a six pack in the fridge", "Dave, have you ever crashed?", "my mum's a pilot"):
        assert went(text).where == "home", text


def test_carrying_on_with_a_hard_one_stays_with_the_model_that_started_it():
    hard, easy = Line("Dave", "Which bus tie is open, and what does the page say?", True, went="online"), Line("Dave", "Chips, obviously. You?", True, went="home")
    for text in ("the left one, it's all amber", "and the right one?", "that didn't work", "ok so what do I press"):
        assert route_of(Request([hard], "Lewis", text)).where == "online", text
    for text in ("cheers mate", "nice one, that worked", "how's Harry?", "lol"):
        assert route_of(Request([hard], "Lewis", text)).where == "home", text
    assert route_of(Request([easy], "Lewis", "roast potatoes")).where == "home"


def test_what_must_never_leave_still_never_does():
    assert went("what do I fly again?", memory_question=True).strict and went("look at this", images=["x"], personal=True).strict
    said = Line("Dave", "You still owe Tom a tenner.", True, True, "home")
    assert route_of(Request([said], "Lewis", "what do you mean?", quoted=said)).strict
    assert went("my dog died this morning").where == "home"


@pytest.mark.parametrize("text", ["how intelligent are you?", "what is a cunt?", "what's the capital of Peru?", "tell me a joke", "I love you Dave", "write me a poem about chips"])
async def test_everyday_messages_cost_nothing(home, text):  # noqa: F811
    home.nas.parrot = lambda body: gemma("Here you are then, one answer.")
    message = await home.tell("Lewis", f"Dave, {text}")
    assert message.replies and not ai(home) and not home.world.brain.used["groq:openai/gpt-oss-120b"]


# When things go wrong ---------------------------------------------------------------------------------------------------------
async def test_a_second_go_stays_with_the_model_that_had_the_first(home):  # noqa: F811
    home.nas.replies = [gemma("no no no no no no no no no no no no no no")] * 2
    message = await home.tell("Lewis", "Dave, what does gaslighting mean?")
    assert message.replies[0].startswith(quality.LOST_ANSWER) and len(home.nas.chats) == 2 and not home.world.asked
    assert home.bot.people.routed()[0][4] == "nonsense"


async def test_when_gemma_is_down_only_real_questions_may_go_online_and_not_the_last_twenty(home):  # noqa: F811
    home.nas.replies, home.world.script = [], [say("Lima.")] * 9
    assert (await home.tell("Lewis", "Dave, what's the capital of Peru?")).replies == ["Lima."]
    row = home.bot.people.routed()[0]
    assert row[0] == "online" and GEMMA in row[3] and row[7] == 1                           # and the record says that it wasn't the plan
    online = next(m for m in home.bot.captain.settings.models if not m.local)
    free = online.__class__(online.provider, "nvidia/nemotron:free", online.url, "k")
    home.bot.captain.settings = home.bot.captain.settings.__class__(**{**home.bot.captain.settings.__dict__, "models": (free, *[m for m in home.bot.captain.settings.models if m.local])})
    home.world.brain.used[free.label], asked = 31, len(ai(home))
    home.world.brain.resting.clear()
    message = await home.tell("Lewis", "Dave, what's the capital of Chile?")
    assert len(ai(home)) == asked and "look it up" in message.replies[0]


async def test_looking_it_up_goes_online_with_the_question_before(home):  # noqa: F811
    home.nas.replies = [gemma("Not sure about that one, mate.")]
    first = await home.tell("Lewis", "Dave, which ship took Darwin to the Galapagos?")
    assert quality.OFFER in first.replies[0] and not home.world.asked
    home.world.script = [say("The Beagle.")]
    second = await home.tell("Lewis", "Dave, look it up")
    assert second.replies[0].startswith("The Beagle.") and "Darwin" in str(home.world.asked[-1]["messages"])


async def test_facts_with_one_answer_are_looked_up_for_free(home, monkeypatch):  # noqa: F811
    async def pages(query, recent=False):
        assert "Lewis" not in query
        return [("Rugby union (Wikipedia)", "https://en.wikipedia.org/wiki/Rugby", "Rugby began at a school in England a very long time ago. In rugby union a try is worth five points. The World Cup is held every four years in a different country.", "")]
    monkeypatch.setattr(home.bot.captain.toolbox, "_tavily", pages)
    home.nas.replies = [gemma("Five points.")]
    assert (await home.tell("Lewis", "Dave, how many points is a try in rugby union?")).replies[0].startswith("Five points.")
    given = home.nas.chats[0]["messages"][-1]["content"]
    assert "worth five points" in given and "World Cup" not in given and not ai(home)          # only the sentence that answers it

    async def broken(query, recent=False, longest=0):
        raise OSError("no internet")
    monkeypatch.setattr(home.bot.captain.toolbox, "_tavily", broken)
    monkeypatch.setattr(home.bot.captain.toolbox, "_wikipedia", broken)
    home.nas.replies = [gemma("It has 4 legs.")]
    said = (await home.tell("Lewis", "Dave, how many legs does a cow have?")).replies[0]
    assert said.startswith("It has 4 legs.") and quality.UNCHECKED in said                              # and he says that it wasn't checked


# Which model was that? ----------------------------------------------------------------------------------------------------------
def test_knowing_when_they_are_asking_which_model():
    for text in ("what model answered that?", "which model was that", "was that gemma?", "did nemotron write that", "what AI are you using", "are you running on gemma", "who answered that", "was that online?", "did that use a request",
                 "which brain did you use for that", "was this the local model"):
        assert routing.asks_which_model(text), text
    for text in ("what model of car is that", "what's the best phone model", "who said that thing about Tom at the pub last night when we were all there and it kicked off", "how intelligent are you?", "she's a model", "was that Tom?"):
        assert not routing.asks_which_model(text), text


async def test_which_model_comes_from_the_record_and_not_from_a_model(home):  # noqa: F811
    home.nas.replies, home.world.script = [gemma("It's Lima.")], [say("Check the bleed.")]
    easy = await home.tell("Lewis", "Dave, what's the capital of Peru?")
    chats, asked = len(home.nas.chats), len(home.world.asked)
    said = (await home.tell("Tom", "Dave, what model answered that?")).replies[0]
    assert GEMMA in said and "at home" in said and "no online requests" in said and "not from an AI" in said
    assert (len(home.nas.chats), len(home.world.asked)) == (chats, asked)                    # nobody was asked
    assert GEMMA in (await home.tell("Tom", "Dave, which model was that?")).replies[0]       # asking twice still means the answer, not the answer about the answer
    hard = await home.tell("Lewis", "Dave, why won't my A320 packs start?")
    said = (await home.tell("Lewis", "Dave, was that online?")).replies[0]
    assert "gpt-oss-120b" in said and "1 online request " in said and "technical fault" in said
    mine = next(m for m in home.channel.log if m.content == easy.replies[0])
    assert GEMMA in (await home.tell("Lewis", "Dave, which model was that?", reply_to=mine)).replies[0] and hard.replies   # by replying to an older one


async def test_no_ai_at_all_says_so(home):  # noqa: F811
    await home.tell("Lewis", "Dave, what's 17 x 23?")
    assert (await home.tell("Lewis", "Dave, what model did that?")).replies[0].startswith("No model wrote that.")


async def test_he_is_told_the_truth_about_himself(home):  # noqa: F811
    home.nas.parrot = lambda body: gemma("Clever enough to run on a server in a cupboard.")
    await home.tell("Lewis", "Dave, how intelligent are you?")
    given = home.nas.chats[-1]["messages"][-1]["content"]
    assert GEMMA in given and "You're an AI" in given
    for text in ("how do you work?", "who made you?", "are you a robot?", "is Dave an AI", "do you learn from us?"):
        assert human.about_his_mind(text), text
    for text in ("what do you think of Boeing?", "are you coming out later?", "do you work today?", "what's for tea?"):
        assert not human.about_his_mind(text), text


# The record -----------------------------------------------------------------------------------------------------------------------
async def test_the_record_shows_everything_but_what_was_said(home):  # noqa: F811
    home.bot.people.remember(LEWIS, "has a dog called Quibbleton", guild=9)
    home.nas.parrot, home.world.script = (lambda body: gemma("Good lad, that Quibbleton.")), [say("Check the bleed.")] * 2
    for text in ("how's my dog?", "what does gaslighting mean?", "why won't my A320 packs start?", "what's 2+2*10"):
        await home.tell("Lewis", f"Dave, {text}")
    rows, report = home.bot.people.routed(), routing_report(home.bot)
    assert [r[0] for r in rows] == ["program", "online", "home", "home"] and [r[7] for r in rows] == [0, 1, 0, 0]
    assert "Gemma at home 50%, no AI at all 25%, online 25%" in routing_share(home.bot) and "Online requests: 1" in report and "a technical fault to work out: 1 (1 requests)" in report
    stored = str(home.bot.people._all("SELECT * FROM routes"))
    assert not [w for w in ("Quibbleton", "gaslighting", "packs", "Lewis") if w in stored.replace("technical", "")]
    assert not any(LEWIS in row for row in home.bot.people._all("SELECT * FROM routes"))          # looked for as text, "10," turned up now and then in how long something took
    home.bot.people.db.execute("UPDATE routes SET created=created-40*86400")
    home.bot.people.forget_routes()
    assert not home.bot.people._all("SELECT * FROM routes")


async def test_two_answers_at_once_are_counted_apart(home):  # noqa: F811
    import asyncio

    async def one(times):
        TALLY.set(tally := Tally())
        for _ in range(times):
            home.world.brain._count(next(m for m in home.bot.captain.settings.models if not m.local))
            await asyncio.sleep(0)
        return tally.online
    assert await asyncio.gather(*(asyncio.create_task(one(n)) for n in (1, 3, 5))) == [1, 3, 5]


# Done without any AI ----------------------------------------------------------------------------------------------------------------
def test_plain_weather_requests():
    for text in ("what's the weather at EGCC", "metar egcc", "wind at EGLL?", "weather for EGCC and EGLL please", "what's the wind doing at EGCC?"):
        assert routing.just_weather(text), text
    for text in ("what's the weather at EGCC, can I land?", "which runway suits the wind at EGCC?", "weather's awful", "what's the weather in Spain"):
        assert not routing.just_weather(text), text


async def test_live_weather_is_exact_and_free(home):  # noqa: F811
    reply = (await home.tell("Lewis", "Dave, what's the wind at EGCC?")).replies[0]
    assert "**EGCC Manchester" in reply and "19 kt, gusting 30 kt" in reply and "headwind 15 kt" in reply and "TAILWIND" not in reply and "METAR EGCC" in reply
    assert not home.world.asked and not home.nas.chats


def test_world_clock():
    assert re.fullmatch(r"\d\d:\d\d on \w+day in Tokyo\.", thinking.clock_in("what time is it in Tokyo?")) and thinking.clock_in("time in New York now")
    assert not thinking.clock_in("what time is it in the oven?") and not thinking.clock_in("what time is it?")


async def test_somebody_in_danger_always_gets_the_number(home):  # noqa: F811
    home.nas.replies = [gemma("I'm really glad you told me. Are you safe right now?")]
    reply = (await home.tell("Lewis", "Dave, I don't want to be here any more")).replies[0]
    assert "116 123" in reply and "999" in reply and not home.world.asked


async def test_short_translations_are_free(nas):  # noqa: F811
    nas.replies = [{"role": "assistant", "content": "Bonjour."}]
    assert await nas.captain.translate("Good morning", "French") == "Bonjour." and not nas.world.asked
    nas.world.script = [say("Long one.")]
    assert await nas.captain.translate("word " * 60, "French") == "Long one."


def test_the_router_is_quick_and_cannot_be_hung():
    began = time.monotonic()
    for text in ("a " * 2000, "is " * 1300, "what is " * 500, "x" * 4000, "1 or " * 800, "weather at " * 300, "EGCC " * 700, "fly " * 900):
        routing.choose(text, parts=len(parts_of(text)))
        routing.just_weather(text)
        routing.asks_which_model(text)
        human.about_his_mind(text)
        human.steady(text)
        thinking.clock_in(text)
    assert time.monotonic() - began < 3


async def test_quick_looks_are_rationed_and_shown(home, monkeypatch):  # noqa: F811
    from captain.tools import QUICK, QUICK_A_DAY
    home.world.tavily = {"results": [{"title": "Cows", "url": "https://example.com/cow", "content": "Every cow has four legs and a tail, more or less.", "published_date": ""}]}
    home.nas.parrot = lambda body: gemma("Four of them.")
    await home.tell("Lewis", "Dave, how many legs does a cow have?")
    assert home.bot.people.routed()[0][9] == 1 and "1 web search" in (await home.tell("Lewis", "Dave, what model was that?")).replies[0]
    await home.tell("Tom", "Dave, how many legs does a cow have?")
    assert home.bot.people.used_today()[QUICK] == 1                                          # the second time comes from what he kept
    home.bot.people.use(QUICK, QUICK_A_DAY)
    searched = len(home.world.asked)
    await home.tell("Lewis", "Dave, how many legs does a duck have?")
    assert len(home.world.asked) == searched


def test_he_only_talks_about_himself_when_asked_about_himself():
    """"Where is the train station?" once counted as asking how he was trained."""
    from captain import human
    for text in ("how do you say where is the train station in Spanish?", "are you getting the train?", "how do you use an ai to write a cv", "how do you work out a tip", "how do you make a robot costume",
                 "how do you learn to juggle", "do you support Real Madrid", "have you made dinner", "do you know how magnets work together", "how do you train a puppy", "how do you build a model plane"):
        assert not human.about_his_mind(text), text
    for text in ("how intelligent are you?", "how smart are you", "are you an AI", "what model are you", "how do you work", "how do you work?", "how does your brain work", "do you use ChatGPT", "are you better than chatgpt", "what are you running on",
                 "are you real", "who made you", "how were you trained", "do you learn", "are you clever", "are you human", "what are you made of"):
        assert human.about_his_mind(text), text


def test_the_words_to_translate_are_picked_out():
    """Real Gemma, asked for "where is the train station" in Spanish, gave only "the train station"."""
    from captain import human
    for text, words, language in (("Dave, how do you say where is the train station in Spanish?", "where is the train station", "Spanish"), ('translate "I\'d like two beers please" into german', "I'd like two beers please", "German"),
                                  ("what's cheese in french", "cheese", "French"), ("how would I say good luck in welsh?", "good luck", "Welsh")):
        assert human.put_into(text) == (words, language), text
    for text in ("how do you say that in french", "what is it in spanish", "is Spanish hard to learn?", "what's the best beach in Spain", "how do you say Worcester"):
        assert not human.put_into(text)[0], text


# ---------------------------------------------------------------- going by meaning as well as words
def test_a_problem_is_a_problem_without_a_question_mark():
    """Real: 2.1.0 sent 1 of 25 technical problems to the online model when nobody asked a question. The word lists can't know every wording, so the meaning counts too."""
    said = "my toe brakes only work on one side"
    assert routing.choose(said).where == "home" and routing.choose(said, lean=0.9).where == "online" and routing.choose(said, lean=0.75).why == "it reads like a technical problem"
    assert routing.choose(said, lean=0.5).where == "home"


def test_what_always_stays_home_whatever_it_reads_like():
    for more in ({"memory": True}, {"about_memory": True}, {"personal_picture": True}, {"upset": True}):
        assert routing.choose("my server's crashed and I can't cope", lean=0.99, **more).where == "home"
    assert routing.choose("do you reckon the A320's any good", lean=0.75).where == "home" and routing.choose("Boeing is rubbish", lean=0.95).where == "home"          # his opinion, and theirs


def test_without_the_little_model_the_word_lists_carry_on():
    assert len(learned._numbers("leaning")[""][0]) == 389 and routing.leaning("my toe brakes only work on one side", None) == 0 and routing.leaning("hello", (0.1, 0.2)) == 0
    assert 0 < routing.leaning("hello", (0.0,) * 384) < 1


async def test_the_message_is_weighed_once_and_before_anybody_answers(home, monkeypatch):  # noqa: F811
    seen = []
    monkeypatch.setattr(routing, "leaning", lambda text, vector: seen.append(text) or (0.9 if "toe brakes" in text else 0.1))
    home.world.script = [say("Check the pedal axis.")]
    home.nas.replies = [gemma("Lovely.")]
    assert "Check the pedal axis." in (await home.tell("Lewis", "Dave my toe brakes only work on one side")).replies[0]
    assert (await home.tell("Lewis", "Dave I've bought a parrot")).replies == ["Lovely."] and len(home.world.asked) == 1 and len(seen) == 2


def test_a_part_number_is_not_an_error_message():
    assert routing.choose("my graphics card is a RTX 4070").where == "home" and routing.choose("I love my PMDG 737").where == "home"         # real: both used an online request


def test_a_strong_lean_beats_a_matey_wording():
    said = "do you reckon it's meant to do that when I arm it"
    assert routing.choose(said, lean=0.75).where == "home" and routing.choose(said, lean=0.9).where == "online"


async def test_the_benchmark_weighs_its_questions_too(home, monkeypatch):  # noqa: F811
    """It talks to the captain directly, and has to be routed the way people are."""
    monkeypatch.setattr(routing, "leaning", lambda text, vector: 0.9)
    home.world.script = [say("Check the pedal axis.")]
    home.bot.captain.meaning = home.bot.meaning
    request = Request([], "Lewis", "my toe brakes only work on one side")
    assert "pedal axis" in (await home.bot.captain.answer("Dave", request)).text and request.route.where == "online"


@needs_meaning
@pytest.mark.parametrize("text,where", [
    ("a plumber's £40 to turn up and £25 an hour, what's 3 hours", "online"), ("if I set off at 7:20 and it takes 50 minutes when do I get there", "online"),
    ("what's 12 times 9", "home"), ("what's ten percent of 350", "home"), ("fancy a pint at 7 or 8", "home"), ("Harry's had 3 burgers and 2 pints", "home")])
async def test_a_sum_with_several_steps_goes_to_the_bigger_model(meaning, text, where):
    from captain.captain import Request, route_of, weigh
    request = Request([], "Tom", text)
    await weigh(request, meaning)
    assert route_of(request).where == where, route_of(request)


@needs_meaning
@pytest.mark.parametrize("text,plain", [
    ("our hoover's stopped working", True), ("my webcam won't turn on", True), ("whales are fish aren't they", True), ("the moon landing was in 1996 wasn't it", True),
    ("gorgeous day for a picnic that, only got struck by lightning once", False), ("what a holiday, only lost three suitcases and a kid", False), ("it's a laugh in here isn't it", False), ("the wife's mother is coming for a fortnight", False)])
async def test_a_problem_or_a_wrong_fact_gets_a_proper_answer(meaning, text, plain):
    """Neither has a question in it, so both used to be taken for banter."""
    from captain.captain import Request, route_of, weigh
    request = Request([], "Tom", text)
    await weigh(request, meaning)
    assert route_of(request).answer == plain, (request.wants, route_of(request))


@pytest.mark.parametrize("text,has", [
    ("what's the crosswind if it's 30 degrees off at 20 knots", "10 kt of crosswind"), ("wind's 240/15, how much crosswind on runway 27", "crosswind 7.5 kt from the left"), ("where's my top of descent from FL360", "108 nautical miles"),
    ("when should I start descending from 34,000 to 3000", "93 nautical miles"), ("how far out do I start coming down from 31000", "93 nautical miles"), ("what's the crosswind limit on an A320", ""), ("we came down from 5000 feet lol", ""), ("is 25 knots a lot", ""), ("crosswind landing at 20 knots, nailed it", "")])
def test_flying_sums_are_done_by_the_program(text, has):
    """The home model said that she'd use trigonometry, and then didn't."""
    from captain import aero
    assert has in aero.asked_in_words(text) and bool(has) == bool(aero.asked_in_words(text))


def test_half_a_lookup_is_never_an_answer():
    assert quality.look('flight_math{inputs:{descent:{"from_altitude":36000,"angle":3}},operation:<|"|>descent<|"|>}', said="how do I work out my top of descent")
    assert not quality.look("It's about 108 miles, mate. Three for every thousand.", said="how do I work out my top of descent")


def test_text_speak_is_put_right_only_for_reading():
    assert routing.respelt("wots the bigest planet") == "what's the biggest planet" and routing.respelt("y do we sneeze") == "why do we sneeze" and routing.respelt("hw meny legs dus a spider hav") == "how many legs does a spider hav"
    assert routing.respelt("he had a dose of flu") == "he had a dose of flu"


@needs_meaning
@pytest.mark.parametrize("text", ["wots the bigest animal", "wen did the war end", "I've got 4 packs of 6 and 5 are gone, how many left"])
async def test_spelling_does_not_make_it_banter(meaning, text):
    from captain.captain import weigh
    request = Request([], "Tom", text)
    await weigh(request, meaning)
    assert route_of(request).answer, (request.wants, route_of(request))
