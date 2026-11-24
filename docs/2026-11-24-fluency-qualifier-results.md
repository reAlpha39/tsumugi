# Fluency keeps qualifiers: results

Date: 2026-11-24. Protocol: `docs/2026-11-24-fluency-qualifier-protocol.md` (frozen before any call). Result: **fail** on gate 1 by one outcome; recorded and stopped, no tuning on these lines.

## What ran

68 Prompt Studio try calls on niizumalc (`gemini-3.8-flash-medium`, nothing saved): 34 rewrites, 34 keeps, no failures. 21 distinct rewrites went to one fresh blind Claude Opus assessor (conditions mixed and hidden).

## Outcomes

| Set | Condition | Good | Lossy | Keep |
|---|---|---|---|---|
| H (#281, #322, #417), 9 each | A (live) | 2 | 4 | 3 |
| | B (with the sentence) | 4 | 3 | 2 |
| R (#326, #501, #506), 9 each | A | 2 | 6 | 1 |
| | B | 4 | 1 | 4 |
| C (8 controls), 16 each | A | 5 | 0 | 11 |
| | B | 2 | 0 | 14 |

No rewrite was rated ungrammatical.

## Gates

1. H: B good at least 5 of 9 (4), lossy at most 2 (3), fewer lossy than A (3 against 4): **fail**.
2. C: B lossy 0 against A 0, B rewrites 2 against A 5: pass.

## Reading

- All three of B's lossy outcomes on H are #322 rewrites that keep ほぼ and the だろう/と思う hedge ("I think there's almost no one who hasn't heard of it") and lose only the hearsay とかで, which the input English (Draft's) had already lost. Re-review compares with the earlier English, which also lacks it, so these would very likely survive re-review; A's #322 rewrites dropped ほぼ in 2 of 3, the case re-review restored in job 3. Under the frozen rule they are lossy against the Japanese, so the gate fails.
- B cut lossy rewrites on all six restore lines from 10 to 4 of 18; the added-hedge case (#501, "Maybe I could…") went from 3 of 3 to 0 of 3 (B kept the line instead).
- B made Fluency rewrite less on the controls (2 against 5), with no lossy rewrite in either condition.
- Not shown: whether this holds on unseen lines, another runner, or in chunked real runs, or what re-review does with B's rewrites.

## Next, if pursued

A new frozen test on held-out lines, not these: real re-review restores from another project (dc5fl jobs 36 and 37 restored 196 Fluency rewrites), split by what Fluency lost, with controls, and re-review run on the rewrites so the gate measures what the pipeline does.

## Cost

68 calls; one assessor agent. No live data, settings or code changed. Working notes in the session scratchpad `ln/`, private, not committed.
