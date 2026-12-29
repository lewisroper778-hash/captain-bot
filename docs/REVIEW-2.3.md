# Dave 2.3.0.dev1: what was found, what changed, and what's still wrong

For Harry's review, 29 December 2026. This is on `develop` only. The live bot is still 2.2.1.

## The short version

- **On questions he'd never seen, 2.2.1 got 135 of 311 right (43%). The new version got 207 (67%).** That's the home model only, counted on the first run, on six sets that were locked beforehand.
- **The biggest fault was the design, not the model.** The bare model got 32 of 48 questions right. With only Dave's personality added, the same model got 16.
- **He isn't good enough yet in long conversations or on flying.** Asked about flying in people's own words, the home model got 7 of 24, which is no better than before.
- **The online model still hasn't been tested with his instructions.** I don't have its key. In normal use it answers most flying and technical questions, so this is the biggest unknown.

## How it was measured

- Real Gemma (`gemma4:e2b-it-qat`, the same file the server runs) through each version's own code, on GitHub's machines, with invented people.
- Each set was written and committed before the code it was meant to test. The first run is the one that counts.
- I marked the answers myself. Where the table says "blind", I marked them from a shuffled list that didn't say which version wrote what. A second marker would be better, and every answer and mark is in `evaluation/results/` for you to check.
- "Finished" is the final code on the same sets, after I'd fixed what the first run showed. Those sets aren't unseen any more, so read that column as "the fixes work", and not as a score. Where there are two figures, it's two goes with different chances.
- A few small fixes came after the finished run: standing by a sum, whose "him" it is, contrails, and "I'll check that for you". They have tests. The two-go figures include all but the last.

| Set | Marked | Bare model | Personality only | 2.2.1 | New, first run | Finished |
|---|---|---|---|---|---|---|
| Family (40) | blind | | | 21 | **34** | 35 |
| Questions of every kind (48) | blind | 32 | 16 | 23 | **33** | 38, 36 |
| Four long conversations (82 lines) | side by side | | | 44 | **58** | 63, 64 |
| Pictures and doing things (37) | side by side | | | 12 | **30** | 33 |
| Later set: questions (36) | blind | 26 | | 10 | **20** | 24, 26 |
| Later set: two conversations (44 lines) | side by side | | | 17 | **25** | 33, 29 |
| Later set: flying, in people's own words (24) | blind | 6 | | 8 | **7** | 8 |
| **All of them (311)** | | | | **135** | **207** | |

The bare model has no idea that it's in a group chat, so it couldn't be marked on conversations. It also writes four or five times as much, which helps it.

His humour hasn't changed: 22 of 31 practice jokes for 2.2.1, and 21 for the finished version.

## The four live faults

| What happened | Why | What stops it now |
|---|---|---|
| "Wife?" about Chardonnay got "She's my wife, yeah" | The follow-up reached the model as one word. Nothing said who it was about, and nothing checked the answer | The program works out who is meant and what's being claimed, gives the facts, and reads the answer before it goes. It's the same for every model |
| "Enhance this" got a description and Windows updates | He had no way to change a picture. The program added "(Look at the attached picture.)", so he looked. Old chat was sent along with it | He works out what's wanted, does it, and says what he did. A picture only brings the last three lines with it |
| Icelandic got a line about nothing, then "I don't feel like it" | Nothing noticed the language. The model called the same line Norwegian, Danish and nothing at all | The language is spotted first, the words are looked up, and he says when he's unsure |
| "Try again" got something about pictures | "Again" was matched to the nearest thing it fitted, from another conversation | The program notes the last thing he did for each person. "Again", "wrong" and "are you sure" go to that |

**The same fault nearly got out again.** In the last unseen set, "Chardonnays your sister right", with no apostrophe, got "Yeah, she is." It's fixed and tested. It's also a fair warning that somebody will find another wording.

## Your acceptance criteria

| Wanted | Met? | Evidence |
|---|---|---|
| Coherent over 20 messages or more | **Partly** | Six conversations of 21 or 22 lines. The best had 19 of 22 lines right, both times. The worst, with a roast and a bike chain going on at once, had 13 to 16. None was right all the way through |
| Corrects himself when challenged | **Mostly** | 6 of 6 in one set and 2 of 4 in the other. He still says a violin has six strings, and that Leonardo painted the Sistine Chapel. Sums are never talked round |
| Recognises and translates unfamiliar languages | **Mostly** | 46 of 60 lines in 30 languages with nothing online. 1,986 English lines, none taken for foreign. Most wrong ones are marked as shaky |
| Follow-ups without his name | **Yes** | Every conversation after the first line. He still gets some of the answers wrong |
| Consistent identity and family | **Mostly** | 35 of 40. The misses include his age, and somebody else's brother who is also called Harry |
| Serious and funny in the right places | **Mostly** | Kind about the hamster and the grandad, every time. Jokes unchanged |
| Knows when he doesn't know | **Partly** | Right about things nobody could know. But he's sure that Mercury has the shortest day, and Venus the next time he's asked. He can't tell when he's wrong |
| No unrelated memories or tasks | **Yes, in these tests** | None in anything I read. These chats have few memories behind them, so watch for it live |
| Accurate, without his personality getting in the way | **Much better, not solved** | From 10 to 20 of 36 on the later questions. The bare model got 26 |

## Architecture review

**What was hurting him**
1. **One long set of instructions for everything.** Most of what the model read each time was about who he is. Now a question gets a hundred words and no personality, and banter keeps the long one. This is the biggest gain in the whole version.
2. **Needing a question mark.** "My phone won't charge" was banter. The learned reading finds about nine in ten now, and takes 17 of 643 ordinary lines for questions.
3. **The stand-in.** When the online model was out, the home one got the longest instructions of all, and tools that she used once in 48 tries. It took up to 26 seconds. It's now 9 at most.
4. **Sums and flying facts left to a model that guesses.** The program does those now.

**What was fine and stays:** memory staying at home, the date handling, attention, the joke reading and the answer checker.

**Tried and dropped** after measuring: working in steps, thinking out loud, answering then rewriting in his voice, one short brief for all, the bigger home model, a dedicated translation model, letting Gemma choose the picture tool. The figures are in [DECISIONS.md](DECISIONS.md).

**Speed**, on GitHub's machines. Your i7-6700 will differ, but the comparison should hold.

| | 2.2.1 | Finished |
|---|---|---|
| Question: words read (tokens) | 1,488 | 175 |
| Question: usual time, slowest tenth | 1.3 s, 3.0 s | 2.6 s, 6.4 s |
| Conversation: usual time, slowest tenth | 2.7 s, 7.0 s | 2.5 s, 4.4 s |
| Model calls for 75 lines of conversation | 87 | 78 |

Questions take longer because he now answers them. Before, many got a one-line joke.

## My own view

You asked for this separately, and not for agreement.

**Where I disagree with Harry**
- **"No keyword triggers" shouldn't be a rule for everything.** Judgement belongs to a model. Arithmetic and danger don't. When a dog had eaten a bar of chocolate he made a joke, and the answer to that is fixed text and a word list.
- **A consistent personality on every route is the wrong aim.** It halved his accuracy. His facts about himself should be the same everywhere. His manner should go away when somebody needs a right answer.
- **The roadmaps have been about features.** Three versions added memory, moods and participation, and nobody asked whether his answers were right. That includes me.

**Where I was wrong**
- I built and defended the single long personality prompt. I should have compared it with the bare model in version 2.0.
- I reported over a thousand passing tests as if they showed quality. They show that the code does what I meant. They didn't show that half his answers were wrong.
- My first short brief dropped any mention of flying, and he told somebody that TCAS was how you apply to university. Only the real model showed that.

**What software can still fix:** family, sums, dates, look-ups, keeping two conversations apart, and saying when he's unsure.

**What it can't, with this model:** general knowledge, flying questions in people's own words, a chat that stays sharp for 20 lines, and knowing when he's wrong. More instructions won't help. I tried, and most made him worse.

**What I'd do next, in order**
1. **Test the online model before anything else.** Either run `/benchmark start` on a test copy, or Lewis adds the key to GitHub himself as a secret called `OPENROUTER_API_KEY`. It should never be pasted into a chat. It would share the 50 requests a day.
2. **If it's good, stop rationing it.** OpenRouter allows 1,000 requests a day once 10 credits have been bought. Then every question could go to the better model, and Gemma would keep the banter and the memories. I expect that to help more than any code I could write, but it's a guess until step 1 is done.
3. **Freeze features.** He's 13,235 lines of Python, up from 10,450. Every rule can go wrong with another. I'd spend the next version taking things out.
4. **Have somebody else mark a set.** I wrote the questions, the code and the marks.

**What I wouldn't do:** the bigger home model. It scored the same, took about twice as long, and needs 2 GB more of a 12 GB server.

## Limits

- **Pictures:** he can't make one from nothing, take somebody out, swap a sky or mend scratches. That needs a graphics card or a paid service. 1080p to 4K takes about half a minute here, one at a time, and it hasn't been timed on the i7. In testing the most memory the app used was 333 MB of its 512.
- **Languages:** very short phrases are easily missed, and so are Romanian and Turkish sayings.
- **Emergencies:** the list is short. If he says nothing, that doesn't mean it's safe.
- **Not tested:** the live server, live Discord, and anything the online model writes.

## Outside services

| Service | Used for | What it gets | Cost |
|---|---|---|---|
| OpenRouter (as before) | Hard questions | The question and recent chat, never memories | Free, 50 a day |
| Wikipedia (as before) | Facts | The question as typed | Free |
| Wiktionary (**new**) | Words and sayings | The words being asked about. One at a time, in alphabetical order, if it's somebody's own message | Free |
| Tavily (as before, if set) | Web search | The question as typed | Its own allowance |

Changing a picture uses nothing outside the server. The enlarging model and the language table are built into the image, with their licences in `captain/THIRD_PARTY.md`.

## Keeping what was there

- The memory file hasn't changed. One file was opened by 2.2.1, then this version, then 2.2.1 again, with nothing lost.
- No feature was removed. What did go is the home model's own tools, because the program does those look-ups for her now.
- 1,285 tests pass. About 90 parts were broken on purpose, one at a time. Tests caught all of them in the end, and the ones they missed at first now have better tests.

## For Lewis to decide

- Kevin McNugget and Barry Biscuit being **sons** is my assumption from their names. Is that right?
- Chardonnay being the **eldest** isn't in his story, though he's said it. Should it be?
