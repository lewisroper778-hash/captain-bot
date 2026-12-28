"""Run inside the finished image before it's published."""
import asyncio
import base64
import io
import resource
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import captain
import captain.discord_bot  # noqa: F401  everything Dave needs is installed
from captain import attention, learned, reading, routing, screenshots
from captain.meaning import Meaning
from captain.people import People

people = People(Path("/data/captain.db"))
people.remember(1, "flies the A320", guild=9)
assert [m.text for m in people.recall(1, 9, 1, "A320")] == ["flies the A320"] and not people.healthy()

meaning = Meaning.inside()
ask, same, other = asyncio.run(meaning.of(["why won't my engine start", "the motor would not turn over", "loves a curry on a Friday"]))
alike = lambda a, b: sum(x * y for x, y in zip(a, b))
assert meaning.works and alike(ask, same) > 0.35 and alike(ask, other) < 0.2, "finding memories by meaning doesn't work in this image"

# Who answers goes by meaning too, so the numbers for it have to fit the model that's really in here.
problem, natter = "my toe brakes only work on one side", "we're getting a puppy"
heard = asyncio.run(meaning.of([routing.plainer(problem), routing.plainer(natter)]))
assert routing.leaning(problem, heard[0]) > routing.LEAN and routing.leaning(natter, heard[1]) < 0.3, "telling a technical problem from a natter doesn't work in this image"

# And so do hearing a joke and knowing when a question is open to anybody.
joke, question, open_to_all, private = [learned.plainer(t) for t in ("is Harry getting lucky tonight?", "how do I get a stiff drawer to open", "anyone know how to fix this?", "see you at eight then")]
heard = asyncio.run(meaning.of([joke, question, open_to_all, private]))
assert reading.of(joke, heard[0]).kind == "innuendo" and not reading.of(question, heard[1]).joke and reading.sayings("it's all gone pete tong"), "hearing what somebody means doesn't work in this image"
assert attention.inviting(open_to_all, heard[2]) > 0.65 > 0.3 > attention.inviting(private, heard[3]), "telling an open question from a private chat doesn't work in this image"

picture = Image.new("RGB", (1200, 300), "white")
ImageDraw.Draw(picture).text((40, 40), "Signed in as: someone@example.com", font=ImageFont.load_default(30), fill="black")
out = io.BytesIO()
picture.save(out, "PNG")
cleaned = screenshots.redact("data:image/png;base64," + base64.b64encode(out.getvalue()).decode())
assert cleaned and cleaned[1] >= 1, "the screenshot check doesn't work in this image"
mine = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
assert mine < 330, f"he takes {mine} MB himself, which leaves too little of his 512 MB for reading a screenshot"
print("Memory he used at most, MB:", mine)
print("Version", captain.VERSION, "starts, remembers and cleans screenshots")
