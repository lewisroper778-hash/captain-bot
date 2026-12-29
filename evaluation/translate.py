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
CAREFUL = ("You turn other languages into plain British English for a group of friends. Say which language it is and what it means, the way somebody British would really say it, keeping the slang, the jokes and the "
           "swearing just as strong. A saying means what people use it for, not its separate words. If you're given dictionary entries, they're right, so go by them. If you aren't certain, say which bit you're not sure of, and never make "
           "a meaning up. Two or three short sentences, with no headings or lists.")


ONLY = ("Turn this {language} into natural British English, the way somebody would say it to a friend. Keep slang, jokes and swearing just as strong. If it's a saying, give what people mean by it, not the separate words. "
        "Reply with the English and nothing else.")


async def patiently(box, titles, search):
    """This runs from a shared address, which the dictionary turns away when it's busy."""
    for wait in (3, 10, 25, 60):
        try:
            return await box._wiktionary(titles, search)
        except LookupError:
            await asyncio.sleep(wait)
    return {}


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
                entry = await languages.look_up(foreign, lambda t, q: patiently(box, t, q)) if args.how.startswith("dictionary") else languages.Entry(foreign)
                found, foreign = entry.line(), entry.foreign
                told = f"{told}\n[It's {foreign.name}." + (f" In the dictionary: {found}." if found else "") + "]"
            looked, others = time.monotonic() - began, []
            if args.how.startswith("only"):
                if "dictionary" in args.how and foreign:
                    entry = await languages.look_up(foreign, lambda t, q: patiently(box, t, q))
                    found, foreign = entry.line(), entry.foreign
                asked = [{"role": "system", "content": ONLY.format(language=foreign.name if foreign else "")}, {"role": "user", "content": (f"In the dictionary: {found}\n\n" if found else "") + said}]
                for warmth in (0.0, 0.9, 0.9):
                    async with session.post(f"{args.ollama}/api/chat", json={"model": args.model, "stream": False, "think": False, "options": {"num_ctx": 8192, "num_predict": 120, "temperature": warmth}, "messages": asked}) as response:
                        others.append((await response.json())["message"]["content"].strip())
                out.append({"id": scene["id"], "code": scene["code"], "spotted": foreign.code if foreign else "", "text": said, "wants": scene["wants"], "dictionary": found, "looked": round(looked, 1), "seconds": round(time.monotonic() - began - looked, 1), "answer": others[0], "others": others[1:]})
                continue
            async with session.post(f"{args.ollama}/api/chat", json={"model": args.model, "stream": False, "think": False, "options": {"num_ctx": 8192, "num_predict": 300, "temperature": 0.3, "seed": int(args.go)},
                                                                     "messages": [{"role": "system", "content": CAREFUL if "careful" in args.how else CHAT}, {"role": "user", "content": told}]}) as response:
                got = await response.json()
            out.append({"id": scene["id"], "code": scene["code"], "spotted": foreign.code if foreign else "", "text": said, "wants": scene["wants"], "dictionary": found, "looked": round(looked, 1), "seconds": round(time.monotonic() - began, 1), "answer": got["message"]["content"].strip()})
    json.dump(out, open(args.out, "w"), ensure_ascii=False)

asyncio.run(main())
