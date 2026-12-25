# Fluency keeps qualifiers, held-out: results

Date: 2026-11-24. Protocol: `docs/2026-11-24-fluency-qualifier-heldout-protocol.md` (frozen before any call). Result: **pass**, at the threshold.

## What ran

96 Fluency calls on dc5fl through Prompt Studio tries (nothing saved): 41 rewrites, 54 keeps, 1 call blocked by agy's prompt filter (#785, condition B; counted as unchanged, not retried). 34 distinct rewrites went through re-review once on the local `agy` CLI with `gemini-3.8-flash-medium` (18 kept, 16 restored); one render request timed out and the run was resumed, no call lost. One fresh blind Claude Opus assessor rated all 34, conditions hidden.

## Outcomes (24 per condition and set)

| | Polished | Slipped | Restored | Unchanged |
|---|---|---|---|---|
| Positives, A (live) | 4 | 0 | 10 | 10 |
| Positives, B (with the sentence) | 8 | 0 | 5 | 11 |
| Controls, A | 7 | 0 | 1 | 16 |
| Controls, B | 4 | 0 | 2 | 17 (+1 blocked) |

Gate 1: B polished 8 against A 4 + 4, slipped 0 against 0: pass (exactly at the threshold). Gate 2: slipped 0 against 0: pass.

## Reading

- On lines where Fluency had lost meaning before, the sentence doubled the rewrites that survive re-review as faithful polish (4 to 8) and halved the wasted restores (10 to 5). A's restored rewrites lost a hedge or added a degree word (#13561 drops と思う, #14283 drops だろう, #15158 adds "much"); B's kept them.
- No meaning loss shipped in either condition: re-review caught every unfaithful rewrite. So the gain is polish that survives and fewer wasted calls, and the #322 trap (a restore bringing back a broken Draft line) becomes rarer; it is not fewer shipped errors.
- The cost: on ordinary lines B made Fluency polish less (7 to 4 surviving rewrites on the controls), the same direction as in-sample (5 to 2 rewrites). Across both sets, surviving faithful polish is about equal (A 11, B 12).
- Re-review still restored faithful rewrites in both conditions (B: #14283 twice, #15158, #24184 twice, control #21 twice), the over-strictness the item 2 audit found; the sentence does not touch that.

## Limits

12 positives of 20 eligible, two repeats, single-line requests, re-review once per distinct rewrite on the local CLI, one assessor. The pass is exactly at its threshold.

## Cost

96 Fluency calls, 34 re-review calls, one assessor agent. No live data, settings or code changed. Working notes in the session scratchpad `ho/`, private, not committed.
