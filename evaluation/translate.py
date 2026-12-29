"""How well the home model turns other languages into English, told nothing, told which language it is, and given the dictionary as well.

    python evaluation/translate.py --scenes evaluation/practice_translate.json --as named --out result.json
"""
import argparse
import asyncio
import json
import pathlib
import sys
import time

import aiohttp

args = argparse.ArgumentParser()
for name, default in (("--scenes", ""), ("--code", "."), ("--as", "dictionary"), ("--out", "result.json"), ("--ollama", "http://127.0.0.1:11434"), ("--meaning", ""), ("--only", ""), ("--model", "gemma4:e2b-it-qat"), ("--online", ""), ("--go", "1")):
    args.add_argument(name, default=default, dest="how" if name == "--as" else name.strip("-"))
args = args.parse_args()
sys.path.insert(0, args.code)
from captain import languages                                                                # noqa: E402
from captain.tools import Toolbox                                                            # noqa: E402

CHAT = json.load(open(pathlib.Path(__file__).parent / "variants.json"))["mate"]["system"]
CAREFUL = ("You turn other languages into plain English for a group of friends. First give what it means in natural English, the way a person would say it, keeping slang, jokes and swearing just as strong. "
           "Then, only if it needs it, one short line on what's behind it. If you aren't certain, say which part you're unsure of. Never leave something rude out, never tone it down, and never make up a meaning.")


async def main():
    out = []
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=300)) as session:
        box = Toolbox.__new__(Toolbox)
        box.session, box.cache = session, {}
        for scene in json.load(open(args.scenes))["scenes"]:
            said, began = scene["text"], time.monotonic()
            foreign = languages.spot(scene.get("ask", "{}").format(said)) or languages.look(said, asked=True)
            told, found = scene.get("ask", 'Dave what does "{}" mean').format(said), ""
            if args.how != "nothing" and foreign:
                found = await box.dictionary(foreign) if args.how.startswith("dictionary") else ""
                told = f"{told}\n[It's {foreign.name}." + (f" From a dictionary: {found}." if found else "") + "]"
            looked = time.monotonic() - began
            async with session.post(f"{args.ollama}/api/chat", json={"model": args.model, "stream": False, "think": False, "options": {"num_ctx": 8192, "num_predict": 300, "temperature": 0.3, "seed": int(args.go)},
                                                                     "messages": [{"role": "system", "content": CAREFUL if args.how.endswith("careful") else CHAT}, {"role": "user", "content": told}]}) as response:
                got = await response.json()
            out.append({"id": scene["id"], "code": scene["code"], "spotted": foreign.code if foreign else "", "text": said, "wants": scene["wants"], "dictionary": found, "looked": round(looked, 1), "seconds": round(time.monotonic() - began, 1), "answer": got["message"]["content"].strip()})
    json.dump(out, open(args.out, "w"), ensure_ascii=False)

asyncio.run(main())
