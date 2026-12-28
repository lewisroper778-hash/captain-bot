# Why it's built this way

Newest first. Each entry says what was decided, why, and what it costs.

## 2.2.0

**The program reads the room, and Gemma does the talking.** Gemma 4 E2B is good company once it knows what's going on, and poor at working out what's going on. Told only "Reply to Kit", it told Kit off when Kit had asked it to tell Ben something. Told who "him" is, it got it right. So `social.py` works out one thing about each message, in plain rules, and says it in a sentence. Cost: rules miss what they weren't written for.

**One direction, not several.** Two directions could disagree: passing a driving test was once both "pleased" and "frustrated". `social.read` returns the single most important one.

**Directions say what to do, not what to avoid.** "Don't make out you know anything about it" still got invented memories, twice out of twice. "Ask Sam one thing about it" got a question instead.

**The program answers date questions.** Shown "Thursday 7 January, 10 days from now", Gemma said "Thursday", three times out of three.

**Plans and opinions have tables of their own, compared in full.** The word and meaning index is shared with 2.1.0, which doesn't expect new kinds of memory in it. Keeping them out means 2.1.0 can still open the file. Comparing in full takes 4 ms for 500 plans.

**A trigger finishes "forget everything".** 2.1.0 doesn't know about the new tables. It clears `style` when it forgets somebody, and the trigger clears the rest, so going back a version can't leave anything behind.

**Moans are kept as events.** Events already count how many days something has happened on. "Was moaning about the printer" needed no new table. Moans about people are never kept.

**What makes somebody laugh is a count.** How many jokes of each of four kinds, and how many got a laugh. Nothing about what was said, and nothing for anybody whose memory is off.

**Plain jokes come from home life.** Asked to make up a joke, Gemma mostly recited famous ones, like the scarecrow who was outstanding in his field. Asked what had just happened at home, it made something up every time. The program picks who and what is involved, or it was always Chardonnay teaching Kevin something.

**Hellos cost a reply now.** They used to be instant, from a list. The roadmap asked for no list, and this is the price.
