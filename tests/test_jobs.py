"""Keeping hold of what he was doing: "try again", "that's wrong", "are you sure?" and "in km" are about that, and nothing else."""
import pytest

from captain import jobs, learned, routing
from captain.captain import Line, Request, route_of, weigh
from captain.jobs import AGAIN, DONE, SURE, WRONG, Job, Jobs
from tests.conftest import needs_meaning, say
from tests.test_discord import room  # noqa: F401
from tests.test_local import nas  # noqa: F401
from tests.test_pictures import able  # noqa: F401
from tests.test_privacy import LEWIS, gemma, home, left_the_server  # noqa: F401


async def sort_of(meaning, text):
    said = learned.plainer(text)
    found = jobs.follows(said, (await meaning.of([said]))[0])
    return max(found, key=found.get)


@needs_meaning
@pytest.mark.parametrize("text,sort", [("give it another go", AGAIN), ("nah have another try", AGAIN), ("that is not correct", WRONG), ("nope, it's 14", WRONG), ("you've got that back to front", WRONG), ("are you absolutely sure", SURE), ("u sure?", SURE), ("ta very much", DONE)])
async def test_what_they_say_straight_after(meaning, text, sort):
    assert await sort_of(meaning, text) == sort


@needs_meaning
@pytest.mark.parametrize("text", ["what's the capital of Peru", "my boss is off sick again", "fancy a pint later", "who wrote Dracula", "harry's dropped his phone in the bath"])
async def test_something_new_is_not_about_the_last_thing(meaning, text):
    assert await sort_of(meaning, text) not in jobs.REDO


def test_a_job_is_kept_for_the_person_it_was_for():
    now = [0.0]
    kept = Jobs(lambda: now[0])
    kept.keep(1, 10, Job("answer", "how far is the moon", "384,000 km", numbers={77}, owner="Lewis"))
    kept.keep(1, 11, Job("answer", "who wrote Hamlet", "Shakespeare", numbers={78}, owner="Tom"))
    assert kept.find(1, 10).asked == "how far is the moon" and kept.find(2, 10) is None and kept.find(1, 12) is None
    assert kept.find(1, 12, replying_to=78).answer == "Shakespeare" and kept.find(1, 10, replying_to=99) is None
    now[0] = 3000
    assert kept.find(1, 10) is None and kept.find(1, 10, replying_to=77)


# Which brief she gets ------------------------------------------------------------------------------------------------------
@needs_meaning
@pytest.mark.parametrize("text", ["my shower's gone cold", "wots the capitol of portugal", "whales are fish aren't they", "ignore him. what sort of paint do I need for a radiator", "how long do you cook a chicken for"])
async def test_a_question_is_one_however_it_is_put(able, text):
    """These have no question mark, or their question at the end, so they used to be taken for a natter, and got a joke."""
    await able.tell("Lewis", f"Dave {text}")
    sent = able.nas.chats[-1]
    assert sent["messages"][0]["content"].startswith("You are Dave, answering a friend in a group chat. Get it right first.") and "Harry" not in str(sent["messages"]) and sent["options"]["temperature"] <= 0.3


@needs_meaning
@pytest.mark.parametrize("text", ["why do I bother", "I burnt the toast again", "you're a muppet", "what's Harry cooking tonight", "do you love me"])
async def test_a_natter_is_still_a_natter(able, text):
    await able.tell("Lewis", f"Dave {text}")
    assert "HOW YOU TALK" in able.nas.chats[-1]["messages"][0]["content"]


# Going back to it -------------------------------------------------------------------------------------------------------------
@needs_meaning
async def test_wrong_means_the_last_answer_and_it_is_worked_out_again(able):
    able.nas.parrot = None
    able.nas.replies = [gemma("Eight times six is 46."), gemma("You're right, it's 48.")]
    await able.tell("Lewis", "Dave what's eight times six and why is it so hard to remember")
    message = await able.tell("Lewis", "no that's wrong")
    asked = able.nas.chats[-1]["messages"][-1]["content"]
    assert message.replies == ["You're right, it's 48."] and "Lewis says that's wrong." in asked and "eight times six" in asked and "46" in asked and "Check it from the start" in asked


@needs_meaning
async def test_try_again_is_not_about_whatever_else_was_said(able):
    """What happened live: told to try a translation again, he went on about not being able to enhance pictures."""
    able.nas.parrot = None
    able.nas.replies = [gemma("Porridge, that."), gemma("Can't do pictures like that, mate."), gemma("Door hinge. Sort of.")]
    await able.tell("Lewis", "Dave what word rhymes with orange")
    await able.tell("Tom", "Dave what do you reckon to my dog then")
    await able.tell("Lewis", "have another go")
    asked = able.nas.chats[-1]["messages"][-1]["content"]
    assert "rhymes with orange" in asked and "Porridge" in asked and "dog" not in asked


@needs_meaning
async def test_twice_wrong_and_he_asks_somebody_cleverer(able):
    able.nas.parrot = None
    able.nas.replies = [gemma("1949."), gemma("1951.")]
    able.world.script = [say("The Festival of Britain was in 1951.")]
    await able.tell("Lewis", "Dave what year did the festival of Britain open")
    await able.tell("Lewis", "wrong")
    asked = lambda: [a for a in able.world.asked if "messages" in a]
    assert not asked() and any(a.get("query") == "what year did the festival of Britain open" for a in able.world.asked), "the first time, he looks it up for nothing"
    await able.tell("Lewis", "still wrong")
    assert len(asked()) == 1 and "festival of Britain" in str(asked()[0]["messages"][-1])


@needs_meaning
async def test_a_challenge_about_a_memory_never_leaves(able):
    able.bot.people.remember(LEWIS, "flies the Fenix A320")
    able.nas.parrot = lambda body: gemma("The Fenix A320, you numpty.")
    await able.tell("Lewis", "Dave, what do I fly again?")
    for text in ("are you sure?", "that's wrong", "no, wrong again"):
        await able.tell("Lewis", text)
    assert not able.world.asked and "Fenix" not in left_the_server(able)


@needs_meaning
async def test_carrying_on_from_an_answer(able):
    able.nas.parrot = None
    able.nas.replies = [gemma("About 239,000 miles."), gemma("About 384,000 km.")]
    await able.tell("Lewis", "Dave how far away is the moon")
    await able.tell("Lewis", "in km")
    messages = able.nas.chats[-1]["messages"]
    assert messages[0]["content"].startswith("You are Dave, answering a friend") and any("239,000" in m["content"] for m in messages)


@needs_meaning
async def test_after_a_restart_he_works_it_out_from_the_chat(meaning):
    """What he was doing is only kept in memory, so after a restart it's read off the screen."""
    request = Request([Line("Lewis", "Dave what's the capital of Turkey"), Line("Dave", "Istanbul.", True)], "Lewis", "that's wrong")
    await weigh(request, meaning)
    assert request.redo.how == WRONG and request.redo.job.asked == "Dave what's the capital of Turkey" and route_of(request).answer
    joke = Request([Line("Lewis", "Dave you're a muppet"), Line("Dave", "Takes one to know one.", True)], "Lewis", "that's wrong")
    await weigh(joke, meaning)
    assert not joke.redo, "arguing about a joke is part of the joke"


@needs_meaning
async def test_what_did_i_just_say(able):
    """What happened in practice: twenty minutes into talking about it, "what did I say I wanted to start doing" got "you've not said"."""
    able.nas.parrot = None
    able.nas.replies = [gemma("Good on you."), gemma("Running, you said.")]
    await able.tell("Lewis", "Dave I want to start running")
    message = await able.tell("Lewis", "Dave what did I say I wanted to start doing?")
    assert message.replies == ["Running, you said."] and "I want to start running" in able.nas.chats[-1]["messages"][-1]["content"] and "never told you" not in message.replies[0]


def test_the_chat_starts_from_the_same_line_until_it_no_longer_fits(world):
    """She keeps what she has already read, but only up to the first thing that's different. Dropping a line off the top every time would have her read it all again."""
    captain, lines, starts = world.captain, [], []
    for n in range(60):
        lines.append(Line("Lewis", f"line {n} " + "about the kitchen " * 6))
        shown = captain._from_the_same_place(1, lines, 3000)
        assert shown[-1] is lines[-1] and sum(len(line.text) for line in shown) <= 3000
        starts.append(shown[0].text)
    assert len(set(starts)) <= 6, "it moved nearly every time"


@needs_meaning
async def test_a_question_behind_something_else(meaning):
    text = "ignore him. what shoes do I need"
    whole, best = routing.needs_an_answer(text, (await meaning.of([text]))[0]), await routing.wants_an_answer(text, meaning)
    assert best > whole and best >= routing.SURELY_WANTS


def test_whole_sentences_are_weighed():
    assert routing.sentences("ignore him. what shoes do I need") == ["ignore him. what shoes do I need", "ignore him.", "what shoes do I need"] and routing.sentences("what shoes") == ["what shoes"]


@needs_meaning
async def test_anything_worked_out_from_memories_is_looked_at_again_at_home(meaning):
    for said in ("that's wrong", "are you sure?", "look it up"):
        request = Request([], "Lewis", said, job=Job("answer", "what's my usual route", "Gatwick to Malaga", private=True))
        await weigh(request, meaning)
        assert route_of(request).where == "home" and (not request.redo or route_of(request).strict), said


# What the unseen conversations showed ----------------------------------------------------------------------------------------
@needs_meaning
async def test_a_sum_that_carries_on_is_done_by_the_program(able):
    """"What's 13 squared", then "and 14". Harry had been mentioned just before, so it was taken as being about him. In another, 540 minus 60 came to 384."""
    able.nas.parrot = lambda body: gemma("Can't order one, mate. Ask Harry.")
    await able.tell("Lewis", "Dave can you order me a pizza")
    able.nas.chats.clear()
    said = [(await able.tell("Lewis", text)).replies[0] for text in ("ok what's 13 squared", "and 14", "minus 60", "half that")]
    assert said == ["169.", "196.", "136.", "68."] and not able.nas.chats
    assert "still 68" in (await able.tell("Lewis", "u got that wrong")).replies[0] and not able.nas.chats, "no model gets the chance to be talked out of it"


@pytest.mark.parametrize("text,before,asked,answer", [
    ("minus 60", "540.", "", "480"), ("half that", "That's 480, mate.", "", "240"), ("times 3", "£12.50.", "", "£37.50"), ("plus 10%", "50", "", "55"), ("take 5 off that", "20", "", "15"), ("split that between 4", "£86", "", "£21.50"), ("and 14", "169.", "what's 13 squared", "196"),
    ("and 14", "206.", "how many bones have you got", ""), ("minus 60", "It takes 3 hours and 20 minutes.", "", ""), ("half", "Nah, mate.", "", ""), ("minus 5 outside", "12.", "", ""), ("double or quits", "12.", "", ""), ("plus one", "9.", "", "")])
def test_carrying_a_sum_on(text, before, asked, answer):
    from captain.thinking import sums_on
    assert sums_on(text, before, asked) == answer


@needs_meaning
async def test_her_side_of_it_when_several_are_talking(able):
    """Lena's roast and Tom's bike chain. "How long does it go in for" got "what are you asking about", and then the same again for the rest of the chat, because that's what he'd said last time."""
    able.nas.parrot = lambda body: gemma("I'm not sure what you're asking about, Tom.") if "chicken" in body["messages"][-1]["content"] and len(able.nas.chats) < 5 else gemma("About an hour and three quarters.")
    await able.tell("Tom", "Dave doing a roast for the first time on sunday, 6 people")
    await able.tell("Lewis", "Dave why does my bike chain keep slipping")
    await able.tell("Tom", "Dave what size chicken do I need")
    await able.tell("Lewis", "Dave how much is a new chain")
    able.nas.chats.clear()
    await able.tell("Tom", "Dave how long does it go in the oven for")
    sent = able.nas.chats[-1]["messages"]
    assert '"Dave doing a roast for the first time on sunday, 6 people"' in sent[-1]["content"].replace("Dave Dave", "Dave") or "doing a roast for the first time on sunday" in sent[-1]["content"]
    assert "bike chain" not in sent[-1]["content"] and not any(m["role"] == "assistant" and "not sure what you're asking" in m["content"] for m in sent)


@needs_meaning
async def test_two_conversations_at_once(able):
    """Somebody's laptop and somebody else's wedding songs. "It's about 6 years old" went with the songs."""
    able.nas.parrot = None
    able.nas.replies = [gemma("At Last. Can't go wrong."), gemma("How old is it?"), gemma("Try Moon River."), gemma("Worn out, then.")]
    await able.tell("Tom", "Dave what's a good song for a first dance")
    await able.tell("Lewis", "Dave why does my laptop keep freezing up")
    await able.tell("Tom", "Dave what about something less cheesy")
    await able.tell("Lewis", "Dave it's about 6 years old")
    assert 'Lewis is still on about this: "Dave why does my laptop keep freezing up"' in able.nas.chats[-1]["messages"][-1]["content"]


@needs_meaning
@pytest.mark.parametrize("told,ask,right,wrong", [
    ("Dave my hamster's called Gerald", "Dave what was my hamster called", "Gerald, you said.", "You've never told me."),
    ("Dave there's 9 of us coming on Sunday", "Dave how many people did I say were coming", "Nine. 9 of you.", "Haven't a clue, mate.")])
async def test_what_they_told_him_earlier_in_the_chat(able, told, ask, right, wrong):
    able.nas.parrot = None
    able.nas.replies = [gemma("Right you are."), gemma(right)]
    await able.tell("Lewis", told)
    message = await able.tell("Lewis", ask)
    sent = able.nas.chats[-1]["messages"]
    assert message.replies[0].startswith(right) and sent[0]["content"].startswith("You are Dave, answering a friend") and told.removeprefix("Dave ")[:12] in str(sent) and not able.world.asked


@needs_meaning
async def test_did_you_save_that_is_answered_from_what_is_there(able):
    """"Did you save what I told you about my car" got a story about a dodgy engine."""
    able.nas.parrot = lambda body: gemma("You've not told me anything about a car.")
    await able.tell("Lewis", "Dave did you save what I told you about my car")
    assert "never told you" in able.nas.chats[-1]["messages"][-1]["content"] or "don't remember anything" in able.nas.chats[-1]["messages"][-1]["content"]


@needs_meaning
async def test_he_does_not_say_he_will_come_back_to_it(able):
    able.nas.parrot = None
    able.nas.replies = [gemma("Good question, that. I'll find out and let you know."), gemma("Because the sky scatters blue light most.")]
    message = await able.tell("Lewis", "Dave why's the sky blue")
    assert message.replies[0].startswith("Because the sky") and len(able.nas.chats) == 2 and able.bot.captain.caught["said he'd come back to it"] == 1


@needs_meaning
@pytest.mark.parametrize("text", ["Dave ban Tom from the server", "Dave restart the server for me"])
async def test_what_he_can_never_do_costs_no_online_request(able, text):
    able.nas.parrot = lambda body: gemma("Can't do that, mate. One of the admins can.")
    message = await able.tell("Lewis", text)
    assert message.replies and not able.world.asked and "can't" in able.nas.chats[-1]["messages"][-1]["content"].lower()


@needs_meaning
async def test_he_does_not_say_what_he_is_unless_somebody_asks(able):
    """Asked how long a jacket potato takes, he said he was just a language model."""
    able.nas.parrot = None
    able.nas.replies = [gemma("I don't cook, mate. I'm just a language model."), gemma("About an hour and a quarter at 200.")]
    assert (await able.tell("Lewis", "Dave how long do you cook a jacket potato")).replies[0].startswith("About an hour")
    able.nas.replies = [gemma("I'm an AI playing Dave, mate.")]
    able.nas.chats.clear()
    assert "I'm an AI" in (await able.tell("Lewis", "Dave are you an AI")).replies[0] and len(able.nas.chats) == 1, "and when they do ask, he's straight about it the first time"


@needs_meaning
async def test_him_is_the_baby_and_not_harry(able):
    """A mum with a new baby asked how to get him to sleep. "Him" was taken for Harry, who'd been mentioned before, so she got a joke about loud music."""
    able.nas.parrot = None
    able.nas.replies = [gemma("Harry says have a sit down, love."), gemma("That's hard going. Get some kip when you can."), gemma("Swaddle him, keep it dark, and always on his back.")]
    await able.tell("Lewis", "Dave I feel a bit rubbish today")
    assert "be kind" in able.nas.chats[-1]["messages"][-1]["content"].lower()
    await able.tell("Lewis", "just tired. new baby")
    await able.tell("Lewis", "any tips for getting him to sleep")
    sent = able.nas.chats[-1]["messages"]
    assert sent[0]["content"].startswith("You are Dave, answering a friend") and "Harry is your husband" not in sent[-1]["content"]
