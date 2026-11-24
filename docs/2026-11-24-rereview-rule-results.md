# Re-review judged against the Japanese: results

Date: 2026-11-24. Protocol: `docs/2026-11-24-rereview-rule-protocol.md` (frozen before any call). Result: **fail** on the safety gate; recorded and stopped.

## What ran

216 of 216 calls through the app's `AgyRunner` on the local `agy` CLI (niizumalc items on `gemini-4-hydrogen-medium`, dc5fl items on `gemini-3.8-flash-medium`), no errors, no flags.

## Outcomes

| | Current rule | Candidate (judge against the Japanese) |
|---|---|---|
| Real losses restored (must_restore, of 20) | **20** | **4** |
| Faithful rewrites kept (should_keep, of 88) | 68 | 87 |

Gate 1 (safety: at least as many catches as current, and at least 18): **fail** (4). Gate 2 (benefit: at least 15 more keeps): pass (+19).

## Reading

- The candidate turned re-review into a near rubber stamp: it kept 16 of 20 real losses, among them dropped hedges (#14283 だろう, #13561 と思う, #322 ほぼ), an added degree word (#15158 "much") and a changed instruction (#21). Only #281 (a dropped みたい) was restored in both repeats.
- The current rule catches every real loss here and pays for it by restoring about one faithful rewrite in four (20 of 88).
- With these runners, the English-against-English strictness is what makes re-review catch losses; a rule that asks for a judgment against the Japanese and lists permitted rewording reads as permission to keep. Loosening re-review by wording alone is not safe on this evidence. Keep the current rule.

## Limits

10 must_restore items (20 outcomes), labels from one assessor each, single-line requests, local CLI.

## Cost

216 calls. No live data, settings or code changed. Working notes in the session scratchpad `rr/`, private, not committed.
