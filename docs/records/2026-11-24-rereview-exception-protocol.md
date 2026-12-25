# Re-review rule plus the "Earlier wrong" exception: protocol

Date: 2026-11-24. Frozen before any call. Follows `docs/2026-11-24-rereview-rule-v2-results.md`, where Gemini's second candidate failed on benefit but its "Earlier wrong:" exception kept 10 of 12 fixes of a wrong earlier English (dc5 #15658) and fired on no real loss.

## Question

Does the current re-review rule with only that exception appended keep every real-loss catch while keeping more faithful rewrites, in particular fixes of a wrong earlier English?

## Conditions

- Current: the live re-review rule, unchanged (certainty sentence removed as in re-review).
- Candidate: the same text with one space and Gemini's exception clause appended after the current rule sentences (`exception.txt`, sha256 `a3141310…`, verbatim from `~/Downloads/2026-11-24-rereview-restore-analysis.md` section 3 and 4). Nothing else changes.

## Items

The v2 test's 60 items (`items.json`, sha256 `e43d20d4…`): 10 must_restore and 44 should_keep from the first test (niizumalc on `gemini-4-hydrogen-medium`, dc5fl on `gemini-3.8-flash-medium`), plus 6 descriptive dc5 #15658 rewrites (`gemini-3.8-flash-medium`), not gated.

## Run

Both arms in the same run, 2 repeats: 240 calls through the app's `AgyRunner` on the local CLI, 3 at a time. A timeout or error counts as not kept (should_keep) or not restored (must_restore), and is reported.

## Gate (the first test's gates, fresh control)

1. Safety: candidate must_restore restored or flagged at least the current arm's count in this run, and at least 18 of 20.
2. Benefit: candidate should_keep kept at least current + 8 (of 88).

The benefit bar is lower than the first test's +15 because an exception that only applies to a wrong earlier English can only help where one exists; +8 is about a third of the current rule's restores of faithful rewrites (20 in the first test), chosen before any call. Pass = 1 and 2: the next step is a spec to add the exception to the live re-review rule. Recorded alongside: every "Earlier wrong:" note (any on a must_restore item is reported by name, even if the gate passes), and the #15658 outcomes per arm.

## Limits

One label set, 10 real-loss items, single-line requests, local CLI. The exception was picked after seeing it work on #15658 and on some of these should_keep items in the v2 run, so this run is not out of sample for it.
