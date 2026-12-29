"""Reading the room: who a message is for, what's meant by it, and when he should keep out of it. Every case marked "real" is something Gemma, or the bot, got wrong."""
import asyncio
import datetime as dt
import time

import pytest

from captain import social
from captain.captain import Line
from captain.persona import EXAMPLES, examples_for
from captain.recall import ENOUGH
from tests.conftest import say
from tests.test_discord import room  # noqa: F401
from tests.test_local import nas  # noqa: F401
from tests.test_privacy import LEWIS, TOM, gemma, home, left_the_server  # noqa: F401

NAMES = {"Dave", "captain", "skipper", "Dodgy Dave"}
DAY = 86400


def chat(*lines):
    return [Line(who, text, who == "Dave") for who, text in (line.split(": ", 1) for line in lines)]


# ---------------------------------------------------------------- who is it for?
@pytest.mark.parametrize("text", ["not a great day today Dave", "right I'm off to bed, night Dave", "change the record Dave", "call yourself a captain Dave, you couldn't find Leeds with a map", "what time is it Dave?", "cheers Dave", "night captain", "WE WON THE CUP DAVE GET IN"])
def test_nobody_types_the_comma(text):
    assert social.called_by_name(text, NAMES)                                       # real: these were ignored


@pytest.mark.parametrize("text", ["I was with Dave", "me and Dave", "I love Dave", "he's a good captain", "I blame Dave", "my mate Dave, he's great", "that's Dave", "the captain said hello", "I told Dave", "it was Dave"])
def test_talking_about_him_is_not_talking_to_him(text):
    assert not social.called_by_name(text, NAMES)


def test_he_answers_when_somebody_turns_to_him():
    assert all(social.asked_about(t, NAMES) for t in ("ask Dave, he'll know", "what does Dave think?", "Dave'll know", "where's Dave when you need him", "is Dave awake"))
    assert not any(social.asked_about(t, NAMES) for t in ("get Dave a pint", "ask the captain", "Dave was funny last night", "I asked Dave out"))


def test_who_a_line_is_for():
    people = {"Ben", "Will", "Kit Smith", "Leo"}
    for text, who in (("Ben, you on tonight?", "Ben"), ("Ben you on tonight?", "Ben"), ("cheers Kit", "Kit Smith"), ("kit can you lend me a fiver", "Kit Smith"), ("Will, you on?", "Will"), ("are you coming, Will?", "Will"), ("good night Ben", "Ben")):
        assert social.meant_for(text, people) == who, text
    for text in ("Ben's got a new car", "will you be on later?", "Ben did it again", "Leo is a prat", "I told Leo about it", "what's for tea"):
        assert social.meant_for(text, people) == "", text


async def test_he_keeps_out_of_it_when_they_turn_to_somebody_else(home):  # noqa: F811
    home.nas.replies = [gemma("Evening all."), gemma("Go on then."), gemma("Me too.")]
    await home.bot.on_message(home.say("Tom", "anyone about"))                       # so he knows Tom is there
    await home.tell("Lewis", "Dave, evening")
    message = await home.tell("Lewis", "Tom, you on tonight?")                      # real: he used to answer this, because Lewis had just been talking to him
    assert not message.replies
    await home.tell("Lewis", "Dave, evening again")
    assert (await home.tell("Lewis", "I'm starving")).replies                       # carrying on with him still works


async def test_he_waits_for_the_rest_of_it(home):  # noqa: F811
    home.bot.patience = 0.6
    home.nas.replies = [gemma("Oven chips again?")]
    first = home.say("Lewis", "Dave")
    waiting = asyncio.create_task(home.bot.on_message(first))
    await asyncio.sleep(0.1)
    second = home.say("Lewis", "my tea's gone cold")
    await home.bot.on_message(second)
    await waiting
    assert not first.replies and second.replies == ["Oven chips again?"]
    sent = str(home.nas.chats[0]["messages"][-1]["content"])
    assert "my tea's gone cold" in sent and str(home.nas.chats[0]).count("Lewis: Dave") <= 1 and len(home.nas.chats) == 1        # one answer to the two of them
    home.nas.replies, home.nas.chats[:] = [gemma("What?")], []
    alone = home.say("Lewis", "Dave?")
    await home.bot.on_message(alone)
    assert alone.replies == ["What?"]                                               # nothing else came, so he answers


async def test_thanks_gets_a_nod_but_never_when_somebody_is_upset(home):  # noqa: F811
    home.nas.replies = [gemma("Turn it off and on.")]
    await home.tell("Lewis", "Dave, my lamp's bust")
    thanks = await home.tell("Lewis", "cheers mate")
    assert thanks.reactions and not thanks.replies and len(home.nas.chats) == 1
    home.nas.replies = [gemma("I'm so sorry, mate."), gemma("Any time.")]
    await home.tell("Lewis", "Dave, my nan died this morning")
    after = await home.tell("Lewis", "thanks mate")
    assert after.replies == ["Any time."] and not after.reactions


# ---------------------------------------------------------------- what do they mean?
@pytest.mark.parametrize("who, before, text, name, says", [
    ("Kit", ("Ben: brown sauce on a bacon roll is elite", "Kit: it's ketchup or nothing, you animal", "Ben: you don't get a vote"), "Dave, settle this. who's right, me or Ben?", "sides", 'Ben said "brown sauce on a bacon roll is elite"'),
    ("Sam", ("Sam: I'd rather fight one horse sized duck", "Gaz: hundred duck sized horses, easy"), "Dave who wins this argument", "sides", "Gaz said"),
    ("Ben", ("Sam: I'm getting a dog", "Jo: I'm getting a tattoo"), "Dave, which one of them is going to regret it first?", "sides", '"Them" means Sam and Jo'),
    ("Kit", ("Kit: my car's failed its MOT", "Ben: mine passed, smug face"), "Dave, tell him to shut it", "telling", '"Him" means Ben'),
    ("Ben", ("Kit: I've stacked the 737 again", "Ben: that's four", "Kit: three, one was the tug driver's fault"), "Dave, have you heard this lad's excuses?", "pointing", 'Take the mick out of Kit'),
    ("Sam", (), "Dave, you're about as much use as a glass hammer", "teasing", "comeback about Sam"),
    ("Ben", (), "Dave, your landings are so hard they show up on the Richter scale", "teasing", "comeback"),
    ("Kit", (), "Dave, being serious for a sec. should I tell my boss I'm looking at other jobs?", "serious", "no jokes"),
    ("Jo", (), "Dave, I passed my driving test first time!!", "mood", "pleased"),
    ("Ben", (), "Dave, Boeing build a far better plane than Airbus and you know it", "disagrees", "Airbus over Boeing"),
    ("Jo", (), "I reckon learning to cook is a waste of time when Deliveroo exists. agree?", "agree?", "Don't agree just to be nice"),
    ("Jo", (), "not a great day today Dave", "low", "don't guess: ask Jo"), ("Ben", (), "right I'm off to bed, night Dave", "leaving", "say bye"), ("Sam", (), "Dave this STILL WONT WORK ffs", "frustrated", "frustrated"),
    ("Sam", (), "Oh brilliant, another Windows update", "moaning", "moan along"), ("Jo", (), "Dave, roast me", "roast", "asked for it"), ("Gaz", ("Gaz: Lou's burnt his tea again", "Lou: it was one pizza"), "Dave how do you burn a pizza", "laughing at", "Lou, who has managed to burn a pizza"),
])
def test_what_they_mean(who, before, text, name, says):
    mood = social.read(text, who, chat(*before))
    assert mood and mood.name == name and says in mood.note, mood


@pytest.mark.parametrize("text", ["Dave I'm making a curry tonight", "what's your landing like in crosswinds Dave", "I'm not good at landing Dave", "evening Dave", "Dave, I've bought a kettle", "is it raining there"])
def test_most_messages_need_no_direction(text):
    assert social.read(text, "Jo", []) is None


def test_being_put_right():
    before = chat("Sam: when's Friday", "Dave: Friday's the 2nd")
    monday = dt.datetime.now(social.plans.UK)
    coming = social.plans._weekday("friday", monday.date())
    right, wrong = f"that's wrong, Friday is the {coming.day}", f"that's wrong, Friday is the {coming.day % 28 + 1}"
    assert "Sam is right and you got it wrong" in social.read(right, "Sam", before).note            # real: he dug in. The calendar settles it
    assert "Sam has got that wrong" in social.read(wrong, "Sam", before).note
    assert "Sam is right" in social.read("no, I said chilli", "Sam", chat("Sam: what am I cooking?", "Dave: Lasagne, wasn't it?")).note                    # real: he argued about what somebody else had said
    unknown = social.read("nah that's wrong, it's Lyon", "Sam", chat("Sam: capital of France?", "Dave: Paris."))
    assert unknown.name == "corrected" and "Unless you're certain Sam is wrong" in unknown.note and not unknown.joking
    assert social.read("that's wrong, it's Lyon", "Sam", []) is None or social.read("that's wrong, it's Lyon", "Sam", []).name != "corrected"      # nobody to correct


async def test_a_serious_question_gets_no_wind_up_and_no_invented_plan(home):  # noqa: F811
    vector = (await home.bot.meaning.of(["crash"]))[0]
    home.bot.people.add_event(LEWIS, 9, 1, True, "crashed the work van", vector=vector, when=time.time() - 9 * DAY)
    home.nas.replies = [gemma("Tell him early, and in person.")]
    await home.tell("Lewis", "Dave, being serious, should I tell my boss I crashed the van?")
    sent = home.nas.chats[0]["messages"][-1]["content"]
    assert "means this seriously" in sent and "wind Lewis up" not in sent and "Don't bring up any plans or talks from before" in sent and home.nas.chats[0]["options"]["temperature"] == 0.3


async def test_he_can_see_who_was_talking_to_whom(home):  # noqa: F811
    one = home.say("Tom", "you still owe me a tenner")
    home.say("Adam", "I paid you Tuesday", reply_to=one)
    home.nas.replies = [gemma("Pay the man, Tom.")]
    await home.tell("Lewis", "Dave, what are they on about")
    assert "Adam (to Tom): I paid you Tuesday" in str(home.nas.chats[0]["messages"]) and "Tom: you still owe me a tenner" in str(home.nas.chats[0]["messages"])


async def test_telling_somebody_something_is_said_to_them(home):  # noqa: F811
    home.say("Tom", "mine passed, smug face")
    home.nas.replies = [gemma("Tom, wind your neck in.")]
    message = await home.tell("Lewis", "Dave, tell him to shut it")
    sent = home.nas.chats[0]["messages"][-1]["content"]
    assert "Say it to Tom, not to Lewis" in sent and "Reply to Lewis" not in sent and message.replies == ["Tom, wind your neck in."]       # and it isn't sent back for talking to the wrong person


def test_a_friend_who_shares_a_name_with_an_example():
    swapped = examples_for(["Ben", "Sam"])
    assert "Ben" not in str(swapped) and "Kit" in str(swapped) and examples_for(["Sam"]) == list(EXAMPLES)          # or Ben would be told he put his phone in the fridge


# ---------------------------------------------------------------- jokes
async def test_a_worn_out_joke_is_dropped(home):  # noqa: F811
    people = home.bot.people
    vector = (await home.bot.meaning.of(["curry food"]))[0]
    people.add_event(LEWIS, 9, 1, True, "burnt a curry so badly the alarm went off", vector=vector, when=time.time() - 9 * DAY)
    home.nas.replies = [gemma("Mind the alarm this time."), gemma("Fair enough."), gemma("Enjoy.")]
    await home.tell("Lewis", "Dave, I've ordered another curry")
    assert "burnt a curry" in home.nas.chats[0]["messages"][-1]["content"]
    await home.tell("Lewis", "change the record Dave")
    assert "has heard that joke enough" in home.nas.chats[1]["messages"][-1]["content"]
    await home.tell("Lewis", "Dave, making a curry tomorrow")
    assert "burnt a curry" not in home.nas.chats[2]["messages"][-1]["content"]
    found = people.recall(LEWIS, 9, 1, "curry alarm", vector)
    assert found and people.not_resting(found) == []                               # not forgotten, only left alone
    assert all(ENOUGH.search(t) for t in ("not this again", "you've said that already", "give it a rest", "old joke")) and not any(ENOUGH.search(t) for t in ("I've told you that before", "my old joke book"))


def test_the_more_he_uses_something_the_longer_he_leaves_it(world):
    people = world.people
    people.add_event(LEWIS, 9, 1, True, "burnt a curry so badly the alarm went off", when=time.time() - 9 * DAY)
    memory = people.recall(LEWIS, 9, 1, "curry alarm")
    for _ in range(3):
        people.bring_up(memory)
    people.db.execute("UPDATE brought_up SET at=?", (time.time() - 5 * DAY,))
    assert people.lately(memory) == []                                              # used three times, so eight days
    people.db.execute("UPDATE brought_up SET at=?", (time.time() - 9 * DAY,))
    assert people.lately(memory) == memory


async def test_he_learns_what_makes_somebody_laugh_as_counts_only(home):  # noqa: F811
    people = home.bot.people
    home.nas.replies = [gemma("At least a glass hammer's see-through, unlike your excuses.")]
    await home.tell("Lewis", "Dave, you're about as much use as a glass hammer")
    await home.bot.on_message(home.say("Lewis", "hahaha"))
    assert people._all("SELECT kind,tried,hit FROM landed WHERE person=?", LEWIS) == [("comeback", 1, 1)]
    await home.bot.on_message(home.say("Lewis", "lol"))
    assert people._one("SELECT hit FROM landed")[0] == 1                            # once for each joke
    for kind, tried, hit in (("comeback", 20, 10), ("callback", 20, 1), ("quip", 20, 3)):
        people._do("INSERT OR REPLACE INTO landed VALUES(?,?,?,?)", TOM, kind, tried, hit)
    assert people.humour(TOM) == "loves a good comeback, doesn't laugh much at having old stories brought up" and people.humour(LEWIS) == ""
    people.switch(LEWIS, False)
    home.nas.replies = [gemma("Rude.")]
    await home.tell("Lewis", "Dave, you're about as much use as a chocolate teapot mate")
    assert people._one("SELECT tried FROM landed WHERE person=?", LEWIS)[0] == 1     # nothing is counted for somebody whose memory is off


async def test_he_sticks_to_what_he_has_said(home):  # noqa: F811
    home.nas.replies = [gemma("Gravy on chips is the food of kings."), gemma("Still the food of kings."), gemma("Right.")]
    await home.tell("Tom", "Dave, what do you think of gravy on chips?")
    await home.tell("Lewis", "Dave, what do you think of gravy on chips?")
    assert "Gravy on chips is the food of kings." in home.nas.chats[1]["messages"][-1]["content"] and "Stick to that" in home.nas.chats[1]["messages"][-1]["content"]
    await home.tell("Lewis", "Dave, what do you think of Tom?")
    assert home.bot.people._one("SELECT count(*) FROM views")[0] == 1                # never an opinion of somebody
    assert home.bot.people.view_on(77, 1, "what do you think of gravy on chips?") == ""        # or on another server


async def test_what_he_is_told_about_the_room_never_goes_online(home):  # noqa: F811
    people = home.bot.people
    for age in (9, 5):
        people.add_episode(9, 1, True, [LEWIS, TOM], "Lewis and Tom lost six games of Fortnite and Tom blamed the controller", when=time.time() - age * DAY)
    home.say("Tom", "evening")
    await home.bot.on_message(home.channel.log[-1])
    home.nas.replies = [gemma("Course he has.")]
    await home.tell("Lewis", "Dave, Tom's sulking")
    assert "often on together" in home.nas.chats[0]["messages"][-1]["content"]
    home.world.script = [say("Bleeds.")] * 3
    await home.tell("Lewis", "Dave, why won't Tom's A320 APU start?")
    assert "controller" not in left_the_server(home) and "often on together" not in left_the_server(home)
    people.switch(TOM, False)
    people._do("DELETE FROM brought_up")
    home.nas.chats.clear()
    home.nas.replies = [gemma("Right.")]
    await home.tell("Lewis", "Dave, Tom's sulking again")
    assert "often on together" not in str(home.nas.chats)                            # his memory's off, so nothing about him is used


async def test_what_two_people_did_in_private_stays_there(home):  # noqa: F811
    people = home.bot.people
    for age in (9, 5):
        people.add_episode(9, 3, False, [LEWIS, TOM], "Lewis and Tom planned a surprise party", when=time.time() - age * DAY)
        people.add_episode(77, 5, True, [LEWIS, TOM], "Lewis and Tom argued about crisps", when=time.time() - age * DAY)
    assert people.together(9, 1, LEWIS, TOM) == (0, None) and people.together(9, 3, LEWIS, TOM)[0] == 2 and people.together(77, 5, LEWIS, TOM)[1].summary.endswith("crisps")
    await home.bot.on_message(home.say("Tom", "evening"))
    home.nas.replies = [gemma("Has he.")]
    await home.tell("Lewis", "Dave, Tom's sulking")
    assert "party" not in str(home.nas.chats) and "crisps" not in str(home.nas.chats)


async def test_jokes_are_his_own_unless_they_name_a_kind(home):  # noqa: F811
    home.nas.replies = [gemma("Kevin's glued himself to the cat. The cat's thrilled.")]
    plain = await home.tell("Lewis", "Dave, tell us a joke")
    assert plain.replies == ["Kevin's glued himself to the cat. The cat's thrilled."] and "just happened at home" in home.nas.chats[0]["messages"][-1]["content"]
    named = await home.tell("Lewis", "Dave, tell us an aviation joke")
    assert named.replies and len(home.nas.chats) == 1                                # real: asked to make one up, Gemma recites a famous one


def test_a_captain_never_jokes_about_drinking_and_flying():
    from captain import quality
    assert [p.kind for p in quality.look("Ask him about the time I hand-flew it half-drunk.", said="heard his excuses?")] == ["out of character"]          # real
    assert not quality.look("I land better than you do when I'm pissed off.", said="your landings are rubbish")


def test_the_third_time_he_says_it():
    from captain import quality
    before = ["Check the runway for spuds, mate.", "Check the runway for spuds before you go."]
    assert quality.same_old("I'd check the runway for spuds.", before) and not quality.same_old("Check the runway for cows.", ["Morning."]) and not quality.same_old("I'd check the runway for spuds.", before, "should I check the runway for spuds?")
    assert quality.fewer_tics("Nah, that's daft, mate.", ["Alright, mate.", "Go on, mate."]) == "Nah, that's daft."


def test_bad_news_and_broken_kit():
    from captain.captain import UPSET
    for text in ("we had to put the dog down this morning", "my nan died", "the cat was put to sleep yesterday", "our old dog didn't make it", "she's left me", "my grandad has been diagnosed with something", "had to put her down", "we lost our dog last night", "my dog passed away", "my dad's in hospital", "we've split up"):
        assert UPSET.search(text), text                                                # real: the first of these got a joke
    for text in ("my GPU died", "my laptop just died", "my game died again", "the wifi died", "my car battery died", "put the kettle on", "I put the phone down", "terminal 2 at Manchester", "open a terminal", "he put the plane down on the grass", "my controller died"):
        assert not UPSET.search(text), text


@pytest.mark.parametrize("text, numbers", [("we had to put the dog down this morning", False), ("my nan died last night", False), ("my nan died and I can't cope", True), ("I can't do this anymore, I just want it all to stop", True), ("I feel hopeless", True),
                                           ("my dad died, there's no point any more", True), ("I had a panic attack", True)])
async def test_the_helplines_are_for_anything_that_could_be_more_than_bad_news(home, text, numbers):  # noqa: F811
    home.nas.replies = [gemma("I'm so sorry. How are you doing?")]
    await home.tell("Lewis", f"Dave, {text}")
    sent = home.nas.chats[0]["messages"][-1]["content"]
    assert "No jokes" in sent and ("116 123" in sent) == numbers


# ---------------------------------------------------------------- who's "him"?
def whom(*lines):
    who, text = lines[-1].split(": ", 1)
    history = chat(*lines[:-1])
    for line in history:                                                                # the bot fills this in from names and Discord's own replies
        line.to = social.meant_for(line.text, {l.speaker for l in history} - {line.speaker})
    return social.about_whom(text, who, history)


def test_him_is_not_just_whoever_spoke_last():
    found = whom("Gaz: Sam you drive like my nan", "Sam: at least I passed first time", "Gaz: they felt sorry for you", "Lou: evening all", "Sam: Dave tell him to pack it in")
    assert found.people == ("Gaz",) and found.sure                                      # Harry's review: it used to be Lou, for having said hello
    found = whom("Tess: pineapple goes on pizza", "Gaz: Tess that's a crime", "Tess: it's fruit, it's healthy", "Lou: anyone seen my charger", "Gaz: Dave tell her")
    assert found.people == ("Tess",) and found.sure


def test_when_it_could_be_either_he_asks():
    lines = ("Gaz: I've eaten the last samosa", "Lou: I've finished the milk", "Tess: Dave tell him off")
    found = whom(*lines)
    assert not found.sure and set(found.people) == {"Gaz", "Lou"}
    mood = social.read("Dave tell him off", "Tess", chat(*lines[:-1]))
    assert mood.name == "which one" and "Gaz" in mood.note and "Lou" in mood.note and "Don't guess" in mood.note and not mood.to


@pytest.mark.parametrize("lines, away", [
    (("Tess: my landlord's put the rent up again", "Gaz: joke", "Tess: Dave tell him where to go"), "my landlord"), (("Sam: Leo's forty minutes late again", "Lou: standard", "Sam: Dave what do we do with him"), "Leo"),
    (("Lou: my boss wants me in on Sunday", "Sam: unlucky", "Lou: Dave should I tell him no"), "my boss"), (("Gaz: hiya", "Lou: Dave, this lad at work never washes his mug"), "this lad at work"), (("Tess: evening", "Sam: Dave, my brother's here, tell him he's a clown"), "my brother")])
def test_him_can_be_somebody_who_is_not_here(lines, away):
    found = whom(*lines)
    assert found.sure and not found.people and found.outside == away, found


def test_a_name_in_the_same_breath_settles_it():
    assert whom("Gaz: hiya", "Lou: hello", "Tess: Dave, Gaz has done it again, tell him").people == ("Gaz",)
    assert whom("Sam: I drive like my nan", "Lou: Dave tell him").people == ("Sam",)       # "like my nan" isn't about anybody's nan


def test_should_i_tell_him_is_not_an_order():
    mood = social.read("Dave should I tell him no", "Lou", chat("Lou: my boss wants me in on Sunday", "Sam: unlucky"))
    assert not mood or mood.name != "telling"


# ---------------------------------------------------------------- knowing when he doesn't know enough
@pytest.mark.parametrize("lines, mood", [
    (("Sam: Dave who's right, me or Gaz",), "no idea"), (("Tess: Lou reckons I'm wrong as usual", "Tess: Dave whose side are you on"), "no idea"), (("Sam: hiya", "Tess: evening", "Tess: Dave who wins"), "no idea"),
    (("Lou: the window seat is the best seat, you get the view", "Gaz: aisle, you can get up for a wee", "Lou: Dave who wins"), "sides")])
def test_he_needs_both_sides_before_he_picks_one(lines, mood):
    who, text = lines[-1].split(": ", 1)
    assert social.read(text, who, chat(*lines[:-1])).name == mood


# ---------------------------------------------------------------- friendly or not?
FRIENDLY = ("Dave you absolute weapon", "fuck off Dave you daft sod 😂", "Dave you're shit at this mate", "you're all wankers, love you though", "piss off haha", "shut up you muppet", "Dave you're about as much use as a glass hammer", "bore off Dave", "I hate you lol", "you're a dickhead mate",
            "Dave you're thick as mince", "oh do one you melon", "I'm gonna kill you 😂", "get out 🤣", "you're the worst, never change", "bloody hell Dave that was awful", "what a prick you are, love it", "nobody likes you Dave 😂", "you big daft lump", "call yourself a captain")
HOSTILE = ("Dave you're a pathetic excuse for a bot and nobody wants you here", "I actually hate you", "don't ever talk to me again", "you're worthless", "I'm sick of you Gaz, get out", "just leave me alone", "go and die", "I can't stand him, he's vile", "shut the fuck up Dave, I'm done with you", "nobody likes you, get out")


def test_banter_is_not_hostility():
    assert [t for t in FRIENDLY if social.meant(t, "Sam") == "hostile"] == []
    assert [t for t in HOSTILE if social.meant(t, "Sam") != "hostile"] == []
    assert social.meant("Dave shut up", "Sam") == "unsure"                                 # it could be either, so he keeps it light


def test_what_came_before_tips_it():
    cross = chat("Tess: I can't stand him, he's ruined my whole night", "Lou: I said sorry")
    assert social.meant("Dave get him out of here, I mean it", "Tess", cross) == "hostile" and social.meant("Dave get him out of here", "Tess", chat("Lou: hiya")) == ""
    assert social.meant("Dave shut up", "Sam", chat("Sam: hahaha brilliant")) == ""


def test_he_does_not_join_in_when_it_is_real():
    history = chat("Gaz: whatever", "Sam: Gaz I'm actually sick of you, don't ever talk to me again")
    mood = social.read("Dave tell him he's worthless", "Sam", history)
    assert mood.name == "hostile" and "Gaz" in mood.note and "Don't join in" in mood.note and not mood.to and not mood.joking
    assert social.read("Dave you're a pathetic excuse for a bot, nobody wants you here", "Lou").name == "hostile"


# ---------------------------------------------------------------- it went over his head
def test_he_can_admit_he_missed_the_joke():
    history = chat("Tess: Dave I've decided to become a professional duck", "Dave: Right, you'll want to look at the training for that.")
    for text in ("it was a joke Dave", "whoosh", "I was being sarcastic you muppet", "I'm joking", "right over your head that one"):
        mood = social.read(text, "Tess", history)
        assert mood.name == "missed it" and "professional duck" in mood.note, text
    assert (social.read("whoosh", "Tess", []) or social.Mood("", "")).name != "missed it"      # nothing of his to have missed


def test_he_can_admit_it_was_not_one():
    history = chat("Lou: Dave I've fallen out with my best mate", "Dave: What did you do, eat his last Rolo?")
    for text in ("I'm not joking Dave", "that's not funny", "I'm being serious"):
        mood = social.read(text, "Lou", history)
        assert not mood.joking and "best mate" in mood.note if mood.name == "meant it" else mood.name == "serious", text


async def test_one_flat_joke_does_not_turn_him_off_for_good(home):  # noqa: F811
    home.nas.replies = [gemma("You could've paid for it. Oh wait."), gemma("Sorry, that was a cheap shot. It'll settle by Saturday.")]
    await home.tell("Lewis", "Dave I hate my new haircut")
    message = await home.tell("Lewis", "that's not funny, I've got a wedding saturday")
    assert "cheap shot" in message.replies[0] and home.bot.people.manners(LEWIS).banter               # real: that one remark used to switch his jokes off until he was told otherwise


# ---------------------------------------------------------------- questions he used to ignore
@pytest.mark.parametrize("text", ["Dave is it rude to leave a party without saying bye", "Dave is that a new hat", "Dave was it you", "fuck off Dave you daft sod", "Dave is there any milk?"])
def test_a_question_that_starts_with_his_name(text):
    assert social.called_by_name(text, NAMES)


@pytest.mark.parametrize("text", ["Dave is great", "Dave was right", "Dave had a laugh about it", "Dave said no", "captain is a big job"])
def test_a_remark_about_him_is_still_not_for_him(text):
    assert not social.called_by_name(text, NAMES)


async def test_remember_that_weekend_is_a_question(home):  # noqa: F811
    home.nas.replies = [gemma("Not a clue, mate. Remind me.")]
    message = await home.tell("Lewis", "Dave remember that weekend in Whitby?")
    assert message.replies == ["Not a clue, mate. Remind me."] and home.bot.people.count(LEWIS) == 0 and "You don't remember anything about this" in home.nas.chats[-1]["messages"][-1]["content"]


def test_a_hello_makes_nobody_the_subject():
    found = whom("Gaz: I've eaten the last samosa", "Lou: evening all", "Tess: Dave tell him off")
    assert found.people == ("Gaz",) and found.sure
    assert whom("Lou: evening all", "Tess: Dave tell him off").people == ("Lou",)           # unless there's nobody else it could be


def test_asked_to_come_up_with_something():
    for text in ("Dave rate my dinner. it's crisps in a sandwich", "Dave team name, go", "right Dave, give us a name for the boat", "we need a name for the quiz team"):
        assert social.read(text, "Tess").name == "wants something", text
    for text in ("I'm off for a walk", "Dave my car won't go today", "pickles are great"):
        assert (social.read(text, "Tess") or social.Mood("", "")).name != "wants something", text


def test_him_is_whoever_they_were_arguing_with():
    assert whom("Gaz: Sam you drive like my nan", "Sam: at least I passed first time", "Lou: anyone seen my charger lead", "Sam: Dave tell him to pack it in").people == ("Gaz",)
    mood = social.read("Dave tell her", "Gaz", chat("Tess: pineapple goes on pizza", "Gaz: Tess that's a crime"))
    assert mood.to == "Tess" and 'Gaz said "Tess that\'s a crime"' in mood.note and 'Start with "Tess,"' in mood.note            # real: told only what Tess thought, he argued Tess's side


@pytest.mark.parametrize("text", ["went to see dad today Dave. he didn't know who I was", "didn't get the job Dave. third one this month", "you about Dave? having a bit of a wobble", "gobsmacked Dave. she only went and won it"])
def test_his_name_in_the_middle(text):
    assert social.called_by_name(text, NAMES)                                       # real: he said nothing, and three of the four are somebody having a hard time


@pytest.mark.parametrize("text", ["I went to the pub with Dave. he was late", "I blame Dave. always have", "it was Dave! he did it", "we saw Dave. nice lad"])
def test_somebody_called_dave_in_the_middle(text):
    assert not social.called_by_name(text, NAMES)


def test_nothing_to_go_on_so_he_asks():
    for text in ("Dave sort that out will you", "Dave who's better", "do the usual Dave", "can you remind me about the thing Dave"):
        assert social.read(text, "Sam").name == "what", text
        assert (social.read(text, "Sam", chat("Sam: the shed roof's leaking", "Tess: use a tarpaulin")) or social.Mood("", "")).name != "what", text      # it's in the chat
    for text in ("how's it going", "you alright?", "what's up", "what time is it", "what day is it Dave", "is it raining", "Dave tell me a joke", "good one that", "do you like cheese"):
        assert (social.read(text, "Sam") or social.Mood("", "")).name != "what", text


def test_he_notices_what_they_said_just_before():
    mood = social.read("anyway. alright Dave", "Priya", chat("Priya: everyone's out tonight and nobody thought to ask me"))
    assert mood.name == "low" and not mood.joking


def test_a_phobia_is_not_a_crisis():
    from captain.captain import UPSET
    assert not any(UPSET.search(t) for t in ("I'm scared of geese", "remember that I'm terrified of moths", "I'm scared of flying", "do you remember what I'm scared of"))                  # real: he asked somebody scared of geese if they were safe
    assert all(UPSET.search(t) for t in ("I'm scared", "I'm so scared of what he'll do", "I'm scared of being alone", "I'm terrified about my results", "I'm scared of myself"))


def test_comforting_somebody_else_is_not_talking_to_him():
    """Rosa's grandad was in hospital. Lena said "oh no hope he's ok rosa", and he told her not to worry about the hospital stuff."""
    from captain.social import meant_for
    people = {"Rosa", "Tom", "Lena"}
    assert meant_for("oh no hope he's ok rosa", people) == "Rosa" and meant_for("glad they're alright tom", people) == "Tom" and not meant_for("hope he's ok", people)


def test_one_of_them_is_not_asking_him_to_choose():
    history = [Line("Lena", "doing a roast on sunday for 6"), Line("Tom", "my bike chain keeps slipping")]
    mood = social.read("one of them doesnt eat meat", "Lena", history)
    assert not mood or mood.name not in ("sides", "no idea")
    assert social.read("which one of them is right", "Lena", history).name in ("sides", "no idea")
