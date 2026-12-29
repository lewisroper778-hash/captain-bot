"""Changes pictures, on this server, with nothing sent anywhere.

Light, colour, turning and cropping are Pillow, which was already here. Making things bigger and cleaner is a small neural network: Real-ESRGAN's "general x4v3" (BSD 3-Clause, Copyright (c) 2021
Xintao Wang), 1.2 million numbers in 5 MB, run by the onnxruntime that was already here to find memories. It works a tile at a time, so a 4K picture takes no more memory than a small one. It sharpens
what's in a picture and makes up nothing bigger than a texture. The kind that redraws faces was left out on purpose: it gives people somebody else's face.

Every step says what it did, in words that go straight into his answer. If a step did nothing, it says nothing, so he can't claim it.
"""
from __future__ import annotations

import io
import logging
import math
import os
import re
import threading
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageChops, ImageCms, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps, ImageStat

log = logging.getLogger(__name__)
MODEL = Path(__file__).with_name("sharper.onnx")
ROOM = 24_000_000               # pixels held at once: 72 MB. A bigger JPEG is read at half size
NETWORK = 2_200_000             # pixels the network will go through, about half a minute's work on the home processor
TILE, EDGE = 160, 10
SIZES = {"1080p": (1920, 1080), "2K": (2560, 1440), "4K": (3840, 2160)}
KINDS = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}
ONE_AT_A_TIME = threading.Lock()


class CantDo(Exception):
    """Said to them as it is."""


@dataclass(frozen=True)
class Step:
    """One thing to do. `much` is how strongly, 1 being ordinary, and `how` is the detail: a size, an angle, some words."""
    name: str
    much: float = 1.0
    how: tuple = ()


@dataclass(frozen=True)
class Look:
    """What a picture is like, measured. Nothing here is a guess by an AI."""
    width: int
    height: int
    light: float                # middle brightness, 0 to 255
    low: float                  # nearly the darkest and nearly the lightest
    high: float
    most: float                 # what nine points in ten are darker than
    grain: float                # standard deviation of the noise, on the same scale
    soft: float                 # 0 is sharp, 1 is a blur
    cast: float                 # how far off neutral the colours lean
    grey: bool

    @property
    def dark(self) -> bool:
        """Too dark, and not just a dark jumper in front of a bright sky."""
        return self.light < 85 and (self.high < 200 or self.most < 110)

    @property
    def flat(self) -> bool:
        return self.high - self.low < 150

    @property
    def rough(self) -> float:
        """The grain there'll be once it's been brightened, which is when people notice it."""
        return self.grain * (max(1.0, min(3.0, 110 / max(20.0, self.light))) if self.dark else 1.0)

    def in_words(self) -> str:
        return ", ".join([f"{self.width}x{self.height}", *(word for is_so, word in ((self.dark, "dark"), (self.light > 190, "very bright"), (self.flat, "not much contrast"), (self.rough > 4, "grainy"), (self.soft > 0.42, "soft"), (self.cast > 16, "a colour cast"), (self.grey, "black and white")) if is_so)])


@dataclass
class Done:
    data: bytes
    name: str
    before: tuple[int, int]
    after: tuple[int, int]
    did: list[str] = field(default_factory=list)            # what was really done
    notes: list[str] = field(default_factory=list)          # what they ought to know
    seconds: float = 0.0


def measure(image: Image.Image) -> Look:
    import numpy
    small = image.convert("RGB")
    small.thumbnail((700, 700), Image.BILINEAR)
    grey = numpy.asarray(small.convert("L"), numpy.float32)
    low, middle, most, high = numpy.percentile(grey, (1, 50, 90, 99))
    means = numpy.asarray(small, numpy.float32).reshape(-1, 3)
    lean = _lean(means)
    # Noise and blur are judged at full size, on the middle
    w, h = image.size
    side = min(w, h, 900)
    middle_bit = numpy.asarray(image.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2)).convert("L"), numpy.float32)
    grain = soft = 0.0
    if side >= 48:
        p = middle_bit
        rough = numpy.abs(p[:-2, :-2] - 2 * p[:-2, 1:-1] + p[:-2, 2:] - 2 * p[1:-1, :-2] + 4 * p[1:-1, 1:-1] - 2 * p[1:-1, 2:] + p[2:, :-2] - 2 * p[2:, 1:-1] + p[2:, 2:])
        n = rough.shape[0] // 24
        blocks = rough[:n * 24, :n * 24].reshape(n, 24, n, 24).mean((1, 3))
        light = p[1:-1, 1:-1][:n * 24, :n * 24].reshape(n, 24, n, 24).mean((1, 3))
        usable = blocks[(light > 12) & (light < 243)]               # solid black or white has no noise to see
        grain = float(numpy.percentile(usable, 20) * math.sqrt(math.pi / 2) / 6) if usable.size >= 4 else 0.0
        soft = max(_blur(p), _blur(p.T))
    return Look(w, h, float(middle), float(low), float(high), float(most), grain, soft, float(max(lean) - min(lean)), bool(numpy.ptp(means, axis=1).mean() < 3))


def _lean(dots) -> tuple[float, float, float]:
    """How far red, green and blue are each off neutral, judged from what ought to be white. A blue sky or a red carpet isn't a colour cast. A white shirt that has gone orange is."""
    import numpy
    light = dots.mean(1)
    usable = dots[(light < 250) & (light > 60) & (numpy.ptp(dots, axis=1) < 80)]
    if len(usable) < 0.03 * len(dots):
        return 0.0, 0.0, 0.0
    bright = usable[usable.mean(1) >= numpy.percentile(usable.mean(1), 92)].mean(0)
    whole = usable.mean(0)
    by_white, by_all = bright - bright.mean(), whole - whole.mean()
    if numpy.argmax(by_white) != numpy.argmax(by_all) or numpy.argmin(by_white) != numpy.argmin(by_all):
        return 0.0, 0.0, 0.0                                # the lights and the rest don't agree, so it's the scene and not the camera
    return tuple(float(v) for v in numpy.where(numpy.abs(by_white) < numpy.abs(by_all), by_white, by_all))


def _blur(p) -> float:
    """Crete and others, 2007: blur it some more, and see how much difference that makes. A blurred picture hardly changes."""
    import numpy
    k = 9
    total = numpy.cumsum(numpy.pad(p, ((k // 2 + 1, k // 2), (0, 0)), "edge"), axis=0)
    again = (total[k:] - total[:-k]) / k
    was, now = numpy.abs(numpy.diff(p, axis=0)), numpy.abs(numpy.diff(again, axis=0))
    lost = numpy.maximum(0, was - now).sum()
    return float((was.sum() - lost) / max(was.sum(), 1e-6))


# The network --------------------------------------------------------------------------------------------------------
class Sharper:
    """Makes a picture four times the size, or cleans it at the size it is. Loaded when it's wanted and let go afterwards."""

    def __init__(self, path: Path = MODEL, threads: int = 2):
        self.path, self.threads = path, threads

    def there(self) -> bool:
        return self.path.is_file()

    def run(self, image: Image.Image, scale: int = 4) -> Image.Image:
        """`scale` is 1, 2 or 4. The network always makes it four times bigger, and each tile is brought down to what's wanted before the next, so that it never all has to fit in memory."""
        import numpy
        import onnxruntime
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = self.threads
        options.enable_cpu_mem_arena = options.enable_mem_pattern = False
        model = onnxruntime.InferenceSession(str(self.path), options, providers=["CPUExecutionProvider"])
        w, h = image.size
        out, shrink = Image.new("RGB", (w * scale, h * scale)), 4 // scale
        for top in range(0, h, TILE):
            for left in range(0, w, TILE):
                right, bottom = min(w, left + TILE), min(h, top + TILE)
                box = (max(0, left - EDGE), max(0, top - EDGE), min(w, right + EDGE), min(h, bottom + EDGE))
                piece = numpy.asarray(image.crop(box), numpy.float32).transpose(2, 0, 1)[None] / 255
                big = model.run(None, {"image": piece})[0][0].transpose(1, 2, 0)
                big = big[(top - box[1]) * 4:(bottom - box[1]) * 4, (left - box[0]) * 4:(right - box[0]) * 4]
                if shrink > 1:
                    big = big.reshape(big.shape[0] // shrink, shrink, big.shape[1] // shrink, shrink, 3).mean((1, 3))
                out.paste(Image.fromarray((numpy.clip(big, 0, 1) * 255 + 0.5).astype(numpy.uint8)), (left * scale, top * scale))
        return out


SHARPER = Sharper()


# Steps --------------------------------------------------------------------------------------------------------------
def _curve(image: Image.Image, makes) -> Image.Image:
    """The same change to every point of every colour, from a table."""
    table = [min(255, max(0, round(makes(v / 255) * 255))) for v in range(256)]
    return image.point(table * 3)


def _lighter(image, much):
    look = measure(image)
    aim = min(150.0, look.light + 38 * much)
    power = math.log(max(0.05, aim / 255)) / math.log(min(0.95, max(0.02, look.light / 255)))       # shadows come up, highlights stay where they are
    return _curve(image, lambda v: v ** min(1.0, max(0.35, power))), "brightened it"


def _darker(image, much):
    return _curve(image, lambda v: v ** (1 + 0.45 * much)), "darkened it"


def _more_contrast(image, much):
    bend = 0.35 * much
    return _curve(image, lambda v: v + bend * v * (1 - v) * (2 * v - 1) * 2), "put more contrast in it"


def _less_contrast(image, much):
    return _curve(image, lambda v: 0.5 + (v - 0.5) * (1 - 0.25 * much)), "took the contrast down"


def _levels(image, look: Look, much: float = 1.0):
    """Spreads a flat picture over the whole range, the same for each colour so that nothing changes hue."""
    low, high = min(look.low, 60) * 0.85 * much, 255 - (255 - max(look.high, 190)) * 0.85 * much
    return image if low < 5 and high > 250 else _curve(image, lambda v: (v * 255 - low) / (high - low))


def _balance(image, much, gentle: float = 0.9):
    """Takes out a colour cast, if what ought to be white isn't."""
    import numpy
    small = image.copy()
    small.thumbnail((400, 400))
    dots = numpy.asarray(small, numpy.float32).reshape(-1, 3)
    lean = _lean(dots)
    if max(lean) - min(lean) < 7:
        return image, ""
    level = float(numpy.percentile(dots.mean(1), 85))
    gains = [level / max(20.0, level + v * min(1.0, gentle * much)) for v in lean]
    warm, green, blue = lean
    tint = "blue" if blue == max(lean) else "green" if green == max(lean) else "yellow" if green > blue + 4 else "red"
    return image.point([min(255, round(v * gain)) for gain in gains for v in range(256)]), f"took the {tint} tint off it"


def _warmer(image, much):
    return image.point([min(255, round(v * g)) for g in (1 + 0.09 * much, 1 + 0.015 * much, 1 - 0.10 * much) for v in range(256)]), "warmed the colours up"


def _cooler(image, much):
    return image.point([min(255, round(v * g)) for g in (1 - 0.09 * much, 1.0, 1 + 0.09 * much) for v in range(256)]), "cooled the colours down"


def _more_colour(image, much):
    return ImageEnhance.Color(image).enhance(1 + 0.4 * much), "brought the colours out"


def _less_colour(image, much):
    return ImageEnhance.Color(image).enhance(max(0.0, 1 - 0.4 * much)), "toned the colours down"


def _grey(image, much):
    return image.convert("L").convert("RGB"), "made it black and white"


def _sepia(image, much):
    grey = image.convert("L")
    return Image.merge("RGB", [grey.point([min(255, round(v * g + a)) for v in range(256)]) for g, a in ((1.0, 14), (0.87, 8), (0.68, 2))]), "gave it an old sepia look"


def _blurred(image, much):
    return image.filter(ImageFilter.GaussianBlur(max(2, max(image.size) / 160) * much)), "blurred it"


def _edges(image, much, radius: float | None = None):
    """Ordinary sharpening, on brightness only, so that colours don't fringe."""
    light, blue, red = image.convert("YCbCr").split()
    radius = radius or max(1.0, min(3.0, max(image.size) / 1400))
    return Image.merge("YCbCr", (light.filter(ImageFilter.UnsharpMask(radius, int(min(220, 85 * much)), 2)), blue, red)).convert("RGB")


def _smooth(image, much, grain: float):
    """Ordinary noise reduction. Speckles of colour go, brightness is evened out only where nothing is going on, and edges are left alone."""
    light, blue, red = image.convert("YCbCr").split()
    blur = light.filter(ImageFilter.GaussianBlur(1.1 + 0.4 * much))
    busy = ImageChops.difference(blur.filter(ImageFilter.GaussianBlur(1.5)), light.filter(ImageFilter.MedianFilter(3))).filter(ImageFilter.GaussianBlur(1.5))
    limit = max(3.0, grain * 1.3)
    mask = busy.point([max(0, min(255, round(255 * (1.8 - v / limit)))) for v in range(256)])
    return Image.merge("YCbCr", (Image.composite(blur, light, mask), *(c.filter(ImageFilter.GaussianBlur(1.5 + 1.2 * much)) for c in (blue, red)))).convert("RGB")


def _cleaned(image, much: float = 1.0) -> Image.Image | None:
    """Through the network at the size it is: grain, blotches and softness go. None if the picture is too big for that here."""
    if image.width * image.height > NETWORK or not SHARPER.there():
        return None
    done = SHARPER.run(image, 1)
    return done if much >= 1 else Image.blend(image, done, max(0.3, much))


def _sharper(image, much):
    look = measure(image)
    if done := _cleaned(image, much) if look.soft > 0.3 or look.rough > 4 else None:
        return _edges(done, 0.7 * much), "sharpened it up"
    return _edges(image, 1.5 * much), "sharpened it up"


def _less_grain(image, much):
    return _cleaned(image, much) or _smooth(image, much, measure(image).grain), "cleaned the grain out of it"


def _bigger(image, target: tuple[int, int]) -> tuple[Image.Image, str]:
    """To exactly this size. Whatever the network can't stretch to is done the ordinary way, and he's told."""
    (w, h), look = image.size, measure(image)
    times = max(target[0] / w, target[1] / h)
    if w * h > NETWORK or not SHARPER.there():
        return _edges(image.resize(target, Image.LANCZOS), 0.8), "ordinary"
    big = SHARPER.run(image, 2 if times <= 2 else 4)
    big = big if big.size == target else big.resize(target, Image.LANCZOS)
    if look.rough < 4 and look.soft < 0.35:                 # a good picture keeps some of its own texture, or skin and hair start to look painted
        big = Image.blend(image.resize(target, Image.LANCZOS), big, 0.6)
    return big, "stretched" if times > 4 else ""


def fit(size: tuple[int, int], box: tuple[int, int]) -> tuple[int, int]:
    """This shape, as big as it can be inside that one. A picture that's taller than it's wide gets the box on its side."""
    w, h = size
    box = box if w >= h else box[::-1]
    times = min(box[0] / w, box[1] / h)
    return max(1, round(w * times)), max(1, round(h * times))


def _enhance(image, much, notes: list[str]) -> tuple[Image.Image, list[str]]:
    """Whatever it needs, from what was measured, and nothing it doesn't."""
    look, did = measure(image), []
    w, h = image.size
    if max(w, h) < 1600 and w * h <= NETWORK and SHARPER.there():
        target = fit((w, h), SIZES["1080p"])
        if max(target) > 4 * max(w, h):
            target = (w * 4, h * 4)
        if look.rough > 6:
            image = _smooth(image, 0.6, look.rough)
        image, _ = _bigger(image, target)
        did.append("cleaned it up and sharpened it" if look.rough > 4 or look.soft > 0.42 else "sharpened it")
        did.append(f"took it from {w}x{h} to {image.width}x{image.height}")
    elif look.rough > 4:
        image, said = _less_grain(image, 0.8)
        did.append(said)
    elif look.soft > 0.3:
        image, said = _sharper(image, 0.8)
        did.append(said)
    if look.flat and not look.grey or look.low > 25 or look.high < 215:
        image = _levels(image, look)
        did.append("put some contrast back in")
    if look.dark:
        image, said = _lighter(image, min(1.4, (110 - look.light) / 38) * much)
        did.append("lifted the shadows")
    if look.cast > 16 and not look.grey:
        image, said = _balance(image, much, 0.7)
        did += [said] if said else []
    if not look.grey and look.flat:
        image, _ = _more_colour(image, 0.4 * much)
    if not did:
        image = _edges(image, 0.6 * much)
        did.append("gave it a touch of sharpening")
        notes.append("There wasn't much wrong with it, so it won't look very different.")
    return image, did


def _restore(image, much, notes) -> tuple[Image.Image, list[str]]:
    look, did = measure(image), []
    cleaned = _cleaned(image, much)
    image = cleaned or _smooth(image, much, max(4.0, look.grain))
    did.append("cleaned it up")
    if not look.grey and look.cast > 10:
        image, said = _balance(image, much)
        did += ["took the fading out of the colours"] if said else []
    if look.low > 12 or look.high < 235:
        image = _levels(image, measure(image))
        did.append("put the contrast back")
    notes.append("Scratches, tears and missing bits are still there: I can't paint those out.")
    return _edges(image, 0.6), did


def _crop(image, how) -> tuple[Image.Image, str]:
    w, h = image.size
    what = how[0] if how else "middle"
    if isinstance(what, tuple):                             # a shape, such as 16 by 9
        across, down = what
        nw, nh = (w, round(w * down / across)) if w * down <= h * across else (round(h * across / down), h)
        box = ((w - nw) // 2, (h - nh) // 2, (w - nw) // 2 + nw, (h - nh) // 2 + nh)
        return image.crop(box), "cropped it square" if across == down else f"cropped it to {across}:{down}"
    share = how[1] if len(how) > 1 else 0.5
    boxes = {"left": (0, 0, w * share, h), "right": (w * (1 - share), 0, w, h), "top": (0, 0, w, h * share), "bottom": (0, h * (1 - share), w, h), "middle": (w * (1 - share) / 2, h * (1 - share) / 2, w * (1 + share) / 2, h * (1 + share) / 2)}
    return image.crop(tuple(round(v) for v in boxes[what])), "cropped in on the middle" if what == "middle" else f"kept the {what} {'half' if share == 0.5 else 'part'}"


def _words(image, how) -> tuple[Image.Image, str]:
    """A caption, in white with a black edge."""
    text, where = " ".join(how[0].split())[:120], how[1] if len(how) > 1 else "bottom"
    draw, size = ImageDraw.Draw(image), max(14, image.width // 12)
    while True:
        font = ImageFont.load_default(size)
        rows, row = [], ""
        for word in text.split(" "):
            if row and draw.textlength(f"{row} {word}", font=font) > image.width * 0.92:
                rows.append(row)
                row = word
            else:
                row = f"{row} {word}".strip()
        rows.append(row)
        if size <= 14 or len(rows) * size * 1.25 < image.height * 0.35 and all(draw.textlength(r, font=font) <= image.width * 0.96 for r in rows):
            break
        size = max(14, int(size * 0.85))
    tall = round(size * 1.25)
    y = round(image.height * 0.03) if where == "top" else image.height - tall * len(rows) - round(image.height * 0.03)
    for row in rows:
        draw.text(((image.width - draw.textlength(row, font=font)) / 2, y), row, font=font, fill="white", stroke_width=max(1, size // 14), stroke_fill="black")
        y += tall
    return image, f'put "{text}" on it'


SIMPLE = {"brighter": _lighter, "darker": _darker, "contrast": _more_contrast, "softer": _less_contrast, "warmer": _warmer, "cooler": _cooler, "colour": _more_colour, "muted": _less_colour, "grey": _grey, "sepia": _sepia,
          "blur": _blurred, "sharper": _sharper, "cleaner": _less_grain}
# Making it bigger comes before sharpening, words go on last, and so on, whatever order they were asked for in.
ORDER = ("crop", "turn", "flip", "restore", "enhance", "cleaner", "size", "sharper", "brighter", "darker", "contrast", "softer", "balance", "warmer", "cooler", "colour", "muted", "grey", "sepia", "blur", "words", "format", "lighter file")


def wanted_size(size: tuple[int, int], how: tuple) -> tuple[int, int]:
    """The size to aim for: ("4K",), ("times", 2), ("exact", 800, 600), ("wide", 1200) or ("tall", 900)."""
    w, h = size
    kind = how[0] if how else "times"
    if kind in SIZES:
        return fit(size, SIZES[kind])
    if kind == "exact":
        return fit(size, (max(how[1:]), min(how[1:])))
    times = how[1] / w if kind == "wide" else how[1] / h if kind == "tall" else how[1] if len(how) > 1 else 2
    return max(1, round(w * times)), max(1, round(h * times))


def _resize(image, how, did, notes) -> Image.Image:
    target, w, h = wanted_size(image.size, how), *image.size
    if max(target) > 3840 or target[0] * target[1] > 3840 * 2160 * 1.35:
        target = fit((w, h), SIZES["4K"])
        notes.append("4K is as big as I go: any more wouldn't fit on Discord.")
    if target == (w, h) or how and how[0] in SIZES and target[0] <= w:
        if how and how[0] in SIZES and target[0] < w:
            raise CantDo(f"It's already {w}x{h}, which is bigger than {how[0]}. If you want it brought down to {how[0]}, say so and I will.")
        raise CantDo(f"It's {w}x{h} already, so there's nothing to do.")
    if target[0] < w:
        did.append(f"brought it down from {w}x{h} to {target[0]}x{target[1]}")
        return image.resize(target, Image.LANCZOS)
    image, way = _bigger(image, target)
    did.append(f"took it from {w}x{h} to {target[0]}x{target[1]}")
    if way == "ordinary":
        notes.append("It was big to begin with, so that's ordinary enlarging: bigger, not any more detailed.")
    elif way == "stretched":
        notes.append(f"It was only {w}x{h}, so don't expect miracles close up.")
    return image


# Opening and saving -------------------------------------------------------------------------------------------------
def _tidy_details(image: Image.Image) -> bytes:
    """The camera's notes, without where it was taken, a stale thumbnail, or a turn that has already been made."""
    try:
        notes = image.getexif()
        for tag in (0x0112, 0x8825, 0x014A, 0x0201, 0x0202):
            notes.pop(tag, None)
        return notes.tobytes() if len(notes) else b""
    except Exception:                                       # half the pictures on the internet have something odd in here
        return b""


def _saved(image: Image.Image, kind: str, extra: dict, quality: int) -> bytes:
    out = io.BytesIO()
    if kind == "PNG":
        image.save(out, "PNG", **extra)
    elif kind == "WEBP":
        image.save(out, "WEBP", quality=quality, method=4, **extra)
    else:
        image.convert("L" if image.mode == "L" else "RGB").save(out, "JPEG", quality=quality, subsampling=0 if quality >= 93 else 2, optimize=image.width * image.height < 6_000_000, **{k: v for k, v in extra.items() if k != "dpi" or v})
    return out.getvalue()


def change(data: bytes, steps: Iterable[Step], limit: int = 10_000_000, name: str = "picture") -> Done:
    """Does these things to it. One at a time, at a low priority, so that he can still talk while he works."""
    with ONE_AT_A_TIME:
        try:
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)       # this thread only, and the network's threads take after it
        except (AttributeError, OSError):
            pass
        began = time.monotonic()
        done = _change(data, sorted(steps, key=lambda s: ORDER.index(s.name)), limit, name)
        done.seconds = time.monotonic() - began
        return done


def _change(data: bytes, steps: list[Step], limit: int, name: str) -> Done:
    did, notes = [], []
    try:
        image = Image.open(io.BytesIO(data))
        if getattr(image, "is_animated", False):
            raise CantDo("That's an animation, and I can only do still pictures.")
        kind, across, down = image.format if image.format in KINDS else "PNG", *image.size
        if across * down > ROOM:
            if image.format != "JPEG" or across * down > ROOM * 8:
                raise CantDo(f"That's {across}x{down}, which is more than this server has room for. Send me a smaller copy and I'll do it.")
            image.draft("RGB", (across // 2, down // 2))
            notes.append(f"It was {across}x{down}, which is more than this server can hold, so it's come down in size.")
        extra = {"icc_profile": image.info.get("icc_profile"), "dpi": image.info.get("dpi")}
        image.load()
        image = ImageOps.exif_transpose(image)              # held sideways: turned for good now, before the note that says so goes
        extra["exif"] = _tidy_details(image)
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
        raise CantDo("I can't open that picture. It might be damaged, or not really a picture.") from error
    before, grey, clear = image.size, image.mode in ("1", "L", "LA", "I", "I;16"), None
    if image.mode == "CMYK":
        image, extra["icc_profile"] = _from_print(image, extra["icc_profile"]), None
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        image = image.convert("RGBA")
        clear = image.getchannel("A")
        clear = None if clear.getextrema() == (255, 255) else clear
    if image.mode.startswith("I"):                          # sixteen bits
        image = image.point(lambda v: v / 256).convert("L")
        notes.append("It had sixteen bits a colour, and I work in eight.")
    image = image.convert("RGB")
    if min(image.size) < 8:
        raise CantDo("That's too tiny to do anything with.")
    for step in steps:
        much = min(2.0, max(0.3, step.much))
        if step.name in SIMPLE:
            image, said = SIMPLE[step.name](image, much)
            did += [said] if said else []
            grey = grey and step.name != "sepia" or step.name == "grey"
        elif step.name == "balance":
            image, said = _balance(image, much)
            did += [said] if said else []
            notes += [] if said else ["The colours looked neutral to me, so I've left them."]
        elif step.name == "enhance":
            image, said = _enhance(image, much, notes)
            did += said
        elif step.name == "restore":
            image, said = _restore(image, much, notes)
            did += said
        elif step.name == "size":
            image = _resize(image, step.how, did, notes)
        elif step.name == "crop":
            clear = _crop(clear, step.how)[0] if clear else None
            image, said = _crop(image, step.how)
            did.append(said)
        elif step.name == "turn":
            angle = int(step.how[0]) % 360 if step.how else 90
            if angle:
                turn = {90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_90}[angle]          # clockwise, as people say it
                image, clear = image.transpose(turn), clear.transpose(turn) if clear else None
                did.append("turned it upside down" if angle == 180 else "turned it " + ("clockwise" if angle == 90 else "anticlockwise"))
        elif step.name == "flip":
            upright = bool(step.how) and step.how[0] == "up"
            way = Image.Transpose.FLIP_TOP_BOTTOM if upright else Image.Transpose.FLIP_LEFT_RIGHT
            image, clear = image.transpose(way), clear.transpose(way) if clear else None
            did.append("flipped it top to bottom" if upright else "mirrored it")
        elif step.name == "words" and step.how:
            image, said = _words(image, step.how)
            did.append(said)
        elif step.name == "format":
            kind = step.how[0]
            did.append(f"saved it as a {'JPG' if kind == 'JPEG' else kind}")
    after = image.size
    if grey and not any(s.name in ("sepia", "words", "warmer", "cooler") for s in steps):
        image = image.convert("L")
        extra["icc_profile"] = None
    if clear is not None:
        if kind == "JPEG":
            notes.append("JPGs can't be see-through, so the clear parts are white now.")
            flat = Image.new("RGB", image.size, "white")
            flat.paste(image.convert("RGB"), mask=clear.resize(image.size, Image.LANCZOS))
            image, clear = flat, None
        else:
            image = image.convert("RGB")
            image.putalpha(clear.resize(image.size, Image.LANCZOS) if clear.size != image.size else clear)
    extra = {k: v for k, v in extra.items() if v}
    small = next((s for s in steps if s.name == "lighter file"), None)
    if small:
        was = len(data)
        if small.how and was <= small.how[0]:
            raise CantDo(f"It's only {_weight(was)} as it is, so it's under {_weight(round(small.how[0] / 0.98))} already.")
        limit = min(limit, small.how[0] if small.how else int(was * 0.4))
    data, kind = _within(image, kind, extra, limit, notes if not small else [])
    if small:
        did.append(f"got it down from {_weight(was)} to {_weight(len(data))}")
    if not did:
        raise CantDo("I had a look, and there's nothing there I could improve that way.")
    stem = re.sub(r"[^\w-]+", "_", Path(name).stem).strip("_")[:40] or "picture"
    return Done(data, f"{stem}_dave.{KINDS[kind]}", before, after, did, notes)


def _weight(size: int) -> str:
    return f"{size / 1e6:.1f} MB" if size >= 1e6 else f"{max(1, round(size / 1000))} KB"


def _from_print(image: Image.Image, profile) -> Image.Image:
    """A picture made for a printer, which screens show in the wrong colours."""
    try:
        return ImageCms.profileToProfile(image, io.BytesIO(profile), ImageCms.createProfile("sRGB"), outputMode="RGB") if profile else image.convert("RGB")
    except (ImageCms.PyCMSError, OSError, ValueError):
        return image.convert("RGB")


def _within(image, kind: str, extra: dict, limit: int, notes: list[str]) -> tuple[bytes, str]:
    """Saved as what it was, if that fits. If it doesn't, the best that does."""
    data = _saved(image, kind, extra, 95)
    if len(data) <= limit:
        return data, kind
    if kind == "PNG":
        kind = "WEBP" if image.mode == "RGBA" else "JPEG"
        notes.append(f"It was too big for Discord as a PNG, so it's a {'WebP' if kind == 'WEBP' else 'JPG'} now.")
    for quality in (95, 92, 88, 82, 74, 64, 50, 38):
        data = _saved(image, kind, extra, quality)
        if len(data) <= limit:
            return data, kind
    while len(data) > limit and min(image.size) > 64:
        image = image.resize((round(image.width * 0.8), round(image.height * 0.8)), Image.LANCZOS)
        data = _saved(image, kind, extra, 70)
    notes.append(f"To fit, it had to come down to {image.width}x{image.height}.")
    return data, kind


def difference(a: bytes, b: bytes) -> float:
    """How different two pictures look, from 0 to 255, for tests."""
    one, two = (Image.open(io.BytesIO(d)).convert("RGB").resize((256, 256)) for d in (a, b))
    return sum(ImageStat.Stat(ImageChops.difference(one, two)).mean) / 3
