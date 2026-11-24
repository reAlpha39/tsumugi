# Re-review rule, Gemini's second candidate: results

Date: 2026-11-24. Protocol: `docs/2026-11-24-rereview-rule-v2-protocol.md` (frozen before any call). Result: **fail** on the benefit gate; recorded and stopped.

## What ran

120 of 120 calls through the app's `AgyRunner` on the local CLI. Two calls timed out (agy's 5-minute print timeout, should_keep #2272 and #17342, repeat 2) and count as not kept.

## Outcomes

| | Current rule (recorded) | Candidate |
|---|---|---|
| Real losses restored (must_restore, of 20) | 20 | **20** |
| Faithful rewrites kept (should_keep, of 88) | 68 | **45** (41 restored, 2 timed out) |
| dc5 #15658, earlier English wrong (of 12) | 0 kept (4 restored, 2 flagged, of 6) | 10 kept, 2 flagged |

Gate 1 (safety: at least 18): pass (20). Gate 2 (benefit: at least 83 kept): **fail** (45; 47 even if both timeouts had kept).

## Reading

- The candidate made re-review stricter, not looser: it restored about twice as many faithful rewrites as the current rule. Spelling out "default to restore whenever ... any meaning, certainty, degree, or nuance" and listing what counts gave Flash more reasons to restore: "nuance" drew restores for alert against observant (注意深い), "fast-paced" against dizzying, "how bad I felt" against guilty; the hedge clause drew restores for an added "I suppose" and for "surely" becoming "probably" on だろう (which the Japanese supports).
- The "Earlier wrong:" exception worked where it was meant to. On #15658 it kept 10 of 12 fixes, each note naming 私も and the invented "earlier"; the other 2 were flagged, and no outcome restored the wrong English. It fired on no real loss. It also kept 12 should_keep outcomes with plausible notes (別の土地 as "another town", a missing かもしれない), and once restored #2272 saying a hedge in the Japanese "is not a concrete factual error", as the clause told it to.
- So the two parts behave differently: the restore list hurts, the exception helps. The exception alone, added to the current rule, is the part worth testing next if this line continues.

## Decision

The live re-review rule stays. Gemini's second candidate does not ship.

## Limits

Control from the first test's recorded current arm (no fresh current arm), one label set, 10 real-loss items, single-line requests, local CLI, two timeouts.

## Cost

120 calls. No live data, settings or code changed. Working notes in the session scratchpad `rr2/`, private, not committed.
