"""What it costs the home model to go from one set of instructions to another and back, when it keeps what it has already read.

    python evaluation/switching.py --out result.json
"""
import argparse
import asyncio
import json
import pathlib
import sys

import aiohttp

args = argparse.ArgumentParser()
for name, default in (("--scenes", ""), ("--code", "."), ("--as", ""), ("--out", "result.json"), ("--ollama", "http://127.0.0.1:11434"), ("--meaning", ""), ("--only", ""), ("--model", "gemma4:e2b-it-qat"), ("--online", ""), ("--go", "1")):
    args.add_argument(name, default=default, dest="how" if name == "--as" else name.strip("-"))
args = args.parse_args()
sys.path.insert(0, args.code)
from captain.persona import CHAT_PROMPT, SWEARING_ON, examples_for                              # noqa: E402

LONG = [{"role": "system", "content": CHAT_PROMPT.format(name="Dave", swearing=SWEARING_ON, fucking="")}]
for said, direction, reply in examples_for([]):
    LONG += [{"role": "user", "content": f"{said}\n({direction})"}, {"role": "assistant", "content": reply}]
SHORT = [{"role": "system", "content": json.load(open(pathlib.Path(__file__).parent / "variants.json"))["mate"]["system"]}]
CHAT = [("user", "Sam: evening Dave"), ("assistant", "Evening mate, what's occurring?"), ("user", "Sam: just got in, the traffic was murder"), ("assistant", "Nine miles in two hours, was it? You'd have been quicker on a donkey."), ("user", "Sam: I'm thinking of painting the kitchen this weekend"),
        ("assistant", "Brave. What colour are you going for?"), ("user", "Sam: green maybe. how much paint do I need for 40 square metres"), ("assistant", "About four litres a coat, so eight for two coats."), ("user", "Sam: and how long between coats")]


async def main():
    out = []
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=600)) as session:
        history = [{"role": r, "content": c} for r, c in CHAT]
        for n, which in enumerate(("long", "long", "short", "short", "long", "short", "long", "long")):
            history = history + [{"role": "assistant", "content": "Two to four hours."}, {"role": "user", "content": f"Sam: ok, and question number {n}, what about the ceiling"}]
            async with session.post(f"{args.ollama}/api/chat", json={"model": args.model, "stream": False, "think": False, "keep_alive": -1, "options": {"num_ctx": 8192, "num_predict": 20, "temperature": 0}, "messages": (LONG if which == "long" else SHORT) + history}) as response:
                got = await response.json()
            out.append({"id": n, "which": which, "tokens": got.get("prompt_eval_count"), "reading": round(got.get("prompt_eval_duration", 0) / 1e9, 2), "writing": round(got.get("eval_duration", 0) / 1e9, 2)})
    json.dump(out, open(args.out, "w"))

asyncio.run(main())
