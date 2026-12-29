"""His name, spelled any old how and anywhere in a message, and the difference between talking to him and about him."""
import pytest

from captain import names

NAMES = {"Dave", "captain", "skipper", "Dodgy Dave"}
TO = """Dave has Harry got you under the thumb|Dave has Gaz been on|Dave does Harry like football|Dave does Harry know you're on here again|Dave is Harry getting lucky tonight|Dave can Harry fix my pc|what would you do dave if it was you|Dave how are you|How are you Dave|dave, how are you?|Dvae what do you think|Oi Dave you about|What do you reckon Dave?|Captain Dave what do you think|Captain what do you think|Skipper you there|DAVE|Dav you about|daev|Davee help|what do you reckon dave|so dave what's the plan
yo dave|dave?|hey, dave how are you|right then dave what we doing|my sim's broken dave can you help|can you help me dave with my a320|thanks dave|@Dave hi|davey boy|well dave I don't know about that|honestly dave you're a prat|u ok dave|dave dave dave|what you up to dave|what's it like dave
who are you with dave|what are you on about dave|what do you know dave|what did you say dave|why not dave|I hope not dave|Dave never mind|Dave will it rain|Dave can a cat swim|Dave could the wing come off|Dave would my car make it to leeds|Dave should these be in the fridge|Dave did you see that|Dave is the A320 better?|Dave thoughts?|Dave got any tips|yes I did dave|I love you dave|happy birthday dave from all of us
DAAAAVE|captian you there|skiper help|aye aye captain|what do you think captain|cheers skipper|long day Dave. feet are killing me|nice one Dave!! did you see that|do you reckon dave|looking good dave lad|Dave I've bought a parrot|what have you got dave|dave 😂|no idea what you're on about dave|I give up dave
right I'm off to bed, night Dave|you alright dave|come on dave|good luck with that dave|that was awful dave|it's over dave|is it hard to fly dave|Dave Tom says you're wrong|what's that for dave|who asked you dave|cap, quick one|cheers skip|hey cap you there|call yourself a captain Dave, you couldn't find Leeds|you about Dave? got a minute""".replace("\n", "|").split("|")
ABOUT = """Dave has Harry round his little finger|Dave is Harry's husband|Dave does Airbus better than anyone|Dave did Harry a favour|can you ask dave if he can help you|I think dave is wrong|does dave know|Dave's a legend|I was talking to dave earlier|me and dave went|tell dave to shut up|I love dave's jokes|Dave said no|Dave and Tom are late|I blame Dave|with Dave|I told Dave|it was Dave|that's Dave|what do you think of dave|what's up with dave|how about dave|who told dave
how well do you know dave|poor old dave|if dave comes we're full|yesterday dave said it'd be fine|where's dave|have you seen dave|I went to the pub with Dave. he was late|Dave is great|Dave was right|Dave had a laugh about it|my mate Dave, he's great|did dave fix it|can someone ask dave|Dave just told me|what happened to dave
I love Dave|why do you hate dave|thanks to dave we crashed""".replace("\n", "|").split("|")
NOBODY = """the captain said hello|he's a good captain|captain obvious strikes again|I want to be captain|save me a seat|date night tonight|the first captain I ever met|dove in the pool|dare you to|my skipper's a nightmare|no names here|skip this song|captain america is on|the caption's wrong|slipper socks|skip the intro|cap it at ten|no cap|I'll skip lunch
I have no idea|gave it a go|the cave was dark|a big wave|dive in|it's a rave|Dale's coming|two captains|certain about that|contain yourself""".replace("\n", "|").split("|")


@pytest.mark.parametrize("wanted, texts", [("to", TO), ("about", ABOUT), ("", NOBODY)])
def test_who_a_name_is_for(wanted, texts):
    assert [t for t in texts if names.read(t, NAMES).how != wanted] == []


def test_every_single_slip_of_the_finger():
    """Every way of getting one letter of his name wrong, unless it makes another word."""
    made = set()
    for i in range(5):
        made |= {"dave"[:i] + c + "dave"[i:] for c in "abcdefghijklmnopqrstuvwxyz"}                            # one too many
        made |= {"dave"[:i] + "dave"[i + 1:]} if i < 4 else set()                                               # one missing
        made |= {"dave"[:i] + "dave"[i + 1] + "dave"[i] + "dave"[i + 2:]} if i < 3 else set()                   # two swapped
    known = {w for w in made if names.meant(w, "dave")}
    assert {"dav", "dvae", "daev", "davee", "ddave", "dabve", "dae", "dve"} <= known and not {"ave", "wdave"} & known        # the first letter has to be there, or half the dictionary would do
    assert len(known) > 0.75 * len(made)


def test_real_words_and_real_people_are_left_alone():
    for word in "have gave save cave wave rave pave dove dive date dare dame dale daze dane daves day dad dan dev david captains caption certain contain curtain slipper skipped".split():
        assert not any(names.meant(word, n) for n in ("dave", "captain", "skipper")), word
    assert names.read("Davy are you coming", NAMES).how == "to" and names.read("Davy are you coming", NAMES, ["Davy Jones", "Tess"]).how == ""


def test_his_name_is_put_right_and_taken_out():
    found = names.read("Dvae what do you think", NAMES)
    assert (found.text, found.rest, found.typed) == ("Dave what do you think", "what do you think", "Dvae")
    assert names.read("my sim's broken dave can you help", NAMES).rest == "my sim's broken can you help" and names.read("can you help me, dave, with this?", NAMES).rest == "can you help me, with this?"
    assert names.read("my brother Davey's getting married", NAMES).text == "my brother Davey's getting married"          # not something to correct, or he'd remember the wrong name
    assert names.read("Dave run `dvae --help`", NAMES).text == "Dave run `dvae --help`"                                  # nor is code


def test_other_names_are_only_corrected_when_it_is_obvious():
    assert names.read("Rxe you there", {"Rex", "captain"}).how == "" and names.read("Mavreick you there", {"Maverick"}).how == "to" and names.read("Maverik you there", {"Maverick"}).how == ""
