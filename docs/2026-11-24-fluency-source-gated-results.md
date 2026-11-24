# Source-gated Fluency hedge sentence: results

Date: 2026-11-24. Protocol: `docs/2026-11-24-fluency-source-gated-protocol.md` (frozen before any call). Result: **fail** for both C (Gemini's sentence) and B (the tested sentence) on gate 1; neither ships. Recorded and stopped.

## What ran

192 of 192 Fluency calls on dc5 (`gemini-3.8-flash-medium`, Prompt Studio tries, single-line, 2 repeats), no errors, no prompt-filter blocks. 87 distinct rewrites went through re-review once (dc5's live Review template with the certainty sentence removed, `AgyRunner` on the local CLI): 65 kept, 20 restored, 2 flagged. One fresh blind Claude Opus assessor judged all 87 against the scene's Japanese: 0 unfaithful, 0 ungrammatical.

## Outcomes (32 per cell)

| | Unchanged | Polished | Slipped | Restored | Flagged |
|---|---|---|---|---|---|
| Hedge, A (live) | 13 | 14 | 0 | 4 | 1 |
| Hedge, B (tested) | 11 | 15 | 0 | 6 | 0 |
| Hedge, C (Gemini) | 9 | 14 | 0 | 8 | 1 |
| Plain, A | 15 | 15 | 0 | 2 | 0 |
| Plain, B | 12 | 17 | 0 | 3 | 0 |
| Plain, C | 14 | 14 | 0 | 4 | 0 |

Gate 1 (hedge: polished at least A + 3 = 17, slipped at most 0): C 14, **fail**; B 15, **fail**. Gate 2 (plain: polished at least 13, slipped at most 1): C 14, pass; B 17, pass.

## Reading

- There was nothing for a hedge sentence to win here. The live template already slipped 0 of 64 on dc5's lines, so the hedge set measured only polish, and A, B and C polished within one outcome of each other (14, 15, 14).
- C made Fluency rewrite more hedged lines (23 of 32 against A's 19), but the extra rewrites were restored, not kept: 9 restores or flags against A's 5. Re-review's restore notes for them are about wording, not hedges (`その秘密` as "it", 行為 dropped, a name moved into a tag question, "though" dropped), and the assessor judged every one faithful. So C bought more rewrite attempts and lost them to re-review's strictness (`docs/2026-11-24-rereview-rule-results.md`).
- #15658 took 6 of the 20 restores and flags: its live English ("they asked me something similar earlier ... Everyone") is itself unfaithful (drops 私も, mistranslates 今みたいな, invents Everyone), every arm's rewrite fixed it, and re-review restored or flagged the fix because it compares English with English. Two flags said the earlier English was wrong too. This is the known cost of the strict rule: re-review protects a bad earlier English as firmly as a good one.
- On plain lines B polished the most (17), unlike on dc5fl, where it polished less. Across the two held-out tests B is neutral to slightly helpful on plain lines; its hedge gain on dc5fl did not repeat here because there was no loss to prevent.

## Decision

Neither sentence ships. The live Fluency template stays. On these two held-out projects (dc5fl, dc5) the hedge-sentence gain depends on the project's Fluency already slipping hedges; dc5's did not.

## Limits

Single-line requests, re-review once per distinct rewrite on the local CLI, one assessor (who found no slip at all, so slips can only be undercounted), two repeats, 16 lines per set with one line (#15658) carrying a large share of the restores.

## Cost

192 Fluency calls, 87 re-review calls, one assessor. No live data, settings or code changed. Working notes in the session scratchpad `sg/`, private, not committed.
