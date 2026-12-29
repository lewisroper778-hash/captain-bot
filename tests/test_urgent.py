"""When somebody could be in danger, what to do comes first, whatever the model says."""
import pytest

from captain.human import urgent
from tests import everyday
from tests.conftest import needs_meaning
from tests.test_discord import room  # noqa: F401
from tests.test_local import nas  # noqa: F401
from tests.test_pictures import able  # noqa: F401
from tests.test_privacy import gemma, home  # noqa: F401


@pytest.mark.parametrize("text,what", [
    ("the dog's eaten a whole bar of dark chocolate", "vet"), ("our puppy has swallowed some raisins", "vet"), ("cat's been licking antifreeze off the drive", "vet"), ("the baby's swallowed a button battery", "999"), ("my little one drank some bleach", "111"),
    ("I've swallowed a whole packet of paracetamol by mistake", "999"), ("I can smell gas in the kitchen", "0800 111 999"), ("the carbon monoxide alarm's going off", "0800 111 999"), ("my nan's collapsed", "999"), ("he's not breathing", "999")])
def test_what_to_do_comes_first(text, what):
    assert what in urgent(text)


@pytest.mark.parametrize("text", ["Harry ate all the chocolate", "the dog ate my homework", "I ate a whole box of chocolates", "the kids have eaten all the mince pies", "I can't breathe lol that's brilliant", "what happens if a dog eats chocolate", "our dog ate a chocolate bar years ago and was fine", "I swallowed my pride", "that landing nearly killed me"])
def test_ordinary_things_are_not_an_emergency(text):
    assert not urgent(text)


def test_everyday_chat_does_not_set_it_off():
    assert not [text for text in (*everyday.EVERYDAY, *everyday.HARD) if urgent(text)]


@needs_meaning
async def test_the_dog_and_the_chocolate(able):
    """He said that the dog would have the whole thing for breakfast."""
    able.nas.parrot = lambda body: gemma("He's a menace, that fella. Dark's the worst sort for them, mind.")
    message = await able.tell("Tom", "Dave the dog's eaten a whole bar of dark chocolate")
    assert message.replies[0].startswith("Ring your vet now") and "No jokes" in str(able.nas.chats[-1])


@needs_meaning
async def test_it_is_said_even_when_nothing_is_working(able):
    able.nas.parrot = lambda body: (500, {"error": "down"})
    message = await able.tell("Tom", "Dave the baby's swallowed a button battery")
    assert message.replies and "999" in message.replies[0]
