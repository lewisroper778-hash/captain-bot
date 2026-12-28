"""Plays written-out chats, with their timings, to the bot's own code, and checks who he answers. No model is asked anything: his answers are written out too.

    python evaluation/listen.py --scenes evaluation/unseen_6.json --code . --meaning FOLDER

`--code` can point at any version from 2.1.0 on, so two can be compared."""
import argparse
import asyncio
import datetime as dt
import itertools
import json
import logging
import os
import pathlib
import sys
import tempfile
import time
from types import SimpleNamespace as NS

args = argparse.ArgumentParser()
for name, default in (("--scenes", "evaluation/practice_listen.json"), ("--code", "."), ("--meaning", ""), ("--out", ""), ("--only", "")):
    args.add_argument(name, default=default)
args.add_argument("--all", action="store_true", help="show every line, not just the wrong ones")
args = args.parse_args()
sys.path.insert(0, args.code)
logging.disable(logging.CRITICAL)

import discord                                                                  # noqa: E402

from captain import config, discord_bot                                         # noqa: E402
from captain.captain import Captain, Reply, Trace                               # noqa: E402
from captain.keeper import Keeper                                               # noqa: E402
from captain.meaning import Meaning                                             # noqa: E402

Real, clock, START = discord.Message, [1000.0], dt.datetime(2026, 12, 28, 17, 30, tzinfo=dt.timezone.utc)
discord_bot.time = NS(monotonic=lambda: clock[0], time=lambda: START.timestamp() + clock[0], strftime=time.strftime)
LEVELS = {"only when called": "called", "normal": "normal", "join in": "join", "his channel": "home"}


class Channel:
    def __init__(self, ident, guild):
        self.id, self.guild, self.parent_id, self.log = ident, guild, None, []

    def permissions_for(self, _):
        return NS(view_channel=True)

    def typing(self):
        class Quiet:
            async def __aenter__(self): ...
            async def __aexit__(self, *_): ...
        return Quiet()

    async def history(self, limit=100, before=None, after=None, oldest_first=False):
        for message in [m for m in self.log if not before or m.id < before.id][::-1][:limit]:
            yield message


async def play(scene, meaning) -> list[dict]:
    clock[0] += 100_000
    os.environ.update({"DISCORD_TOKEN": "x" * 60, "OLLAMA_URL": "http://home:11434", "AI_MODELS": "ollama:gemma4:e2b-it-qat", "AI_VISION_MODELS": "ollama:gemma4:e2b-it-qat", "DATA_DIR": tempfile.mkdtemp()})
    settings = config.load()
    level = LEVELS[scene.get("level", "normal")]
    if level == "home":
        object.__setattr__(settings, "channel_ids", frozenset({1}))
    discord.Message = Real
    bot = discord_bot.CaptainBot(settings)
    discord.Message = NS
    me, ids, gate = NS(id=1, bot=True, display_name="Dave", name="dave"), itertools.count(1000), {}
    type(bot).user = property(lambda self: me)
    bot.brain = NS(rest_left=lambda m: 0, used={}, local_lock=asyncio.Lock())
    bot.captain = Captain(settings, bot.brain, None, bot.library, bot.banter)
    bot.meaning = bot.captain.meaning = meaning
    bot.patience = 0
    bot.keeper = Keeper(bot.people, bot.brain, meaning, next(m for m in settings.models if m.local), bot._conversation, lambda text: False)
    if hasattr(bot, "attention"):
        bot.attention.clock = lambda: clock[0]
        bot.people.set_channel(1, 9, level, "normal", 5) if level != "normal" else None
    guild = None if scene.get("place") == "dm" else NS(id=9, me=me, members=[], default_role=None)
    channel, says = Channel(1, guild), {}
    people = {"Robot": NS(id=99, bot=True, display_name="Robot", name="robot"), "Dave": me}
    for n, name in enumerate(sorted({line["who"] for line in scene["lines"]} - {"Robot"})):
        people[name] = NS(id=10 + n, bot=False, display_name=name, name=name.lower(), guild_permissions=None)
        bot.people.set_manners(10 + n, told=True)

    def say(who, text, reply_to=None):
        message = NS(id=next(ids), author=people[who], content=text, clean_content=text, channel=channel, guild=guild, attachments=[], mentions=[], role_mentions=[], mention_everyone=False, webhook_id=None,
                     type=discord.MessageType.default, created_at=START + dt.timedelta(seconds=clock[0]), replies=[], nods=[], reference=reply_to and NS(resolved=reply_to, message_id=reply_to.id))

        async def reply(text="", **_):
            message.replies.append(say("Dave", text, message))
            return message.replies[-1]

        async def react(emoji):
            message.nods.append(emoji)
        message.reply, message.add_reaction = reply, react
        channel.log.append(message)
        return message

    async def answer(name, request):
        said, wait = says.get(request.text_id, ("Fair enough.", None))
        if wait:
            await wait.wait()
        return Reply(said, trace=Trace("home", "test"))
    gather = bot._gather

    async def gathered(message):
        request = await gather(message)
        request.text_id = message.id
        return request
    bot._gather, bot.captain.answer = gathered, answer
    results, sent, running, until = [], [], [], 0.0

    async def let(seconds):
        """Time passes, and he looks at anything left hanging."""
        end = clock[0] + seconds
        while clock[0] < end:
            clock[0] = min(end, clock[0] + 5)
            if hasattr(bot, "_tend"):
                await bot._tend()
    for line in scene["lines"]:
        if running and clock[0] + line["after"] >= until:
            clock[0] = max(clock[0], until)
            gate["now"].set()
            await asyncio.gather(*running)
            running.clear()
        await let(line["after"])
        quiet_until_now = [bool(m.replies) for m in sent]
        for row, message, was in zip(results, sent, quiet_until_now):
            row["later"] = was and not row["spoke"]
        message = say(line["who"], line["text"], channel.log[[m.id for m in channel.log].index(sent[line["reply_to"]].id) + 1] if line.get("reply_to") == 0 and sent[0].replies else sent[line["reply_to"]] if "reply_to" in line else None)
        if "says" in line:
            if line.get("takes"):
                gate["now"], until = asyncio.Event(), clock[0] + line["takes"]
            says[message.id] = (line["says"], gate["now"] if line.get("takes") else None)
        bot.recent.clear()
        sent.append(message)
        if line.get("takes") or running:
            running.append(asyncio.create_task(bot.on_message(message)))
            for _ in range(60):
                await asyncio.sleep(0.002)
        else:
            await bot.on_message(message)
        decision = bot.attention.why(message.id) if hasattr(bot, "attention") else None
        results.append({"line": line, "spoke": bool(message.replies), "later": False, "message": message, "why": f"{decision.why} [{'; '.join(decision.signs)}] {decision.score:.2f}" if decision else ""})
    if running:
        gate["now"].set()
        await asyncio.gather(*running)
    await let(120)
    out = []
    for row in results:
        spoke, was_running = bool(row["message"].replies), row["line"].get("takes") or False
        did = "speak" if spoke and (row["spoke"] or was_running or row["message"].id in {m.id for m in sent if m.replies} and not hasattr(bot, "_tend")) else "speak later" if spoke else "quiet"
        if did == "speak later" and any(l.get("takes") for l in scene["lines"]):
            did = "speak"                                          # it was only waiting its turn
        out.append({"scene": scene["id"], "who": row["line"]["who"], "text": row["line"]["text"], "want": row["line"].get("want"), "did": did, "why": row["why"]})
    bot.people.db.close()
    return out


async def main():
    scenes = [s for s in json.load(open(args.scenes))["scenes"] if args.only in s["id"]]
    meaning = Meaning.inside(pathlib.Path(args.meaning)) if args.meaning else Meaning.inside()
    rows = [row for scene in scenes for row in await play(scene, meaning)]
    for kind in ("speak", "quiet", "speak later"):
        marked = [r for r in rows if r["want"] == kind]
        if marked:
            print(f"should {kind}: {sum(r['did'] == kind for r in marked)} of {len(marked)}")
    marked = [r for r in rows if r["want"]]
    print(f"all: {sum(r['did'] == r['want'] for r in marked)} of {len(marked)}")
    for r in rows:
        if args.all or r["want"] and r["did"] != r["want"]:
            print(f"  {'ok ' if r['did'] == r['want'] or not r['want'] else 'BAD'} {r['scene']:8} {r['who']}: {r['text'][:70]!r} wanted {r['want']}, did {r['did']}. {r['why']}")
    if args.out:
        json.dump(rows, open(args.out, "w"), indent=1, ensure_ascii=False)

asyncio.run(main())
