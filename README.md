# Dave, the captain

Dave as an AI airline captain. He sits in your Discord server and talks like one of the group. He uses the original Dave's Discord account, so there is no new bot to create, but he is a separate program with his own storage. The original Dave's app, code and memories are not changed.

**Only run one Dave at a time.** Both use the same Discord account, so if both are running, both will answer. To go back, stop this app and start the original.

## What he does

- **Chats like one of the group.** He follows conversations between several people, knows who said what, and tells two people apart even if they use the same name. He answers when called ("Dave, ...", "Captain, ...", an @mention or a reply), and answers everything in his own channel.
- **Remembers each person.** Tell him what you fly and he uses it next time. He says so when he saves something. `/memory` shows it, deletes it or turns it off. It is kept by Discord ID, on your TrueNAS.
- **Has an identity.** His age, husband Harry, the kids, his favourites and his looks come from the original Dave. The wording is in `captain/persona.py`.
- **Has photos.** Ask for a selfie, or one with Harry. If someone posts one of his own photos, he knows it's him, even if it has been resized, compressed, mirrored, screenshotted or lightly cropped. It compares whole pictures, not faces, so he can't recognise a new photo of himself or a real person.
- **Knows aviation**, sims and add-ons, with live METARs, TAFs and runway winds worldwide, exact flight maths, web search with sources, and your own manuals by page number.
- **Reads screenshots**, such as an ECAM page or an MCDU error.
- **Translates.** "Dave, translate this to Spanish", `/translate`, or right-click a message > Apps > Translate to English.
- **Decodes and encodes** without using any AI: binary, hexadecimal, octal, ASCII decimal, Base32, Base58, Base64, Base85, Morse, NATO phonetic, URL, HTML entities, Unicode escapes, ROT13, Caesar, Atbash and Vigenere. He also reads JWTs, names common hashes, works out which code something is, and peels off several layers.

## How he avoids making things up

He is told to look up exact figures and to say when he isn't sure. The sources line under an answer is built by the program from what was really fetched, so he can't invent one. If an answer has figures and no source, the program adds "Figures from general knowledge, not checked against a manual".

He will still be wrong sometimes. Your manuals and `/note add` are the best way to improve him. He is for simulators and general knowledge, not for flying or fixing a real aircraft.

## Commands

| Command | What it does |
| --- | --- |
| `/metar` | Live weather and runway winds, without using the AI |
| `/status` | AI allowance used today, manuals, version |
| `/manual add`, `list`, `remove` | His aircraft manuals (PDF, TXT, MD) |
| `/note add`, `list`, `remove` | Teach or correct him |
| `/memory show`, `forget`, `off`, `on` | What he remembers about you. Only you see it |
| `/translate` | Translate something |
| `/decode`, `/encode` | Codes and ciphers |

`/manual` and `/note` need the Manage Server permission. You can change that in Server Settings > Integrations. Manuals too big for Discord can be copied into the `manuals` folder in his storage, and he picks them up within five minutes.

## Setup

1. Make a dataset called `captain-bot` on TrueNAS.
2. Copy `DISCORD_TOKEN`, `OLLAMA_URL` and `OPENROUTER_API_KEY` from the original Dave's app settings. Get a Tavily key at https://app.tavily.com for web search.
3. Stop the original Dave's app. Don't delete it.
4. In TrueNAS go to Apps > Discover Apps > three dots > Install via YAML, paste `truenas-app.yaml`, and fill in the four values and your pool name.

To update him, stop and start his app. To go back, stop him, restart Ollama and start the original.

He needs the Attach Files permission in Discord to send photos.

## His models

- **Nemotron 3.5 Super VL** on OpenRouter answers real questions and reads pictures. The free allowance is 50 requests a day.
- **Gemma 4 E2B** (`gemma4:e2b-it-qat`, a 4.3 GB download) runs in Ollama on the TrueNAS and handles plain chatter, so that it doesn't use up the online allowance. It takes over completely when OpenRouter is out of allowance or offline. It also reads pictures. It is slower and gets more wrong.
- **Groq** is supported but not used in `truenas-app.yaml`, to leave its allowance to NAVDECK.

When he starts he unloads whatever else is in Ollama's memory, downloads Gemma if it is missing, loads it and keeps it loaded. He checks every five minutes and loads it again if Ollama has restarted. Unloading doesn't delete anything: the original Dave's models stay installed. `/status` shows how it is going.

`AI_MODELS` sets which models are used, and in what order. To leave other models in memory alone, set `OLLAMA_UNLOAD_OTHERS=false`.

## Limits and privacy

- OpenRouter's free models allow 50 requests a day, or 1,000 once 10 credits have been bought. Most real questions take one or two. After that Gemma answers until midnight UTC.
- The recent messages in a conversation he answers, and any picture in it, are sent to OpenRouter, unless Gemma is answering. The free model's provider logs what it is sent, so keep personal details out of questions. Web searches go to Tavily. Let your friends know.
- To use a stronger paid model, set `AI_MODELS` (see `.env.example`).

## Changing him

His character and rules are in `captain/persona.py`. His name is set by `BOT_NAME`. Tests: `pip install -r requirements-dev.txt && python -m pytest`.
