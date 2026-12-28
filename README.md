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

1. **Token.** Copy `DISCORD_TOKEN` from the original Dave's app settings in TrueNAS.
2. **Groq key.** Create one at https://console.groq.com/keys.
3. **Tavily key** (recommended, for web lookups). Create one at https://app.tavily.com.
4. **Storage.** Make a dataset called `captain-bot`. Don't use the original Dave's.
5. **Stop** the original Dave's app. Don't delete it.
6. **Install.** In TrueNAS go to Apps > Discover Apps > three dots > Install via YAML, paste `truenas-app.yaml`, and fill in the keys and your pool name.
7. **His channel** (optional). Put its ID in `CAPTAIN_CHANNEL_IDS`, and he answers everything there without being called.

When he first starts he replaces the original Dave's slash commands with his own. The original puts his back when he is started again.

## Limits and privacy

- Groq's free plan allows about 100 requests a day for each model, shared by everything on the same Groq account. He uses two models and most answers take one or two requests. When both run out he says when he'll be back.
- The recent messages in a conversation he answers, and any picture in it, are sent to Groq. Web searches go to Tavily. Let your friends know.
- To use a stronger paid model, set `AI_MODELS` (see `.env.example`).

## Changing him

His character and rules are in `captain/persona.py`. His name is set by `BOT_NAME`. Tests: `pip install -r requirements-dev.txt && python -m pytest`.
