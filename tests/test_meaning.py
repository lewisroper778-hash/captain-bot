"""The small model that finds memories by meaning, which runs inside Dave. Skipped where the model isn't installed; the finished image is always checked in .github/tryout.py."""
import pytest

from captain.meaning import Meaning, Reader
from tests.test_discord import room  # noqa: F401
from tests.test_local import GEMMA, nas  # noqa: F401
from tests.test_privacy import LEWIS, gemma, home  # noqa: F401

reader = Reader()
real = pytest.mark.skipif(not reader.there(), reason="the model isn't installed here")


@real
async def test_things_about_the_same_subject_are_close():
    meaning = Meaning.inside()
    ask, same, other = await meaning.of(["why won't my engine start", "the motor would not turn over", "loves a curry on a Friday"])
    likeness = lambda a, b: sum(x * y for x, y in zip(a, b))
    assert meaning.works and len(ask) == 384 and likeness(ask, ask) == pytest.approx(1) and likeness(ask, same) > 0.35 > 0.2 > likeness(ask, other)


@real
def test_words_are_split_the_way_the_model_expects():
    reader._load()
    names = {n: p for p, n in reader.pieces.items()}
    shown = lambda t: [names[i] for i in reader.split(t)]
    assert shown("Café's A320, ok?") == ["[CLS]", "cafe", "'", "s", "a", "##32", "##0", ",", "ok", "?", "[SEP]"]
    assert shown("") == ["[CLS]", "[SEP]"] and len(reader.split("fly " * 900)) == 256 and shown("😂")[1:-1] == ["[UNK]"]


async def test_no_message_makes_ollama_swap_models(home):  # noqa: F811
    home.bot.people.remember(LEWIS, "flies the A320", guild=9)
    home.nas.parrot, asked, post = (lambda body: gemma("Fair play, that sounds grim.")), [], home.world.session.post

    class Watching:
        def __getattr__(self, name):
            return getattr(home.world.session, name)

        def post(self, url, **given):
            if "/api/" in str(url):
                asked.append(given["json"]["model"])
            return post(url, **given)
    home.bot.brain.session = Watching()
    for text in ("the train was late again", "my boiler has packed in", "I burnt the toast", "what plane do I fly again?"):
        await home.tell("Lewis", f"Dave, {text}")
    assert len(asked) >= 4 and set(asked) == {GEMMA}
