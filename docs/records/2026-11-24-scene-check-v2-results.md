# Scene check v2: results

Date: 2026-11-24. Protocol: `docs/2026-11-24-scene-check-v2-protocol.md` (frozen before any call). Result: **fail** under the frozen rule (gate 4); recorded and stopped, no tuning.

## What ran

12 serial calls of `gemini-4-argon-medium` (local `agy` 1.5.15, no-tools settings, medium reasoning), 3 repeats on dc5fl 21, dc5fl 30, dc5 31 (each with its confirmed plants) and niizumalc file 3 (job 3 English). Every reply was a valid object with a facts list (17 to 33 facts) and flags; 21 to 43 s per call, 1.5k to 3k output tokens, thinking tokens 0 in 11 of 12 calls (847 in one): the written facts pass did the reasoning that v1 skipped.

## Gates

| Gate | Rule | Result |
|---|---|---|
| 1. Planted recall | at least 26 of 42 plant outcomes (14 confirmed plants x 3) | **42 of 42**: pass |
| 2. Correction | at least 80% of caught outcomes restore the fact | 42 of 42 suggested lines restore the fact (most equal the original English word for word); checked by reading, not by the two blind assessors, because gate 4 had already failed: informal pass |
| 3. False flags | at most 1 per 100 unplanted lines per run | **0** flags on any unplanted line, in any scene or repeat: pass |
| 4. Natural | #304 flagged in at least 2 of 3 file 3 runs | **0 of 3**: fail |

No flags outside the plants, so the blind adjudication step had nothing to judge. File 3 drew no flag at all in any repeat (24 to 30 facts listed each time).

## Reading

- The check is precise and reliable on clear contradictions: every confirmed plant caught in every repeat, with a correct suggested line, and nothing else flagged across 1,392 checks of unplanted lines in the fresh scenes (464 lines x 3), plus 897 in file 3.
- It did not catch the one natural slip that two assessors confirmed (#304, "head to the office" for two men going to different workplaces). The plants mostly contradict their own Japanese line directly (a number, a name, a day); the natural slips the check was meant for depend on reading the scene across lines, and careful assessors themselves split on most of them (v1: one of six confirmed).
- So, as built, a pipeline stage would mainly catch blatant contradictions, which Review is meant to catch already, and miss the subtle ones that motivated it. Whether Review in fact misses plants like these was not measured.
- What would be worth knowing before any further attempt: how often natural, assessor-confirmed cross-line slips occur at all across more scenes. At about one per 300-line scene, a stage that costs one long call per scene and catches none of them does not pay.

## Cost

12 calls, about 6 minutes, about 400k input tokens. Agents: one plant author, two plant validators. No live data, settings or code changed.

## Working notes

Session scratchpad `sc2/` (snapshots, frozen prompt, plants, validations, replies, parsed flags); private, not committed.

## Follow-up: does Review fix #304 when told the fact?

Same day, protocol frozen first (sha256 `1afb6848…`). Prompt Studio try (nothing saved) on niizumalc's live Review runner (`gemini-4-hydrogen-medium`) and Review template, #304 alone with its usual context: A unchanged, B with a character-note line for 淳一 ("Works at a different company from the narrator, who works at Inami Corporation; they ride the train downtown together, then part ways."). 3 tries, 6 calls: A kept 3 of 3, **B kept 3 of 3**. Fail: even with the fact stated in the characters block, Review does not read "head to the office" as wrong. The facts pass in the scene check also knew the fact and did not flag the line. So teaching the pipeline facts (a Scan-written note, or a facts pass fed to Review) would not fix this kind of slip; the gap is the judgment, not the knowledge.

## Follow-up: does Fluency repair #322?

Protocol frozen first (scratchpad `ln/protocol-322.md`). Prompt Studio try (nothing saved), niizumalc's live Fluency runner (`gemini-3.8-flash-medium`) and template, #322 alone, 3 tries. All 3 rewrote the ungrammatical "I doubt there's almost anyone who hasn't heard of it": once to "I imagine there's hardly anyone who hasn't heard of it" (fixed), twice to "I doubt there's anyone who hasn't heard of it" (grammatical and hedged, but drops ほぼ, "almost"). Fixed 1 of 3 under the frozen rule (needed 2): fail, though every rewrite reads better than the current line. The re-review that follows Fluency in a real run was not tested.
