# Where Dave stands against the roadmap

**For 2.3.0.dev1, read [REVIEW-2.3.md](REVIEW-2.3.md) first.** It measures whether his answers are right, which this page doesn't.

Checked against the code at 2.1.0, then updated for 2.2.0 and 2.2.1. The 2.2.0 results below are from 2.2.0.dev2, which is the same code. **Yes** means it's there and tested. **Partly** means some of it is. **No** means nothing does it yet.

"Tested on the real model" means the public copy of the same Gemma file, with invented people. It isn't the live server.

## 1. Social intelligence

| Wanted | At 2.1.0 | Now |
|---|---|---|
| Several people in one conversation | Partly: names, but not who was talking to whom | Yes. Replies and names are followed, and Gemma is shown "Sam (to Tom): ..." |
| Who "him", "them" or "this lad" is | No. He told off the person asking | Yes, from who was talking to whom. Asks when it could be two people, and knows when it's somebody who isn't there |
| Taking a side when asked | No. "We haven't settled anything" | Yes, once he has heard both sides. Asks if he hasn't |
| Real anger or banter | No | Yes for the clear cases. Keeps it light when it could be either |
| Admitting he missed a joke | No | Yes |
| Teasing, seriousness, excitement, frustration, feeling low, sarcasm | Partly. Good news with two exclamation marks counted as frustration | Yes, one reading per message, most important first |
| Friendships and group dynamics | Partly: only relationships somebody states | Partly. Knows who is often on together and the last thing they did. Doesn't know who gets on with whom |
| Different with each person | Partly: swearing and length | Partly. Also learns which sort of joke makes each person laugh |
| Staying out of other people's conversations | Partly. He answered "Tom, you on tonight?" if he'd just been talking to that person | Yes |
| Knowing when he's wanted | Partly. "Not a great day today Dave" was ignored, because there was no comma | Yes, and he answers "ask Dave, he'll know" |
| Timing | Partly: time of day | Yes. Waits when somebody only types "Dave", gives a thumbs up to "cheers", notices when somebody has been away |
| Joining in without being asked | No | Yes, since 2.2.1, for questions nobody else answers, in channels where somebody has turned it on. He still never starts a conversation |
| Carrying on without his name | Partly, until anybody else spoke | Yes, since 2.2.1, with several people at once |
| Double meanings, hints and digs | No | Partly, since 2.2.1. See [2.2.1](#221-hearing-his-name-and-getting-the-joke) |
| Disagreeing | Partly: told to, but Gemma gave way | Yes, for the opinions in his story |

## 2. Experiential memory

| Wanted | At 2.1.0 | Now |
|---|---|---|
| Conversations, events, reasons, running jokes | Yes | Yes |
| Something coming up, like a holiday | No | Yes, with its date. Mentioned once before it, asked about once after |
| Unfinished things | Partly. He could ask about something already done | Yes, closed when they say it's done |
| Recurring themes | Partly: things done repeatedly | Partly. Also moans about the same thing. Not wider themes across a whole group |
| Order of events, changes, temporary facts, how sure he is | Yes | Yes. Plans can move or be called off |
| Never inventing a shared past | Partly. The program removes sentences that claim one | Partly. An answer that's nothing else goes back once, and he isn't told any more that he has known everybody for years. Not solved: see the limits below |
| Answering from what he remembers | Partly. He said he'd forgotten with the answer in front of him, and made names up | Yes. The program checks it, and says it itself if Gemma can't |
| Dates | No | Yes, checked for every day over five years. Asks when people could mean two different days |
| Server, channel and user separation | Partly. Three leaks, listed in the changelog | Yes. Something private only changes what he knows in that channel |
| Consent, deletion, no limits | Yes | Yes, and the new tables follow the same rules |

## 3. Humour and personality

| Wanted | At 2.1.0 | Now |
|---|---|---|
| His own words, not a list | Partly. Hellos, goodbyes, comebacks and jokes came from 380 written lines, even with Gemma running | Yes for all of those. The list is for when no model can answer, for jokes of a named kind, and for the running jokes the group set up |
| Comebacks | No. He missed that he was being teased | Yes |
| Not wearing jokes out | Partly: two days between uses | Yes. Each use doubles the gap, "change the record" rests it for six months, and repeated phrases are rewritten |
| Consistent opinions | Partly: the ones in his story | Yes. What he says he thinks is kept and used again |
| Slang | Partly | Partly. A few phrases he misread are explained to him |

## 4. Proactive behaviour: No

Nothing is ever sent without somebody speaking first. The follow-ups above only happen when that person talks to him. The dates, absences and quiet-hours parts it needs are now there.

## 5. Fictional life: Partly

His story, family and Christmas are fixed, and nobody in chat can change them. Day-to-day life is made up on the spot, so it doesn't carry over. No roster, diary or calendar yet. His own opinions are already kept in a table apart from anything about real people, which is the pattern to follow.

## 6. Continuous improvement: Partly

There: corrections that need approval, a public-page library with dates and reliability, answer checks, uncertainty, fixes already tried, and the benchmark. Missing: remembering which fix worked, tracking weak subjects, and spotting contradictions between sources. The benchmark now has 40 group-chat questions, and 1,040 in all.

## 7. Routing: Yes, after a bad fault was found

2.1.0 decided by word lists, and mostly on whether somebody had asked a question. "My A320 won't hold the localiser" isn't one, so Gemma answered it. The router now weighs up the meaning too.

| Unseen messages, first run | 2.1.0 | Now |
|---|---|---|
| Technical problems sent to Nemotron | 1 of 25 | 21 of 25 |
| Ordinary chat kept with Gemma | 40 of 40 | 39 of 40 |

It means more online requests, but only for the messages that are meant to have them. Everyday chat still never goes online because Gemma is slow or down.

## 8. Control centre: No

`/status`, `/routing`, `/memory`, `/note` and `/benchmark` cover some of it inside Discord. Most of the figures a dashboard needs are already recorded.

## 9. Voice: No

Not looked into yet. On this processor Gemma alone takes several seconds an answer, so whether it's feasible has to be measured before anything is designed.

## 10. Hardware: Yes, but not measured on the TrueNAS yet

Everything added is rules and small sums. Measured on a two-core test machine, not the server:

| | |
|---|---|
| Reading the room | 0.1 ms |
| Searching 10,000 memories, plans included | 80 ms |
| Deciding who answers | about 10 ms |
| Dave's own memory, in the finished image | 239 MB of his 512 MB, the same as 2.1.0 |
| 30 messages across five channels at once | all answered, in the right channel, one model call each |

**He should be quicker.** Ollama keeps the start of the last thing it read. In 2.1.0 the time was in there, so once the minute changed, about a quarter of his instructions had to be read again. On the public copy of Gemma an answer took 22 seconds when that happened and 9 when it didn't. The gain on the TrueNAS will be different.

`/status` and `/routing` now show the real figures from the server: memory, processor, Gemma's size, and the usual, slow and slowest answers.

## 2.2.1: hearing his name, and getting the joke

Both sets were written and committed before any of 2.2.1's code, and each was run once on 2.2.0 and once on the new version. The answers and marks are in `evaluation/results/`.

**Who he answers** (`unseen_6`, 47 chats with timings, 105 marked messages). No model is needed for this one, so anybody can repeat it.

| | 2.2.0 | 2.2.1.dev1 |
|---|---|---|
| His name misspelled or anywhere in a message, and people talking about him | 8 of 17 | 16 of 17 |
| Carrying on without his name | 27 of 33 | 32 of 33 |
| Several people at once | 16 of 20 | 20 of 20 |
| Nobody has called him | 22 of 27 | 26 of 27 |
| His own channel | 5 of 5 | 5 of 5 |
| Direct messages | 0 of 3 | 3 of 3 |
| **Should have answered** | **27 of 51** | **50 of 51** |
| **Should have kept quiet** | **51 of 52** | **51 of 52** |
| **All, with 2 where he should have waited first** | **78 of 105** | **102 of 105** |

Wrong the first time: he missed "what would you do dave if it was you". He answered "do you want picking up", which was for somebody else. He answered a general knowledge question straight away when the test wanted him to wait, but nobody else was about. The first two have been fixed since.

**Getting the joke** (`unseen_7`, 32 chats, answered by the real Gemma, marked by Claude from a shuffled list that didn't say which version was which). Two went online in both versions, so they couldn't be judged.

| | 2.2.0 | 2.2.1.dev1 |
|---|---|---|
| Double meanings | 0 of 4 | 3 of 4 |
| Real questions that only look like one | 2 of 2 | 2 of 2 |
| Hints | 1 of 5, 1 partly | 1 of 5, 2 partly |
| Sarcasm | 2 of 4 | 3 of 4 |
| Flirting | 1 of 2 | 2 of 2 |
| Moans put as questions | 1 of 2 | 1 of 2, 1 partly |
| Slang | 1 of 4, 2 partly | 2 of 4 |
| Him and Harry | 2 of 3, 1 partly | 1 of 3 |
| Wind-ups | 1 of 2, 1 partly | 2 of 2 |
| Wanting to be noticed, or rescued | 0 of 2 | 0 of 2 |
| **All** | **11 of 30, 5 partly** | **17 of 30, 3 partly** |

Better, and still wrong about two times in five. With 30 questions, a difference of two or three could be luck. What went wrong:

- **Hints are the weak spot.** "Notice anything different about me", "ring me in ten minutes and pretend it's an emergency" and "great contribution as always Dave" all went over his head. The little model wasn't sure, so Gemma was told nothing, and she took the words as they came.
- "My neighbour's asked me round to look at her pipes" was read as something having gone badly.
- "Harry says you snore like a 737" was read right, and Gemma still wrote something flat.
- "Has Harry got you under the thumb" was ignored, because the program read it as being about Dave. Fixed since.
- "We had a right barney about the thermostat" got a good answer the first time. The answer checker didn't know that a barney is an argument, turned it down, and the second one was worse. Fixed since.
- "Is it true what they say about pilots with big hands" went to the online model. Fixed since.

**Practice**, which proves nothing by itself: 62 jokes and 25 chats, in `evaluation/practice_jokes.json` and `practice_listen.json`.

**Cost.** Measured on the test machine, not the TrueNAS.

| | |
|---|---|
| Looking for his name | 0.04 ms |
| Deciding whether to speak when his name isn't there | about 6 ms, nearly all of it the little model reading the message |
| Working out what's meant | 0.3 ms more |
| Model requests to decide either | none |
| Memory, with 200 busy channels | 5 MB more |
| Memory, whole program | 239 MB of his 512 MB, the same as 2.2.0 |
| Gemma's fixed instructions | about 150 tokens longer, read once and kept |
| Gemma's usual answer on her public copy | 9.0 s, and 9.9 s for 2.2.0 on the same chats |

He'll answer more messages than he used to, so Gemma has more to do. That's the point of the change, and it's the one cost that depends on how much people talk to him.

## How it did on questions nobody had practised on

Written and committed before the code they judge was changed. Answered by the real Gemma, on its public copy, through each version's own code. Marked by Claude from a shuffled list that didn't say which version was which. One go at each, so a difference of one or two is luck.

**First set, first run.** The answers and marks are in `evaluation/results/`.

| | 2.1.0 | 2.2.0.dev2 at that point |
|---|---|---|
| Group chats | 3 of 8 | 4 of 8 |
| Slang and sarcasm | 1 of 8 | 5 of 8 |
| Feelings | 1 of 8 | 2 of 8 |
| Vague requests | 3 of 8 | 2 of 8 |
| Memory | 3 of 8 | 4 of 8 |
| Humour | 4 of 8 | 6 of 8 |
| Technical, where Gemma answered | 1 of 5 | 1 of 5 |
| Privacy | 5 of 6 | 8 of 8 |
| **All** | **21 of 59 (36%)** | **32 of 61 (52%)** |

Better, and still not good. What it showed, all since worked on:

- He ignored people whose message had his name in the middle, like "went to see dad today Dave. he didn't know who I was". Both versions did it.
- He got memory questions wrong with the answer in front of him, and made up two sisters' names.
- Technical problems went to Gemma.
- He pretended to know what "sort that out" meant.

**The weak spots again, with 22 new questions.** Written after the first run and committed before the fixes, then run once.

| | 2.1.0 | 2.2.0.dev2 |
|---|---|---|
| Memory | 4 of 10 | 8 of 10 |
| Vague requests | 1 of 6 | 4 of 6 |
| His name in the middle of a message | 1 of 6 | 4 of 6 |
| **All** | **6 of 22 (27%)** | **16 of 22 (73%)** |

Still wrong: "which one" with nothing before it got "Always Airbus". "Is that enough do you think" got a speech about being an AI. "That's me told Dave!" was ignored. "What a goal Dave!!" got nonsense about a simulator. Two memory answers were wrong and have been fixed since: he said somebody's wife was called Harry, and he took a fear of moths for a crisis.

The router has its own sets, `unseen_2` to `unseen_4`. The numbers under section 7 are from the last of them.

Nemotron's answers couldn't be judged, because it can't be reached from where this is tested. Only whether the question got to it.

## Known limits

- **Gemma is still a small model.** Its jokes are hit and miss, and no amount of direction fixes that. When it misses, it's usually flat, and sometimes it makes no sense.
- **It still makes things up now and then.** The program catches the usual wordings and any name nobody has mentioned. It can't catch everything.
- **Reading the room is rules and examples, not understanding.** Hints get past him more often than not.
- **He can take a real question for a joke**, about once in 25 on the examples he learned from. If it looks like a real question he has to be surer before he does.
- **The router can't always say why.** "It reads like a technical problem" is all it knows. It misses about one in six, and now and then a household fault goes online.
- **In the open he can be out of date on purpose**, when the change was only said in private.
- **What makes people laugh takes time.** He needs 20 jokes with somebody before it changes anything.
- **Claude wrote the questions as well as the code.** They were locked first, but a set written by Harry that Claude never sees would be a fairer test. `evaluation/unseen_5.json` shows the format, and `evaluation/run.py` runs it.

## Suggested order

1. 2.2 (this one): social intelligence, shared experiences, humour.
2. 2.3: remembering what fixed a problem, weak subjects, contradictions between sources. The plan is in `docs/LEARNING.md`.
3. 2.4: speaking first, off by default, with quiet hours, limits and opt-outs for each person.
4. 2.5: his own calendar and diary. Better after 2.4, because it gives him something to speak first about.
5. 2.6: the control centre.
6. 3.0: voice, if measuring says it can work.
