# Where Dave stands against the roadmap

Checked against the code at 2.1.0, then updated for 2.2.0. The results below are from 2.2.0.dev2, which is the same code. **Yes** means it's there and tested. **Partly** means some of it is. **No** means nothing does it yet.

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
| Joining in without being asked | No | No. That's unsolicited, so it belongs in 2.4 with its opt-ins |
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
- **Reading the room is rules, not understanding.** A joke with none of the usual signs will be missed.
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
