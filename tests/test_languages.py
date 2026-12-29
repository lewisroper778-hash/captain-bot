"""Other languages: knowing which one it is, what the words mean, and owning up when he doesn't know."""
import pytest

from captain import human, jobs, languages
from captain.captain import Line, Request
from captain.languages import Entry, Foreign, look_up, meanings
from captain.providers import BrainUnavailable
from tests.conftest import needs_language, needs_meaning, say
from tests.test_discord import room  # noqa: F401
from tests.test_local import nas  # noqa: F401
from tests.test_pictures import able  # noqa: F401
from tests.test_privacy import gemma, home, left_the_server  # noqa: F401

ICELANDIC = "Mér finnst gaman í typpi."
TYPPI = "==Finnish==\n\n===Noun===\n{{fi-noun}}\n\n# [[nitrogen]]\n\n==Icelandic==\n\n===Noun===\n{{is-noun}}\n\n# [[penis]]\n# a (small) [[protruding]] [[pin]]\n"


# Which one it is -----------------------------------------------------------------------------------------------------------
@needs_language
@pytest.mark.parametrize("text,code,part", [
    (ICELANDIC, "is", ICELANDIC), ("Dave translate this into English: Þetta er mjög dýrt", "is", "Þetta er mjög dýrt"), ('Dave what does "Ich habe keine Ahnung" mean', "de", "Ich habe keine Ahnung"), ("the sign said Défense de fumer, what's that mean", "fr", "Défense de fumer"),
    ("my nan keeps saying nie mam pojęcia what does it mean", "pl", "nie mam pojęcia"), ("Dave wat ben je vandaag aan het doen", "nl", None), ("Привет, как дела?", "ru", None), ("今日はとても疲れました", "ja", None), ("Tengo muchísima hambre", "es", None)])
def test_it_is_named_and_the_right_part_picked_out(tongues, text, code, part):
    found = languages.spot(text)
    assert found and found.code == code and (part is None or found.text == part), (text, found)


@needs_language
@needs_meaning
def test_mates_who_cannot_spell_are_still_english(tongues):
    from tests import everyday
    for text in (*everyday.HARD, *everyday.EVERYDAY, "alrite m8 u about l8r", "wots the craic", "lol", "ta x", "A320 crosswind limit", "Chardonnay innit", "def add(a, b): return a + b", "kk brb", "yer da sells avon", "aye reet", "nowt so queer as folk"):
        assert not languages.spot(text), (text, languages.spot(text))


@needs_language
@needs_meaning
def test_misspelt_english_is_not_danish(tongues):
    """"What shud i pack" got a footnote with its meaning in English."""
    for text in ("what shud i pack", "shud i bring a coat", "wen shud we go", "cud do wiv a brew", "wud u rather av tea"):
        assert not languages.spot(text), (text, languages.spot(text))
    for text in ("jeg skal i byen i dag", "vi mangler kaffe i skabet", "wat een grap man", "kommer du i dag"):
        assert languages.spot(text), text


@needs_language
@needs_meaning
def test_whats_that_is_not_always_about_a_language(tongues):
    """"Nose keeps wagging side to side, whats that" was read as Dutch, and he said that it meant "my nose is just going wild"."""
    for text in ("tail keeps swinging about in the cruise, whats that", "a pack of 24 costs 6 quid, what's that each", "how do I boil an egg, what does that mean", "my knee keeps clicking whats that"):
        assert not languages.spot(text), (text, languages.spot(text))
    for text, code in (("my nan said nie mam pojęcia whats that", "pl"), ("what does no hay moros en la costa mean", "es"), ("Param yok ama keyfim yerinde whats that", "tr")):
        assert languages.spot(text).code == code, text


@needs_language
@needs_meaning
def test_what_is_she_on_about(tongues):
    """A gran's blessing on a card, "Bóg zapłać", went through with "on the card" stuck to it and came out filthy."""
    found = languages.spot("my gran wrote Bóg zapłać on the card what's she on about")
    assert found.text == "Bóg zapłać" and found.code == "pl" and languages.asks_for_english("my gran wrote Bóg zapłać on the card what's she on about")
    assert not languages.spot("what's he on about")


def test_whats_in_quotes_is_asking_what_it_means():
    assert languages.asks_for_english('what\'s "je ne sais quoi"') and languages.asks_for_english("Dave what's 'Feierabend'") and not languages.asks_for_english("what's a feierabend party like")


@needs_language
def test_close_cousins_are_both_named(tongues):
    assert Foreign("Jeg er sulten", "da", 0.4, ("no",)).name == "Danish or Norwegian" and Foreign("Jeg er sulten", "da", 0.9, ("no",)).name == "Danish"


# The dictionary ---------------------------------------------------------------------------------------------------------------
def test_reading_a_dictionary_page():
    assert meanings(TYPPI, "is") == (["penis", "a (small) protruding pin"], "") and meanings(TYPPI, "fi") == (["nitrogen"], "")
    assert meanings("==German==\n\n# {{plural of|de|Tasse}}\n", "de") == ([], "Tasse") and meanings("==Spanish==\n# {{es-verb form of|cagar}}", "es") == ([], "cagar")
    assert meanings("==Polish==\n# {{lb|pl|vulgar}} [[fuck off]], [[get lost|go away]] {{gl|to somebody}}<ref>x</ref>", "pl")[0] == ["(vulgar) fuck off, go away (to somebody)"]
    assert meanings("==Serbo-Croatian==\n# [[yes]]", "hr") == (["yes"], "") and meanings(TYPPI, "de") == ([], "")


async def test_a_saying_is_looked_up_whole():
    pages = {"nicht alle Tassen im Schrank haben": "==German==\n# {{lb|de|idiomatic}} to be [[mad]]", "Tassen": "==German==\n# {{plural of|de|Tasse}}", "Tasse": "==German==\n# [[cup]]"}

    async def fetch(titles, search):
        return {t: pages[t] for t in titles if t in pages} if not search else {t: p for t, p in pages.items() if "Tassen" in search and " " in t}
    entry = await look_up(Foreign("Er hat nicht alle Tassen im Schrank", "de", 0.9), fetch)
    assert entry.whole == "to be mad" and entry.sayings[0][0] == "nicht alle Tassen im Schrank haben"
    pages.update({"no hay moros en la costa": "==Spanish==\n# the coast is clear"})

    async def fetch_spanish(titles, search):
        return {"no hay moros en la costa": pages["no hay moros en la costa"]} if search else {}
    assert (await look_up(Foreign("No hay moros en la costa", "es", 0.9), fetch_spanish)).whole == "the coast is clear"
    assert not (await look_up(Foreign("Hay moros en la costa", "es", 0.9), fetch_spanish)).whole, "the opposite isn't the same saying"


async def test_the_words_settle_which_language():
    pages = {"boli": "==Serbo-Croatian==\n# to [[hurt]]", "me": "==Albanian==\n# [[with]]\n\n==Serbo-Croatian==\n# [[me]]", "boli me briga": "==Serbo-Croatian==\n# I couldn't [[care]] less"}

    async def fetch(titles, search):
        return {t: pages[t] for t in titles if t in pages}
    entry = await look_up(Foreign("Boli me briga", "sq", 0.3, ("hr", "et")), fetch)
    assert entry.foreign.code == "hr" and entry.whole == "I couldn't care less"


async def test_asked_word_by_word_it_never_sees_the_line():
    asked = []

    async def fetch(titles, search):
        asked.extend(titles + [search])
        return {}
    await look_up(Foreign("Jag har fått sparken idag", "sv", 0.9), fetch, words_only=True)
    assert asked and all(" " not in t for t in asked) and asked == sorted(asked) + [] or asked[:-1] == sorted(asked[:-1])


# All the way through --------------------------------------------------------------------------------------------------------------
@pytest.fixture
def abroad(able, tongues):  # noqa: F811
    """With the home model on its own, which is how it was when this went wrong."""
    able.nas.parrot = None
    able.world.words["typpi"] = TYPPI
    return able


@needs_language
@needs_meaning
async def test_the_icelandic_that_started_this(abroad):
    object.__setattr__(abroad.bot.captain.settings, "models", tuple(m for m in abroad.bot.captain.settings.models if m.local))
    abroad.nas.replies = [gemma("I don't feel like it."), gemma('"I like having fun with willies."')]
    message = await abroad.tell("Lewis", f"Dave translate this into English: {ICELANDIC}")
    assert message.replies[0].startswith("That's Icelandic, and it means \"I don't feel like it\".")
    told = str(abroad.nas.chats[-1]["messages"])
    assert "Icelandic" in told and '"typpi" means penis' in told and "Harry" not in told and "Chardonnay" not in told, "the job and nothing else"
    assert '-# My Icelandic is shaky' in message.replies[0] and 'Wiktionary: "typpi" means penis' in message.replies[0]
    again = await abroad.tell("Lewis", "that's wrong, try again")
    assert "scrap that" in again.replies[0] and "having fun with willies" in again.replies[0] and "Icelandic" in again.replies[0]
    told = str(abroad.nas.chats[-1]["messages"])
    assert ICELANDIC in told and "Not \"I don't feel like it.\"" in told.replace("\\", ""), told


@needs_language
@needs_meaning
async def test_a_language_she_is_poor_at_goes_to_the_better_model(abroad):
    abroad.world.script = [say("I enjoy willies.")]
    message = await abroad.tell("Lewis", f'Dave what does "{ICELANDIC}" mean')
    assert 'it means "I enjoy willies"' in message.replies[0] and "shaky" not in message.replies[0] and not abroad.nas.chats
    abroad.nas.replies = [gemma("I'm absolutely knackered.")]
    spanish = await abroad.tell("Lewis", 'Dave what does "Estoy hecho polvo" mean')
    assert spanish.replies[0].startswith("That's Spanish, and it means \"I'm absolutely knackered\".") and len(abroad.world.asked) == 1


@needs_language
@needs_meaning
async def test_said_to_him_in_another_language_he_knows_what_it_means(abroad):
    abroad.nas.replies = [gemma("I like fun in a type."), gemma("I enjoy willies."), gemma("Steady on, Lewis.")]
    message = await abroad.tell("Lewis", f"Dave {ICELANDIC}")
    assert message.replies == ['Steady on, Lewis.\n-# Icelandic: "I enjoy willies"'] and not abroad.world.asked
    assert "I enjoy willies." in abroad.nas.chats[-1]["messages"][-1]["content"] and all(" " not in looked for looked in "|".join(abroad.world.looked_up).split("|"))


@needs_language
@needs_meaning
async def test_a_bad_day_in_swedish_is_still_a_bad_day(abroad):
    abroad.nas.replies = [gemma("I can't go on any more, my mum died."), gemma("I'm so sorry, Lewis. I'm here.")]
    message = await abroad.tell("Lewis", "Dave jag orkar inte mer, min mamma dog igår")
    assert message.replies[0].startswith("I'm so sorry") and not abroad.world.looked_up and not abroad.world.asked, "nothing personal is looked up or sent anywhere"
    assert "No jokes" in str(abroad.nas.chats[-1]["messages"])


@needs_language
@needs_meaning
async def test_when_nobody_can_read_it_he_says_so(abroad, monkeypatch):
    async def nobody(*_, **__):
        raise BrainUnavailable("asleep")
    monkeypatch.setattr(abroad.bot.captain.brain, "chat", nobody)
    message = await abroad.tell("Lewis", 'Dave what does "Elfelejtettem a kulcsomat" mean')
    assert message.replies == ["That's Hungarian, but I can't make out what it says, and I'm not going to guess."]


@needs_language
@needs_meaning
async def test_into_another_language_and_back_to_check(abroad):
    abroad.nas.replies = [gemma("¿Dónde está la estación de tren?"), gemma("Where is the train station?")]
    message = await abroad.tell("Lewis", "Dave how do you say where is the train station in Spanish?")
    assert message.replies == ['In Spanish: "¿Dónde está la estación de tren?"']
    abroad.nas.replies = [gemma("Où est la gare ?"), gemma("Where is the train station?")]
    assert (await abroad.tell("Lewis", "and in French?")).replies == ['In French: "Où est la gare ?"']
    abroad.nas.replies = [gemma("Das Boot ist grün."), gemma("The boat is green.")]
    assert "German is shaky" in (await abroad.tell("Lewis", "Dave how do you say I lost my wallet in German")).replies[0], "it came back as something else"


@pytest.mark.parametrize("text,words,language", [("how do you say good luck in Welsh", "good luck", "Welsh"), ('translate "two beers please" into german', "two beers please", "German"), ("is Welsh hard to learn", "", "")])
def test_what_to_put_into_what(text, words, language):
    assert human.put_into(text) == (words, language)


@pytest.mark.parametrize("text,back", [("translate that please", True), ("Dave what does that mean", True), ("what's he saying", True), ("in english?", True), ("what's that noise", False), ("what's that you're eating", False), ("what do you say we go to the pub", False)])
def test_pointing_at_something_further_up(text, back):
    assert languages.points_back(text) is back


@needs_language
@needs_meaning
async def test_somebody_elses_polish_can_be_pointed_at(abroad):
    abroad.say("Tom", "Nie chce mi się dzisiaj pracować")
    abroad.nas.replies = [gemma("I can't be bothered working today.")]
    assert "Polish" in (await abroad.tell("Lewis", "Dave what does that mean")).replies[0]
    abroad.nas.replies = [gemma("Probably the boiler, that.")]
    assert (await abroad.tell("Lewis", "Dave what's that noise")).replies == ["Probably the boiler, that."]


# How to say something, from the dictionary --------------------------------------------------------------------------------------
SORRY = """==English==
===Adjective===
{{en-adj}}
# {{lb|en|of a person}} [[regretful]]
====Translations====
{{trans-top|regretful for an action}}
* French: {{t+|fr|désolé}}
* Norwegian: {{t|nb|lei seg}}
{{trans-bottom}}

===Interjection===
{{en-interj}}
# Expresses [[regret]]
====Translations====
{{trans-top|expression of [[regret]]}}
* French: {{t+|fr|pardon}}, {{t-check|fr|nonsense}}
* Norwegian:
*: Bokmål: {{t+|nb|unnskyld}}, {{t|nb|beklager}}
*: Nynorsk: {{t|nn|orsak}}
* Russian: {{t+|ru|извини́те|alt=извините|tr=izviníte}}
{{trans-bottom}}
{{trans-top|request to repeat}}
* French: {{t+|fr|comment}}
{{trans-bottom}}
"""


def test_reading_what_an_english_page_gives_for_another_language():
    from captain.languages import translations
    assert translations(SORRY, "Norwegian") == [("regretful for an action", False, ["lei seg"]), ("expression of regret", True, ["unnskyld", "beklager", "orsak"])]
    assert translations(SORRY, "Russian")[0][2] == ["извините (izviníte)"] and not translations(SORRY, "Welsh")
    assert "nonsense" not in str(translations(SORRY, "French"))              # somebody has marked it as doubtful
    thanks = "==English==\n===Interjection===\n====Translations====\n{{trans-top|polite expression of gratitude}}\n* Portuguese: {{t+|pt|obrigado|m}}, {{t+|pt|obrigada|f}}\n{{trans-bottom}}"
    assert translations(thanks, "Portuguese")[0][2] == ["obrigado (masculine)", "obrigada (feminine)"]


@needs_language
@needs_meaning
async def test_how_to_say_a_word_comes_from_the_dictionary(abroad):
    abroad.world.words |= {"sorry": SORRY, "goodnight": "==English==\n===Interjection===\n# {{alternative form of|en|good night}}", "good night": "==English==\n===Interjection===\n====Translations====\n{{trans-top|farewell}}\n* Italian: {{t+|it|buonanotte}}\n{{trans-bottom}}"}
    message = await abroad.tell("Tom", "Dave how do you say sorry in norwegian")
    assert '"unnskyld" or "beklager"' in message.replies[0] and "Wiktionary" in message.replies[0] and not abroad.nas.chats           # and no model had anything to do with it
    assert "buonanotte" in (await abroad.tell("Tom", "Dave how do you say goodnight in italian")).replies[0]
    assert "comment" in (await abroad.tell("Tom", "Dave how do you say sorry in french, when you want them to repeat what they said")).replies[0]
    abroad.nas.parrot = lambda body: gemma("ja")
    await abroad.tell("Tom", "Dave how do you say what time does the last train go in norwegian")
    assert abroad.nas.chats, "a whole sentence isn't in a dictionary"


@needs_language
@needs_meaning
async def test_what_did_she_say(abroad):
    """Somebody says something in Danish, and somebody else asks him what it was, without his name."""
    abroad.nas.parrot = lambda body: gemma("You're a right silly sod.") if "Danish" in str(body) else gemma("Alright.")
    await abroad.tell("Lewis", "Dave what's the capital of Denmark")
    assert not (await abroad.tell("Tom", "Du er sgu en rigtig fjollerik hva")).replies, "that wasn't to him"
    assert "silly sod" in " ".join((await abroad.tell("Lewis", "wot did she say")).replies)
