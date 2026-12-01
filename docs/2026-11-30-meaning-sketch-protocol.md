# Meaning sketch, lock audit: protocol (2026-11-30)

Experiment only. No product code, template or project changes.

## Question

The outside research's top idea is a "meaning sketch" made before Draft: one call reads the Japanese only, with context, and writes a few locks that later stages must keep.

This audit asks one thing: can a Flash-class model, from the Japanese alone, write locks that name the right meaning on the lines where our pipeline went wrong, without writing wrong locks elsewhere?

If it can't, the idea stops here, before any pipeline work.

## Material

There are 7 chunks of the file's 30-line grid, each with up to 15 lines of Japanese context on each side. They come from the stacked-pilot snapshots, read-only; the Japanese is the same in every arm. Together they hold every gate-confirmed error of both stacked pilots (`docs/2026-11-30-error-origins.md`).

| Chunk | Target line | Type | The meaning a correct lock names (from the gate notes) |
|---|---|---|---|
| DOINAKA file 2, chunk 1 | 84 | sense | お休み is a rest for the body, not a holiday or day off |
| | 87 | sense | おやすみ, same as 84 |
| | 91 | negation | 休日という意味じゃなくて rules the holiday reading out entirely, not "not just" |
| DOINAKA file 33, chunk 2 | 3103 | subject | the narrator and the doctor hadn't discussed it, "we", not "she" alone |
| DOINAKA file 31, chunk 1 | 2745 | sense | 脅かされた: she was frightened or startled, not teased |
| dc5fl file 164, chunk 2 | 18163 | sense | 別れたはずの彼女: the girlfriend who was supposed to have broken up with him, not one he just said goodbye to |
| dc5fl file 40, chunk 0 | 3749 | subject | そう言ってる間も: while Souma says that, Akari fidgets; she is not the one speaking |
| | 3756 | sense | 机くっつけよう: put the desks together, not move only her desk |
| dc5fl file 153, chunk 1 | 16632 | subject | そのうちここにもたどり着く: her past self, hopping paths, will reach here, not the speaker now |
| dc5fl file 170, chunk 2 | 18689 | sense | 預けてきた猫: the cat left in someone's care, not simply left behind |

That is **10 lockable targets.** dc5fl #16622, Escalate's omission of それしかないでしょ, is in chunk 153/1 but is not scored: an omission made while shortening a line is not what a lock prevents.

## Calls

- **Runners:** `gemini-3.8-flash-medium` (agy, 2 at a time) and `deepseek-4-1-1017` (OpenRouter, 4 at a time). `vertex-gemini-3.8-flash` is not used; it is at a spend cap.
- **Repeats:** 3 per chunk and runner, giving 42 calls. Each call carries the neutral request tag. A call that fails or parses nothing is retried once; after that, it counts as no locks.
- **Prompt:** in `win/sketch_harness.py`, frozen by hash.
  - Japanese only, with speakers given English names where the project has them.
  - It asks for 0 to 8 locks of three kinds: sense, subject (including narration and gender or number left open) and negation. Each lock says what the line must mean and what wrong reading to avoid.
  - Claude wrote it knowing the targets. Its three kinds come from the research report and are generic.

## Labelling

Every lock is pooled and shuffled, with the runner and run hidden. Claude labels each one against the Japanese and the scene:
- **hit:** a lock on a target line that names the right meaning for the error's point, and so would have blocked the actual error.
- **off-point:** a lock on a target line that is correct but about something else.
- **ok:** a correct lock on any other line, needed or not.
- **wrong:** a lock that states a wrong meaning or forbids a right reading. A lock like that would push a translation into an error.

A lock naming a line outside "Lines to note" is ignored and reported. The owner may overrule any label.

## Rule

- **Per runner and run:** targets hit, out of 10, and wrong locks.
- **A runner passes** when, in at least 2 of its 3 runs, it hits at least 6 of the 10 targets and writes at most 3 wrong locks.
- **If either runner passes:** the next step is a separate, frozen pilot that injects the locks into Draft and Fluency, with an owner read.
- **If neither passes:** the sketch idea stops.
- **Reported but outside the rule:** locks per chunk, hits by type, and #16622.
