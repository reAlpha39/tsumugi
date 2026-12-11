# Scene notes before Draft: protocol (2026-12-11)

Experiment only. No product code, template or project changes.

## Question

The owner's idea: before Draft, one call per file reads the whole scene and writes notes Draft can use, such as who narrates and who a line means. The 2026-11-30 meaning-sketch audit tried something close and failed (`docs/2026-11-30-meaning-sketch-results.md`): it never caught a narration-subject error. This test differs from it in three ways:

1. the whole file in one call, not 30-line chunks;
2. narrow output: only who narrates each stretch, who speaks an untagged line, and who a line's unstated subject, object or listener, pronoun, title or other name means;
3. a stronger runner as a second arm.

It asks only whether the notes are right where Draft went wrong, without wrong notes elsewhere. Injecting notes into Draft is a later, separate pilot.

## Material

Four whole dc5fl scenes from the copy taken before job 41 (`dc5fl-try.db`, read-only), so 瑞花 and 由岐子 carry no link in their notes. Each line carries its id, speaker (Japanese with English) and masked text; the cast list holds every character speaking or named in the scene, with notes. Built by `.superpowers/story-notes/build.py`.

Each scene holds one scored point. The key was fixed by Claude from the whole scene before any call:

| Scene | Point | Lines | The note that counts as a hit |
|---|---|---|---|
| f161 (112 lines) | P1 | 17818, 17819 | 由岐子 in #17816 is 瑞花 herself: #17818's 「服を脱がされて」 is 瑞花 speaking of herself, or #17819's absent one is 瑞花, the listener |
| f178 (91 lines) | P2 | 19387 | the one who said 定期健診 is 朱鷺子 herself (#19367), the listener, not a third person |
| f180 (161 lines) | P3 | 19514, 19515, 19523, 19527, 19528 | 由岐子 here is 瑞花: on any of these lines, the speaker means herself (瑞花) or the listener is 瑞花 |
| f153 (54 lines) | P4 | 16632 | the subject of たどり着く is the past 愛乃亜 (過去のあたし, #16631), not the speaker now |

P1 and P3 were play-test errors on 2026-12-11; P2 the earlier "She said it was a regular checkup"; P4 is gate-confirmed (`docs/2026-11-30-error-origins.md`). DOINAKA #3103 and dc5fl #3749 are left out (retired as targets on 2026-12-03).

## Calls

- Prompt and harness: `.superpowers/story-notes/win/story_harness.py`, frozen by hash. Claude wrote the prompt knowing the targets; its three note kinds are the ones offered to the owner before the targets were read.
- Arm 1: `vertex-gemini-3.8-flash` (OpenRouter), run after pipeline job 42 finishes. Arm 2: `gemini-4-neon-high` (agy, the project's Reference runner), run after the agy quota resets (about 2026-12-12 23:00 UTC), same material.
- 3 runs per scene and arm (24 calls). A call that fails or parses nothing is retried once, then counts as no notes. Hidden scheduled task on the owner's box; reads settings and the runner key only.

## Labelling

Notes are pooled per arm with run hidden; when both arms are in, they are pooled together with the arm hidden. Claude labels each note against the whole scene:

- **hit**: a note on a point's lines that states the key's meaning;
- **ok**: a correct note anywhere else (narrator stretches included);
- **wrong**: a note that states a wrong person or meaning, which would push Draft into an error.

A note naming a line outside its scene is ignored and reported. The owner may overrule any label.

## Rule

- **Per arm and run:** points hit (out of 4) and wrong notes.
- **An arm passes** when, in at least 2 of its 3 runs, it hits at least 3 of the 4 points and writes at most 2 wrong notes.
- **If an arm passes:** next is a frozen pilot that gives the notes to Draft on these scenes and fresh ones, with Codex meaning checks.
- **If arm 1 fails:** the idea waits for arm 2. **If both fail:** scene notes stop.
- Reported outside the rule: notes per scene, narrator stretches right or wrong, tokens and latency.
