# Why it's built this way

Newest first. Each entry says what was decided, why, and what it costs.

## 2.2.0, after Harry's review

**Private changes are notes beside a memory, never changes to it.** When somebody moves a public plan in a private channel, the public plan stays as it was, and a small `asides` row says that it's out of date in that one channel. The alternative was copying the whole memory for each channel, which would have doubled everything that touches memories. Cost: in the open he can be out of date, and that's the point. He won't bring up a plan with an aside unless he's asked, so he doesn't look daft either.

**Functions that change a memory assume they're private.** Forgetting to say where something was said now fails safe.

**He asks which day, in the program's words.** Gemma gets dates wrong too often to ask the question itself. One question, one chance to answer, and then he lets it go.

**The calendar is checked against counting.** The tests walk through every day from November 2023 to March 2029, one at a time, with none of the parser's own arithmetic, so a mistake in one can't hide in the other.

**The router learns from examples.** Word lists were tried first. New rules got all 20 of one set of technical messages right, and then 2 of the next 20, because they only knew the wordings they had been written for. Now 389 numbers, worked out from about 690 example messages, are applied to what the message means. It uses the model that already finds memories, so there's no new dependency and no extra request, and it takes about a hundredth of a second. The word lists still decide everything they're sure of, and still work alone if that model is missing. Cost: it can't always be explained why one message went one way, and `/routing` just says "it reads like a technical problem".

**The program checks answers about people's own lives.** The home model said it couldn't remember while the answer was in front of it, and invented names. Three checks catch that: a name nobody has mentioned, an answer when nothing was ever said, and a memory he had and didn't use. Cost: a second go for some memory questions, about 9 seconds more. If that fails as well, what the program says is stiff ("What I've got is that Lewis flies the PMDG 737") but right.

**Tell him who to talk to by how the answer starts.** Asked to "tell him to pack it in", Gemma told the wrong person, or gave in, in both tries. Given "Start with 'Gaz,'", it was right in all three.

**Nothing in his instructions changes from one message to the next.** Ollama keeps the start of what it last read. The clock was in there, so it kept losing its place.

**What's shown as an example matters more than what's asked for.** Two examples were added, a comeback and owning up to a missed joke. They're read once and kept, so they cost nothing for each message.

**Rejected: a second Gemma call to work out the mood.** It would have doubled the wait for every message, for something the rules get right most of the time.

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
