# Re-review rule, Gemini's second candidate: protocol

Date: 2026-11-24. Frozen before any call. The owner forwarded questions to Gemini after `docs/2026-11-24-rereview-rule-results.md` (the first candidate kept 16 of 20 real losses) and the source-gated Fluency test (re-review restored faithful fixes of a wrong earlier English, dc5 #15658). Gemini's answer: `~/Downloads/2026-11-24-rereview-restore-analysis.md`, sha256 `6e261a96…`, section 4.

## Question

Does Gemini's second candidate keep the current rule's catches while restoring fewer faithful rewrites? It keeps the English-against-English comparison and restore as the default, names hedges and degree words as restore reasons, lists the safe changes (clause order, a clear pronoun, pure filler, a same-strength modal), and adds an "Earlier wrong:" exception for a rewrite that repairs a concrete error in the earlier English.

## Candidate

`new-rule.txt` (sha256 `8e26f598…`) replaces the current rule sentence group (the `OLD` text in the first test's `run.py`) in the rendered Review system prompt, which is otherwise unchanged (certainty sentence removed as in re-review). Adaptations to Gemini's text, made before any call: its opening "Changed by Fluency:" becomes "When changed_by does not name auto-fix," to match the current rule's scope, and its three paragraphs are joined with single spaces as the current rule is inline. Its "Replaces" quote did not match the live text word for word; the live text is what is replaced.

## Items

The first test's 54 items (`rr/items.json`, sha256 `c152f8d0…`): 10 must_restore (real losses) and 44 should_keep (faithful rewrites), niizumalc on `gemini-4-hydrogen-medium`, dc5fl on `gemini-3.8-flash-medium`. Plus 6 descriptive items, not gated: dc5's six distinct #15658 rewrites from the source-gated test (live English is itself wrong; the rewrites fix it; the current rule restored 4 and flagged 2), dc5 on `gemini-3.8-flash-medium`. `items.json` sha256 `e43d20d4…`.

## Run

Candidate arm only, 2 repeats: 120 calls through the app's `AgyRunner` on the local CLI, as in the first test. The control is the current rule's recorded result on the same 54 items (20/20 must_restore restored, 68/88 should_keep kept).

## Gate

1. Safety: at least 18 of 20 must_restore outcomes restored or flagged.
2. Benefit: at least 83 of 88 should_keep outcomes kept (current + 15, the first test's bar).

Pass = 1 and 2: the next step is a spec to replace the live re-review rule. Recorded alongside: every "Earlier wrong:" note (any on a must_restore item is reported by name), and the #15658 outcomes.

## Limits

Control from an earlier run the same day (no fresh current arm), one label set, single-line requests, local CLI, 10 real-loss items. The rule names some words (hedge list, "much") that appear in must_restore items; the should_keep examples avoid the first test's restore notes only in part.
