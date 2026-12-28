"""Several people and channels at once, with a home model that takes its time. The processor can only answer one thing at a time, so what matters is that nobody is missed, nothing crosses over, and nothing extra is asked of it."""
import asyncio
import datetime as dt
import re

import pytest

from tests.conftest import say  # noqa: F401
from tests.test_discord import Channel, room  # noqa: F401
from tests.test_local import nas  # noqa: F401
from tests.test_privacy import gemma, home, left_the_server  # noqa: F401

CHAT = ("I've bought a parrot", "my tea's gone cold", "I'm painting the shed", "that film was shocking", "I've lost my keys again", "the bins went out late")


@pytest.fixture
def busy(home):  # noqa: F811
    """Answers with the words it was sent, so that an answer in the wrong place shows."""
    def parrot(body):
        last = body["messages"][-1]["content"]
        return gemma("You said " + re.search(r"Dave,? (.+?)(?:\n|$)", last)[1].replace("my", "your"))
    home.nas.parrot, home.nas.slow = parrot, 0.02
    return home


async def test_five_channels_at_once(busy):
    channels = [Channel(n) for n in range(1, 6)]
    asked = []
    for turn in range(6):                                                   # thirty messages, from three people
        for n, channel in enumerate(channels):
            message = busy.say(("Lewis", "Tom", "Adam")[(n + turn) % 3], f"Dave {CHAT[turn]} {n}")
            message.channel = channel
            channel.log.append(message)
            asked.append((message, f"{CHAT[turn]} {n}".replace("my", "your")))
    busy.bot.settings.__dict__["per_user_per_minute"] = 60
    real = busy.nas.parrot

    def one_at_a_time(body):
        assert busy.bot.brain.local_lock.locked()
        return real(body)
    busy.nas.parrot = one_at_a_time
    for batch in range(0, len(asked), 5):
        await asyncio.gather(*(busy.bot.on_message(m) for m, _ in asked[batch:batch + 5]))
    assert [m.replies for m, _ in asked] == [[f"You said {text}"] for _, text in asked]      # each answered once, where it was asked, with its own answer
    assert len(busy.nas.chats) == 30 and not busy.world.asked                                                  # one go at the model each, and nothing sent online


async def test_what_one_channel_says_stays_out_of_the_others(busy):
    private, other = Channel(2), Channel(3)
    private.private = True
    secret, open_ = busy.say("Lewis", "Dave I'm planning a surprise party for Tom"), busy.say("Tom", "Dave what's everyone up to")
    for message, channel in ((secret, private), (open_, other)):
        message.channel = channel
        channel.log.append(message)
    await asyncio.gather(busy.bot.on_message(secret), busy.bot.on_message(open_))
    toms = next(c for c in busy.nas.chats if "what's everyone up to" in c["messages"][-1]["content"])
    assert "surprise" not in str(toms) and "surprise" not in left_the_server(busy) and secret.replies and open_.replies


async def test_a_queue_is_kept_short_and_nobody_is_left_wondering(busy):
    busy.bot.settings.__dict__["per_user_per_minute"] = 60
    busy.nas.slow = 0.05
    messages = [busy.say("Lewis", f"Dave {text}") for text in CHAT * 2]
    nods = []
    for message in messages:
        async def react(emoji, who=message):
            nods.append(who)
        message.add_reaction = react
    await asyncio.gather(*(busy.bot.on_message(m) for m in messages))
    assert all(bool(m.replies) != (m in nods) for m in messages) and 1 <= len(nods) < len(messages)            # an answer or an egg timer, never neither and never both


async def test_somebody_talking_comes_before_the_diary(busy):
    from tests.test_memory import LEWIS, TOM
    busy.nas.slow = 0.3
    from captain.keeper import Said
    said = [Said(1, LEWIS, "Lewis", "I came second in the quiz last night with Tom, it was brilliant"), Said(2, 0, "Dave", "Get in."), Said(3, TOM, "Tom", "I got the last question wrong and lost us the whole thing")]
    diary = asyncio.create_task(busy.bot.keeper.remember(1, 9, True, said))
    await asyncio.sleep(0.1)
    began = asyncio.get_running_loop().time()
    message = await busy.tell("Lewis", "Dave I've bought a parrot")
    waited = asyncio.get_running_loop().time() - began
    assert message.replies == ["You said I've bought a parrot"] and waited < 0.55                             # the diary stopped at once, or it'd have been 0.5 on top
    with pytest.raises(Exception, match="somebody wanted an answer"):
        await diary


async def test_he_says_what_he_costs(busy, tmp_path):
    from captain.discord_bot import machine_report, routing_report, spread
    (tmp_path / "self").mkdir()
    (tmp_path / "self" / "status").write_text("Name:\tpython\nVmHWM:\t  245000 kB\nVmRSS:\t  238000 kB\n")
    (tmp_path / "meminfo").write_text("MemTotal:       12000000 kB\nMemFree:          300000 kB\nMemAvailable:    4100000 kB\n")
    (tmp_path / "loadavg").write_text("1.52 1.10 0.90 2/900 1234\n")
    busy.bot.residence = busy.nas.home
    busy.nas.home.size = 4.3e9
    mine, server = machine_report(busy.bot, tmp_path)
    assert "238.0 MB of memory now, 245.0 MB at most" in mine and "4.1 GB of 12.0 GB memory free, load 1.52" in server and "Gemma takes 4.3 GB" in server
    assert machine_report(busy.bot, tmp_path / "nowhere") == []                                                  # not Linux, so nothing to say and no fuss
    assert spread([9, 8, 10, 7, 11, 9, 8, 10, 9, 60]) == "9 s as a rule, 60 s or less nine times in ten, and 60 s at worst (10)"
    await busy.tell("Lewis", "Dave I've bought a parrot")
    assert "Gemma: 0 s as a rule" in routing_report(busy.bot) and "parrot" not in routing_report(busy.bot)


async def test_two_messages_at_once_in_one_channel_are_taken_in_turn(busy, monkeypatch):
    here, log, real = set(), [], busy.bot._reply_to

    async def watched(message, **how):
        log.append((message.content, len(here)))
        here.add(message.id)
        await real(message, **how)
        here.discard(message.id)
    monkeypatch.setattr(busy.bot, "_reply_to", watched)
    await asyncio.gather(*(busy.bot.on_message(busy.say("Lewis", f"Dave {text}")) for text in CHAT[:3]))
    assert log == [(f"Dave {text}", 0) for text in CHAT[:3]]                     # in the order they came, with nobody else's half done


async def test_he_only_has_to_read_who_he_is_once(busy, monkeypatch):
    """Ollama keeps the start of the last thing it read. Real: with the time in it, some 350 to 500 tokens were read again whenever the minute had changed, which was nearly always."""
    from captain import captain as brain, human
    starts = []
    for hour, text in ((9, "Dave I've bought a parrot"), (14, "Dave it's Tuesday tomorrow"), (23, "Dave my tea's gone cold")):
        now = dt.datetime(2026, 12, 28, hour, hour, tzinfo=dt.timezone.utc)
        monkeypatch.setattr(brain.dt, "datetime", type("Fixed", (dt.datetime,), {"now": classmethod(lambda cls, tz=None, at=now: at.astimezone(tz) if tz else at)}))
        await busy.tell("Lewis", text)
        starts.append(busy.nas.chats[-1]["messages"][:len(busy.bot.captain.opening("Dave"))])
    assert starts[0] == starts[1] == starts[2] and "2026" not in str(starts[0])
    assert "2026" in busy.nas.chats[1]["messages"][-1]["content"] and "2026" not in busy.nas.chats[2]["messages"][-1]["content"]            # told the date when it matters, and not when it doesn't
    assert human.today("what day is it", dt.datetime(2026, 12, 28, 17, 5, tzinfo=dt.timezone.utc)) == "It's Monday 28 December 2026, 17:05 in the UK" and human.today("I've bought a parrot") == ""
