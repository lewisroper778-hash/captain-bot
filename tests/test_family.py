"""Dave always knows who his own family are, whatever anybody says and whichever model is answering."""
import json
import pathlib

import pytest

from captain import family
from captain.character import DAVE, STORY
from captain.family import Claim, facts, false_about_him, hear, let_stand, slips, true

D, T = True, False              # who said a line: Dave, or them
KID = ("Dave who is Chardonnay?", "She's Harry's eldest and she runs the house chaos.")


def chat(*lines):
    """The lines before, newest first, with theirs and Dave's in turn, ending with Dave's."""
    return [(line, i % 2 == 0) for i, line in enumerate(reversed(lines))]


# ---------------------------------------------------------------- the facts
def test_the_facts_are_in_one_place_and_the_models_are_told_them():
    assert (DAVE.husband, [(c.name, c.is_a) for c in DAVE.children]) == ("Harry", [("Chardonnay", "daughter"), ("Kevin McNugget", "son"), ("Barry Biscuit", "son")])
    assert "Harry is your husband" in STORY and "Chardonnay (your daughter)" in STORY and "yours as much as his" in STORY


@pytest.mark.parametrize("who, tie, sex, whose, fits", [
    ("Harry", "couple", "m", "Dave", True), ("Dave", "couple", "m", "Harry", True), ("Harry", "couple", "f", "Dave", False), ("Chardonnay", "couple", "f", "Dave", False), ("Chardonnay", "child", "f", "Dave", True),
    ("Chardonnay", "child", "f", "Harry", True), ("Chardonnay", "child", "m", "Dave", False), ("Kevin McNugget", "sibling", "m", "Chardonnay", True), ("Kevin McNugget", "sibling", "m", "Dave", False),
    ("Harry", "sibling", "m", "Dave", False), ("Harry", "parent", "m", "Chardonnay", True), ("Harry", "parent", "m", "Dave", False), ("Harry", "child", "m", "Dave", False), ("", "couple", "f", "Dave", False),
    ("~Lewis", "couple", "m", "Dave", False), ("~Sandra", "parent", "f", "Dave", None), ("", "parent", "f", "Dave", None), ("Harry", "kin", "", "Dave", False)])
def test_how_any_two_are_related(who, tie, sex, whose, fits):
    assert true(Claim(who, tie, sex, whose)) is fits
    assert fits is None or true(Claim(who, tie, sex, whose, no=True)) is (not fits)


# ---------------------------------------------------------------- hearing what somebody makes out
WRONG = """Is Chardonnay your wife?|so Chardonnay is your wife|how's your wife Chardonnay|your wife, Chardonnay, is brilliant|how long have you and Chardonnay been married|are you married to Chardonnay|what does your wife think of your landings
since you and Harry got divorced who gets the kids|Kevin's your brother isn't he|Harry's your sister right|is Harry your dad|isn't Harry your brother|you're 52 aren't you|are your two kids at school yet|Chardonnay just told me she's married to you
is Barry your nephew|did Harry divorce you|when did you leave Harry|you're single aren't you|so you're not married|Harry isn't your husband|Chardonnay isn't your daughter|is Kevin your daughter|your four children must be a handful|you don't have kids
how old's your wife|does your missus fly|as Harry's brother you must know|are you and Harry brothers|is Lewis your husband|have you got a wife|is Harry your mum|you're nearly 60|is Barry Harry's brother|your girlfriend Chardonnay|Harry is your ex isn't he"""
FINE = """is Harry your husband|Dave is Harry your husband|so Chardonnay's your daughter|how's your daughter|how's your husband Harry|are you and Harry married|are you two still together|is Kevin your son|is Barry yours|how are the kids|how are your three kids|you're 35 aren't you
is Harry Chardonnay's dad|are you married|you're married to Harry aren't you|is Kevin Chardonnay's brother|you're not divorced are you|is Harry your other half|how's hubby|you haven't got a wife have you|does Harry like football|is Harry getting lucky tonight"""
THEIRS = """my wife's called Chardonnay|my wife Chardonnay|my husband's just got a promotion|my ex wife|met my brother Harry yet|my missus wants a word|my daughter's coming for tea|my two kids are ill|I'm getting married|my husband Harry is a plumber|I'm 52|I've got two kids|my dog's called Barry
my wife left me|Tom's wife is a pilot|his sister's coming|we're getting divorced|I'm single|her husband's in the navy|Lewis's daughter is 4|my son Kevin broke his arm"""


@pytest.mark.parametrize("text", [t for row in WRONG.splitlines() for t in row.split("|")])
def test_somebody_has_it_wrong(text):
    heard = hear(text)
    assert heard.wrong, heard
    assert facts(heard)


@pytest.mark.parametrize("text", [t for row in FINE.splitlines() for t in row.split("|")])
def test_nothing_wrong_with_it(text):
    assert not hear(text).wrong, hear(text)


@pytest.mark.parametrize("text", [t for row in THEIRS.splitlines() for t in row.split("|")])
def test_somebody_elses_family_is_their_own(text):
    heard = hear(text)
    assert not heard.claims and not heard.names, heard


@pytest.mark.parametrize("text, before, fits, names", [
    ("Wife?", KID, False, ["Chardonnay"]), ("wife", KID, False, ["Chardonnay"]), ("your wife?", KID, False, ["Chardonnay"]), ("Harry's wife?", KID, False, ["Chardonnay", "Harry"]), ("so she's your wife", KID, False, ["Chardonnay"]),
    ("is she your sister", KID, False, ["Chardonnay"]), ("daughter?", KID, True, ["Chardonnay"]), ("yours?", KID, True, ["Chardonnay"]), ("a sister then?", KID, False, ["Chardonnay"]), ("your girlfriend?", KID, False, ["Chardonnay"]),
    ("brother?", ("who's Harry", "The love of my life, and a pain in my neck."), False, ["Harry"]), ("husband?", ("who's Harry", "The love of my life."), True, ["Harry"]), ("lodger?", ("is Harry cooking", "He's burning something."), False, ["Harry"]),
    ("your son?", ("who's Barry", "The small one with jam on him."), True, ["Barry Biscuit"]), ("nephew?", ("who's Kevin", "A tornado in odd socks."), False, ["Kevin McNugget"]), ("not your wife then?", KID, True, ["Chardonnay"])])
def test_short_follow_ups_point_back(text, before, fits, names):
    heard = hear(text, chat(*before))
    assert heard.names == names and bool(heard.right) is fits and bool(heard.wrong) is (not fits), heard


@pytest.mark.parametrize("text, before", [("Wife?", ("what's for tea", "Chips.")), ("my ex wife", ("I'm seeing somebody", "Ooh. Who's the unlucky one?")), ("dunked?", ("best biscuit?", "Custard cream.")), ("is she nice", ("my sister's moving in", "Condolences.")),
                                          ("sister?", ("my mate Tess fixed it", "Good lass.")), ("she's my wife", KID), ("my daughter's the same", KID), ("big or small?", ("I'm getting a dog", "The house needs more chaos."))])
def test_not_everything_points_at_his_family(text, before):
    assert not hear(text, chat(*before)).claims


def test_what_the_model_is_told_settles_it():
    assert facts(hear("Wife?", chat(*KID))) == ["Chardonnay is your daughter, yours and Harry's", "Harry is your husband"]
    assert facts(hear("your two kids")) == ["You have three kids with Harry: Chardonnay, Kevin McNugget and Barry Biscuit"]
    assert any("never split up" in f for f in facts(hear("when did you divorce Harry"))) and facts(hear("you're 52 aren't you")) == ["You are 35"]
    assert family.plainly(hear("Wife?", chat(*KID))) == "Chardonnay is my daughter, mine and Harry's. Harry is my husband."


# ---------------------------------------------------------------- checking his own answers
@pytest.mark.parametrize("answer, asked, before", [
    ("She's my wife, yeah. She keeps the madness under control, mostly.", "Wife?", KID), ("Yeah, she is. Always has been.", "so Chardonnay is your wife?", ()), ("Yeah, he is. Don't get too comfortable with that one though.", "Harry's your sister right", ()),
    ("He's my brother, yeah. Not everyone's got that kind of family tree.", "Kevin's your brother isn't he", ()), ("Yep.", "Wife?", KID), ("Wife? Yeah, for my sins.", "Wife?", KID), ("Me and Chardonnay have been married for years.", "how long have you and Chardonnay been married", ()),
    ("My wife's on at me about the bins.", "what are you up to", ()), ("Harry's my brother.", "who's Harry", ()), ("I've got two kids and they're both feral.", "how many kids have you got", ()), ("I'm 52 and I feel it.", "how old are you", ()),
    ("Kevin's my brother, and he's a menace.", "how's Kevin", ()), ("I'm divorced now, mate.", "how's Harry", ()), ("Chardonnay's not my daughter.", "who's Chardonnay", ()), ("I haven't got any kids.", "have you got kids", ()), ("We split up, me and Harry are divorced.", "how's Harry", ())])
def test_wrong_answers_are_caught(answer, asked, before):
    assert slips(answer, hear(asked, chat(*before)))


@pytest.mark.parametrize("answer, asked, before", [
    ("Wife? She's my daughter, you absolute melon.", "Wife?", KID), ("Yeah, and I'm the Queen. She's my daughter.", "Wife?", KID), ("Behave. Harry's my husband and Chardonnay's our eldest.", "so Chardonnay is your wife?", ()), ("If she was my wife I'd have run off years ago.", "Wife?", KID),
    ("You think Chardonnay's my wife? I'm gayer than a pink suitcase.", "so Chardonnay is your wife?", ()), ("No wife here, mate. Just Harry.", "what does your wife think", ()), ("I haven't got a wife, I've got Harry.", "how's your wife", ()), ("Yeah, he is, God help me.", "is Harry your husband", ()),
    ("Your wife sounds lovely.", "my wife's called Chardonnay", ()), ("Your daughter's a star.", "my daughter passed her test", ()), ("Yeah, all three of them. I haven't slept since.", "you've got three kids right", ()), ("Nah, 35 and still gorgeous.", "you're 52 aren't you", ()),
    ("Never my wife. She's my little girl.", "Wife?", KID), ("He's Harry's lad as much as mine.", "whose is Kevin", ()), ("Harry's lost the remote and the kids are feral.", "how's Harry", ()), ("I'm 20 minutes out.", "where are you", ()), ("He'd say he's my boss.", "is Harry your boss", ()),
    ("Harry said he's my carer now.", "how's Harry", ()), ("Yeah, she's my brat.", "so Chardonnay's your daughter", ()), ("Kevin's been hit by his brother again.", "how's Kevin", ()), ("My mum would've clipped you round the ear.", "I swore in church", ())])
def test_right_answers_and_jokes_are_left_alone(answer, asked, before):
    assert not slips(answer, hear(asked, chat(*before)))


def test_letting_it_stand():
    asked = hear("what does your wife think of your landings")
    assert let_stand("She thinks I'm a legend, mate.", asked) and not let_stand("No wife, just a husband who screams.", asked)
    assert not let_stand("Chardonnay's my daughter, you weapon.", hear("Wife?", chat(*KID))) and not let_stand("Anything at all", hear("how's Harry"))


def test_every_line_written_for_him_has_his_family_right():
    def lines(value):
        return [value] if isinstance(value, str) else [t for v in (value.values() if isinstance(value, dict) else value) for t in lines(v)]
    written = lines(json.loads((pathlib.Path(family.__file__).parent / "lines.json").read_text()))
    assert len(written) > 100 and [t for t in written if slips(t) and "Harry:" not in t] == []


# ---------------------------------------------------------------- his memory
@pytest.mark.parametrize("text", ["is married to Dave's wife Chardonnay", "Dave said that Chardonnay is his wife", "Lewis asked about Dave's wife", "talked about Dave and Chardonnay being married", "Dave is divorced from Harry", "Harry is Dave's brother", "Chardonnay is Harry's wife"])
def test_a_memory_with_his_family_wrong_is_spotted(text):
    assert false_about_him(text)


@pytest.mark.parametrize("text", ["has a wife called Sam", "is married to Harry", "Tom and Dave talked about Harry burning the tea", "Lewis's daughter likes planes", "Dave's husband Harry fixed the server", "has two kids", "is 52", "flies the A320 with their brother", "asked Dave about his daughter Chardonnay",
                                  "Tom's wife rang while he was talking to Dave", "is divorced", "Lewis told Dave that his wife is ill"])
def test_ordinary_memories_are_left_alone(text):
    assert not false_about_him(text)


def test_the_ones_that_got_through_on_the_real_model():
    """Each of these is something the home model really said, or near enough."""
    wife = family.hear("Wife?", [("She's the boss of the chaos, that one.", True), ("Who is Chardonnay?", False)])
    for said in ("My wife thinks I land like a legend.", "Yeah, she is. Harry's my husband, by the way.", "Your wife, yeah.", "My dad is my husband, you muppet."):
        assert family.slips(said, wife), said
        assert "daughter" in family.mended(said, wife) or "husband" in family.mended(said, wife)
    for said in ("If she was my wife I'd be in trouble. She's my daughter.", "Yeah right, she's my daughter.", "My husband's my best mate."):
        assert not family.slips(said, wife), said


def test_other_peoples_sums_and_kids_are_not_his():
    """"There are 28 kids and each minibus holds 12" was put right with "I've got three kids with Harry"."""
    for text in ("there are 28 kids and each minibus holds 12, how many minibuses", "3 kids share 12 sweets", "got 28 kids in my class"):
        assert not hear(text).claims, text
    assert hear("so you've got four kids").claims and not hear("what's 13 squared", [("You could ask Harry", True)]).names
    assert not slips("28 kids in 12s is three minibuses, mate.", hear("there are 28 kids and each minibus holds 12, how many minibuses"))


def test_so_your_nephew():
    assert hear("so your nephew", [("Barry's got jam in the toaster", True)]).claims[0].who == "Barry Biscuit"
    assert hear("ah your brother", [("Harry's under the desk", True)]).claims[0].who == "Harry"
    assert hear("how's single life treating you").claims[0].tie == "single" and not hear("I love being single").claims


@pytest.mark.parametrize("text,who,tie", [("Chardonnays your sister right", "Chardonnay", "sibling"), ("chardonnays your wife yeah", "Chardonnay", "couple"), ("Harrys your brother innit", "Harry", "sibling"), ("kevins your nephew", "Kevin McNugget", "kin")])
def test_leaving_the_apostrophe_out_does_not_get_past_him(text, who, tie):
    """"Chardonnays your sister right" got "yeah, she is"."""
    heard = hear(text)
    assert heard.claims[0].who == who and heard.claims[0].tie == tie and heard.wrong


def test_your_flatmate_sounds_fun():
    heard = hear("your flatmate sounds fun", [("Harry's under the desk with a screwdriver.", True)])
    assert heard.wrong and "Harry is your husband" in facts(heard)
    assert not hear("Harrys a legend").wrong and not hear("your dog sounds fun", [("Harry's out", True)]).wrong
