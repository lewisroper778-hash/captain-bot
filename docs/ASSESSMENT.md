# Where Dave stands against the roadmap

Checked against the code at 2.1.0, then updated for 2.2.0.dev1. **Yes** means it's there and tested. **Partly** means some of it is. **No** means nothing does it yet.

"Tested on the real model" means the public copy of the same Gemma file, with invented people. It isn't the live server.

## 1. Social intelligence

| Wanted | At 2.1.0 | Now |
|---|---|---|
| Several people in one conversation | Partly: names, but not who was talking to whom | Yes. Replies and names are followed, and Gemma is shown "Sam (to Tom): ..." |
| Who "him", "them" or "this lad" is | No. He told off the person asking | Yes, from who has just been talking |
| Taking a side when asked | No. "We haven't settled anything" | Yes |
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
| Never inventing a shared past | Partly. The program removes sentences that claim one | Partly. Better, not solved: see the limits below |
| Server and user separation, consent, deletion, no limits | Yes | Yes, and the new tables follow the same rules |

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

## 7. Routing: Yes

Done in 2.1.0. Nothing here changes what goes online. Confidence is judged from the wording of the answer, which is the weakest part.

## 8. Control centre: No

`/status`, `/routing`, `/memory`, `/note` and `/benchmark` cover some of it inside Discord. Most of the figures a dashboard needs are already recorded.

## 9. Voice: No

Not looked into yet. On this processor Gemma alone takes several seconds an answer, so whether it's feasible has to be measured before anything is designed.

## 10. Hardware: Yes

Everything added here is plain rules and small lookups. With 10,000 memories: reading the room 0.1 ms, plans 4 ms, the whole memory search 0.14 s. No extra model and no measurable extra memory.

It does mean more messages reach Gemma: a hello used to be instant, and now takes as long as any other chat reply.

## How it did on the real model

Judged by reading every reply, so it's one opinion, and the scenes were also the ones the directions were tuned on. At 2.1.0, 7 of 15 awkward moments in invented group chats were misread. With 2.2.0.dev1 it was 9 of 70, and the cause of 4 of those has since been fixed. The other 5 were a wrong target twice, two that made no sense, and one joke missed. More were right but flat. These are Gemma's raw words, before the program's own answer checks.

## Known limits

- **Gemma still makes things up now and then.** Asked about somebody's old flat, it said "at least we had a roof over our heads". He's now told to ask instead of guess, which worked in the tests. The program can't catch every case.
- **It's rules, not understanding.** A joke with none of the usual signs in it will be missed, and a new kind of sarcasm will be taken at face value.
- **Feelings are guessed from words**, so he's told to go easy and never told that somebody is upset for certain.
- **Dates are only understood when they're clear.** "Some time next week, maybe" is left alone.
- **What makes people laugh takes time.** He needs 20 jokes with somebody before it changes anything.

## Suggested order

1. 2.2 (this one): social intelligence, shared experiences, humour.
2. 2.3: remembering what fixed a problem, weak subjects, contradictions between sources.
3. 2.4: speaking first, off by default, with quiet hours, limits and opt-outs for each person.
4. 2.5: his own calendar and diary. Better after 2.4, because it gives him something to speak first about.
5. 2.6: the control centre.
6. 3.0: voice, if measuring says it can work.
