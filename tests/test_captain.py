import pytest

from captain.captain import Line, Request
from captain.persona import NO_SOURCE_NOTE
from captain.providers import BrainUnavailable
from captain.tools import airports_mentioned
from tests.conftest import say

ask = lambda text, **k: Request(k.pop("history", []), k.pop("speaker", "Lewis"), text, **k)


async def test_weather_is_fetched_first_with_runway_winds(world):
    world.script = [say("Manchester's gusty: 19 gusting 30 from the west [S1].")]
    reply = await world.captain.answer("Captain", ask("what's the crosswind like at EGCC?"))
    prompt = world.asked[0]["messages"][-1]["content"]
    assert "27019G30KT" in prompt and "RWY 23R: headwind" in prompt and "RWY 05L: TAILWIND" in prompt
    # 270 true against 232 true: 19 kt gives 15.0 along and 11.7 across from the right.
    assert "RWY 23R: headwind 15 kt, crosswind 12 kt from the right" in prompt
    assert reply.text.endswith("from the west [1].")
    assert reply.footer == "-# Sources: [1] EGCC weather 01:00Z (aviationweather.gov)"
    assert len(world.asked) == 1


async def test_forgotten_tags_still_show_what_was_looked_up(world):
    # Seen on the real server: right figures from the live report, but no tag.
    world.library.add_note("The crosswind limit on our A320 is 38 kt", "Lewis")
    world.script = [say("Wind at EGCC's 270 at 19 knots, 23R's your best bet with an 12 knot crosswind.")]
    reply = await world.captain.answer("Dave", ask("what's the crosswind at EGCC on our A320?"))
    assert reply.footer == "-# Looked up: EGCC weather 01:00Z (aviationweather.gov)"      # not the note, which was only offered


async def test_other_weather_address_is_used_when_one_dies(world):
    world.weather_down = {"data"}
    assert "METAR EGCC" in await world.toolbox.airport_weather(__import__("captain.tools", fromlist=["Sources"]).Sources(), ["egcc"])
    assert world.toolbox.weather_base == 1


async def test_tools_run_and_answers_cite_only_real_sources(world):
    world.library.add_note("Our A320 pack reset is ten seconds", "Lewis")
    world.script = [say(calls=[("search_manuals", {"query": "pack reset"}), ("flight_math", {"operation": "convert", "inputs": {"value": 1, "from_unit": "kg", "to_unit": "lb"}})]),
                    say("Turn it off for ten seconds [S1], and that's 2.2 lb [S9].")]
    reply = await world.captain.answer("Captain", ask("thing keeps faulting"))
    assert reply.text == "Turn it off for ten seconds [1], and that's 2.2 lb."
    assert reply.footer == "-# Sources: [1] Note 1"
    sent = world.asked[1]["messages"]
    assert [m["role"] for m in sent[-3:]] == ["assistant", "tool", "tool"]
    assert "1 kg = 2.20 lb" in sent[-1]["content"]


async def test_unchecked_figures_are_flagged_but_banter_is_not(world):
    world.script = [say("Max tyre speed is 195 kt."), say("Morning Lewis. Kettle's on.")]
    assert (await world.captain.answer("Captain", ask("tyre speed limit?"))).footer == NO_SOURCE_NOTE
    assert (await world.captain.answer("Captain", ask("morning cap"))).footer == ""


async def test_moves_to_the_next_model_when_one_is_out(world):
    world.script = [(429, {"error": {"message": "Rate limit. Please try again in 7m12.5s"}}, {}), say("Second brain here.")]
    assert (await world.captain.answer("Captain", ask("hi"))).text == "Second brain here."
    assert [a["model"] for a in world.asked] == ["openai/gpt-oss-120b", "qwen/qwen3.8-27b"]
    world.script = [say("Still the second.")]
    await world.captain.answer("Captain", ask("hi"))
    assert world.asked[-1]["model"] == "qwen/qwen3.8-27b"
    assert 400 < world.brain.rest_left(world.settings.models[0]) < 433


async def test_out_of_allowance_reports_when_it_is_back(world):
    limit = (429, {"error": {"message": "daily limit"}}, {"retry-after": "3600"})
    world.script = [limit, limit]
    with pytest.raises(BrainUnavailable) as error:
        await world.captain.answer("Captain", ask("hi"))
    assert 3500 < error.value.retry_after <= 3600


async def test_too_large_request_is_trimmed(world):
    big = [Line("Tom", "word " * 130) for _ in range(12)]
    too_big = (413, {"error": {"message": "Request too large"}}, {})
    world.script = [too_big, too_big, say("Got it.")]
    assert (await world.captain.answer("Captain", ask("so?", history=big))).text == "Got it."
    size = lambda a: sum(len(str(m["content"])) for m in a["messages"])
    assert size(world.asked[2]) < size(world.asked[0])


async def test_several_people_and_own_messages(world):
    world.script = [say("Evening both.")]
    await world.captain.answer("Captain", ask("and mine?", speaker="Tom", history=[
        Line("Lewis", "my IRS won't align"), Line("Captain", "Which aircraft?", mine=True), Line("Lewis", "Fenix")]))
    roles = [(m["role"], m["content"]) for m in world.asked[0]["messages"][1:]]
    assert roles == [("user", "Lewis: my IRS won't align"), ("assistant", "Which aircraft?"), ("user", "Lewis: Fenix"), ("user", "[You are answering Tom.]\nTom: and mine?\n[A simple one, so answer in a sentence or two unless it really needs more.]")]


async def test_pictures_go_to_the_model_that_can_see(world):
    from captain.discord_bot import shrink_image
    from tests.test_discord import png
    world.script = [say("That's an ENG 1 FAIL.")]
    await world.captain.answer("Captain", ask("what's this", images=[shrink_image(png().data)]))
    assert world.asked[0]["model"] == "qwen/qwen3.8-27b"
    assert world.asked[0]["messages"][-1]["content"][1]["image_url"]["url"].startswith("data:")


async def test_endless_tool_calls_are_stopped(world):
    call = say(calls=[("web_search", {"query": "x"})])
    world.script = [call, lambda b: (500, {}, {}), call, lambda b: (500, {}, {}), call, lambda b: (500, {}, {}), say("Couldn't check that one.")]
    assert (await world.captain.answer("Captain", ask("hm"))).text == "Couldn't check that one."
    assert "tools" not in world.asked[-1]


async def test_web_search_through_groq_and_think_text_removed(world):
    world.script = [say(calls=[("web_search", {"query": "fenix a320 update"})]),
                    say("Version 2 adds IAE engines, per https://fenixsim.com/news. 【1†L2】"),
                    say("<think>secret</think>It adds the IAE engines [S1].")]
    reply = await world.captain.answer("Captain", ask("latest fenix update?"))
    assert reply.text == "It adds the IAE engines [1]." and reply.footer == "-# Sources: [1] <https://fenixsim.com/news>"


async def test_bad_tool_calls_come_back_as_errors(world):
    from captain.tools import Sources
    run = lambda n, a: world.toolbox.run(n, a, Sources())
    for name, args in (("nope", "{}"), ("flight_math", "{bad"), ("flight_math", '{"operation":"wind","inputs":{"speed":1}}'),
                       ("flight_math", '{"operation":"wind","inputs":{}}'), ("airport_weather", '{"icao_codes":["London"]}'),
                       ("route_distance", '{"from_icao":"EGCC","to_icao":"ZZZZ"}'), ("web_search", '{"q":1}'), ("run", "{}")):
        assert (await run(name, args)).startswith("Error"), name
    assert "nm great circle" in await run("route_distance", '{"from_icao":"egcc","to_icao":"lemg"}')
    assert "from the right" in await run("flight_math", '{"operation":"wind","wind_direction":300,"wind_speed":10,"runway_heading":270}')


async def test_old_reports_and_variable_wind(world):
    from captain.tools import Sources
    text = await world.toolbox.airport_weather(Sources(), ["KMCI"])
    assert "WARNING: this report is" in text and "RWY" not in text


def test_finding_airports_in_chat():
    assert airports_mentioned("weather at egll and EGCC please") == ["EGLL", "EGCC"]
    assert airports_mentioned("what is the wind like with ECAM faults") == []
    assert airports_mentioned("EGLL is my favourite") == []
    assert airports_mentioned("metar lemg") == ["LEMG"]


async def test_openrouter_daily_limit_rests_until_midnight(world):
    world.script = [(429, {"error": {"message": "Rate limit exceeded: free-models-per-day"}}, {}), say("Fine.")]
    await world.captain.answer("Dave", ask("why is VNAV off"))
    import datetime as dt
    now = dt.datetime.now(dt.timezone.utc)
    left = 86400 - (now.hour * 3600 + now.minute * 60 + now.second)
    assert abs(world.brain.rest_left(world.settings.models[0]) - left) < 5
