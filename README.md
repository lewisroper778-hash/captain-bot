# Captain

An AI airline captain who sits in your Discord server and talks like one of the group. He is a separate bot from Dave: his own Discord account, container, storage and AI. He ignores other bots, so the two won't set each other off.

## What he does

- Follows a conversation between several people and knows who said what.
- Answers when you call him ("Captain, ...", "hey cap", an @mention, or a reply to him). In his own channel he answers everything. He stays out of replies between other people.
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

1. **Discord bot.** At https://discord.com/developers/applications choose New Application and name it (this is the name he answers to). On the Bot page turn on **Message Content Intent**, turn off **Public Bot**, then Reset Token and copy it.
2. **Invite him.** On OAuth2 > URL Generator tick `bot` and `applications.commands`, then View Channels, Send Messages, Send Messages in Threads, Read Message History, Add Reactions. Open the link and pick your server.
3. **Groq key.** Create one at https://console.groq.com/keys.
4. **Tavily key** (recommended). Create one at https://app.tavily.com.
5. **Storage.** Make a dataset called `captain-bot` on TrueNAS. Don't share Dave's.
6. **Install.** In TrueNAS go to Apps > Discover Apps > three dots > Install via YAML, paste `truenas-app.yaml`, and fill in the keys and your pool name.
7. **His channel** (optional). Put its ID in `CAPTAIN_CHANNEL_IDS`. Use a different channel from Dave's.

## Limits and privacy

- Groq's free plan allows about 100 requests a day for each model, shared by everything on the same Groq account. He uses two models and most answers take one or two requests. When both run out he says when he'll be back.
- The recent messages in a conversation he answers, and any picture in it, are sent to Groq. Web searches go to Tavily. Let your friends know.
- To use a stronger paid model, set `AI_MODELS` (see `.env.example`).

## Changing him

His character and rules are in `captain/persona.py`. Tests: `pip install -r requirements-dev.txt && python -m pytest`.
