"""Changing pictures: that each job does what it says, and that he never says he's done one he hasn't."""
import io

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from captain import doing, jobs, learned, pictures
from captain.pictures import CantDo, Step, change, fit, measure
from tests.conftest import needs_meaning
from tests.test_discord import Picture, ids, room  # noqa: F401
from tests.test_local import nas  # noqa: F401
from tests.test_privacy import gemma, home, left_the_server  # noqa: F401


def scene(size=(400, 240), **how):
    """A plane on a runway, near enough."""
    w, h = size
    image = Image.linear_gradient("L").resize(size).point(lambda v: 90 + v // 2).convert("RGB")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, h * 0.7, w, h), fill=(70, 74, 68))
    draw.polygon([(w * 0.1, h * 0.55), (w * 0.8, h * 0.5), (w * 0.9, h * 0.55), (w * 0.8, h * 0.62), (w * 0.1, h * 0.62)], fill=(235, 236, 240))
    draw.rectangle((w * 0.74, h * 0.3, w * 0.8, h * 0.52), fill=(200, 40, 40))
    if how.get("dark"):
        image = image.point(lambda v: v // 4)
    if how.get("grain"):
        image = Image.fromarray(np.clip(np.asarray(image, float) + np.random.default_rng(1).normal(0, how["grain"], (h, w, 3)), 0, 255).astype("uint8"))
    if how.get("soft"):
        image = image.filter(ImageFilter.GaussianBlur(how["soft"]))
    return image


def saved(image, kind="JPEG", **more):
    out = io.BytesIO()
    image.save(out, kind, **{**({"quality": 92} if kind == "JPEG" else {}), **more})
    return out.getvalue()


def opened(done):
    return Image.open(io.BytesIO(done.data))


# Doing it --------------------------------------------------------------------------------------------------------------
def test_measuring_what_is_wrong():
    fine, dark, grainy, soft = (measure(scene(**how)) for how in ({}, {"dark": True}, {"grain": 14}, {"soft": 3}))
    assert dark.dark and not fine.dark and grainy.grain > 5 > 2 > fine.grain and soft.soft > 0.5 > fine.soft
    assert "dark" in dark.in_words() and "grainy" in grainy.in_words() and "soft" in soft.in_words()


@pytest.mark.parametrize("name,better", [("brighter", lambda was, now: now.light > was.light + 15), ("darker", lambda was, now: now.light < was.light - 10), ("blur", lambda was, now: now.soft > was.soft + 0.2)])
def test_simple_changes_do_what_they_say(name, better):
    was = scene()
    done = change(saved(was), [Step(name)])
    assert better(measure(was), measure(opened(done))) and done.after == done.before == was.size and len(done.did) == 1 and not done.notes


def test_more_and_less_of_it():
    light = [measure(opened(change(saved(scene(dark=True)), [Step("brighter", much)]))).light for much in (0.5, 1.0, 1.8)]
    assert light[0] < light[1] < light[2]


def test_cleaning_and_sharpening():
    grainy, soft = scene(grain=16), scene(soft=1.6)
    assert measure(opened(change(saved(grainy), [Step("cleaner")]))).grain < 0.4 * measure(grainy).grain
    assert measure(opened(change(saved(soft), [Step("sharper")]))).soft < measure(soft).soft - 0.08


def test_bigger_is_closer_to_the_truth_than_ordinary_stretching():
    truth = scene((960, 576))
    small = truth.resize((240, 144), Image.LANCZOS)
    done = change(saved(small), [Step("size", 1.0, ("times", 4))])
    gap = lambda image: float(((np.asarray(image.convert("RGB"), float) - np.asarray(truth, float)) ** 2).mean())
    assert done.after == (960, 576) and gap(opened(done)) < gap(small.resize((960, 576), Image.LANCZOS))
    assert done.did == ["took it from 240x144 to 960x576"]


@pytest.mark.parametrize("size,name,after", [((400, 240), "1080p", (1800, 1080)), ((240, 400), "1080p", (1080, 1800)), ((400, 240), "2K", (2400, 1440)), ((400, 225), "4K", (3840, 2160))])
def test_the_sizes_people_ask_for(size, name, after):
    assert fit(size, pictures.SIZES[name]) == after


def test_it_says_when_there_is_nothing_to_enlarge():
    with pytest.raises(CantDo, match="already 2000x1200, which is bigger than 1080p"):
        change(saved(scene((2000, 1200))), [Step("size", 1.0, ("1080p",))])
    smaller = change(saved(scene((2000, 1200))), [Step("size", 1.0, ("wide", 500))])
    assert smaller.after == (500, 300) and smaller.did == ["brought it down from 2000x1200 to 500x300"]


def test_enhancing_does_what_is_needed_and_owns_up_when_little_was():
    dark = change(saved(scene(dark=True)), [Step("enhance")])
    assert "lifted the shadows" in dark.did and "took it from 400x240 to 1600x960" in dark.did and measure(opened(dark)).light > 60
    fine = change(saved(scene((1900, 1140))), [Step("enhance")])
    assert "lifted the shadows" not in fine.did and fine.after == (1900, 1140)


def test_a_blue_sky_is_not_a_colour_cast_but_a_yellow_shirt_is():
    sky = scene()
    ImageDraw.Draw(sky).rectangle((0, 0, 400, 100), fill=(90, 150, 230))
    assert measure(sky).cast < 16
    lamps = Image.new("RGB", (400, 240), (95, 112, 150))          # a blue evening with warm lights in it is how it looked, not a fault
    ImageDraw.Draw(lamps).rectangle((0, 0, 60, 240), fill=(249, 236, 196))
    assert measure(lamps).cast == 0
    yellow = scene().point([min(255, round(v * g)) for g in (1.1, 1.0, 0.68) for v in range(256)])
    assert measure(yellow).cast > 16
    done = change(saved(yellow), [Step("balance")])
    assert measure(opened(done)).cast < measure(yellow).cast - 8 and "yellow tint" in done.did[0]


def test_turning_cropping_and_words():
    assert change(saved(scene()), [Step("turn", 1.0, (90,))]).after == (240, 400)
    assert change(saved(scene()), [Step("crop", 1.0, ((1, 1),))]).after == (240, 240)
    assert change(saved(scene()), [Step("crop", 1.0, ("left", 0.5))]).after == (200, 240)
    worded = change(saved(scene()), [Step("words", 1.0, ("happy birthday", "bottom"))])
    assert worded.did == ['put "happy birthday" on it'] and pictures.difference(saved(scene()), worded.data) > 1
    both = change(saved(scene()), [Step("grey"), Step("crop", 1.0, ((1, 1),))])
    assert both.did == ["cropped it square", "made it black and white"] and opened(both).mode == "L"


def test_what_it_was_is_kept():
    photo = scene()
    exif = photo.getexif()
    exif[0x010F], exif[0x0112] = "Canon", 6                       # who made the camera, and that it was held sideways
    exif.get_ifd(0x8825)[1] = "N"                                 # where it was taken
    done = change(saved(photo, exif=exif.tobytes(), dpi=(300, 300)), [Step("brighter")])
    kept = opened(done)
    assert kept.format == "JPEG" and done.after == (240, 400) and kept.getexif().get(0x010F) == "Canon" and kept.info["dpi"][0] == 300
    assert not kept.getexif().get(0x8825) and kept.getexif().get(0x0112, 1) == 1
    clear = scene().convert("RGBA")
    clear.putalpha(Image.linear_gradient("L").resize(clear.size))
    done = change(saved(clear, "PNG"), [Step("size", 1.0, ("times", 2)), Step("flip")])
    assert opened(done).format == "PNG" and opened(done).mode == "RGBA" and opened(done).size == (800, 480) and opened(done).getchannel("A").getextrema()[0] < 20
    assert "JPGs can't be see-through" in change(saved(clear, "PNG"), [Step("format", 1.0, ("JPEG",))]).notes[0]


def test_making_a_file_lighter_never_makes_it_heavier():
    """A 9 KB picture that had to be under 5 MB came back as 12 KB."""
    small = saved(scene((200, 120)))
    with pytest.raises(pictures.CantDo, match="already"):
        change(small, [Step("lighter file", 1.0, (5_000_000,))])
    big = saved(scene((1600, 960)), quality=95)
    assert len(change(big, [Step("lighter file")]).data) < len(big)


@needs_meaning
@pytest.mark.parametrize("text,both", [("make it black and white and flip it", {"grey", "flip"}), ("mirror it and turn it black and white", {"grey", "flip"}), ("rotate it and crop it square", {"turn", "crop"}), ("turn it black and white", {"grey"})])
async def test_two_things_in_one_breath(meaning, text, both):
    assert {step.name for step in doing.steps(text, (await meaning.of([learned.plainer(text)]))[0])} == both


@needs_meaning
@pytest.mark.parametrize("text,done", [("flip it the other way round", "flip"), ("turn this black and white and flip it the other way round", "flip"), ("mirror this for me", "flip"), ("turn it the other way up", "turn"), ("rotate it to the left", "turn")])
async def test_flipping_is_not_turning(meaning, text, done):
    names = [step.name for step in doing.steps(text, (await meaning.of([learned.plainer(text)]))[0])]
    assert done in names and not {"flip", "turn"} - {done} & set(names), names


def test_it_always_fits_on_discord():
    noisy = Image.effect_noise((1500, 1500), 90).convert("RGB")
    done = change(saved(noisy, "PNG"), [Step("contrast")], limit=900_000)
    assert len(done.data) <= 900_000 and any("too big for Discord as a PNG" in n for n in done.notes)
    lighter = change(saved(noisy), [Step("lighter file", 1.0, (200_000,))])
    assert len(lighter.data) <= 200_000 and lighter.did[0].startswith("got it down from")


def test_things_that_are_not_pictures_he_can_use():
    frames = [scene(), scene(dark=True)]
    out = io.BytesIO()
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:])
    for data, why in ((b"not a picture", "can't open"), (out.getvalue(), "animation"), (saved(Image.new("RGB", (6, 6))), "too tiny")):
        with pytest.raises(CantDo, match=why):
            change(data, [Step("enhance")])
    grey = Image.new("RGB", (400, 240), (128, 128, 128))
    with pytest.raises(CantDo, match="nothing there I could improve"):
        change(saved(grey), [Step("balance")])


# Knowing what they want ------------------------------------------------------------------------------------------------
async def want(meaning, text, picture=True):
    said = learned.plainer(text)
    return doing.read(said, (await meaning.of([said]))[0], picture)


@needs_meaning
@pytest.mark.parametrize("text,steps", [
    ("Dave enhance this", ["enhance"]), ("could you do something about how dim this came out", ["brighter"]), ("make this 4K for my telly", ["size"]), ("shot this one-handed, it's all smeary, can you sharpen it up", ["sharper"]),
    ("can you do this in black and white and make it square", ["crop", "grey"]), ("stick \"gone fishing\" on the bottom of it", ["words"]), ("need this as a png please", ["format"]), ("it's come out upside down, fix that", ["turn"]), ("get rid of all that grain mate", ["cleaner"])])
async def test_what_they_want_done(meaning, text, steps):
    found = await want(meaning, text)
    assert found.kind == "change" and sorted(s.name for s in found.steps) == sorted(steps), (text, found.kind, found.steps)


@needs_meaning
@pytest.mark.parametrize("text,kind", [("what plane is this then", "look"), ("does that look straight to you", "look"), ("take that bloke out of the background", "cannot"), ("put a party hat on the cat", "cannot"), ("draw me a duck in a hat", "make")])
async def test_what_is_not_a_change_he_can_make(meaning, text, kind):
    assert (await want(meaning, text)).kind == kind


@needs_meaning
@pytest.mark.parametrize("text", ["how does upscaling actually work", "I need to brighten my ideas up", "my telly's 4K", "that film was a bit dark", "harry's really sharp today", "the crop's failed again says my uncle, he's a farmer"])
async def test_talk_is_only_talk(meaning, text):
    found = await want(meaning, text, picture=False)
    assert found.kind != "change" or found.sure < 0.5 or not (doing.POINTS.search(text) or doing.PICTURE.search(text)), (text, found.kind, found.sure)


@pytest.mark.parametrize("text,size", [("in 4k", ("4K",)), ("to 1440p", ("2K",)), ("full hd please", ("1080p",)), ("800x600", ("exact", 800, 600)), ("1200 pixels wide", ("wide", 1200)), ("twice the size", ("times", 2)), ("3 times bigger", ("times", 3.0)), ("half the size", ("times", 0.5)), ("a cup of tea", ())])
def test_reading_a_size(text, size):
    assert doing._size(text) == size


def test_too_bright_now_means_less_of_it():
    did = (Step("brighter", 1.0), Step("sharper", 1.0))
    assert {s.name: s.much for s in doing.again(did, (Step("darker"),), "too bright now")} == {"brighter": 0.5, "sharper": 1.0}
    assert {s.name: s.much for s in doing.again(did, (), "that's a bit much")} == {"brighter": 0.5, "sharper": 0.5}
    assert {s.name: s.much for s in doing.again(did, (), "more")} == {"brighter": 1.5, "sharper": 1.5}
    assert [s.name for s in doing.again(did, (Step("grey"),), "now make it black and white")] == ["brighter", "sharper", "grey"]


# All the way through -----------------------------------------------------------------------------------------------------
def photo(image=None, name="IMG_1.jpg"):
    return Picture(id=next(ids), filename=name, content_type="image/jpeg", size=9000, data=saved(image or scene()))


@pytest.fixture
def able(home, meaning):  # noqa: F811
    home.bot.meaning = home.bot.captain.meaning = home.bot.keeper.meaning = meaning
    home.nas.parrot = lambda body: gemma("That's an A320, that.")
    return home


@needs_meaning
async def test_enhance_this(able):
    """What happened live: asked to enhance a picture, he described it, joked about something else and brought up Windows updates."""
    await able.tell("Tom", "Dave my windows update's stuck again")
    able.nas.chats.clear()
    able.world.asked.clear()
    message = await able.tell("Lewis", "Dave enhance this", files=[photo(scene(dark=True))])
    assert len(message.posted) == 1 and Image.open(io.BytesIO(message.posted[0].data)).size == (1600, 960)
    assert "1600x960" in message.replies[0] and "lifted the shadows" in message.replies[0].lower() and "indows" not in message.replies[0]
    assert not able.nas.chats and not able.world.asked, "no model that writes has any part in it, and the picture goes nowhere"


@needs_meaning
async def test_the_right_picture(able):
    mine, hers = scene((400, 240)), scene((480, 300))
    first = await able.tell("Lewis", "new wallpaper", files=[photo(mine)])
    await able.tell("Tom", "look at this one", files=[photo(hers)])
    assert Image.open(io.BytesIO((await able.tell("Lewis", "Dave turn that black and white")).posted[0].data)).size == (400, 240)          # his own, not the last one
    replied = await able.tell("Adam", "Dave make this one square", reply_to=first)
    assert Image.open(io.BytesIO(replied.posted[0].data)).size == (240, 240)
    assert not (await able.tell("Adam", "Dave I love a good photo of a plane")).posted


@needs_meaning
async def test_carrying_on_with_a_picture_starts_from_the_original(able):
    first = await able.tell("Lewis", "Dave brighten this up", files=[photo(scene(dark=True))])
    less = await able.tell("Lewis", "too bright now")
    light = lambda message: measure(Image.open(io.BytesIO(message.posted[0].data))).light
    assert light(less) < light(first)
    more = await able.tell("Lewis", "now make it black and white as well")
    assert more.posted and "black and white" in more.replies[0] and measure(Image.open(io.BytesIO(more.posted[0].data))).grey
    assert light(more) > measure(scene(dark=True)).light + 5, "still brightened, too"
    back = await able.tell("Lewis", "undo that")
    assert pictures.difference(back.posted[0].data, saved(scene(dark=True))) < 1 and not able.nas.chats
    chat = await able.tell("Lewis", "Dave what's the capital of Peru")
    assert not chat.posted and able.nas.chats


@needs_meaning
async def test_no_picture_and_he_asks_for_one(able):
    message = await able.tell("Lewis", "Dave enhance that photo")
    assert message.replies == ["Which picture? Post it here, or reply to it, and I'll have a go."] and not able.nas.chats


@needs_meaning
async def test_what_he_cannot_do_he_says_he_cannot(able):
    able.nas.parrot = None
    able.nas.replies = [gemma("There you go, I've put a hat on him."), gemma("Can't paint on it, mate. I can make the whole thing brighter or bigger, that's my lot.")]
    message = await able.tell("Lewis", "Dave put a party hat on him", files=[photo()])
    assert message.replies == ["Can't paint on it, mate. I can make the whole thing brighter or bigger, that's my lot."] and not message.posted
    asked = able.nas.chats[0]["messages"][-1]
    assert "you can't do that" in asked["content"] and not asked.get("images"), "it's what he can do that's in question, not what's in the picture"


@needs_meaning
async def test_he_cannot_set_an_alarm_either(able):
    able.nas.parrot = None
    able.nas.replies = [gemma("Done, I've set that for you."), gemma("I can't set reminders, mate. Your phone can.")]
    assert (await able.tell("Lewis", "Dave remind me at 5 to ring the vet")).replies == ["I can't set reminders, mate. Your phone can."]


@pytest.mark.parametrize("text,claims", [("There you go, I've enhanced it for you.", True), ("Here's your enhanced picture!", True), ("Done.", True), ("I'll remind you at five.", True), ("I'll have a look at that for you.", True), ("Hang on a sec.", True), ("I've booked the table.", True), ("Give me a sec while I look. I'll upscale it now.", True),
                                         ("I can't enhance that, but I could have a guess.", False), ("That's a lovely photo of an A320.", False), ("You could sharpen it in Photos.", False), ("I haven't set anything. Your phone can.", False), ("I'd make it brighter if I could.", False), ("If I could, it'd be a case of consider it done.", False)])
def test_catching_him_pretending(text, claims):
    assert doing.pretends(text) is claims, text


@pytest.mark.parametrize("text,off", [("Alright mate, I'll check that for you. I'll see what the weather is doing at Gatwick right now.", True), ("I'll find out and let you know.", True), ("Right, I'll check that again. A hexagon has six sides.", False), ("Give me a sec.", True), ("Yeah, mate.", False), ("It's 351.", False)])
def test_saying_he_will_check_and_then_not(text, off):
    """He only gets one reply, so "I'll check that for you" is a promise that he can't keep."""
    assert doing.puts_off(text) is off, text


@needs_meaning
async def test_looking_at_a_picture_brings_nothing_else_up(able):
    """A picture and a question about it are all that's needed. What was being talked about before isn't."""
    for line in ("my windows update's stuck", "tried turning it off", "still stuck on 30 percent", "I give up", "anyone about"):
        able.say("Tom", line)
    message = await able.tell("Lewis", "Dave what breed is this dog", files=[photo()])
    sent = able.nas.chats[-1]["messages"]
    assert message.replies and any(m.get("images") for m in sent) and "windows" not in str(sent).lower() and "Look at the attached" not in str(sent)


@needs_meaning
async def test_a_failure_is_admitted(able, monkeypatch):
    monkeypatch.setattr(pictures, "change", lambda *_: 1 / 0)
    message = await able.tell("Lewis", "Dave enhance this", files=[photo()])
    assert "fallen over" in message.replies[0] and not message.posted


def test_jobs_let_go_of_old_pictures():
    kept = jobs.Jobs()
    for person in range(6):
        kept.keep(1, person, jobs.Job("picture", "enhance", picture=b"x" * 15_000_000))
    assert sum(bool(job.picture) for job in kept.latest.values()) == 2 and kept.find(1, 5).picture
