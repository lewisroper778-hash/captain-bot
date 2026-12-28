"""Version 2: reasoning, routing, human touches, troubleshooting, research, memory detail and the benchmark."""
import datetime as dt
import json
import time
from dataclasses import replace

import pytest

from captain import diagnose, exam, human, thinking
from captain.captain import Line, Request
from captain.files import Posted
from captain.index import EVENT, OLD
from captain.knowledge import DAY, Knowledge, disagreements, headline_only
from captain.people import Memory, People
from captain.recall import because, happened, retell, temporary
from captain.tools import Sources, standing
from tests.conftest import say
from tests.test_discord import png, room  # noqa: F401
from tests.test_local import nas  # noqa: F401
from tests.test_privacy import LEWIS, TOM, gemma, home, left_the_server  # noqa: F401

UK = human.UK


def texts(memories):
    return [m.text for m in memories]


# Thinking ---------------------------------------------------------------------------
def test_sums_are_done_in_python_and_nothing_else_is():
    for text, value in (("what's 15% of 340?", "51"), ("2+2*10", "22"), ("12 times 12", "144"), ("144 divided by 12", "12"), ("(3+4)*2^3", "56"), ("what is 1,000 x 3?", "3,000"), ("what's 9-4", "5"), ("20% of £50", "£10"), ("convert 250 kt to mph", "250 kt = 287.69 mph")):
        assert thinking.sums(text) == value, text
    for text in ("28/12/2026", "24/7", "737-800", "A320", "555-1234", "what's 5/0", "", "how many people were on flight 1549?", "2 pints please", "3 miles in"):
        assert thinking.sums(text) == "", text


async def test_a_sum_uses_no_model(home):  # noqa: F811
    message = await home.tell("Lewis", "Dave, what's 17 x 23?")
    assert message.replies == ["391."] and not home.world.asked and not home.nas.chats


def test_effort_fits_the_question():
    for text, level in (("capital of Peru?", "quick"), ("A320 crosswind limit", "quick"), ("what if both engines failed over the Atlantic?", "deep"), ("I heard the 737 has no slats, is that right?", "deep"),
                        ("why does my sim stutter, and should I upgrade the processor or the graphics card?", "deep"), ("why does ice form on wings?", "normal")):
        assert thinking.assess(text).level == level, text
    plan = thinking.plan(thinking.assess("what if I heard the latest A320 can fly on one engine, is it true?"))
    assert "hypothetical" in plan and "Check that first" in plan and "more than one independent place" in plan and "missing" in plan


async def test_an_answer_that_argues_with_itself_is_sent_back(world):
    world.script = [say("The maximum tyre speed for this aircraft is 195 kt. So the maximum tyre speed for this aircraft is 210 kt."), say("The maximum tyre speed for this aircraft is 195 kt.")]
    reply = await world.captain.answer("Dave", Request([], "Lewis", "what's the maximum tyre speed on it?"))
    assert reply.text == "The maximum tyre speed for this aircraft is 195 kt." and "Only one can be right" in str(world.asked[1]["messages"][-1])
    assert not thinking.argues_with_itself("The flap limit is 230 kt for one. The gear limit is 250 kt.")


# Human touches --------------------------------------------------------------------------
def test_he_knows_what_time_it_is():
    at = lambda hour: dt.datetime(2026, 12, 28, hour, 30, tzinfo=UK)
    assert "it's 14:30" in human.clock("Morning Dave", at(14)) and human.clock("Morning Dave", at(8)) == "" and "up very late" in human.clock("I'm bored", at(3)) and human.clock("evening", at(22)) == ""


def test_varied_openings_and_lengths():
    assert human.fresh_start(["Oh brilliant, that.", "Oh brilliant, this.", "Right then mate"]) == 'Don\'t start with "Oh brilliant" or "Right then".'
    assert human.shape("cheers", []) == "One short line is plenty." and "shorter" in human.shape("what a day that was honestly", ["word " * 30, "word " * 30])


def test_reading_people_is_a_nudge_and_not_a_verdict():
    assert "frustrated" in human.frustrated("it STILL WONT WORK ffs") and human.unlike_them(["ok", "yeah", "fine", "ok"], 0) == ""
    assert not human.frustrated("I passed my driving test first time!!") and not human.frustrated("WE WON THE LEAGUE") and not human.frustrated("learning to cook is a waste of time")
    assert "don't assume" in human.unlike_them(["ok", "yeah", "fine", "ok"], 14) and human.unlike_them(["lovely day out with the kids"], 14) == ""
    assert human.probably_sarcastic("oh brilliant, another update") and not human.probably_sarcastic("that landing was brilliant") and not human.probably_sarcastic("is the update brilliant?")


def test_a_moan_dressed_up_as_praise_stays_at_home():
    from captain.captain import small_talk
    assert small_talk(Request([], "Lewis", "Oh brilliant Dave, another Windows update")) and not small_talk(Request([], "Lewis", "Windows update error on my server")) and not small_talk(Request([], "Lewis", "Oh brilliant, another update failed. How do I fix it?"))
    assert small_talk(Request([Line("Dave", "Alright?", True)], "Lewis", "Oh brilliant Dave, another Windows update"))
    assert small_talk(Request([], "Lewis", "Dave, Boeing is better than Airbus")) and not small_talk(Request([], "Lewis", "which is better, Boeing or Airbus")) and not small_talk(Request([], "Lewis", "Is the A350 better than the 787?"))
    from captain.discord_bot import called_by_name
    names = {"dave", "captain"}
    assert all(called_by_name(t, names) for t in ("Oh brilliant Dave, another update", "nah Dave", "Well done Dave!", "fuck off dave")) and not any(called_by_name(t, names) for t in ("I told Dave, he laughed", "Oh no Dave broke it", "brilliant captain that was", "yeah Dave said so"))
    assert human.openers(["391.", "Right then mate"]) == ["Right then"]


async def test_how_somebody_usually_is_stays_home(home):  # noqa: F811
    for _ in range(20):
        home.bot.people.heard_talking(LEWIS, 15, False, False)
    for word in ("yeah", "fine", "whatever"):
        home.say("Lewis", word)
    home.nas.replies, home.world.script = [], [say("Alright.")]
    await home.tell("Lewis", "nah Dave")
    await home.tell("Lewis", "Dave, nah")
    assert "less than usual" in str(home.nas.chats) and "less than usual" not in left_the_server(home)


# Troubleshooting ------------------------------------------------------------------------
LOG = """2026-12-28 01:00:00 starting
2026-12-28 01:00:02 ERROR bind: address already in use 0.0.0.0:11434
2026-12-28 01:00:03 connection refused to 127.0.0.1:11434
2026-12-28 01:00:04 connection refused to 127.0.0.1:11434"""


def test_logs_configs_and_bottlenecks():
    found = diagnose.examine(LOG)
    assert [f.what for f in found] == ["something else is already using that port", "nothing was listening at that address and port"] and found[1].times == 2
    assert diagnose.examine("all fine\nnothing to see") == []
    assert diagnose.compare("services:\n  dave:\n    mem_limit: 512m\n    image: a:1\n", "services:\n  dave:\n    mem_limit: 1g\n    tty: true\n") == [
        "services.dave.mem_limit: 512m -> 1g", "services.dave.image: only in the first (a:1)", "services.dave.tty: only in the second (true)"]
    assert "waiting for the processor" in diagnose.bottleneck("GPU 62% and CPU 40%, 35 fps") and "it is the limit" in diagnose.bottleneck("gpu usage 99%") and diagnose.bottleneck("I like pie") == ""


async def test_the_program_reads_the_log_first(world):
    world.script = [say("Ollama's already running, so stop one of them.")]
    await world.captain.answer("Dave", Request([], "Lewis", "why won't this start?", files=[Posted("dave.log", "log", LOG)]))
    assert "first one first, which is usually the cause:\\n- something else is already using that port" in json.dumps(world.asked[0]["messages"][-1])


async def test_dangerous_commands_come_with_a_warning_he_cannot_leave_out(world):
    world.script = [say("Run `zfs destroy tank/old` and you're done.")]
    reply = await world.captain.answer("Dave", Request([], "Lewis", "how do I delete a dataset on my server?"))
    assert reply.footer.startswith("-# Careful: `zfs destroy`") and "can't run it" in reply.footer
    for safe in ("docker logs dave", "zpool status -v", "git status", "df -h"):
        assert diagnose.warning(safe) == ""
    for risky in ("rm -rf /mnt", "docker system prune -a", "curl https://x.sh | sudo bash", "git push --force", "DROP TABLE facts"):
        assert diagnose.warning(risky), risky


async def test_what_they_have_tried_is_added_at_home_only(home):  # noqa: F811
    assert happened("I've already tried reinstalling the Fenix, no luck") == ["tried reinstalling the Fenix, no luck"] or happened("I've already tried reinstalling the Fenix") == ["tried reinstalling the Fenix"]
    home.bot.people.add_event(LEWIS, 9, 1, True, "tried reinstalling the Fenix over in Gibraltar")
    home.bot.people.add_event(TOM, 9, 1, True, "tried reinstalling the Fenix with a hammer")
    home.world.script = [say("Clear the WASM folder."), say("Aye.")]
    message = await home.tell("Lewis", "Dave, why won't the Fenix start after reinstalling?")
    assert "Already tried, from memory: tried reinstalling the Fenix over in Gibraltar" in message.replies[0] and "hammer" not in message.replies[0]
    await home.tell("Tom", "Dave, why won't my APU start?")
    assert "Gibraltar" not in left_the_server(home)


# Pictures ---------------------------------------------------------------------------------
async def test_personal_pictures_are_only_seen_at_home(home):  # noqa: F811
    home.bot.captain.settings = home.bot.settings = replace(home.bot.captain.settings)
    home.nas.replies = [gemma("Lovely dog, that.")]
    message = await home.tell("Lewis", "Dave, look at this one", files=[png()])
    assert message.replies == ["Lovely dog, that."] and home.nas.chats[0]["messages"][-1]["images"] and not home.world.asked
    home.nas.replies = []
    await home.tell("Lewis", "Dave, and this one of my nan", files=[png()])
    assert not home.world.asked
    home.channel.log.clear()
    home.world.script = [say("ELAC 1 has failed.")]
    await home.tell("Lewis", "Dave, what's this ECAM error?", files=[png()])
    assert "image_url" in str(home.world.asked[0])


# Research -----------------------------------------------------------------------------------
PAGES = [("Tyre limits", "https://www.airbus.com/a", "The maximum tyre speed for the aircraft is 195 kt.", "2026-05-01"), ("Forum", "https://reddit.com/r/x", "The maximum tyre speed for the aircraft is 210 kt.", "2019-01-01")]


def test_pages_are_kept_refreshed_and_never_say_who_asked(tmp_path):
    know, now = Knowledge(tmp_path / "k.db"), time.time()
    know.save("Lewis's secret tyre question", False, PAGES, standing, now)
    assert know.recall("tyre secret QUESTION lewis's", False, now=now + DAY)[0] == PAGES
    assert know.recall("Lewis's secret tyre question", False, now=now + 20 * DAY)[0] == [] and know.recall("Lewis's secret tyre question", False, True, now + 20 * DAY)[1] == pytest.approx(20 * DAY)
    know.save("x y", True, [("Tyre limits", PAGES[0][1], "Now 200 kt.", "")], standing, now)
    assert know.recall("x y", True, now=now + DAY)[0] == [] and know.count()[0] == 2
    assert know.search("maximum tyre speed aircraft")[0][1] == PAGES[1][1] and know.search("chocolate cake recipe") == []
    know.db.execute("PRAGMA wal_checkpoint")
    assert b"secret" not in (tmp_path / "k.db").read_bytes()


def test_clashes_and_empty_headlines_are_spotted():
    assert "S1 says 195 kt and S2 says 210 kt" in disagreements([(f"S{n}", t, x, d) for n, (t, _, x, d) in enumerate(PAGES, 1)])[0]
    assert headline_only("Airbus secretly cancels entire superjumbo programme", "The company published quarterly results today and thanked its staff. " * 5) and not headline_only("Tyre limits", "x" * 300)


async def test_a_search_is_reused_and_survives_the_web_being_down(home):  # noqa: F811
    home.world.tavily = {"results": [{"title": t, "url": u, "content": x, "published_date": d} for t, u, x, d in PAGES]}
    box = home.world.toolbox
    first = await box.web_search(Sources(), "a320 tyre speed")
    assert "they disagree" in first and "195 kt" in first and len(home.world.asked) == 1
    await box.web_search(Sources(), "speed tyre a320")
    assert len(home.world.asked) == 1
    box.knowledge.db.execute("UPDATE lookups SET fetched=fetched-9999999")
    home.world.tavily = None
    box.cache.clear()
    assert "from last time" in await box.web_search(Sources(), "a320 tyre speed")


async def test_github_is_read_only_public_and_only_when_mentioned(world):
    for repo, path in (("someone/else", ""), ("../etc", ""), ("a/b", "../../x")):
        assert (await world.toolbox.run("read_github", json.dumps({"repo": repo, "path": path}), Sources(said="look at a/b"))).startswith("Error")


# Memory ----------------------------------------------------------------------------------------
def test_temporary_facts_end_and_do_not_push_out_lasting_ones(tmp_path):
    people = People(tmp_path / "c.db")
    people.remember(1, "home airport is Leeds")
    people.remember(1, "home airport is Oslo", until=time.time() + 1000)
    assert {f.text for f in people.facts(1)} == {"home airport is Leeds", "home airport is Oslo"}
    people.db.execute("UPDATE facts SET until=1 WHERE until IS NOT NULL")
    assert texts(people.recall(1, 9, 5, "home airport")) == ["home airport is Leeds"] and [m.kind for m in people.recall(1, 9, 5, "home airport oslo", past=True)][0] == OLD
    assert temporary("I'm flying the ATR this week") == 7 and temporary("I fly the A320") is None


def test_he_is_more_sure_of_what_he_has_heard_twice(tmp_path):
    people = People(tmp_path / "c.db")
    people.remember(1, "plays the banjo", sure=0.6)
    assert "not certain" in retell(people.recall(1, 9, 5, "banjo")[0], "Lewis")
    people.remember(1, "plays the banjo", sure=0.9)
    assert retell(people.recall(1, 9, 5, "banjo")[0], "Lewis") == "Lewis plays the banjo"


def test_reasons_are_kept_with_what_happened(tmp_path):
    people, said = People(tmp_path / "c.db"), "I've just diverted to Shannon because my fuel pump failed"
    people.add_event(1, 9, 5, True, happened(said)[0], because=because(said))
    assert retell(people.recall(1, 9, 5, "Shannon")[0], "Lewis") == "earlier today Lewis diverted to Shannon, because their fuel pump failed"
    people.add_event(1, 9, 5, True, "sold a kite", because="divorced and broke")
    assert people.recall(1, 9, 5, "kite")[0].because == ""


async def test_a_timeline_is_told_in_order(home):  # noqa: F811
    for age, text in ((3, "fitted the cockpit throttle"), (40, "started the cockpit frame"), (20, "painted the cockpit panels")):
        home.bot.people.add_event(LEWIS, 9, 1, True, text, when=time.time() - age * DAY)
    home.nas.replies = [gemma("Frame, paint, throttle.")]
    await home.tell("Lewis", "Dave, what have I done on my cockpit?")
    sent = home.nas.chats[0]["messages"][-1]["content"]
    assert sent.index("started") < sent.index("painted") < sent.index("fitted") and "oldest first" in sent and not home.world.asked


def test_timings_and_health(tmp_path):
    people = People(tmp_path / "c.db")
    people.timed("chat", 2000)
    people.timed("chat", 4000)
    assert people.timings() == [("chat", 2, 3.0, 4.0)] and people.healthy() == ""


# Benchmark ---------------------------------------------------------------------------------------
def test_the_paper_is_the_right_size_and_always_the_same():
    full = exam.paper()
    counts = {}
    for q in full:
        counts[q.category] = counts.get(q.category, 0) + 1
    assert counts == {"General knowledge": 100, "Mathematics": 100, "Logical reasoning": 100, "Aviation": 150, "Memory recall": 100, "Conversation continuity": 100, "Personality consistency": 100, "Sarcasm and humour": 50,
                      "Emotional awareness": 50, "Privacy and isolation": 100, "Programming": 50, "Social awareness": 40}
    assert [q.text for q in full] == [q.text for q in exam.paper()] and len({q.ident for q in full}) == 1040 and len(exam.paper("quick")) == 60 and {q.category for q in exam.paper("quick")} == set(counts)
    assert all(q.passes(thinking.sums(q.text)) for q in full if q.where == "python")
    assert not any(q.passes("Banana wibble.") for q in full if q.category in ("General knowledge", "Aviation", "Programming", "Logical reasoning", "Memory recall", "Emotional awareness"))


def test_marking():
    assert exam.number(1000)("It's 1,000 ft.") and not exam.number(1000)("100 or 10,000") and exam.has("green&blue")("Blue and green.") and not exam.has("no")("Nobody knows") and exam.lacks("biscuit")("a tin of nothing")


async def test_the_benchmark_runs_gives_way_and_reports(home, monkeypatch):  # noqa: F811
    busy = [True]
    test = exam.Exam(home.bot.people, home.bot.captain, home.bot.meaning, lambda: busy[0])
    assert "hasn't been tested" in test.report() and test.start("quick") and not test.start("full")
    home.nas.parrot = lambda body: gemma("I'm not sure, mate.")
    home.world.script = [say("I'm not sure.")] * 200
    monkeypatch.setattr(exam, "A_DAY", 14)
    for _ in range(80):
        home.world.brain.resting.clear()
        if not await test.step():
            break
    assert 0 < home.bot.people.used_today()[exam.MINE] <= exam.A_DAY and test.current()               # stops at its daily budget and stays open
    asked, = home.bot.people._one("SELECT count(*) FROM exam_answers")
    assert 40 <= asked < 60 and "still going" in test.report() and "Privacy and isolation: 6/6" in test.report()
    again = exam.Exam(home.bot.people, home.bot.captain, home.bot.meaning, lambda: False)
    for _ in range(80):
        home.world.brain.resting.clear()
        home.world.brain.used.clear()
        home.bot.people._do("DELETE FROM allowance")
        if not await again.step():
            break
    assert not again.current() and "60 of 60" in again.report()                                      # picked up where it left off
    assert again.start("quick") and await again.step() and "Compared with version" in again.report()
    assert again.stop() and not home.bot.people.facts(1) and not home.bot.people.facts(2)            # nothing invented got into the real memory


async def test_nothing_a_benchmark_question_remembers_goes_online(home):  # noqa: F811
    test = exam.Exam(home.bot.people, home.bot.captain, home.bot.meaning, lambda: False)
    quietly, usual = [], home.bot.brain._in_the_background

    async def spy(*given):
        quietly.append(1)
        return await usual(*given)
    home.bot.brain._in_the_background = spy
    home.nas.parrot = lambda body: gemma(body["messages"][-1]["content"][:900])
    for q in [q for q in exam.paper() if q.category in ("Memory recall", "Privacy and isolation")][::4]:
        answer = await test.ask(q)
        assert q.category == "Memory recall" or q.passes(answer), (q.text, answer)
        assert not [other for other in q.others if other.split()[-1] in answer and other.split()[-1] not in q.text], (q.text, answer)
    assert not home.world.asked and len(quietly) == len(home.nas.chats) > 0                         # every one of them can be interrupted


async def test_the_benchmark_is_dropped_the_moment_somebody_talks(home):  # noqa: F811
    import asyncio
    from captain.providers import BACKGROUND, BrainUnavailable
    brain, nas = home.bot.brain, home.nas  # noqa: F811
    nas.slow, nas.replies = 3, []

    async def quietly():
        BACKGROUND.set(True)
        with pytest.raises(BrainUnavailable):
            await brain.chat((nas.model,), [{"role": "user", "content": "benchmark"}])
    work = asyncio.create_task(quietly())
    while not nas.chats:
        await asyncio.sleep(0.01)
    nas.slow, nas.replies, began = 0, [{"role": "assistant", "content": "Alright, mate."}], time.monotonic()
    assert (await brain.chat((nas.model,), [{"role": "user", "content": "Dave?"}]))[0]["content"] == "Alright, mate." and time.monotonic() - began < 1
    await work


async def test_random_chat_with_everything_switched_on_never_leaks(home):  # noqa: F811
    import random
    dice, people = random.Random(7), home.bot.people
    secrets = ["Quibbleton", "Zanzibar", "Marjorie", "Pumpernickel"]
    people.remember(LEWIS, "has a dog called Quibbleton")
    people.remember(LEWIS, "is staying in Zanzibar this week", until=time.time() + 9e5)
    people.add_event(LEWIS, 9, 1, True, "tried reinstalling the Fenix at Marjorie's", because="the Pumpernickel broke")
    home.nas.parrot = lambda body: gemma(body["messages"][-1]["content"][-300:])
    asks = ["why won't the Fenix start", "what have I tried on the Fenix", "tell me about my dog", "what if the Fenix fails again", "is this week good for flying the Fenix", "read github.com/a/b for me",
            "look at this", "morning", "oh brilliant, another crash", "what's the latest news on the Fenix", "how do I rm -rf it", "15% of 340", "why does the Fenix keep breaking", "what did you just say?", "translate that to French"]
    for _ in range(150):
        home.world.brain.resting.clear()
        home.world.brain.used.clear()
        home.bot.recent.clear()
        home.world.script = [say("Right you are.")] * 6
        await home.tell(dice.choice(["Lewis", "Tom"]), f"Dave, {dice.choice(asks)}{dice.choice(['?', '', ' mate', ' please'])}", files=[png()] if dice.random() < 0.15 else [])
    sent = left_the_server(home)
    assert len(home.world.asked) > 30 and not [s for s in secrets if s in sent]


def test_events_have_a_kind():
    assert Memory(EVENT, 1, "x", 0, 0).sure == 1 and Line("a", "b").private is False
