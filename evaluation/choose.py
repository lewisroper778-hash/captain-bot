"""Whether the home model can work out what somebody wants done with a picture, by filling in a form.

    python evaluation/choose.py --scenes evaluation/practice_pictures.json --as form --out result.json
"""
import argparse
import asyncio
import json
import time

import aiohttp

args = argparse.ArgumentParser()
for name, default in (("--scenes", ""), ("--code", "."), ("--as", "form"), ("--out", "result.json"), ("--ollama", "http://127.0.0.1:11434"), ("--meaning", ""), ("--only", ""), ("--model", "gemma4:e2b-it-qat"), ("--online", ""), ("--go", "1")):
    args.add_argument(name, default=default, dest="how" if name == "--as" else name.strip("-"))
args = args.parse_args()
STEPS = ["enhance", "size", "sharper", "cleaner", "brighter", "darker", "contrast", "balance", "warmer", "cooler", "colour", "muted", "grey", "sepia", "blur", "restore", "crop", "turn", "flip", "words", "format", "lighter file"]
FORM = {"type": "object", "properties": {"wants": {"type": "string", "enum": ["change", "repaint", "draw", "look"]}, "steps": {"type": "array", "items": {"type": "string", "enum": STEPS}, "maxItems": 3}}, "required": ["wants", "steps"]}
TOLD = """Somebody has posted a picture in a group chat and said something. Work out what they want.
wants:
- "change" if they want the whole picture changed: enhanced, enlarged, sharpened, less grainy, lighter, darker, different contrast or colours, black and white, blurred all over, restored, cropped, turned, mirrored, words put on it, another file type or a smaller file
- "repaint" if something in the picture has to be added, taken out, moved, replaced or redrawn: people, objects, backgrounds, faces, a cartoon or painting of it, one part blurred or recoloured
- "draw" if they want a new picture made from nothing
- "look" if they only want it looked at, or are showing it, or asking or saying something about it
steps, only for "change": which of these. """ + ", ".join(STEPS) + """. "enhance" is for when they just want it better.
Answer in JSON."""


async def main():
    out = []
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=300)) as session:
        for scene in json.load(open(args.scenes))["scenes"]:
            began = time.monotonic()
            async with session.post(f"{args.ollama}/api/chat", json={"model": args.model, "stream": False, "think": False, "format": FORM, "options": {"num_ctx": 8192, "num_predict": 80, "temperature": 0},
                                                                     "messages": [{"role": "system", "content": TOLD}, {"role": "user", "content": scene["text"]}]}) as response:
                got = await response.json()
            out.append({"id": scene["id"], "text": scene["text"], "kind": scene["kind"], "steps": scene["steps"], "answer": got["message"]["content"], "seconds": round(time.monotonic() - began, 1)})
    json.dump(out, open(args.out, "w"), ensure_ascii=False)

asyncio.run(main())
