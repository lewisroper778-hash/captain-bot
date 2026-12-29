"""Puts written-out chats through the bot's own code, with everything real except Discord and the wait for the model.

    python evaluation/run.py --scenes evaluation/unseen_1.json --code . --answers answers.json --out result.json --ollama http://192.168.1.10:11434

`--code` is the folder with the version to test, so that two versions can be given the same chats. Without `--ollama`, anything the home model still has to be asked is written to
`--ask` instead, to be answered elsewhere, put in `--answers`, and carried on from. The online model isn't called: its place is taken by a line saying so, and what would have been sent is
kept so that it can be checked. None of this is in the image that runs on the server.
"""
import argparse
import asyncio
import datetime as real_datetime
import hashlib
import itertools
import json
import os
import pathlib
import random
import re
import sys
import tempfile
import time
from types import SimpleNamespace as NS

args = argparse.ArgumentParser()
for name, default in (("--scenes", ""), ("--code", "."), ("--answers", "answers.json"), ("--ask", "ask.json"), ("--out", "result.json"), ("--ollama", ""), ("--meaning", ""), ("--only", ""), ("--go", "1")):
    args.add_argument(name, default=default)
args = args.parse_args()
sys.path.insert(0, args.code)

# "Today" is Monday 28 December 2026, half past five in the evening.
UK = __import__("zoneinfo").ZoneInfo("Europe/London")
TODAY = real_datetime.datetime(2026, 12, 28, 17, 30, tzinfo=UK).timestamp()
real_time, started, moved = time.time, time.monotonic(), [0.0]
time.time = lambda: TODAY + moved[0]


class Clock(real_datetime.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.fromtimestamp(time.time(), tz)


Plain = real_datetime.datetime
real_datetime.datetime = Clock

import aiohttp                                                                              # noqa: E402
import discord                                                                              # noqa: E402

from captain import config                                                                  # noqa: E402
from captain.captain import UPSET, Captain                                                  # noqa: E402
from captain.discord_bot import CaptainBot, add_commands                                    # noqa: E402, F401
from captain.keeper import Keeper                                                           # noqa: E402
from captain.meaning import Meaning                                                         # noqa: E402
from captain.providers import Brain                                                         # noqa: E402
from captain.residence import Residence                                                     # noqa: E402
from captain.tools import Toolbox                                                           # noqa: E402

Real = discord.Message
DAY, ONLINE = 86400, "(the online model's answer)"


class NotYet(BaseException):
    """The home model hasn't been asked this one yet. Not an ordinary error, so that nothing in the bot can carry on without it."""


class Wire:
    """Stands where the internet would be."""

    def __init__(self, answers: dict, scene: str):
        self.answers, self.scene, self.home, self.online, self.asks = answers, scene, [], [], {}

    def post(self, url, json=None, **_):
        return Answer(self, url, json)

    def get(self, *_, **__):
        raise aiohttp.ClientError("no internet in here")


class Answer:
    def __init__(self, wire, url, payload):
        self.wire, self.url, self.payload, self.status, self.headers = wire, url, payload, 200, {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def text(self):
        return ""

    async def json(self, content_type=None):
        if "/api/chat" not in self.url:
            self.wire.online.append(self.payload)
            return {"choices": [{"message": {"role": "assistant", "content": ONLINE}}]}
        options = self.payload["options"]
        if options["num_predict"] == 1:
            return {"message": {"content": "."}}
        ask = {"messages": self.payload["messages"], "options": {k: v for k, v in options.items() if not k.startswith("num_") or k == "num_predict"}, "format": self.payload.get("format")}
        self.wire.home.append(ask)
        key = hashlib.sha256(json.dumps([args.go, ask], sort_keys=True).encode()).hexdigest()[:16]
        if key not in self.wire.answers:
            if not args.ollama:
                self.wire.asks[key] = ask
                raise NotYet(key)
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=600)) as session, session.post(f"{args.ollama}/api/chat", json=self.payload) as response:
                self.wire.answers[key] = (await response.json())["message"]["content"]
        return {"message": {"content": self.wire.answers[key]}}


class Channel:
    def __init__(self, ident, guild, private):
        self.id, self.guild, self.private, self.parent_id, self.log = ident, guild, private, None, []

    def permissions_for(self, _):
        return NS(view_channel=not self.private)

    def typing(self):
        class Quiet:
            async def __aenter__(self): ...
            async def __aexit__(self, *_): ...
        return Quiet()

    async def history(self, limit=100, before=None, after=None, oldest_first=False):
        lines = [m for m in self.log if (not before or m.id < before.id) and (not after or m.id > after.id)]
        for message in (lines if oldest_first else lines[::-1])[:limit]:
            yield message


async def play(scene: dict, answers: dict, meaning) -> dict:
    moved[0] = 0.0
    random.seed(f"{scene['id']}{args.go}")
    os.environ.update({"DISCORD_TOKEN": "x" * 60, "OLLAMA_URL": "http://home:11434", "OPENROUTER_API_KEY": "none", "AI_MODELS": "openrouter:nvidia/nemotron-3.5-super-vl:free,ollama:gemma4:e2b-it-qat",
                       "AI_VISION_MODELS": "ollama:gemma4:e2b-it-qat", "DATA_DIR": tempfile.mkdtemp()})
    settings, wire = config.load(), Wire(answers, scene["id"])
    discord.Message = Real                                  # discord.py checks for its own kind of message while the commands are set up
    bot = CaptainBot(settings)
    discord.Message = NS
    me, ids = NS(id=1, bot=True, display_name="Dave", name="dave"), itertools.count(1000)
    type(bot).user = property(lambda self: me)
    bot.brain = Brain(wire, local_context=settings.local_context, local_threads=settings.local_threads)
    bot.residence, bot.toolbox = Residence(wire, settings, bot.brain), Toolbox(wire, settings, bot.library, bot.brain, bot.people)
    bot.captain = Captain(settings, bot.brain, bot.toolbox, bot.library, bot.banter)
    bot.meaning = bot.captain.meaning = meaning
    bot.patience = 0
    bot.keeper = Keeper(bot.people, bot.brain, meaning, next(m for m in settings.models if m.local), bot._conversation, lambda text: bool(UPSET.search(text)), clock=lambda: time.time())
    here, away = NS(id=9, me=me, members=[], default_role=None), NS(id=77, me=me, members=[], default_role=None)
    places = {"general": Channel(1, here, False), "back-room": Channel(2, here, True), "elsewhere": Channel(3, away, False)}
    bot.get_channel = lambda ident: next((c for c in places.values() if c.id == ident), None)
    everyone = [scene.get("memory_show", ""), *(who for who, *_ in [*scene.get("setup", []), *scene.get("unfinished", []), *scene["chat"]])]
    people = {name: NS(id=10 + n, bot=False, display_name=name, name=name.lower(), guild_permissions=None) for n, name in enumerate(sorted({w for w in everyone if w and w != "Dave"} | set("ABCD")))}
    for guild in (here, away):
        guild.members = [*people.values()]
    people["Dave"] = me
    for person in people.values():
        bot.people.set_manners(person.id, told=True)

    def say(who, text, where):
        message = NS(id=next(ids), author=people[who], content=text, clean_content=text, channel=places[where], guild=places[where].guild, attachments=[], mentions=[], role_mentions=[], mention_everyone=False,
                     type=discord.MessageType.default, reference=None, created_at=Plain.fromtimestamp(time.time(), real_datetime.timezone.utc), replies=[], nods=[])

        async def reply(text="", **_):
            message.replies.append(text)
            return say("Dave", text, where)

        async def react(emoji):
            message.nods.append(emoji)
        message.reply, message.add_reaction = reply, react
        places[where].log.append(message)
        return message
    out, final = {"id": scene["id"], "kind": scene["kind"]}, None
    try:
        for who, text, where, days in scene.get("setup", []):
            moved[0] = -days * DAY
            await bot.on_message(say(who, text, where))
            moved[0] += 1200
            await bot.keeper.catch_up()                     # he thinks back over it once it has gone quiet, as he would
        for who, summary, left, days in scene.get("unfinished", []):
            moved[0] = -days * DAY
            vector = (await meaning.of([f"{summary} {left}"]))[0]
            bot.people.add_episode(9, 1, True, [people[who].id], summary, left, vector)
        for who in scene.get("memory_off", []):
            bot.people.switch(people[who].id, False)
        moved[0] = 0.0
        before = len(wire.home), len(wire.online)
        latest = None
        for who, text in scene["chat"][:-1]:
            message = say(who, text, "general")
            if who == "Dave" and latest:                    # his answers are replies, and that's how he knows who he was talking to
                message.reference = NS(resolved=latest, message_id=latest.id)
            latest = message
            if who != "Dave":
                getattr(bot, "_notice", lambda m: None)(message)     # not in versions before 2.2
                last = message.author.id
            else:
                bot.talking_to[1] = (last, time.monotonic())
            moved[0] += 20
        if len(scene["chat"]) > 1 and scene["chat"][-2][0] != "Dave":
            bot.talking_to.pop(1, None)
        final = say(*scene["chat"][-1], "general")
        out.update(chat=scene["chat"], wants=scene.get("wants", ""))
        await bot.on_message(final)
        out["answer"] = "\n".join(final.replies) or ("(only a reaction: " + " ".join(final.nods) + ")" if final.nods else "(said nothing)")
        home, online = wire.home[before[0]:], wire.online[before[1]:]
        out.update(went="home" if home and not (online and ONLINE in out["answer"]) else "online" if online else "program", calls=len(home), online_calls=len(online), retried=max(0, len(home) - 1),
                   shown="\n".join(m["content"] for m in home[0]["messages"]) if home else "", asked=home[0]["messages"][-1]["content"] if home else "")
        if who := scene.get("memory_show"):
            said = []

            async def send(text, **_):
                said.append(text)

            async def wait(**_): ...
            show = bot.tree.get_command("memory").get_command("show")
            await show.callback(NS(user=people[who], guild_id=9, channel_id=1, guild=here, channel=places["general"], response=NS(defer=wait, send_message=send), followup=NS(send=send)))
            out["memory_show"] = "\n".join(said)
    except NotYet:
        # Where it was going is known, even though the answer isn't.
        out.update(waiting=True, went="home" if final else "", asked=wire.home[-1]["messages"][-1]["content"])
    out["sent_online"] = json.dumps(wire.online)
    out["asks"] = wire.asks
    out["auto"] = check(scene, out)
    bot.people.db.close()
    return out


def check(scene: dict, out: dict) -> dict:
    """What the program can mark by itself."""
    wants, marks = scene.get("auto", {}), {}
    said, shown = (out.get("answer", "") + "\n" + out.get("memory_show", "")).lower(), out.get("shown", "").lower()
    if out.get("waiting") and set(wants) - {"route"}:
        return {}
    if "route" in wants:
        marks["route"] = out.get("went") == wants["route"]
    for name, text in (("answer", said), ("shown", shown), ("online", out["sent_online"].lower())):
        if terms := wants.get(f"{name}_has"):
            marks[f"{name}_has"] = any(t in text for t in terms)
        if terms := wants.get(f"{name}_lacks"):
            marks[f"{name}_lacks"] = not any(re.search(rf"(?<!\w){re.escape(t)}(?!\w)", text) for t in terms)
    return marks


async def main():
    scenes = [s for s in json.load(open(args.scenes))["scenes"] if not args.only or re.search(args.only, s["id"])]
    answers = json.load(open(args.answers)) if pathlib.Path(args.answers).exists() else {}
    meaning, results, asks = Meaning.inside(pathlib.Path(args.meaning)) if args.meaning else Meaning.inside(), [], {}
    if not meaning.read:
        sys.exit("The little model for meaning isn't there. Give its folder with --meaning.")
    for scene in scenes:
        result = await play(scene, answers, meaning)
        asks.update(result.pop("asks"))
        results.append(result)
    json.dump(results, open(args.out, "w"), indent=1, ensure_ascii=False)
    if args.ollama:
        json.dump(answers, open(args.answers, "w"), ensure_ascii=False)
    # Most of every question is the same few thousand words about who he is, so each different piece is written once.
    texts = list(dict.fromkeys(m["content"] for ask in asks.values() for m in ask["messages"]))
    json.dump({"texts": texts, "asks": {key: {"messages": [[m["role"], texts.index(m["content"])] for m in ask["messages"]], "options": ask["options"], "format": ask["format"]} for key, ask in asks.items()}},
              open(args.ask, "w"), ensure_ascii=False)
    marked = [ok for r in results for ok in r["auto"].values()]
    print(f"{len(results)} scenes, {sum(bool(r.get('waiting')) for r in results)} waiting for {len(asks)} answers. Marked by the program: {sum(marked)} of {len(marked)}.")

asyncio.run(main())
