"""Dave's own photos: picking one to send, and knowing them when someone posts one back.

He recognises copies of these exact pictures (resized, compressed, screenshotted, lightly cropped or mirrored).
It is a comparison of whole pictures, not of faces, so it can't identify real people or mistake a friend for him.
"""
from __future__ import annotations

import io
import logging
import random
import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageOps

log = logging.getLogger(__name__)
FOLDER = Path(__file__).with_name("album")
SIDE = 16
CLOSE = 0.25          # share of differing bits. Different photos of him are 0.30 or more apart, other pictures 0.35 or more.


@dataclass(frozen=True)
class Photo:
    file: str
    about: str
    kind: str = "me"

    @property
    def path(self) -> Path:
        return FOLDER / self.file


PHOTOS = (
    Photo("Dave_Selfie.jpg", "you laughing in a dark red sports jacket at home, with your gaming desk behind you"),
    Photo("Dave_Selfie_Airport.jpg", "you in a dark jacket with a coffee at an airport cafe, planes outside the window"),
    Photo("Dave_Selfie_Cafe.webp", "you in a cream blazer and white shirt outside a street cafe in the sun"),
    Photo("Dave_Selfie_Coffee.webp", "you in your purple hoodie with a white mug, on a misty tree-lined path"),
    Photo("Dave_Selfie_Football.webp", "you in a red shirt with a white collar at a park kickabout, the lads celebrating behind you"),
    Photo("Dave_Selfie_Market.webp", "you in a green jacket on a wet street with market stalls, looking unimpressed"),
    Photo("Dave_Selfie_Park.webp", "you grinning in a purple hoodie and grey T-shirt on a tree-lined path"),
    Photo("Dave_Selfie_Sofa.webp", "you relaxing on the sofa in the evening in your purple hoodie"),
    Photo("Dave_Selfie_Street.jpg", "you laughing in a navy hoodie on a sunny street of terraced houses"),
    Photo("Dave_Harry_Couple_Morning.webp", "you and your husband Harry by the window with a mug and a tartan blanket", "harry"),
    Photo("Dave_Harry_Couple_Sofa.webp", "you and your husband Harry cuddled up on the sofa under a blanket", "harry"),
    Photo("Dave_Christmas_Present.jpg", "you at Christmas in a Santa hat with the pink toy laptop Harry bought you, and Harry laughing behind you", "christmas"),
)

SHOW = r"(?:send|show|post|share|give|drop|gimme|got|see|have|take)"
PICTURE = r"(?:selfie|selfies|photo|photos|pic|pics|picture|pictures|pickie|snap)"
ASKS = [
    re.compile(rf"\b{SHOW}\b.{{0,30}}\b{PICTURE}\s+(?:of|with)\s+.{{0,15}}\b(?:you|yourself|ya|u|harry|husband|dave)\b", re.I),
    re.compile(rf"\b{SHOW}\b.{{0,20}}\b(?:your|ur|a|another|us)\s+(?:\w+\s+)?selfies?\b", re.I),
    re.compile(rf"\b{SHOW}\b.{{0,20}}\b(?:your|ur)\s+(?:\w+\s+)?{PICTURE}\b", re.I),
    re.compile(rf"^\W*(?:(?:another|new|a)\s+)?(?:selfie|{PICTURE}\s+of\s+(?:you|yourself|you\s+and\s+harry))\W*(?:please|pls|then)?\W*$", re.I),
    re.compile(r"\bwhat\s+(?:do|does)\s+(?:you|u|ya|dave)\s+(?:actually\s+|really\s+)?look\s+like\b", re.I),
    re.compile(r"\bdescribe\s+(?:yourself|what\s+you\s+look\s+like)\b", re.I),
    re.compile(r"\bshow\s+(?:us|me)\s+(?:yourself|your\s+face|what\s+you\s+look\s+like)\b", re.I),
    re.compile(r"\b(?:show|see|send)\b.{0,20}\b(?:harry|your\s+husband|what\s+harry\s+got\s+you|your\s+christmas\s+present)\b", re.I),
]
NOT_ASKS = re.compile(r"\b(?:of\s+(?:the|a|an|my|our|his|her|their)\b|screenshot|ecam|cockpit|aircraft|plane|mcdu|chart)", re.I)


def wanted(text: str) -> str | None:
    """'me', 'harry' or 'christmas' if someone is asking to see him."""
    if NOT_ASKS.search(text) or not any(p.search(text) for p in ASKS):
        return None
    if re.search(r"\b(?:christmas|xmas|present|laptop|santa)\b", text, re.I):
        return "christmas"
    return "harry" if re.search(r"\b(?:harry|husband|couple|both)\b", text, re.I) else "me"


def _trim(image: Image.Image) -> Image.Image:
    """Cut off plain borders, like the black bars around a phone screenshot."""
    corner = Image.new("RGB", image.size, image.getpixel((0, 0)))
    box = ImageChops.difference(image, corner).convert("L").point(lambda v: 255 if v > 24 else 0).getbbox()
    if box and (box[2] - box[0]) * (box[3] - box[1]) > 0.15 * image.width * image.height:
        return image.crop(box)
    return image


def _print(image: Image.Image) -> int:
    """512 bits: is each patch brighter than the one to its right, and than the one below."""
    small = image.convert("L").resize((SIDE + 1, SIDE + 1), Image.Resampling.BOX).tobytes()
    bits = 0
    for y in range(SIDE):
        for x in range(SIDE):
            here = small[y * (SIDE + 1) + x]
            bits = bits << 2 | (here > small[y * (SIDE + 1) + x + 1]) << 1 | (here > small[(y + 1) * (SIDE + 1) + x])
    return bits


def _crops(image: Image.Image):
    yield image
    width, height = image.size
    for scale in (0.92, 0.84, 0.76):
        w, h = int(width * scale), int(height * scale)
        for fx in (0, 0.5, 1):
            for fy in (0, 0.5, 1):
                left, top = int((width - w) * fx), int((height - h) * fy)
                yield image.crop((left, top, left + w, top + h))


class Album:
    def __init__(self, photos: tuple[Photo, ...] = PHOTOS, shuffle=random.shuffle):
        self.photos = tuple(p for p in photos if p.path.is_file())
        self.shuffle = shuffle
        self.bags: dict[str, list[Photo]] = {}
        self.last: dict[str, Photo] = {}
        self.prints: list[tuple[int, Photo]] = []
        for photo in self.photos:
            with Image.open(photo.path) as image:
                image = image.convert("RGB")
                image.thumbnail((400, 400))
            for crop in _crops(image):
                self.prints.append((_print(crop), photo))

    def pick(self, kind: str) -> Photo | None:
        """A different one each time, until they've all been seen."""
        choices = [p for p in self.photos if p.kind == kind] or [p for p in self.photos if p.kind == "me"]
        if not choices:
            return None
        bag = self.bags.setdefault(kind, [])
        if not bag:
            bag.extend(choices)
            self.shuffle(bag)
            if len(bag) > 1 and bag[-1] is self.last.get(kind):
                bag[0], bag[-1] = bag[-1], bag[0]
        self.last[kind] = bag.pop()
        return self.last[kind]

    def distance(self, image: Image.Image) -> tuple[float, Photo | None]:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((400, 400))
        trimmed = _trim(image)
        best, found = 1.0, None
        for view in (image, trimmed, ImageOps.mirror(trimmed)):
            mark = _print(view)
            for other, photo in self.prints:
                share = (mark ^ other).bit_count() / (2 * SIDE * SIDE)
                if share < best:
                    best, found = share, photo
        return best, found

    def recognise(self, data: bytes) -> Photo | None:
        try:
            with Image.open(io.BytesIO(data)) as image:
                share, photo = self.distance(image)
        except (OSError, ValueError, Image.DecompressionBombError):
            return None
        return photo if share <= CLOSE else None
