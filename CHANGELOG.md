# Changelog

## 1.5.0 (in development, not live)

### Added
- Memory of conversations, unfinished jobs and in-jokes, as well as facts. On by default, and each person is told the first time.
- Recall by meaning, using a 46 MB model in Ollama. Falls back to matching words.
- New facts replace the ones they contradict. Repeated and important ones are kept longest, and old trivia is dropped.
- Personal memories stay on the TrueNAS. `/memory cloud` lets the online model use them, and shared ones need everyone's permission.
- What's said in a private channel stays in that channel.
- `/memory correct` and `/memory cloud`, forgetting by subject, and plain words for all of it.
- Corrections from anyone who doesn't manage the server wait in `/note pending`.
- People can ask for shorter or longer answers, no jokes, or no swearing.
- Reads posted PDF, Word, Excel, CSV, code and log files, with passwords and personal details blanked out.
- Checks the figures and dates in an answer against what was looked up, with one retry, and says what couldn't be confirmed.
- Better research: whole pages, official sources first, page dates, and Wikipedia as a backup.
- The full character sheet, the original Dave's banter and Harry's takeovers, a corner photo, the wave video and the sofa song.
- Personal sign-offs by Discord ID.
- Nightly backups, and a copy of the database before every upgrade.

### Changed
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
