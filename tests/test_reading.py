"""What somebody is getting at: jokes, digs and hints. How well it does on whole chats, with the real Gemma, is in docs/ASSESSMENT.md. These are the parts that can be tested for certain."""
import json
import random

import pytest

from captain import learned, reading, routing, social
from captain.captain import CALLED
from captain.meaning import Meaning, Reader
from captain.reading import SAYS, Reading
from tests.test_discord import room  # noqa: F401
from tests.test_local import nas  # noqa: F401
from tests.test_privacy import gemma, home  # noqa: F401

there = pytest.mark.skipif(not Reader().there(), reason="the little model isn't here")


@pytest.fixture
def him(home):  # noqa: F811
    home.nas.parrot = lambda body: gemma("He should be so lucky.")
    home.bot.meaning = home.bot.captain.meaning = Meaning(None)
    return home


@pytest.fixture
def seems(monkeypatch):
    """Decides what a message seems to be getting at, in place of the little model."""
    def set_to(kind, sure=0.8, plain=0.1):
        monkeypatch.setattr("captain.reading.of", lambda text, vector: Reading(kind, sure, plain))
    return set_to


def told(home):
    return home.nas.chats[-1]["messages"][-1]["content"]


# ---------------------------------------------------------------- the one that started it
async def test_no_story_about_home_unless_somebody_asks(him):
    await him.tell("Lewis", "Dave, is Harry getting lucky tonight?")
    assert "Make up" not in told(him) and "yours to make up, so" not in told(him) and "you and Harry" in told(him)                 # real: a story about debugging and tea
    await him.tell("Lewis", "Dave what's Harry up to tonight?")
    assert "yours to make up, so" in told(him)


@pytest.mark.parametrize("text, asks", [("how's Harry", True), ("what's Harry doing tonight", True), ("what have the kids been up to", True), ("anything going on at home", True), ("how are the kids", True), ("what's Harry cooking", True),
                                        ("is Harry getting lucky tonight", False), ("does Harry like football", False), ("what's Harry got that I haven't", False), ("Harry deserves a medal", False), ("who's the clever one, you or Harry", False)])
def test_asking_after_home(text, asks):
    assert reading.asks_after_home(text) == asks


# ---------------------------------------------------------------- what Gemma is told
def test_every_kind_has_something_to_say_and_never_what_to_say():
    kinds = set(json.loads((reading.Path(reading.__file__).parent / "reading.json").read_text())["kinds"])
    assert {*kinds, "my excuse"} == {*SAYS, "plain"}
    assert all('"' not in note and len(note.split()) < 45 for note in SAYS.values())                                # a direction, not a line to repeat


@pytest.mark.parametrize("text, says", [("she keeps asking me to help her park", "that she fancies Gaz"), ("Lou said five minutes an hour ago", "Lou fancies"), ("funny how Tess's back always goes", "Tess fancies"), ("my card was signed with two kisses", "somebody fancies")])
def test_who_else_is_in_it(text, says):
    assert says in Reading("keen", 0.8, 0.1).note("Gaz", text)
    assert "{" not in "".join(Reading(kind, 0.8, 0.1).note("Gaz", text) for kind in SAYS)


def test_whose_excuse():
    assert "means he is making" in Reading("excuse", 0.8, 0.1).note("Gaz", "he's got a dentist appointment again") and "Gaz is making excuses" in Reading("excuse", 0.8, 0.1).note("Gaz", "I'd love to but I've got to wash the cat")


def test_what_it_seems_to_mean_changes_the_direction():
    assert "sarcastic" in social.read("lovely, the shed's in the pond", "Tom", (), Reading("went badly", 0.8, 0.1)).note
    assert social.read("lovely, the shed's in the pond", "Tom") is None
    assert social.read("no no, you go", "Tom", (), Reading("not really fine", 0.8, 0.1)).gentle


@pytest.mark.parametrize("text", ["I hate you, get out", "seriously though, should I take the job", "I'm so fed up"])
def test_a_joke_never_comes_before_something_that_matters(text):
    found = social.read(text, "Tom", (), Reading("innuendo", 0.95, 0.01))
    assert found is None or "innuendo" not in found.note


async def test_nor_does_it_come_before_bad_news(him, seems):
    seems("went badly")
    await him.tell("Lewis", "Dave great start to the year, my dad died last night")
    assert "sarcastic" not in told(him) and "No jokes" in told(him)


async def test_a_real_question_still_gets_a_real_answer(him, seems):
    seems("no answer wanted", 0.5, 0.45)                                                 # nearly as likely to mean what it says
    await him.tell("Lewis", "Dave how many people fit in a minibus?")
    assert him.nas.chats[-1]["messages"][0]["content"].startswith("You are Dave, answering a friend") and "tease" not in told(him)
    seems("no answer wanted", 0.8, 0.1)
    await him.tell("Lewis", "Dave how many times do I have to say it?")
    assert "wants a real answer" not in told(him) and "isn't a question" in told(him)


def test_jokes_about_flying_stay_at_home_and_faults_do_not():
    assert routing.choose("how often do you go down", joke=True).where == "home"
    assert routing.choose("isn't the a350 a bit plastic?", joke=True).where == "home" and routing.choose("what's the a350's max takeoff weight?").where == "online"
    for text in ("why does my fenix a320 show IR ALIGN FAULT?", "my msfs keeps crashing on the approach, how do I fix it?"):
        assert routing.choose(text, joke=True).where == "online"


# ---------------------------------------------------------------- sayings
@pytest.mark.parametrize("text, meaning", [("it's all gone pete tong", "gone wrong"), ("she's got a right cob on", "bad mood"), ("I got a rollicking off the gaffer", "telling off"), ("he's got short arms and deep pockets", "too mean")])
def test_sayings(text, meaning):
    assert meaning in reading.sayings(text)


@pytest.mark.parametrize("text", ["how do I get a stuck lid off", "do one more", "I'm wearing pants", "is there a mint flavour", "the trolley dolly", "my nut allergy", "what time's the train"])
def test_not_a_saying(text):
    assert not reading.sayings(text)


def test_nothing_in_the_dictionary_is_an_answer():
    rows = json.loads((reading.Path(reading.__file__).parent / "sayings.json").read_text())
    assert len(rows) < 150 and all(len(row) == 3 and len(row[2].split()) <= 22 for row in rows)


# ---------------------------------------------------------------- the learned part
def test_without_the_little_model_it_says_nothing():
    assert reading.of("is Harry getting lucky tonight", None) == Reading() and not Reading().joke


@there
async def test_it_tells_a_joke_from_a_question():
    meaning = Meaning.inside()

    async def seems_like(text):
        said = learned.plainer(CALLED.sub("", text))
        return reading.of(said, (await meaning.of([said]))[0])
    assert (await seems_like("is Harry getting lucky tonight?")).kind == "innuendo"
    assert (await seems_like("great, the car won't start again and it's raining")).kind == "went badly"
    for text in ("how do I get a stiff drawer to open", "what's a good length for curtains", "what's the crosswind limit on an a320", "how many people fit in a minibus", "my autopilot won't hold altitude"):
        assert not (await seems_like(text)).joke, text


@pytest.fixture(autouse=True)
def same_every_time():
    random.seed(4)


# ---------------------------------------------------------------- somebody who has said they're under 18
@pytest.mark.parametrize("text, expected", [("I'm 15", True), ("is 14", True), ("I'm in year 9", True), ("turned 16 last week", True), ("it's my 16th birthday", True), ("my gcses are killing me", True), ("I'm 35", False), ("I'm 15 minutes away", False), ("I'm 14 miles out", False), ("has a son who is 15", False), ("I'm 7 months pregnant", False)])
def test_who_is_young(text, expected):
    assert reading.young([text]) == expected


async def test_nothing_saucy_for_somebody_young(him, seems):
    seems("innuendo")
    await him.tell("Lewis", "Dave do you like a tight approach")
    assert "innuendo" in told(him)
    him.bot.people.remember(him.people["Tom"].id, "is 15", asked=True, place=1, open=True)
    for text in ("Dave do you like a tight approach", "Dave is Harry getting lucky tonight"):
        await him.tell("Tom", text)
        assert "innuendo" not in told(him) and "Nothing flirty or rude" in told(him) and "18" not in told(him) and "15" not in told(him)


def test_an_unclear_joke_about_him_still_stays_home():
    assert Reading("", 0.0, 0.18, 0.55).about_him and not Reading("", 0.0, 0.6, 0.55).about_him and not Reading("keen", 0.9, 0.05, 0.02).about_him


@there
async def test_a_saying_counts_as_the_subject(him):
    """Real: "a proper scrap" was turned down as having nothing to do with a barney, and the next answer was worse."""
    him.bot.meaning = him.bot.captain.meaning = Meaning.inside()
    him.nas.parrot = lambda body: gemma("Sounds like you two were having a proper scrap. Hopefully nobody lost their marbles.")
    message = await him.tell("Lewis", "Dave we had a right barney about the thermostat")
    assert "proper scrap" in message.replies[0] and len(him.nas.chats) == 1
