"""Run inside the finished image before it's published."""
import asyncio
import base64
import io
import resource
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import captain
import captain.discord_bot  # noqa: F401  everything Dave needs is installed
from captain import screenshots
from captain.meaning import Meaning
from captain.people import People

people = People(Path("/data/captain.db"))
people.remember(1, "flies the A320", guild=9)
assert [m.text for m in people.recall(1, 9, 1, "A320")] == ["flies the A320"] and not people.healthy()

meaning = Meaning.inside()
ask, same, other = asyncio.run(meaning.of(["why won't my engine start", "the motor would not turn over", "loves a curry on a Friday"]))
alike = lambda a, b: sum(x * y for x, y in zip(a, b))
assert meaning.works and alike(ask, same) > 0.35 and alike(ask, other) < 0.2, "finding memories by meaning doesn't work in this image"

picture = Image.new("RGB", (1200, 300), "white")
ImageDraw.Draw(picture).text((40, 40), "Signed in as: someone@example.com", font=ImageFont.load_default(30), fill="black")
out = io.BytesIO()
picture.save(out, "PNG")
cleaned = screenshots.redact("data:image/png;base64," + base64.b64encode(out.getvalue()).decode())
assert cleaned and cleaned[1] >= 1, "the screenshot check doesn't work in this image"
peak = [resource.getrusage(who).ru_maxrss // 1024 for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]
assert sum(peak) < 460, f"too close to the 512 MB limit: {peak}"
print("Memory used at most, MB:", *peak)
print("Version", captain.VERSION, "starts, remembers and cleans screenshots")
