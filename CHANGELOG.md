# Changelog

## 2.3.0.dev1 (29 December 2026, development only)

Four faults found in live use of 2.2.1, a comparison of Dave with the bare model, and a review of how he's built. The findings, the results and what's still wrong are in [docs/REVIEW-2.3.md](docs/REVIEW-2.3.md). Nothing about the memory file changes, so you can go back to 2.2.1 at any time.

### His family
- Fixed, **live**: "Who is Chardonnay?", then "Wife?", got "She's my wife, yeah."
- What he knows about his family comes from his story. The program works out what somebody has just claimed or asked, gives the model the facts, and checks the answer before it's sent. This is the same for every model.
- Short follow-ups are taken with what came before: "wife?", "brother?", "so your nephew", "your flatmate sounds fun".
- A missing apostrophe doesn't get past him: "Chardonnays your sister right".
- Other people's families are left alone.

### Pictures
- Fixed, **live**: "Dave enhance this" got a description, a joke and something about Windows updates.
- He can change pictures: enhance, enlarge (up to 4K), sharpen, clean up grain, brighten, darken, contrast, colour, black and white, sepia, crop, turn, flip, add words, change format, make the file smaller. It's all done on your own server, and pictures never leave it for this.
- Ask in your own words. It works on a picture in the message, in the one you reply to, or your last one. "A bit more", "too much", "undo that" and "go 4K instead" carry on from the original.
- He says what he did. He says so when he can't do something, such as removing a person, or making a picture from nothing.
- Where a photo was taken is removed from anything he sends back.

### Doing things, or talking about them
- He tells "remind me at 6" from "how do I set a reminder". When he can't do something he says so, and never says that he has or will.

### Languages
- Fixed, **live**: "Mér finnst gaman í typpi" got a line about nothing, then a wrong translation, and "try again" got something about pictures.
- He notices when something's in another language, without being told. It knows about 70 languages, and takes well under a thousandth of a second.
- Sayings and rude words are looked up in Wiktionary. Single words and set phrases ("how do you say sorry in Norwegian") come straight from it.
- He says when his version of a language is shaky, and offers to ask the online model.

### Keeping track
- "Try again", "that's wrong" and "are you sure?" go back to the last thing he answered for you. He works it out again, and the second time he asks the online model. He sticks to a right answer.
- Sums carry on exactly: "minus 60", "half that".
- With two conversations going at once, he keeps each person's side separate.

### Getting it right
- Fixed: anything without a question mark could be answered as banter, such as "I've got 12 sweets and give away 5, how many have I got", "my phone won't charge" or "whales are fish aren't they".
- Questions with a right answer now go to the home model with a short brief, without his personality. On the last unseen set he went from 10 of 36 to 20.
- Sums with several steps go to the online model while there's any allowance left.
- A flying dictionary of 114 entries. Without it the home model said that you pull back when the stall warning goes off.
- When the online model is out and the home one steps in, he says so. He won't guess an aircraft limit.

### Emergencies
- When a pet or a person may have swallowed something harmful, somebody has collapsed, or there's a smell of gas, the first line is who to ring. The program writes it, not the model.

### Also fixed
- "Dave can a 737 land itself" was ignored.
- Photos taken sideways were the wrong way up in some answers.
- Good answers were thrown away for having "alright" or "instructions" in them.

### Testing
- Six new locked sets, 194 scenes in all, with every first answer and mark in `evaluation/results/`.
- 1,285 tests. Each new part was broken on purpose to see that a test noticed.

## 2.2.1 (28 December 2026)

Two faults found in live use of 2.2.0: he often didn't notice he was being talked to, and he missed the joke.

### Knowing when he's wanted
- Fixed, **live**: anybody else saying anything, even another bot, ended his conversation with you.
- Fixed, **live**: anything you typed while he was still answering was ignored.
- Fixed, **live**: "What do you reckon Dave?", "Dvae what do you think" and "Dave does Harry like football" were ignored.
- He knows his name with a slip in it, in any case, with or without punctuation, anywhere in a message. "I told Dave" and "Dave's a legend" are still about him, not to him. Somebody in the chat called Davy isn't a spelling mistake.
- Once you're talking to him you don't need his name. He can follow several people at once, and lets go when you turn to somebody else or the chat moves on.
- With nobody else about, he answers a question that has no name in it. With other people there, he only does that in channels set to "Joins in", and he gives them 45 seconds to answer first.
- Direct messages work, and never need his name. They were off unless somebody turned them on.
- New: `/participation set`, `show`, `why` and `me`, and "Why did Dave do that?" on any message.
- After a restart he reads the last few messages once, so a conversation carries on.
- Joining in never uses the last 20 online requests of the day, and if it goes wrong he says nothing.

### Getting the joke
- Fixed, **live**: anything with Harry's name in it told Gemma to make up what was going on at home, so "is Harry getting lucky tonight?" got a story about debugging and tea. He now only does that when somebody asks what's happening at home.
- He works out when somebody means more than they say: a double meaning, flirting, a wind-up, sarcasm, a hint, an excuse, a polite no, a moan put as a question, or "I'm fine" when they aren't. Gemma is told which before she answers.
- He knows about 125 British sayings, such as "gone pete tong" and "a face like a slapped arse". They're meanings, not replies.
- Banter about planes stays with Gemma and doesn't use an online request.
- Nothing flirty or rude for anybody who has said they're under 18.
- "I think" at the end of a message could get a speech about being an AI.

### Testing
- `evaluation/listen.py` plays out chats with their timings through any version. Two new locked sets, one for who he answers and one for jokes, with their results in `docs/ASSESSMENT.md`.
- `evaluation/train_router.py` is now `evaluation/train.py`, because it trains three things.

## 2.2.0 (28 December 2026)

### Second development version (2.2.0.dev2)

After Harry's independent review of dev1. Every fault marked **live** was in 2.1.0 too.

#### Privacy
- Something said in a private channel can only change what he knows in that channel. In the open he carries on as if it hadn't been said.
- Fixed: moving a plan in a private channel changed the date everybody could see.
- Fixed: finishing something in a private channel wrote what was said into a memory everybody could see.
- Fixed, **live**: `/memory show` told somebody what another person had said about them in a private channel or on another server.
- Fixed, **live**: "I mainly fly the 737 now", said in private, retired the public fact, and so did "I've given up Fortnite".
- He won't keep a fact about somebody whose memory is off.

#### Dates
- "In a month" is the same day next month, or the last day if there isn't one. It was 30 days.
- He asks when people really do mean different things: "next Friday" said on a Monday, "on Friday" said on a Friday, "next weekend", "next March" said in January. He asks once, and saves nothing until he knows.
- He says so when a date can't exist (31 April) or doesn't agree with its day (Friday the 14th, when that's a Thursday).
- "In March", said in March, was a year out. "24/7" was a date.
- Days are UK days everywhere, so a clock change can't move anything.

#### Reading the room
- Works out who "him" is from who was talking to whom, names, and what was said, not from who spoke last. Knows when it's somebody who isn't there, like "my landlord". Asks when it could be either of two people.
- Doesn't take sides until he has heard both. Asks what it's about.
- Tells real anger from banter. Doesn't bite back, join in or pass it on.
- Admits it when a joke went over his head, and says sorry when he joked about something serious.
- "That's not funny" used to switch his jokes off for good. Now he says sorry and carries on.
- Asks what somebody means by "sort that out" or "do the usual" when nothing in the chat says.
- **Live**: a message with his name in the middle was ignored, like "went to see dad today Dave. he didn't know who I was".
- Being scared of geese isn't treated as a crisis any more, **live**.
- "Dave is it rude to..." was ignored, **live**. "Remember that weekend in Whitby?" was saved as a memory, **live**.

#### Not making things up
- His instructions said "you go back years with these people", which invited it. That's gone.
- Catches more ways of claiming a shared past. If that's all there was in an answer, he has one more go, and if it happens again he says he has lost his thread.

#### Answering from memory
- **Live**: asked "what do I fly?", he could say he'd forgotten with the answer in front of him, or make up somebody's name. The program now checks these answers against what was said. He gets one more go, and if that's wrong too the program says it itself.
- Knows more questions are about somebody's own life, like "what car have I got" and "who's my best mate". With nothing to go on he says so, and that goes for anybody whose memory is off too.

#### Who answers
- **Live**: a technical problem told as a statement ("my A320 won't hold the localiser") mostly went to Gemma. The router now weighs up what a message means as well as its words.
- "RTX 4070" and "PMDG 737" no longer count as error messages.

#### Speed
- **Live**: the time was at the start of Gemma's instructions, so a quarter to a third of them had to be read again whenever the minute changed. He's now told the date in the message, and only when it matters.
- `/status` shows how much memory and processor he uses, and how much the server has left. `/routing` shows the usual, slow and slowest times.

#### Testing
- `evaluation/` has a runner that puts the same chats through any two versions, five sets of unseen questions with their results, and the examples the router learned from. None of it goes on the server.

### First development version (2.2.0.dev1)

The first part of the long-term roadmap: social intelligence, shared experiences and humour. `docs/ASSESSMENT.md` says what was there already and what's still missing, and `docs/DECISIONS.md` says why it's built this way.

#### Reading the room
- Works out what each message means before Gemma sees it: teasing, serious, being put right, asked to take a side, pleased, low, moaning, off to bed. Before, he often missed it.
- Knows who "him", "them" and "this lad" are, and says things to the right person when asked to tell them something.
- Sees who was talking to whom.
- Argues when somebody says the opposite of what he believes, and owns up when he's wrong. The calendar settles arguments about dates.
- Hears his name without a comma. "Not a great day today Dave" used to be ignored.
- Stays out of it when somebody turns to another person by name. He used to answer that if he'd just been talking to them.
- Answers "ask Dave, he'll know".
- Waits for the rest when somebody only types "Dave", then answers both messages together.
- Gives a thumbs up to "cheers" instead of making a conversation of it, except when somebody has had bad news.

#### Shared experiences
- Remembers what people say they have coming up, with the date. Mentions it once before, and asks how it went once after. Plans can move or be called off.
- Answers "when's my driving test?" from the date itself, with no AI.
- Something left unfinished is closed when they say it's done, so he doesn't ask about it again.
- Counts how many times somebody has moaned about the same thing. Never about a person.
- Knows the last thing two people did together, and notices when somebody has been away for 12 days or more.
- `/memory show` lists what's coming up, and forgetting covers all of it.

#### Humour
- Hellos, goodbyes, comebacks, roasts and plain jokes are his own words now. The written lines are for when no model can answer, for jokes of a named kind, and for the running jokes the group set up.
- Learns which sort of joke makes each person laugh, from laughs and laughing reactions. Counts only.
- The more he uses a story, the longer he leaves it: 2 days, then 4, 8, 16 and up to 45. "Change the record" rests it for six months.
- A phrase he has already used twice lately is written again, and "mate" is dropped after two in a row.
- What he says he thinks of something is kept, so that he doesn't change his mind the next day.
- Never jokes about drinking and flying.

#### Fixed
- "I passed my driving test first time!!" counted as frustration.
- "We had to put the dog down this morning" wasn't recognised as bad news, and "my GPU died" was.
- Somebody whose dog had died was pointed to the Samaritans. The numbers are now for anything that suggests a person is at risk, and any doubt counts as risk.
- A friend who shares a name with somebody in his examples could have been told about things that happened in them.

#### Under the bonnet
- Five small tables and a trigger. Going back to 2.1.0 needs no restore, and was tested both ways.
- 40 group-chat questions in the benchmark, which now has 1,040.

## 2.1.0 (28 December 2026)

### Second development version (2.1.0.dev2)

- Asked how to say something in another language, he picks out the exact words first. The home model had given only "the train station" for "where is the train station".
- A question with the word "train" in it, or "how do you make…", no longer counts as asking how he works.

### First development version (2.1.0.dev1). Includes 2.0.1, which was never released on its own.

#### Who answers
- Found out why simple questions used the online model. The rule was the wrong way round: every question went online unless it matched a short list of matey phrases. Now home is the default, and a message only goes online for a reason.
- The reasons: an aviation question, a technical fault, code, a file or technical picture, a page to read, something that changes and has to be looked up, health, legal, money or safety, planning, a hard question with several signs of difficulty, carrying on with one of those, or being asked to.
- Aviation stays online because the home model isn't good enough at it. Tried on 18 basic aviation facts it got 7 right, and was sure of itself when wrong. On 30 everyday facts and definitions it got about 25.
- If the home model is slow or down, chat never moves online. An everyday question can, but only while more than 20 of the 50 daily requests are left.
- A second go at a poor answer always stays with the model that had the first.
- Somebody having a hard time is answered at home, not online. If they may be in danger, the program itself adds 999 and Samaritans.
- Short translations are done at home.
- "Look it up" sends the last question to the online model. He offers that when he isn't sure, or gives a figure that wasn't checked.

#### Without any AI
- "What's the weather at EGCC?" is answered straight from the live report. "What time is it in Tokyo?" is worked out by the program.
- For figures and dates, the program does a quick web search and gives the home model only the sentences that answer it. At most 12 searches a day, then the encyclopaedia.

#### Being able to check
- "What model answered that?" is answered from a record of what really happened, never by a model. Reply to an older message to ask about that one.
- `/routing` shows the share answered at home, online and without AI, why he went online, anything that didn't go to plan, second goes, times, and the requests each answer used. Nothing about who asked or what was said is kept, and it's cleared after 30 days.
- Questions about how he works are answered from his real settings.
- The benchmark sends each question wherever the real router would.

#### Fixed
- "What's my dog called?" went online, where memories aren't allowed, so he couldn't know. It's now answered at home.

## 2.0.1 (never released on its own)

- Fixed: Gemma could be unloaded and loaded again on every message. Version 2.0.0 added a second, tiny model in Ollama for finding memories by meaning. Where Ollama had room for only one model at a time, the two kept pushing each other out. The tiny one now runs inside Dave, with the same results, so Gemma is the only model he uses in Ollama.
- `/status` says if Ollama ever has to load Gemma again, how often and when, and whether memories are being found by meaning or only by matching words.
- The image is about 200 MB bigger, and Dave himself uses about 180 MB more memory. Ollama uses less.

## 2.0.0 (28 December 2026)

Not yet tried when it was released: the new parts on Nemotron, and speed on the TrueNAS itself.

### Second development version (2.0.0.dev2)

Quality, privacy and reliability only. No new features apart from the answer checker.

#### Answers that make sense
- Found out why the home model sometimes talked nonsense. The example replies were written inside its instructions, and it used them as its own memories: a message about a Windows update got an answer about a keyboard. They're now given as earlier turns of a chat, which stopped it.
- The hint about sarcasm made it explain the joke ("that means you're..."). It's now told to moan along instead.
- "Tea" is explained as the evening meal when that's what is meant, and he's told to stay on the subject and use plain words.
- A checker reads every answer before it's sent. It catches repetition, gibberish, the wrong language, talk about his own instructions, things borrowed from the examples, talking about somebody instead of to them, wandering off the subject and contradicting himself. He gets one more go, and one only, shared with the check of his figures. If that's no good either, he says so instead of sending it. `/status` counts what was stopped.
- Questions about Dave himself are answered at home, not with the online allowance.

- He puts people right when they try to change his story, won't pass on or make up what somebody else has told him, and looks up the chat for an answer before joking.
- His favourite word, "proper", is rationed by the program.

#### Privacy
- "What do you know about me?" used to list your saved details in the channel. They now go in a direct message, or he points to `/memory show`.
- Saved facts stay on the Discord server they were said on. Before this they followed people to any server Dave was on. Facts from older versions are filed under the right server at the first start.
- Health, money and similar details that people asked him to save are never said in a channel.
- Screenshots are read on this server first, and names in file paths, email addresses, passwords, keys, phone numbers and public internet addresses are painted over before the picture goes online. A picture that can't be checked stays at home.
- The same details are taken out of everything typed, quoted or looked up, at the last step before anything goes online. Bank card numbers, product keys, phone numbers, hardware addresses, private keys and Windows names with a space in them are new to the list.

#### Reliability
- The count of online requests used today survives a restart, for people and for the benchmark. Before this, a restart gave the benchmark a new allowance.
- The benchmark stops early enough that even its longest question can't touch the 20 requests kept for people.
- Tests can't reach the internet any more. One run on GitHub failed because it reached the real Wikipedia.

#### Known limits
- The checker can't tell a weak joke from a good one, or spot an answer that's well put but wrong or beside the point. It caught 5 of 12 real bad replies, and stopped none of 25 good ones. Having Gemma judge its own replies was tried and dropped: it approved the bad ones too, and added about four seconds.
- The screenshot check reads print. It can miss blurred or very small words, and doesn't recognise faces.

### First development version (2.0.0.dev1)

#### Thinks harder when it's worth it
- Works out how hard a question is, without using a model. Easy ones get a short answer. Hard ones get more room and a plan: take the parts in turn, say what's missing, check a claim before agreeing with it, compare sources, treat "what if" as a "what if".
- Does exact sums, percentages and unit conversions himself, with no AI.
- Is sent back once if an answer gives two different figures for the same thing, or contradicts what he said a few minutes earlier.
- Moans and opinions about planes or computers are chat, so they're answered at home. "Oh brilliant Dave, ..." and "nah Dave" now count as talking to him.

#### More like a mate
- Knows what time it is when somebody says "morning" at half two.
- Is told when something is probably sarcasm, when somebody sounds frustrated, and when somebody is saying much less than usual. These are nudges, never stated as fact.
- Avoids starting replies the same way, and keeps replies shorter when the last few were long.
- Has fixed opinions and is told to disagree when he does.
- Only brings up unfinished business when somebody is saying hello.

#### Memory
- How sure he is of each fact. Things he picked up himself start lower and go up when he hears them again. Less certain ones are worded that way.
- Temporary facts ("this week I'm on the ATR") run out by themselves and don't replace lasting ones.
- Reasons are kept with what happened ("diverted to Shannon, because the fuel pump failed").
- "What have I done on my cockpit?" is answered in date order.
- Fixes somebody has already tried are listed under a troubleshooting answer. The program adds that line on the server, after the online model has finished.

#### Research
- Pages he has read are kept and reused, refreshed when they're old, and used with a warning if the web is down. Searches are stored only as a scrambled mark, never as text or with a name.
- Points out where pages disagree on a figure, and headlines that their own text doesn't back up.

#### Troubleshooting
- Logs are checked against known faults for Docker, Ollama, TrueNAS, Python and simulators before the AI sees them, in the order they happened.
- Compares two posted settings files, and works out from the figures whether a PC is held back by its processor or graphics card.
- Can read public GitHub repositories that somebody has mentioned in the chat. Read only.
- Dangerous commands in an answer get a warning that the program adds. He has no way to run a command on anything.

#### Pictures
- Personal pictures are looked at by the home model only. Cockpit and error screenshots still go to the online model.

#### Benchmark
- `/benchmark start` asks him 60 or 1,000 questions with known answers in 11 subjects. Uses at most 25 online requests a day, leaves at least 20 for people, stops whenever somebody is talking, and carries on after a restart.
- `/benchmark results` compares him with the last version. `/benchmark jokes` shows his funny ones for people to judge, because a program can't.
- Every question is invented, and runs in a separate, throwaway memory.

#### Looking after itself
- Checks the memory file for damage every night, and `/status` shows that, the pages kept and average answer times.

#### Known limits
- Finding sarcasm and mood from text is guesswork, and will miss some and imagine others.
- The benchmark checks that a joke was understood, not that it was funny.
- Private GitHub repositories can't be read.

## 1.5.0 (never released on its own)

### Second development version (1.5.0.dev2)

#### Memory has no limits
- Removed the limit of 60 facts a person, the limit of 2,000 conversations and 2,000 in-jokes, and the deletion of old memories.
- Facts that are replaced are archived, and found again by questions about how things used to be.
- Things people did are kept with their dates, which is how habits get noticed.
- Repeats are folded together at night, and the older wording is archived with them.
- `/status` shows how many memories there are, the space used, the size of backups and the space free. `/memory show` has pages and `about:`.
- Backups make room by dropping their own oldest copies when the disk is nearly full, and never touch the memory itself.
- Forgetting more than ten things at once asks for "I'm sure".

#### Memories never leave the server
- Removed `/memory cloud`, and switched off any permission given with it.
- The online model no longer has a memory tool, and never sees memories, or anything Dave may have said from memory, including in the chat history, quoted replies, pasted copies and translations.
- Searches by the home model leave out words it only knows from memory.
- A second check refuses to send anything that came from memory, whatever the reason.
- If the home model is down he says that his memory isn't available, and asks nobody else.
- Corrections about a person can't be shared with everyone.

#### Better recall
- Searches everything, however old, by meaning, words, importance, repetition and recency together. It no longer stops at the last 400 conversations.
- Cut-offs set from the real meaning model's scores. The first version's were too strict and would have missed most memories.
- Questions about the past follow what they find to other times it came up, and to the rest of the same conversation.
- Works from indexes in the file: about a tenth of a second and 4 MB of RAM for 100,000 memories.

#### More natural
- Ordinary chat is answered at home with what it brings to mind, even when it's about flying. "I've just done five days of flying" used to count as a technical question.
- A shorter brief for the home model with examples of the style, tried out on the real `gemma4:e2b-it-qat`.
- Notices mood, how people like to talk, and habits. Leads with stories, not plain facts, and doesn't bring the same thing up again for a couple of days unless it's what they're on about.
- Removes any "last time you..." that isn't in his memory or the chat.
- His hand-written lines step in when no model can answer.
- The diary only credits people with what they said about themselves, and falls back on their own words when the model's summary doesn't hold up.
- `/status` shows how fast the home model is.

#### Fixed
- Messages that start with a quoted line are recognised as being for him.
- "Dave" no longer counts as a subject when deciding which model answers.

### First development version (1.5.0.dev1)

#### Added
- Memory of conversations, unfinished jobs and in-jokes, as well as facts. On by default, and each person is told the first time.
- Recall by meaning, using a 46 MB model in Ollama. Falls back to matching words.
- New facts replace the ones they contradict. 
- Personal memories stay on the TrueNAS.
- What's said in a private channel stays in that channel.
- `/memory correct`, forgetting by subject, and plain words for all of it.
- Corrections from anyone who doesn't manage the server wait in `/note pending`.
- People can ask for shorter or longer answers, no jokes, or no swearing.
- Reads posted PDF, Word, Excel, CSV, code and log files, with passwords and personal details blanked out.
- Checks the figures and dates in an answer against what was looked up, with one retry, and says what couldn't be confirmed.
- Better research: whole pages, official sources first, page dates, and Wikipedia as a backup.
- The full character sheet, the original Dave's banter and Harry's takeovers, a corner photo, the wave video and the sofa song.
- Personal sign-offs by Discord ID.
- Nightly backups, and a copy of the database before every upgrade.

#### Changed
- Dave is 35.
- The memories 1.4.0 already has are kept, but no longer go to the online model.
- Anything about health, money, love lives, religion, politics or home addresses is no longer saved unless someone asks.
- He answers to "alright Dave", "ey up Dave" and similar without a comma.

## 1.4.0 (28 December 2026): stable baseline

### Added
- Identity: Dave's age, looks, husband Harry, the kids and his favourites, from the original Dave.
- Photos: sends his own on request, and recognises copies of them.
- Memory of each person, kept by Discord ID, with `/memory show`, `forget`, `off` and `on`.
- Translator: by asking, `/translate`, or right-click > Apps > Translate to English.
- Codes both ways, without AI: binary, hexadecimal, octal, ASCII decimal, Base32, Base58, Base64, Base85, Morse, NATO phonetic, URL, HTML entities, Unicode escapes, ROT13, Caesar, Atbash and Vigenere. Reads JWTs, names hashes, detects codes and peels off layers.
- Up to 40 recent messages of context for the online model.

### Fixed
- Answers based on live weather no longer say "general knowledge" when the model forgets to mark its source.
- Runway winds are rounded before the model sees them.
- When OpenRouter's free allowance runs out he waits until it resets.

## 1.3.0 (28 December 2026)
- Plain chatter stays on the local model, to save the online allowance.

## 1.2.0 (28 December 2026)
- Runs a local model in Ollama, keeps it loaded, and unloads the previous models.

## 1.1.0 (28 December 2026)
- The captain becomes Dave, on the original Dave's Discord account.

## 1.0.0 (28 December 2026)
- First version: aviation chat, live METARs and TAFs, runway winds, flight maths, manuals, notes, web search and screenshots.
