# Re-review rule plus the "Earlier wrong" exception: results

Date: 2026-11-24. Protocol: `docs/2026-11-24-rereview-exception-protocol.md` (frozen before any call). Result: **fail** on the benefit gate; recorded and stopped.

## What ran

240 of 240 calls through the app's `AgyRunner` on the local CLI, both arms in the same run, no errors or timeouts.

## Outcomes

| | Current rule | Current + exception |
|---|---|---|
| Real losses restored (must_restore, of 20) | 20 | **20** |
| Faithful rewrites kept (should_keep, of 88) | 68 | **65** |
| dc5 #15658, earlier English wrong (of 12, not gated) | 1 kept, 11 flagged | **12 kept** |

Gate 1 (safety: at least the current arm and at least 18): pass (20). Gate 2 (benefit: at least current + 8 = 76): **fail** (65, three fewer than current).

## Reading

- Safe: the exception fired on no real loss, and every real loss was restored in both arms.
- Where the earlier English is wrong, it works: #15658's fixes were kept 12 of 12, each note naming 私も and the invented "earlier"; the current rule flagged 11 and kept 1 (in the first source-gated run it restored 4 of 6).
- It does not move the general cost. On the 44 faithful rewrites it fired on two lines only: #26237 (別の土地 "another town" to "somewhere else", 8 notes) and #15158 once (the earlier "much better" had no intensifier in the Japanese). The other restores of faithful rewrites are wording disputes with a correct earlier English, which the exception does not cover by design. The 3-outcome drop against current is within the run-to-run noise seen before.
- So the benefit gate, set for the general restore cost, was the wrong measure for a clause that only helps when the earlier English is wrong, and this set holds few such lines. The protocol fixed the gate before the run, so the result stands as a fail.

## Decision

The live re-review rule stays. If the exception is pursued, the next test needs its own frozen set: lines whose earlier English is independently judged wrong and whose Fluency rewrite fixes it (the population the exception serves), against the same 20 real-loss outcomes for safety, with a benefit gate on that set.

## Limits

One label set, 10 real-loss items, one #15658 line (6 rewrites) as the only wrong-earlier case in the run, single-line requests, local CLI. The exception was picked after seeing it work on these items in the v2 run.

## Cost

240 calls. No live data, settings or code changed. Working notes in the session scratchpad `rr3/`, private, not committed.
