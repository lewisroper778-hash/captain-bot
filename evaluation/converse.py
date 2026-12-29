"""Puts the same questions, or whole conversations, to the home model alone, to the home model with only his personality, and to the whole of him.

    python evaluation/converse.py --scenes evaluation/unseen_9.json --as raw --ollama http://127.0.0.1:11434 --out result.json

`--as` is raw (no instructions at all), persona (who he is and how he talks, and nothing else) or dave (the bot's own code, from the folder in `--code`). `--model` tries a different home model.
In a conversation he answers every line for himself, so what he says early on is there for the rest of it. In anything else only the last line is answered. The online model isn't reachable from
here: where the bot would have used it, its place is taken by a line saying so, unless `--online` gives a home model to stand in for it.
"""
import argparse
import asyncio
import datetime as real_datetime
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
for name, default in (("--scenes", ""), ("--code", "."), ("--as", "dave"), ("--out", "result.json"), ("--ollama", "http://127.0.0.1:11434"), ("--meaning", ""), ("--only", ""), ("--model", "gemma4:e2b-it-qat"), ("--online", ""), ("--go", "1")):
    args.add_argument(name, default=default, dest=name.strip("-").replace("as", "how") if name == "--as" else None)
args = args.parse_args()
sys.path.insert(0, args.code)
UK = __import__("zoneinfo").ZoneInfo("Europe/London")
TODAY = real_datetime.datetime(2026, 12, 28, 17, 30, tzinfo=UK).timestamp()
real_time, real_clock, moved, waited = time.time, time.monotonic, [0.0], [0.0]
time.time = lambda: TODAY + moved[0]
time.monotonic = lambda: real_clock() + moved[0]


class Clock(real_datetime.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.fromtimestamp(time.time(), tz)


Plain = real_datetime.datetime
real_datetime.datetime = Clock
import aiohttp                                                                              # noqa: E402
ONLINE = "(the online model's answer)"


async def ollama(payload: dict) -> dict:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=900)) as session, session.post(f"{args.ollama}/api/chat", json=payload) as response:
        return await response.json()


async def alone(scene: dict, persona: str, how: dict = {}) -> list[dict]:
    """The model by itself, or with only who he is."""
    messages, out = [{"role": "system", "content": persona}] if persona else [], []
    lines = scene["lines"]
    several = len({line[0] for line in lines if line[0] != "Dave"}) > 1
    for n, (who, text, *more) in enumerate(lines):
        if who == "Dave":
            messages.append({"role": "assistant", "content": text})
            continue
        messages.append({"role": "user", "content": (f"{who}: {text}" if several else text) + (f"\n[{how['after']}]" if how.get("after") else "")})
        if scene.get("kind") != "conversation" and n < len(lines) - 1:
            continue
        started = real_clock()
        got = await ollama({"model": args.model, "messages": messages, "stream": False, "think": how.get("think", False), "options": {"num_ctx": 8192, "num_predict": 1200 if how.get("think") else 400, "temperature": how.get("temperature", 0.7), "seed": int(args.go)}})
        said, wrote, plain = got["message"]["content"].strip(), got.get("eval_count", 0), ""
        if how.get("then"):
            plain = said
            again = await ollama({"model": args.model, "messages": [{"role": "system", "content": how["then"]}, {"role": "user", "content": f"{who} said: {text}\nThe answer: {said}"}], "stream": False, "think": False, "options": {"num_ctx": 8192, "num_predict": 200, "temperature": 0.5, "seed": int(args.go)}})
            said, wrote = again["message"]["content"].strip(), wrote + again.get("eval_count", 0)
        messages.append({"role": "assistant", "content": said})
        out.append({"n": n, "who": who, "text": text, "wants": more[0] if more else scene.get("wants", ""), "answer": said, "seconds": round(real_clock() - started, 1), "read": got.get("prompt_eval_count", 0), "wrote": wrote, "plain": plain, "went": "home", "calls": 1})
    return out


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
        lines = [m for m in self.log if (not before or m.id < before.id) and (not after or m.id > after.id)]
        for message in (lines if oldest_first else lines[::-1])[:limit]:
            yield message


class Wire:
    """Stands where the internet would be. Only the home model is real."""

    def __init__(self):
        self.home, self.online = [], []

    def post(self, url, json=None, **_):
        return Answer(self, url, json)

    def get(self, url, **how):
        if "wiktionary.org" in str(url) or "wikipedia.org" in str(url):                       # free, with no key, and the same for whichever version is being tried
            return Page(url, how)
        raise aiohttp.ClientError("no internet in here")


class Page:
    def __init__(self, url, how):
        self.url, self.how = url, how

    async def __aenter__(self):
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            for wait in (0, 3, 10, 30):                                                        # this runs from a shared address, which gets turned away when it's busy
                await asyncio.sleep(wait)
                async with session.get(self.url, params=self.how.get("params"), headers=self.how.get("headers")) as response:
                    self.status, self.headers, self.body = response.status, response.headers, await response.read()
                if self.status != 429:
                    break
        return self

    async def __aexit__(self, *_):
        return False

    async def json(self, content_type=None):
        return json.loads(self.body)

    async def text(self):
        return self.body.decode("utf-8", "replace")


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
            if args.online and args.online != "none":
                got = await ollama({"model": args.online, "messages": [{"role": m["role"] if m["role"] != "tool" else "user", "content": m["content"] if isinstance(m["content"], str) else m["content"][0].get("text", "")} for m in self.payload["messages"] if m.get("content")],
                                    "stream": False, "think": False, "options": {"num_ctx": 8192, "num_predict": 500, "temperature": 0.3}})
                return {"choices": [{"message": {"role": "assistant", "content": got["message"]["content"]}}]}
            return {"choices": [{"message": {"role": "assistant", "content": ONLINE}}]}
        if self.payload["options"]["num_predict"] == 1:
            return {"message": {"content": "."}}
        got = await ollama({**self.payload, "model": args.model, "stream": False})
        self.wire.home.append({"saw": any(m.get("images") for m in self.payload["messages"]), "told": self.payload["messages"][-1]["content"], "read": got.get("prompt_eval_count", 0), "wrote": got.get("eval_count", 0), "said": got["message"]["content"]})
        return got


def scene_picture(n: int) -> bytes:
    """An invented airport, a bit dark and a bit soft, and a different size each time so that it's clear which one he used."""
    import io
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    w, h = 640 + 32 * n, 360 + 18 * n
    image = Image.linear_gradient("L").resize((w, h)).point(lambda v: 60 + v // 3).convert("RGB")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, h * 0.72, w, h), fill=(62, 66, 60))
    draw.polygon([(w * 0.15, h * 0.55), (w * 0.8, h * 0.5), (w * 0.88, h * 0.55), (w * 0.8, h * 0.6), (w * 0.15, h * 0.62), (w * 0.11, h * 0.585)], fill=(170, 172, 178))
    draw.polygon([(w * 0.72, h * 0.51), (w * 0.8, h * 0.33), (w * 0.835, h * 0.33), (w * 0.81, h * 0.51)], fill=(20, 50, 120))
    draw.polygon([(w * 0.42, h * 0.58), (w * 0.57, h * 0.7), (w * 0.6, h * 0.7), (w * 0.5, h * 0.58)], fill=(130, 134, 140))
    for i in range(24):
        draw.rectangle((w * (0.2 + i * 0.021), h * 0.545, w * (0.208 + i * 0.021), h * 0.56), fill=(30, 36, 44))
    draw.text((w * 0.3, h * 0.565), "NORTHWIND", fill=(20, 50, 120), font=ImageFont.load_default(max(10, h // 24)))
    out = io.BytesIO()
    image.filter(ImageFilter.GaussianBlur(1)).save(out, "JPEG", quality=70)
    return out.getvalue()


def attached(data: bytes, name: str):
    async def read():
        return data
    return NS(id=abs(hash(name)) % 10**9, filename=name, content_type="image/jpeg", size=len(data), read=read)


async def whole(scene: dict, meaning) -> list[dict]:
    """The bot's own code, from the message arriving to the reply."""
    import discord
    from captain import config
    from captain.captain import UPSET, Captain
    from captain.discord_bot import CaptainBot
    from captain.keeper import Keeper
    from captain.providers import Brain
    from captain.residence import Residence
    from captain.tools import Toolbox
    moved[0], wire, out = 0.0, Wire(), []
    random.seed(f"{scene['id']}{args.go}")
    os.environ.update({"DISCORD_TOKEN": "x" * 60, "OLLAMA_URL": "http://home:11434", "OPENROUTER_API_KEY": "none", "AI_MODELS": ("" if args.online == "none" else "openrouter:nvidia/nemotron-3.5-super-vl:free,") + "ollama:gemma4:e2b-it-qat",
                       "AI_VISION_MODELS": "ollama:gemma4:e2b-it-qat", "DATA_DIR": tempfile.mkdtemp()})
    settings = config.load()
    discord.Message = REAL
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
    guild = NS(id=9, me=me, members=[], default_role=None)
    channel = Channel(1, guild)
    bot.get_channel = lambda ident: channel if ident == 1 else None
    people = {name: NS(id=10 + n, bot=False, display_name=name, name=name.lower(), guild_permissions=None) for n, name in enumerate(sorted({line[0] for line in scene["lines"]} - {"Dave"}))}
    guild.members = [*people.values()]
    for person in people.values():
        bot.people.set_manners(person.id, told=True)
    people["Dave"] = me

    def say(who, text, to=None, pictures=()):
        message = NS(id=next(ids), author=people[who], content=text, clean_content=text, channel=channel, guild=guild, attachments=list(pictures), mentions=[], role_mentions=[], mention_everyone=False, type=discord.MessageType.default,
                     reference=NS(resolved=to, message_id=to.id) if to else None, created_at=Plain.fromtimestamp(time.time(), real_datetime.timezone.utc), replies=[], nods=[], posted=[])

        async def reply(text="", **how):
            message.replies.append(text)
            given = []
            for file in how.get("files") or []:
                from PIL import Image
                file.fp.seek(0)
                data = file.fp.read()
                message.posted.append(f"{file.filename} {'x'.join(map(str, Image.open(__import__('io').BytesIO(data)).size))}")
                given.append(attached(data, file.filename))
            return say("Dave", text, message, given)

        async def react(emoji):
            message.nods.append(emoji)
        message.reply, message.add_reaction = reply, react
        channel.log.append(message)
        return message
    lines, latest = scene["lines"], None
    for n, (who, text, *more) in enumerate(lines):
        moved[0] += 25
        to = None
        if pointed := re.match(r"> (\d+) ", text):                                              # "> 0 ..." is a reply to the first message
            to, text = channel.log[int(pointed[1])], text[pointed.end():]
        shown = [attached(scene_picture(n), f"IMG_{2000 + n}.jpg")] if more[:1] == ["pic"] else []
        more = [] if shown else more
        if who == "Dave" or scene.get("kind") != "conversation" and n < len(lines) - 1:
            latest = say(who, text, latest if who == "Dave" else to, shown)
            if who == "Dave":
                bot._public(latest)                                                            # as he'd have noted when he said it
            continue
        message, before, asked, started = say(who, text, to, shown), len(wire.home), len(wire.online), real_clock()
        await bot.on_message(message)
        if getattr(bot, "_tend", None) and not message.replies and not message.nods:               # a question he waits a while over, in case somebody else answers
            moved[0] += 46
            await bot._tend()
        home, online = wire.home[before:], wire.online[asked:]
        out.append({"n": n, "who": who, "text": text, "wants": more[0] if more else scene.get("wants", ""), "answer": "\n".join(message.replies) or ("(only a reaction: " + " ".join(message.nods) + ")" if message.nods else "(said nothing)"),
                    "seconds": round(real_clock() - started, 1), "read": sum(h["read"] for h in home), "went": "online" if online else "home" if home else "program", "calls": len(home) + len(online), "posted": message.posted, "saw": sum(bool(h["saw"]) for h in home), "want": getattr(getattr(bot, "last_want", None), "kind", ""),
                    "told": home[0]["told"][-700:] if home else "", "tries": [h["said"][:300] for h in home[:-1]], "retried": (bot.people.routed() or [[""] * 5])[0][4] if home[1:] else ""})
        moved[0] += 5
    bot.people.db.close()
    return out


async def main():
    global REAL
    scenes = [s for s in json.load(open(args.scenes))["scenes"] if not args.only or re.search(args.only, s["id"])]
    results = []
    if args.how == "dave":
        import discord
        REAL = discord.Message
        from captain.meaning import Meaning
        meaning = Meaning.inside(pathlib.Path(args.meaning)) if args.meaning else Meaning.inside()
    else:
        from captain.persona import CHAT_PROMPT, SWEARING_ON
        how = json.load(open(pathlib.Path(__file__).parent / "variants.json"))[args.how] if args.how not in ("raw", "persona") else {}
        persona = CHAT_PROMPT.format(name="Dave", swearing=SWEARING_ON, fucking="") if args.how == "persona" or how.get("persona") else how.get("system", "")
    for scene in scenes:
        answers = await whole(scene, meaning) if args.how == "dave" else await alone(scene, persona, how)
        results.append({"id": scene["id"], "kind": scene.get("kind", ""), "lines": scene["lines"], "answers": answers})
    json.dump(results, open(args.out, "w"), indent=1, ensure_ascii=False)

asyncio.run(main())
