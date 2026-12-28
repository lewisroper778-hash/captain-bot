# Changelog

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
