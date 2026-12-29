"""What flying words mean: the program knows, so the home model doesn't have to guess."""
import json
import pathlib

import pytest

from captain import flying
from captain.captain import Captain, Line, Request
from captain.jobs import Job, Redo, WRONG
from tests import everyday
from tests.conftest import needs_meaning
from tests.test_discord import room  # noqa: F401
from tests.test_local import nas  # noqa: F401
from tests.test_pictures import able  # noqa: F401
from tests.test_privacy import gemma, home  # noqa: F401


@pytest.mark.parametrize("text,names", [
    ("what's v2", ["V2"]), ("whats a papi", ["PAPI"]), ("why do you flare", ["flare"]), ("what's a go around", ["go around"]), ("what's the difference between IAS and TAS", ["IAS", "TAS"]), ("what does squawking 7500 mean", ["squawking 7500"]),
    ("what do you do when the stall warning goes off", ["stall warning"]), ("the stall warning went off just after we took off in the 737, what now", ["stall warning"]), ("why do pilots say heavy on the radio", ["heavy"]), ("why won't my engines start with the packs on", ["packs"]), ("what's a SID", ["SID"])])
def test_the_flying_words_are_found(text, names):
    assert [line.split(":")[0] for line in flying.look(text)] == names


@pytest.mark.parametrize("text", ["this bag's well heavy", "my car keeps stalling at the lights", "I need a trim before saturday", "hold on a sec", "Sid's coming round later", "she's a proper star", "pass the butter", "I packed two packs of crisps", "that's 7500 quid", "I'll go around to his", "crab for tea", "what goes around comes around"])
def test_ordinary_words_are_left_alone(text):
    assert not flying.look(text), flying.look(text)


def test_everyday_chat_does_not_set_it_off():
    assert not [text for text in everyday.EVERYDAY if flying.look(text)]


def test_the_things_that_matter_most_are_right():
    """Asked what to do about a stall, she said to pull back. These are the ones where a wrong answer teaches somebody something dangerous."""
    said = lambda text: " ".join(flying.look(text))
    assert "Push the nose down" in said("what do you do if the stall warning goes off") and "Never pull back" in said("stick shaker's going, what now, the plane's shaking")
    assert "hijacked" in said("what does squawk 7500 mean") and "do it at once, even if ATC says something else" in said("what does TCAS do")
    assert "you carry on" in said("what's V1") and "make less drag" not in said("what's V1") and "full opposite rudder" in said("how do I get out of a spin in this plane")


def test_every_entry_is_fit_to_read():
    entries = json.loads((pathlib.Path(flying.__file__).parent / "flying.json").read_text("utf-8"))
    names = [name.lower() for entry in entries for name in entry["names"]]
    assert len(entries) > 100 and len(names) == len(set(names))
    assert all(20 < len(entry["what"]) < 330 and entry["what"].rstrip(")").endswith(".") and "—" not in entry["what"] for entry in entries)


def test_only_a_few_at_a_time():
    assert len(flying.look("explain V1, V2, LNAV, VNAV, TCAS, the PFD and the FMC")) == flying.MOST


@needs_meaning
async def test_she_is_given_the_meaning_and_not_left_to_guess(able):
    able.nas.parrot = lambda body: gemma("Decision speed. After that you're going flying, mate.")
    message = await able.tell("Tom", "Dave what's V1")
    sent = able.nas.chats[-1]["messages"]
    assert message.replies and sent[0]["content"].startswith("You are Dave, answering a friend") and "Decision speed on takeoff" in sent[-1]["content"] and "captain" not in sent[0]["content"].lower()
    able.nas.chats.clear()
    await able.tell("Tom", "Dave how long do you cook a jacket potato")
    assert "flying" not in able.nas.chats[-1]["messages"][-1]["content"].lower()


def test_it_carries_over_when_they_say_that_he_is_wrong():
    request = Request([Line("Tom", "what's V1"), Line("Dave", "Version one.", True)], "Tom", "no that's wrong", redo=Redo(WRONG, Job("answer", "what's V1", "Version one.")))
    assert "Decision speed" in Captain._flying(request)


@needs_meaning
@pytest.mark.parametrize("text,name", [("why does it take so long for the engines to give me power", "spool up"), ("it's shouting pull up at me on landing", "GPWS"), ("the plane won't climb on a hot day from a high airport", "density altitude"), ("the levers don't move on the airbus but the power changes", "autothrottle"), ("what are those white lines behind a plane when it's up high", "contrails")])
async def test_what_they_describe_without_knowing_the_word(meaning, text, name):
    assert not flying.look(text) and (await flying.nearest(text, meaning))[0].startswith(name)


@needs_meaning
@pytest.mark.parametrize("text", ["how much is a flight to spain", "harry's scared of flying", "my flight's delayed again", "the cabin crew were lovely", "how long do you cook a jacket potato"])
async def test_talk_with_a_plane_in_it_is_not_a_question_about_flying(meaning, text):
    assert not await flying.nearest(text, meaning)
    assert not await flying.nearest(text, None)


def test_he_does_not_say_where_he_read_it():
    from captain import quality
    for text in ("That's what the program says, mate, 108 miles.", "Sounds like the flying dictionary is spot on, mate."):
        assert quality.look(text, said="what's my top of descent"), text
    assert not quality.look("If you get a warning, use full power and follow the instructions on the screen.", said="what's wind shear"), "instructions are what pilots follow, and not only what he was given"


@needs_meaning
async def test_a_flying_word_is_never_looked_up_in_an_ordinary_encyclopaedia(able):
    """Wikipedia's first ILS is an Integrated Library System, and he told somebody that."""
    able.nas.parrot = lambda body: gemma("Two radio beams that bring you down to the runway.")
    able.world.wiki = {"query": {"pages": [{"title": "ILS", "extract": "An ILS is what people call an Integrated Library System, or ILS, which is software for managing a library.", "fullurl": "https://en.wikipedia.org/wiki/ILS", "index": 1}]}}
    looked = []
    able.world.toolbox.quick_fact, kept = (lambda question: looked.append(question) or kept(question)), able.world.toolbox.quick_fact
    for text in ("Dave what's an ILS", "Dave is it true contrails are just water"):              # one that would have gone online, and one that wouldn't
        await able.tell("Tom", text)
    await able.tell("Tom", "Dave when was the first bird strike")                            # what one is doesn't answer that
    assert looked and all("bird strike" in question for question in looked)
    assert "Library" not in str(able.nas.chats) and "two radio beams from the runway" in str(able.nas.chats)


@needs_meaning
async def test_go_around_is_a_question_and_not_banter(able):
    able.nas.parrot = lambda body: gemma("Giving up on the landing and climbing away.")
    await able.tell("Tom", "Dave what's a go around")
    assert able.nas.chats[-1]["messages"][0]["content"].startswith("You are Dave, answering a friend")


@needs_meaning
@pytest.mark.parametrize("answer,sent", [("It's 250 knots, mate.", "not guessing at a number"), ("No idea without the book, mate. Have a look in the manual.", "No idea without the book")])
async def test_he_does_not_make_up_a_limit(able, answer, sent):
    """With the online model out he gave a different flap speed for the A320 every time, and all of them were wrong."""
    able.world.script = [(429, {"error": {"message": "limit"}}, {"retry-after": "4000"})] * 3
    able.nas.parrot = lambda body: gemma(answer)
    message = await able.tell("Tom", "Dave what's the max speed for full flaps on an A320")
    assert sent in message.replies[0] and "250" not in message.replies[0]


@needs_meaning
async def test_a_figure_that_was_worked_out_is_not_a_guess(able):
    able.world.script = [(429, {"error": {"message": "limit"}}, {"retry-after": "4000"})] * 3
    able.nas.parrot = lambda body: gemma("About 108 miles out, and 10 more to slow down.")
    assert "108" in (await able.tell("Tom", "Dave what's my top of descent from 36000 feet")).replies[0]
    able.nas.parrot = lambda body: gemma("About 7.5 knots from the left, with 13 on the nose.")
    assert "13 on the nose" in (await able.tell("Tom", "Dave what's my max crosswind with the wind 240/15 on runway 27 in the A320")).replies[0]
