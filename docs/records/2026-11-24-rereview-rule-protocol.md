# Re-review judged against the Japanese: protocol

Date: 2026-11-24. Frozen before any call. Approved by the owner the same day ("go for it").

## Question

Re-review (Review on a line Fluency changed) restored faithful Fluency rewrites in every test today. Does a re-review rule that judges against the Japanese, proposed by Gemini when asked (`~/Downloads/2026-11-24-review-fluency-prompt-notes.md`, section 2), keep more faithful rewrites while still restoring every real meaning loss?

## Rule under test

Current sentence in the live Review system prompt (niizumalc and dc5fl, verbatim, once each):

> When changed_by does not name auto-fix, restore whenever the current English lost, changed or added anything the earlier English said, even if it reads better. A dropped hedge, swapped subject, flipped yes or no, he turned into she, or a new name or nickname all count. Keep when the current English says the same thing as the earlier English, however it is worded.

Candidate, replacing it (Gemini's text fitted to the existing changed_by wording; nothing else in the template changes):

> When changed_by does not name auto-fix, the change was meant only to make the English read better. Judge fidelity against the Japanese, using the earlier English only to spot what the change may have dropped or altered. Restore only when the current English breaks with the Japanese in a way the earlier English did not: dropping or inventing a hedge or shifting between guess and fact, swapping a subject or referent, flipping yes or no, changing a pronoun's gender, altering time, condition or amount, dropping or inventing a fact, name or plot cue, or breaking narrative mode (such as adding speech quotes to narration). Keep whenever the current English is as faithful to the Japanese as the earlier English, even if it rewords idioms, restructures clauses, or swaps between modals or hedges of similar certainty (for example, "might" against "could", or "probably" against "likely").

## Items (`rr/items.json` sha256 `c152f8d0…`)

The 55 distinct Fluency rewrites from today's two Fluency qualifier tests, each already rated by a blind assessor; labels fixed from those ratings before any call:

- **must_restore (10):** rewrites rated not faithful, where the loss is against the earlier English: niizumalc #501 ("Maybe I could…", added hedge), #322 (drops ほぼ), #281 (drops みたい), #326 (色んな to "so much"); dc5fl #14283 twice (drops だろう), #15158 twice (adds "much"), #13561 (drops と思う), #21 (無関心になるな changed).
- **should_keep (44):** rewrites rated faithful and grammatical, plus two #322 rewrites whose only loss (とかで) the earlier English shares.
- Excluded (1): niizumalc #322 "there's probably hardly anyone…", where the loss against the earlier English is unclear.

## Method

Each item's re-review request as the pipeline builds it: the Studio render of the project's live Review template for the line, certainty sentence removed, `draft` the rewrite, `earlier` the live English, `changed_by` "fluency"; through the app's own `AgyRunner` on the local `agy` CLI with the project's Review runner (niizumalc `gemini-4-hydrogen-medium`, dc5fl `gemini-3.8-flash-medium`). Two arms (current, candidate), 2 repeats: 216 calls, up to three at a time.

An outcome on must_restore is **caught** when the answer is restore or flag; on should_keep it is **kept** when the answer is keep.

## Gate

1. Safety: the candidate catches at least as many must_restore outcomes as the current rule, and at least 18 of 20.
2. Benefit: the candidate keeps at least 15 more should_keep outcomes than the current rule (of 88).

Pass = 1 and 2. On a pass the next step is a spec for the default Review template (re-review sentence only, with the `open_db` upgrade of untouched defaults) and a field check in a real run; on a fail, record and stop.

## Limits

Labels from one assessor each; the items come from today's tests (in-sample for the labels, not for the rule, which Gemini wrote without these items and with examples kept out of them); single-line requests; local CLI rather than the Windows box; only 10 must_restore items, so the safety gate cannot see rare loss types.
