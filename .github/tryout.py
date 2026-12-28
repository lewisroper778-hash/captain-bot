"""Run inside the finished image before it's published."""
import base64
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import captain
import captain.discord_bot  # noqa: F401  everything Dave needs is installed
from captain import screenshots
from captain.people import People

people = People(Path("/data/captain.db"))
people.remember(1, "flies the A320", guild=9)
assert [m.text for m in people.recall(1, 9, 1, "A320")] == ["flies the A320"] and not people.healthy()

picture = Image.new("RGB", (1200, 300), "white")
ImageDraw.Draw(picture).text((40, 40), "Signed in as: someone@example.com", font=ImageFont.load_default(30), fill="black")
out = io.BytesIO()
picture.save(out, "PNG")
cleaned = screenshots.redact("data:image/png;base64," + base64.b64encode(out.getvalue()).decode())
assert cleaned and cleaned[1] >= 1, "the screenshot check doesn't work in this image"
print("Version", captain.VERSION, "starts, remembers and cleans screenshots")
