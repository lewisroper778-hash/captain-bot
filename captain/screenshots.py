"""Blacks out personal details in a picture before it goes to an online model.

A program on this server (Tesseract) reads the words, the same rules as for documents pick out the private ones, and those are painted over. If the picture can't be checked it
doesn't go online at all: the home model looks at it instead. It reads print, not faces or handwriting, and it can miss blurred or tiny words.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import io
import logging
import re
import shutil
import subprocess

from PIL import Image, ImageDraw, ImageOps, ImageStat

from .files import SECRET

log = logging.getLogger(__name__)
PATIENCE = 25                   # seconds
WIDE = 2200                     # small print is read better from a bigger copy
# What comes after one of these on a screen belongs to somebody.
WHOSE = re.compile(r"\b(?:e-?mail|user ?name|user ?id|user|signed in as|logged in as|login|account(?: name)?|password|passcode|pin|token|secret|api key|licen[cs]e key|serial(?: number)?|activation code|phone|mobile|tel|telephone|"
                   r"(?:home |postal )?address|postcode|full name|first name|last name|surname|ssid|date of birth|dob|card number|iban|sort code)\s*[:=]\s*(?=\S)", re.I)
LOOSE = re.compile(r"\S*[\w.+-]{2,}@\S+|\S+[(\[]at[)\]]\S+", re.I)         # the reader often muddles what comes after an @
_checked: set[str] = set()


def ready() -> bool:
    return shutil.which("tesseract") is not None


def _mark(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()


def checked(url: str) -> bool:
    """Whether this exact picture has been through here. Nothing else is allowed online."""
    return _mark(url) in _checked


def _read(image: Image.Image) -> list[dict]:
    buffer = io.BytesIO()
    image.save(buffer, "PNG", compress_level=1)
    done = subprocess.run(["tesseract", "stdin", "stdout", "--psm", "11", "-l", "eng", "tsv"], input=buffer.getvalue(), capture_output=True, timeout=PATIENCE, check=True,
                          env={"OMP_THREAD_LIMIT": "2", "PATH": "/usr/bin:/usr/local/bin:/bin"})
    rows = csv.DictReader(io.StringIO(done.stdout.decode("utf-8", "replace")), delimiter="\t", quoting=csv.QUOTE_NONE)
    return [r for r in rows if (r.get("text") or "").strip() and float(r["conf"]) > 20]


def _lines(rows: list[dict]) -> list[list[tuple[str, tuple[int, int, int, int]]]]:
    """Words side by side, whatever block the reader put them in, so that a label and its value stay together."""
    boxes = [(r["text"], (int(r["left"]), int(r["top"]), int(r["left"]) + int(r["width"]), int(r["top"]) + int(r["height"]))) for r in rows]
    lines: list[list] = []
    for word in sorted(boxes, key=lambda w: (w[1][1] + w[1][3])):
        middle = (word[1][1] + word[1][3]) / 2
        home = next((l for l in reversed(lines[-6:]) if l[0][1][1] <= middle <= l[0][1][3]), None)
        home.append(word) if home else lines.append([word])
    return [sorted(l, key=lambda w: w[1][0]) for l in lines]


def private_parts(rows: list[dict]) -> list[tuple[int, int, int, int]]:
    found = []
    for line in _lines(rows):
        text, spans = "", []
        for word, box in line:
            spans.append((len(text), len(text) + len(word), box))
            text += word + " "
        hits = [m.span() for pattern, _ in SECRET for m in pattern.finditer(text)] + [m.span() for m in LOOSE.finditer(text)]
        hits += [(m.end(), len(text)) for m in WHOSE.finditer(text)]
        found += [box for start, end, box in spans if any(start < b and end > a for a, b in hits)]
    return found


def redact(url: str) -> tuple[str, int] | None:
    """(the picture with private words painted over, how many), or None if it couldn't be checked."""
    if not ready():
        return None
    try:
        with Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))) as opened:
            image = opened.convert("RGB")
        grey = ImageOps.autocontrast(image.convert("L"))
        if ImageStat.Stat(grey).mean[0] < 110:
            grey = ImageOps.invert(grey)                    # dark screens read better as dark on light
        scale = max(1.0, min(2.0, WIDE / max(grey.size)))
        parts = private_parts(_read(grey.resize((round(grey.width * scale), round(grey.height * scale)), Image.BICUBIC)))
        draw = ImageDraw.Draw(image)
        for box in parts:
            left, top, right, bottom = (v / scale for v in box)
            draw.rectangle((left - 4, top - 4, right + 4, bottom + 4), fill="black")
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=88)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        log.warning("Couldn't check a picture, so it stays at home (%s)", type(error).__name__)
        return None
    clean = "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()
    if len(_checked) > 200:
        _checked.clear()
    _checked.add(_mark(clean))
    return clean, len(parts)
