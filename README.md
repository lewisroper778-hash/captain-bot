# Dave, the captain

Dave as an AI airline captain. He sits in your Discord server and talks like one of the group. He uses the original Dave's Discord account, so there is no new bot to create, but he is a separate program with his own storage. The original Dave's app, code and memories are not changed.

**Only run one Dave at a time.** Both use the same Discord account, so if both are running, both will answer. To go back, stop this app and start the original.

## What he does

- **Chats like one of the group.** He follows conversations between several people, knows who said what, and tells two people apart even if they use the same name. He answers to his name however it's spelled and wherever it is in the message, and once you're talking to him you don't need it. How much he joins in is [up to you](#in-a-group-chat).
- **Remembers people and conversations.** See [Memory](#memory).
- **Has an identity.** His age, husband Harry, the kids, his favourites, his looks and his stories are kept apart from memory in `captain/character.py`, so nobody can rewrite him from chat and he stays the same whichever model is answering.
- **Knows his mates.** In ordinary chat the home model answers, with whatever the message brings to mind: a callback, a habit, a job you left half done, how you like to talk. If nothing fits he leaves it out, and any "last time you..." that isn't in his memory is removed before it's sent.
- **Has his own running jokes.** The original Dave's one-liners and Harry's takeovers are still there, picked without any AI. Jokes stop when somebody is having a hard time, or asks him to pack it in.
- **Has personal sign-offs**, kept by Discord ID: `/signoff set`. Anyone can refuse theirs with `/signoff stop`.
- **Reads posted files:** PDF, Word, Excel, CSV, code and logs. Passwords, keys, email addresses and Windows user names are blanked out before any model sees them.
- **Has photos.** Ask for a selfie, or one with Harry. If someone posts one of his own photos, he knows it's him, even if it has been resized, compressed, mirrored, screenshotted or lightly cropped. It compares whole pictures, not faces, so he can't recognise a new photo of himself or a real person.
- **Knows aviation**, sims and add-ons, with live METARs, TAFs and runway winds worldwide, exact flight maths, web search with sources, and your own manuals by page number.
- **Reads screenshots**, such as an ECAM page or an MCDU error. Personal details in them are painted over before they go online, and personal pictures are only looked at on your own server.
- **Troubleshoots** logs, settings files, PCs and code, including public GitHub repositories you mention. He can suggest commands but has no way to run them, and the program adds a warning to dangerous ones.
- **Changes pictures.** "Dave enhance this", "make it 4K", "too dark, sort it out", "crop it square", "a bit less than that". It's done on your own server. He can't make a picture from nothing, or take somebody out of one, and he says so. See [Pictures](#pictures).
- **Knows when something's in another language**, about 70 of them, without being told. "Dave, translate this to Spanish", "what's she on about", `/translate`, or right-click a message > Apps > Translate to English. He says when he isn't sure.
- **Goes back to it.** "Try again", "that's wrong" and "are you sure?" are about the last thing he answered for you. He checks it, and doesn't change a right answer to please you.
- **Puts emergencies first.** If a pet or a child has swallowed something dangerous, somebody has collapsed or there's a smell of gas, the first line is who to ring.
- **Decodes and encodes** without using any AI: binary, hexadecimal, octal, ASCII decimal, Base32, Base58, Base64, Base85, Morse, NATO phonetic, URL, HTML entities, Unicode escapes, ROT13, Caesar, Atbash and Vigenere. He also reads JWTs, names common hashes, works out which code something is, and peels off several layers.

## Pictures

Post one and say what you want, reply to somebody else's, or carry on about the last one. He can enhance, enlarge to any size up to 4K, sharpen, take the grain out, fix the light and colour, make it black and white or sepia, blur, crop, turn, flip, add words, change the format, and get the file under a size.

- Changes always start again from the picture as you posted it, so they don't pile up.
- It keeps the format and the camera details, but takes out where the photo was taken.
- Enlarging to 1080p takes a couple of seconds, and 1080p to 4K about half a minute. He does one at a time, and it gives way to people chatting.
- Enhancing sharpens what's there. It can't bring back a face or a word that was never in the picture.

## Memory

It is on for everyone by default, and he tells each person so the first time he answers them.

- **There is no limit.** Nothing is dropped for being old or because there is too much of it. The only limit is the disk. `/status` shows how much there is, the space it takes and what's left.
- **What he keeps:** facts (what people fly, their sim and computer, games, projects, likes and dislikes, who their mates and family are), things they did and when, what was talked about, jobs left unfinished, and the group's in-jokes. Clear statements are saved on the spot. The rest is picked up when a conversation he was part of has been quiet for five minutes.
- **When things change:** a new fact replaces the one it contradicts, and the old one is archived, so he can still answer "what did I used to fly?". Repeats are folded together at night. Only the person themselves can delete anything.
- **What he leaves out:** jokes and exaggeration, and anything about health, money, love lives, religion, politics, where people live, or passwords. Someone can ask him to remember most of those about themselves ("Dave, remember I'm allergic to nuts"), but never passwords or contact details, and never private things about somebody else.
- **Whose it is:** each person's memories are filed under their Discord ID, only used when talking to that person, and only on the Discord server they were said on. Their saved details are never listed in a channel: he sends them in a direct message. What was said in a channel that not everyone can read is only used in that channel, and it can't change what he says anywhere else. If somebody moves a plan or gives something up in a private channel, he carries on in the open as if it hadn't been said.
- **Keeping it right:** `/memory show` lists everything, a page at a time, or `about:` finds one subject. `correct`, `forget`, `off` and `on` do what they say. Plain words work too: "Dave, what do you know about me?", "forget about the 737". Forgetting is for good, so more than ten things at once needs an "I'm sure".
- **Corrections for everyone:** when a server manager corrects him about aircraft or how something works, he learns it. When anyone else does, it waits in `/note pending` for a manager to approve. Nothing about a person is ever shared this way.
- **How sure he is, and for how long:** things he has heard more than once count for more. "This week I'm on the ATR" runs out by itself.
- **Looking after it:** backed up at 4am into `backups` in his storage, with the last seven kept. An update copies the database first, and undoes itself if anything goes wrong.

### It never leaves the server

Only the home model (Gemma) and the small meaning model, both in Ollama, ever see memories. There is no setting that changes this.

- The online model gets the question and the recent chat. It doesn't get memories, and it doesn't get anything Dave said that he may have said from memory. A message of his counts as private unless it's certain it was written without any.
- Replying to one of those messages, pasting it, or asking Dave to translate it doesn't carry it out either. A question that only makes sense with it is answered at home.
- When the home model looks something up, words it can only know from memory are taken out of the search first.
- If the home model is down, he says his memory isn't available. He doesn't ask anyone else.
- Everything from memory also carries an invisible mark, and the code that talks to online models refuses to send anything with that mark. This is a second lock in case of a mistake in the first.

What does go online: the question, up to 40 recent messages of ordinary chat, display names, and how to write the answer ("keep it short", "no swearing") without saying who asked for that.

### Finding things

A search uses meaning, shared words, importance, how often something has come up and how recent it is. What it's about decides whether something comes up at all. The rest only settles the order, so an old memory is never out of reach. The search goes through indexes in the database file and never loads it all.

Measured with real sentences and the real meaning model on two 2.3 GHz server cores, with every memory belonging to one person, which is the worst case:

| | 10,000 memories | 100,000 memories |
| --- | --- | --- |
| Recall during a chat | 45 ms | 102 ms |
| A question about the past | 103 ms | 206 ms |
| Saving something new | 23 ms | 34 ms |
| Extra RAM | 4 MB | 4 MB |
| Database file | 8 MB | 85 MB |

Among 100,000 it found 96% of the true ten closest memories (77 of 80 in eight searches). `tests/test_scale.py` repeats both sizes on every build.

## How he avoids talking nonsense

A checker reads every answer before it's sent, and catches repetition, gibberish, answers about the wrong thing or to the wrong person, and contradictions. He gets one more go. If that fails too, he says he's lost his thread instead of sending it. `/status` shows how often that has happened. It can't tell a weak joke from a good one.

## How he avoids making things up

After answering, the program compares his figures and dates with what was looked up. If one doesn't match, or two sources disagree, he gets one go at fixing it. If it still doesn't add up, the answer says what he couldn't confirm.

He is told to look up exact figures and to say when he isn't sure. The sources line under an answer is built by the program from what was really fetched, so he can't invent one. If an answer has figures and no source, the program adds "Figures from general knowledge, not checked against a manual".

He will still be wrong sometimes. Your manuals and `/note add` are the best way to improve him. He is for simulators and general knowledge, not for flying or fixing a real aircraft.

## Testing him

`/benchmark start` asks him questions with known answers, when nobody needs him. **Quick** is 60 questions, about 15 of them online, and takes a day or two. **Full** is 1,040, about 220 of them online, and takes two to three weeks, because it uses at most 25 of the 50 free online requests a day. `/benchmark results` shows his score by subject beside the last version's. Run a quick one after every update, and a full one before a big release.

It can't tell whether he's funny. `/benchmark jokes` shows a dozen of his replies so that you can judge.

## Commands

| Command | What it does |
| --- | --- |
| `/metar` | Live weather and runway winds, without using the AI |
| `/routing` | Who answered lately, why, how long it took and what it cost |
| `/participation set`, `show` | How much he joins in in this channel |
| `/participation why` | Why he answered or ignored the last few messages. Also on a message: right-click > Apps > Why did Dave do that? |
| `/participation me` | Ask him to wait until you call him, everywhere |
| `/status` | AI allowance used today, memory and processor, manuals, version |
| `/manual add`, `list`, `remove` | His aircraft manuals (PDF, TXT, MD) |
| `/note add`, `list`, `remove` | Teach or correct him |
| `/note pending`, `approve`, `reject` | Corrections people have suggested |
| `/memory show`, `correct`, `forget`, `off`, `on` | What he remembers about you. Only you see it |
| `/signoff set`, `stop`, `allow` | Personal sign-offs |
| `/benchmark start`, `results`, `stop`, `jokes` | Test how good he is, with 60 or 1,040 questions |
| `/translate` | Translate something |
| `/decode`, `/encode` | Codes and ciphers |

`/manual`, `/note`, `/benchmark`, `/routing` and `/participation set` need the Manage Server permission. You can change that in Server Settings > Integrations. Manuals too big for Discord can be copied into the `manuals` folder in his storage, and he picks them up within five minutes.

## Setup

1. Make a dataset called `captain-bot` on TrueNAS.
2. Copy `DISCORD_TOKEN`, `OLLAMA_URL` and `OPENROUTER_API_KEY` from the original Dave's app settings. Get a Tavily key at https://app.tavily.com for web search.
3. Stop the original Dave's app. Don't delete it.
4. In TrueNAS go to Apps > Discover Apps > three dots > Install via YAML, paste `truenas-app.yaml`, and fill in the four values and your pool name.

To update him, stop and start his app. To go back to the original Dave, stop him, restart Ollama and start the original.

### Trying a new version safely

Give the test version its own app, its own Discord bot and its own dataset (such as `dave-test`), with `:dev` instead of `:latest`. The live Dave, his image and his memories are then never touched, and going back means stopping the test app.

If both use the same OpenRouter key they share its 50 requests a day, and neither can see what the other has used. Don't run `/benchmark` on the test one while people need the live one.

### Going back to an older version

**From 2.2.1 to 2.2.0:** stop his app, change the image from `:latest` to `:2.2.0`, and start it. His memories stay as they are. 2.2.0 doesn't know about `/participation`, so it ignores those settings, and they're still there if you come back.

**From 2.2.0 to 2.1.0:** stop his app, change the image from `:latest` to `:2.1.0`, and start it. His memories stay as they are, with nothing to copy. 2.1.0 doesn't know about plans, so it won't mention them, and they're still there if you come back.

**From 2.1.0 to 2.0.0:** stop his app, change the image from `:latest` to `:2.0.0`, and start it. His memories stay as they are, with nothing to copy.

**To 1.4.0:**

1. Stop his app.
2. In his dataset, rename `captain.db` to `captain-new.db`. If there are files called `captain.db-wal` or `captain.db-shm`, rename those too.
3. Open `backups`, copy the file called `captain-before-2.0.0-...` into the dataset, and name the copy `captain.db`.
4. In the app's settings change the image from `:latest` to `:1.4.0`, then start it.

Everything he knew before the update is back. Anything he learned afterwards is still in `captain-new.db`. Step 3 matters: version 1.4.0 only keeps 30 facts a person, so with a newer database it would drop the oldest one each time it saves something.

He needs the Attach Files permission in Discord to send photos.

## His models

- **Nemotron 3.5 Super VL** on OpenRouter answers aviation and hard questions, and reads technical pictures. The free allowance is 50 requests a day.
- **Gemma 4 E2B** (`gemma4:e2b-it-qat`, a 4.3 GB download) runs in Ollama on the TrueNAS. It handles ordinary chat, everything to do with memory, and Dave's diary. It takes over completely when OpenRouter is out of allowance or offline. It also reads pictures. It is a small model: good company, but slower and more often wrong on technical questions, which is why those go to Nemotron.
- **Groq** is supported but not used in `truenas-app.yaml`, to leave its allowance to NAVDECK.
- **all-MiniLM** is a tiny model that runs inside Dave, not in Ollama, so that it never pushes Gemma out of memory. It lets him find memories by meaning, not just by the same words.

### In a group chat

He answers to Dave, Captain and Skipper, spelled right or not ("Dvae", "Captian"), anywhere in the message. He knows "what do you reckon Dave" is for him and "I told Dave" isn't. After that you don't need his name for the next five minutes or so, even if other people are talking as well. If you turn to somebody else, he keeps out of it. He never starts a conversation.

Each channel has a level, which `/participation set` changes:

| Level | When he answers |
| --- | --- |
| Only when called | His name, a mention or a reply, and nothing else |
| Normal, unless you change it | Also carries on a conversation, and answers a question if nobody else has been about for ten minutes |
| Joins in | Also answers a question that nobody else has after 45 seconds |
| His channel | Everything that isn't for somebody else |

He leaves at least five minutes between times he joins in without being asked, and `/participation set` can change that too.

Direct messages never need his name. `ALLOW_DMS=false` turns them off. In a private channel he doesn't join in until somebody has chosen a level there. He keeps out of anything that sounds personal unless it's said to him, never answers other bots, and says nothing if joining in goes wrong. `/participation why` says what made him answer or not, and never what was said.

All of that is worked out in his own program. No model that writes is asked, so it costs none of the 50 requests. To follow a conversation he holds the last 16 messages of each channel in memory. They aren't saved, and they're gone when he restarts.

He also works out when somebody means more than they say, such as a double meaning, a dig, or "I'm fine", and tells Gemma before she answers. That comes from about 1,300 written examples in `evaluation/what_they_mean.py`, and a short dictionary of British sayings in `captain/sayings.json`. If somebody has said they're under 18, he doesn't flirt or make rude jokes with them.

If you only type "Dave", he waits a moment for the rest. Say "change the record" and he'll drop a joke for six months.

Tell him what you've got coming up ("I'm off to Tenerife on Friday") and he'll ask how it went the next time you talk. If the day isn't clear, like "next Friday" on a Monday, he asks which one you mean. `/memory show` has everything he's kept, and `/memory off` stops it.

### Who answers what

Gemma answers unless there's a reason not to. These go online: aviation questions, technical faults, code, files and technical pictures, things that change (news, prices, scores), health, legal, money and safety, planning, sums with several steps, and hard questions with several parts. Memories, personal pictures and anyone having a hard time always stay at home.

You don't have to ask a question. "My A320 won't hold the localiser" is enough, because he goes by what a message means as well as its words. He learned that from about 690 written examples in `evaluation/who_answers.py` and `tests/everyday.py`. After changing any of the examples in `evaluation/`, run `python evaluation/train.py --meaning FOLDER`, where the folder has the MiniLM files that the `Dockerfile` downloads.

Once the 50 requests are gone, Gemma stands in and says so. The program looks things up for her first, and gives her what the flying words mean from its own dictionary (`captain/flying.json`, which you can add to). She's reliable on ordinary questions and flying terms, and not on faults, limits or anything obscure. He won't guess an aircraft limit.

Say "look it up" to send the last question online. Ask "what model answered that?" to find out who did, from the record. `/routing` shows the totals, the reasons and what each answer cost.

Answering people always comes first. If somebody speaks while Gemma is writing the diary, the diary is dropped and done later. `/status` shows how fast it reads and writes on your server.

When he starts he unloads whatever else is in Ollama's memory, downloads Gemma if it is missing, loads it and keeps it loaded. He checks every five minutes and loads it again if Ollama has restarted. Unloading doesn't delete anything: the original Dave's models stay installed. `/status` shows how it is going.

`AI_MODELS` sets which models are used, and in what order. To leave other models in memory alone, set `OLLAMA_UNLOAD_OTHERS=false`.

## Limits and privacy

- OpenRouter's free models allow 50 requests a day, or 1,000 once 10 credits have been bought. Most real questions take one or two. After that Gemma answers until midnight UTC.
- Questions that go online take the recent chat and any picture with them, but never memories (see [above](#it-never-leaves-the-server)). The free model's provider logs what it is sent, so keep personal details out of questions. Web searches go to Tavily, and Wikipedia is used without a key. Words he's asked to translate are looked up in Wiktionary. None of them is told who asked. Let your friends know.
- Changing pictures never sends them anywhere. Reading a technical screenshot can, as before, with personal details painted out.
- To use a stronger paid model, set `AI_MODELS` (see `.env.example`).

## Changing him

His character is in `captain/character.py`, and how he talks and works is in `captain/persona.py`. New versions are built on the `develop` branch and published only as `:dev`. The live app uses `:latest`, which only `main` can publish. His name is set by `BOT_NAME`. Tests: `pip install -r requirements-dev.txt && python -m pytest`.

`evaluation/` has chats for comparing versions. `python evaluation/run.py --scenes evaluation/unseen_5.json --code . --meaning FOLDER --ollama http://SERVER:11434` puts them through Dave's own code with the real Gemma, and `--code` can point at any version. `python evaluation/listen.py --scenes evaluation/unseen_6.json --code . --meaning FOLDER` plays out chats with their timings and checks who he answers. It needs no model. Use invented people only.
