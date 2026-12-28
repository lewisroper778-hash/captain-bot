# Learning from experience: a plan for 2.3

Nothing here is built. It starts once 2.2 is stable and approved.

## What it's for

Harry's list: remember which fixes worked, don't suggest the ones that didn't, notice the subjects Dave gets wrong, spot reliable sources that disagree, take corrections that somebody has checked, and say how sure he is.

## What's already there to build on

| Needed | Exists now |
|---|---|
| What somebody has already tried | `events`, kept as "tried ..." and added to technical answers after the online model has finished |
| How something ended | `episodes.outcome`, new in 2.2 |
| Corrections | `corrections`, which count only when an admin approves them |
| How sure he is of a fact | `facts.sure` |
| Public pages, their dates and how reliable each site is | `knowledge.py` |
| Why an answer went where it did, and whether it needed a second go | `routes` |

So this is mostly joining up what's there. One new table, perhaps two.

## The pieces, in order

1. **What fixed it.** When somebody says "that worked" or "still broken" after a technical answer, the program links that to the problem and to what he suggested. Table `fixes`: problem, aircraft or program, what was tried, worked or not, when, and who may see it (the same rules as every memory). The next time somebody has that problem, the fixes that worked come first and the failures are left out, with how many times each has been seen.
2. **Weak subjects.** A count for each subject of answers corrected, sent back or marked wrong. Counts only, with no names and none of what was said. A weak subject goes to the online model sooner, and he says he's less sure. `/status` lists the worst five.
3. **Sources that disagree.** When two reliable pages give different figures for the same thing, he gives both, with their dates. He doesn't choose.
4. **Saying how sure he is.** Worked out by the program from how many sources agree, how old they are, and whether anybody has been put right about it. Not from how confident the model sounds.

## Rules that don't change

- What somebody says is only ever what they said. "Reinstalling fixed it" is kept as "worked for one person", never as a fact about the aircraft.
- Only an approved correction or a reliable page can change what he tells other people.
- Fixes said in a private channel stay in that channel. Personal details never leave the server.
- The home model reads and writes all of it. No extra online requests.
- Nothing about somebody whose memory is off.

## How it will be judged

- A set of problems written before any of it is built, half of them with misleading "that worked" messages in them.
- Two numbers: how often the right fix comes first, and how often something false is learned. The second one has to be zero before it's released.

## The awkward parts

- "That worked" often means the last of three things they tried. When it isn't clear which, he should ask, or keep nothing.
- People say "cheers, sorted" out of politeness. One report is weak evidence, and it should be shown as one report.
- A fix can stop being true after an update, so each one needs a date and a version if one was given.
