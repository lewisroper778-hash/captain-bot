from dataclasses import replace

import pytest

from captain import tools
from captain.captain import Captain, Line, Request, parts_of, small_talk, thread
from captain.tools import Sources, Toolbox, label, standing
from tests.conftest import say


@pytest.fixture
def online(world, monkeypatch):
    """The world with a Tavily key, whose address is pointed at the stand-in."""
    settings = replace(world.settings, tavily_key="tvly", groq_key="")
    box = Toolbox(world.session, settings, world.library, world.brain, world.people)
    real_post, real_get = world.session.post, world.session.get
    world.calls = []

    def post(url, **options):
        if "tavily" in url:
            world.calls.append((url.rsplit("/", 1)[1], options["json"]))
            url = world.root + "/search"
        return real_post(url, **options)
    monkeypatch.setattr(world.session, "post", post)
    monkeypatch.setattr(tools, "WIKIPEDIA", world.root + "/wiki/api")
    world.box, world.dave = box, Captain(settings, world.brain, box, world.library)
    return world


def test_who_can_be_trusted():
    assert standing("https://www.caa.co.uk/x") == "official" and standing("https://kb.fenixsim.com/a") == "official" and standing("https://www.gov.uk/x") == "official"
    assert standing("https://forums.flightsimulator.com/t/1") == "forum" and standing("https://www.reddit.com/r/x") == "forum"
    assert standing("https://fenixsim.com.evil.net/") == "" and standing("https://notairbus.com/") == ""
    assert label("https://www.reddit.com/a", "2019-04-01") == " (forum; 2019, may be out of date)" and label("https://x.org/2020/05/a").endswith("may be out of date)") and label("https://x.org/a") == ""


async def test_official_pages_come_first(online):
    online.tavily = {"results": [{"title": "Thread", "url": "https://reddit.com/r/a", "content": "maybe 30 kt"}, {"title": "Blog", "url": "https://blog.example/a", "content": "x"},
                                 {"title": "Airbus", "url": "https://www.airbus.com/a", "content": "38 kt", "published_date": "2026-05-01"}]}
    text = await online.box.web_search(Sources(), "a320 crosswind")
    assert text.index("airbus" if "airbus" in text else "Airbus") < text.index("Blog") < text.index("Thread") and "Airbus (official; 2026)" in text


async def test_recent_searches_fall_back_to_the_newest(online):
    online.tavily = {"results": []}
    monkey = await online.box._tavily("fenix update", True)
    assert monkey == [] and [c[1].get("time_range") for c in online.calls] == ["month", None]


async def test_wikipedia_when_tavily_is_out(online, monkeypatch):
    async def wiki(query, recent=False):
        return [("Airbus A320 (Wikipedia)", "https://en.wikipedia.org/wiki/Airbus_A320_family", "A narrow-body airliner.", "")]
    monkeypatch.setattr(online.box, "_wikipedia", wiki)
    wiki.__name__ = "_wikipedia"
    online.tavily = None                       # the stand-in answers with an error
    assert "narrow-body" in await online.box.web_search(Sources(), "a320")


async def test_he_only_opens_links_people_posted_or_he_found(online):
    online.tavily = {"results": [{"url": "https://kb.fenixsim.com/ir", "raw_content": "Align takes 7 minutes."}]}
    sources = Sources()
    assert (await online.box.read_page(sources, "http://192.168.1.10/admin")).startswith("Error: only open links")
    sources.links = {"https://kb.fenixsim.com/ir"}
    assert "7 minutes" in await online.box.read_page(sources, "https://kb.fenixsim.com/ir", "align time") and sources.names == ["https://kb.fenixsim.com/ir"]


async def test_a_posted_link_is_read_straight_away(online):
    online.tavily = {"results": [{"url": "https://kb.fenixsim.com/ir", "raw_content": "Align takes 7 minutes."}]}
    online.script = [say("Seven minutes [S1].")]
    reply = await online.dave.answer("Dave", Request([], "Lewis", "what does this say about aligning? https://kb.fenixsim.com/ir."))
    assert reply.footer == "-# Sources: [1] <https://kb.fenixsim.com/ir>" and online.calls[0] == ("extract", {
        "urls": ["https://kb.fenixsim.com/ir"], "format": "text", "query": "what does this say about aligning? .", "chunks_per_source": 5})


async def test_a_wrong_figure_gets_one_second_look(world):
    ask = Request([], "Lewis", "what's the crosswind at EGCC?")
    world.script = [say("It's 42 kt across [S1]."), say("12 kt across from the right [S1].")]
    reply = await world.captain.answer("Dave", ask)
    assert reply.text.startswith("12 kt") and "Couldn't" not in reply.footer and len(world.asked) == 2
    assert "'42 kt' isn't in anything you looked up" in world.asked[1]["messages"][-1]["content"]
    world.script = [say("It's 42 kt across [S1]."), say("Definitely 42 kt [S1].")]
    reply = await world.captain.answer("Dave", Request([], "Lewis", "what's the crosswind at EGCC?"))
    assert reply.footer.endswith("-# Couldn't confirm: 42 kt")


async def test_no_second_look_when_the_allowance_is_nearly_gone(world):
    free = replace(world.settings.models[0], name="big:free")
    world.brain.used[free.label] = 46
    world.script = [say("It's 42 kt across [S1].")]
    reply = await Captain(replace(world.settings, models=(free,)), world.brain, world.toolbox, world.library).answer("Dave", Request([], "Lewis", "what's the crosswind at EGCC?"))
    assert "Couldn't confirm: 42 kt" in reply.footer and len(world.asked) == 1


def test_messages_with_several_questions():
    assert len(parts_of("What's VNAV? And how do I arm it?")) == 2
    assert parts_of("check the weather at EGCC and also tell me which runway, and what's the crosswind limit?")[0].startswith("check the weather")
    assert len(parts_of("1. metar for EGLL\n2. fuel for a 2 hour flight\n3. is it icy")) == 3
    for single in ("why is VNAV off?", "salt and vinegar?", "is it green and yellow?", "nice one", "packs and bleeds are off, why?"):
        assert parts_of(single) == [], single


def test_follow_ups_point_back():
    history = [Line("Lewis", "what's the wind at EGCC"), Line("Dave", "270 at 14", mine=True), Line("Tom", "I like chips")]
    assert "wind at EGCC" in thread(Request(history, "Lewis", "and EGLL?")) and "chips" not in thread(Request(history, "Lewis", "and EGLL?"))
    long = "why does the hydraulic system on the A320 have three separate circuits"
    assert thread(Request(history, "Lewis", long)) == long


async def test_a_follow_up_fetches_the_right_weather(world):
    world.script = [say("Fine.")]
    await world.captain.answer("Dave", Request([Line("Lewis", "what's the wind like at EGLL")], "Lewis", "and EGCC?"))
    assert "METAR EGCC" in world.asked[0]["messages"][-1]["content"]


async def test_posted_files_reach_him_and_back_his_figures(world):
    from captain.files import read
    log = read("load.csv", b"Item,kg\nFuel,5200\nBags,1450\n")
    world.script = [say("Total's 6,650 kg, with 5,200 kg of that fuel.")]
    reply = await world.captain.answer("Dave", Request([], "Lewis", "add this up", files=[log]))
    assert reply.footer == "" and len(world.asked) == 1 and "total 6650" in world.asked[0]["messages"][-1]["content"]
    assert not small_talk(Request([], "Lewis", "nice", files=[log]), "")


async def test_wikipedia_answer_is_understood(online):
    pages = {"query": {"pages": {"9": {"index": 2, "title": "B", "fullurl": "https://en.wikipedia.org/wiki/B", "extract": "Second."}, "5": {"index": 1, "title": "A", "fullurl": "https://en.wikipedia.org/wiki/A", "extract": "First."}}}}
    online.wiki = pages
    assert [r[0] for r in await online.box._wikipedia("x")] == ["A (Wikipedia)", "B (Wikipedia)"]
