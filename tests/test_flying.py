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
    ("what do you do when the stall warning goes off", ["stall warning"]), ("why do pilots say heavy on the radio", ["heavy"]), ("why won't my engines start with the packs on", ["packs"]), ("what's a SID", ["SID"])])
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
