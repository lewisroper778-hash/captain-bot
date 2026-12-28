"""Dave knows copies of his own photos, and nobody else's."""
import io
import random

import pytest
from PIL import Image, ImageEnhance, ImageOps

from captain import album
from captain.album import CLOSE, Album, wanted
from captain.album import PHOTOS as ALL

PHOTOS = tuple(p for p in ALL if p.kind not in ("wave", "song"))


@pytest.fixture(scope="module")
def book():
    return Album()


def saved(image, kind="JPEG", **options):
    out = io.BytesIO()
    image.convert("RGB").save(out, kind, **options)
    return out.getvalue()


def test_all_his_photos_are_there(book):
    assert len(book.photos) == len(ALL) == 15 and len(PHOTOS) == 13


@pytest.mark.parametrize("photo", PHOTOS, ids=lambda p: p.file)
def test_he_knows_altered_copies(book, photo):
    image = Image.open(photo.path).convert("RGB")
    width, height = image.size
    screenshot = Image.new("RGB", (width + 200, height * 2), "black")
    screenshot.paste(image, (100, height // 2))
    for version in (saved(image, quality=20), saved(image.resize((width // 4, height // 4))), saved(ImageOps.mirror(image)), saved(screenshot, "PNG"),
                    saved(ImageEnhance.Brightness(image).enhance(1.3)), saved(image.convert("L")), photo.path.read_bytes()):
        assert book.recognise(version) is photo


def test_other_pictures_are_not_him(book):
    for left_out in PHOTOS:             # a new photo of the same man in a similar pose still isn't one he can vouch for
        others = Album(tuple(p for p in PHOTOS if p is not left_out))
        assert others.recognise(left_out.path.read_bytes()) is None
        assert others.distance(Image.open(left_out.path))[0] > CLOSE + 0.04
    rng = random.Random(4)
    for size in (2, 3, 4, 5, 8):
        for _ in range(20):
            tiny = Image.new("RGB", (size, size))
            tiny.putdata([tuple(rng.randrange(256) for _ in range(3)) for _ in range(size * size)])
            assert book.recognise(saved(tiny.resize((320, 260), Image.Resampling.BICUBIC))) is None
    assert book.recognise(saved(Image.new("RGB", (300, 300), "grey"))) is None
    assert book.recognise(b"not a picture") is None


def test_every_photo_gets_a_turn(book):
    fresh = Album()
    mine = [p for p in PHOTOS if p.kind == "me"]
    first = [fresh.pick("me") for _ in mine]
    assert set(first) == set(mine) and fresh.pick("me") is not first[-1]
    assert fresh.pick("harry").kind == "harry" and fresh.pick("christmas").kind == "christmas"


@pytest.mark.parametrize("text,kind", [
    ("send us a selfie", "me"), ("show me a photo of you", "me"), ("what do you look like?", "me"), ("can I see a pic of yourself", "me"), ("selfie please", "me"),
    ("another selfie", "me"), ("send me your best photo", "me"), ("describe yourself", "me"), ("show us a picture of you and Harry", "harry"),
    ("can we see your husband", "harry"), ("show us what Harry got you for christmas", "christmas"), ("got a pic of you", "me"),
    ("send me a photo of the ECAM", None), ("what does the fault look like?", None), ("can you see the pic I sent you", None), ("show me a picture of a A350", None),
    ("I took a photo", None), ("who's Harry", None), ("sing us a song", "song"), ("are you real?", "wave"), ("show us your corner photo", "corner"), ("wave at us", "wave"),
    ("are you real sure about that limit", None), ("sing the praises of Airbus", None), ("sharp corner on the taxiway photo", None), ("send me the chart", None), ("look at this screenshot of your cockpit", None),
])
def test_knowing_when_someone_wants_to_see_him(text, kind):
    assert wanted(text) == kind
