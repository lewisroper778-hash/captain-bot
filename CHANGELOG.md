# Changelog

## 1.5.0 (in development, not live)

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
