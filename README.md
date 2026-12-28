# Dave, the captain

Dave as an AI airline captain. He sits in your Discord server and talks like one of the group. He uses the original Dave's Discord account, so there is no new bot to create, but he is a separate program with his own storage. The original Dave's app, code and memories are not changed.

**Only run one Dave at a time.** Both use the same Discord account, so if both are running, both will answer. To go back, stop this app and start the original.

## What he does

- Follows a conversation between several people and knows who said what.
- Answers when you call him ("Dave, ...", "Captain, ...", an @mention, or a reply to him). In his own channel he answers everything. He stays out of replies between other people.
- Knows aviation in general, plus sims and add-ons.
- Reads screenshots, such as an ECAM page or an MCDU error.
- Fetches live METARs, TAFs and the wind on each runway, worldwide.
- Reads your own manuals and gives the page number.
- Searches the web for add-on bugs, updates and rules.
- Does flight maths in code: wind, descent, density altitude, speeds, conversions, distances.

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

`/manual` and `/note` need the Manage Server permission. You can change that in Server Settings > Integrations. Manuals too big for Discord can be copied into the `manuals` folder in his storage, and he picks them up within five minutes.

## Setup

1. **Token and address.** Copy `DISCORD_TOKEN` and `OLLAMA_URL` from the original Dave's app settings in TrueNAS.
2. **Groq key** (recommended). Create one at https://console.groq.com/keys.
3. **Tavily key** (recommended, for web lookups). Create one at https://app.tavily.com.
4. **Storage.** Make a dataset called `captain-bot`. Don't use the original Dave's.
5. **Stop** the original Dave's app. Don't delete it.
6. **Install.** In TrueNAS go to Apps > Discover Apps > three dots > Install via YAML, paste `truenas-app.yaml`, and fill in the keys and your pool name.
7. **His channel** (optional). Put its ID in `CAPTAIN_CHANNEL_IDS`, and he answers everything there without being called.

When he first starts he replaces the original Dave's slash commands with his own. The original puts his back when he is started again.

## His models

- **Groq** answers real questions, because its larger models are better at aircraft problems.
- **Gemma 4 E2B** (`gemma4:e2b-it-qat`, a 4.3 GB download) runs in Ollama on the TrueNAS and handles plain chatter, so that it doesn't use up the Groq allowance. It takes over completely when Groq is out of allowance or offline. It also reads pictures. It is slower and gets more wrong.

When he starts he unloads whatever else is in Ollama's memory, downloads Gemma if it is missing, loads it and keeps it loaded. He checks every five minutes and loads it again if Ollama has restarted. Unloading doesn't delete anything: the original Dave's models stay installed. `/status` shows how it is going.

To run only on the TrueNAS, leave `GROQ_API_KEY` empty. To put Gemma first, set `AI_MODELS`. To leave other models in memory alone, set `OLLAMA_UNLOAD_OTHERS=false`.

## Limits and privacy

- Groq's free plan allows 100 requests and 200,000 tokens a day for each model, shared by everything on the same Groq account. He uses two models. The tokens usually run out first: allow for very roughly 60 questions a day that need a lookup, or 150 that don't. `/status` shows what has been used. When both run out Gemma takes over.
- The recent messages in a conversation he answers, and any picture in it, are sent to Groq, unless Gemma is answering. Web searches go to Tavily. Let your friends know.
- To use a stronger paid model, set `AI_MODELS` (see `.env.example`).

## Changing him

His character and rules are in `captain/persona.py`. His name is set by `BOT_NAME`. Tests: `pip install -r requirements-dev.txt && python -m pytest`.
