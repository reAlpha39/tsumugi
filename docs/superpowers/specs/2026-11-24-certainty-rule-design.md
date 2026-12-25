# Certainty rule in first Review: design

Small change. Date: 2026-11-24. Follows `docs/records/2026-11-18-translation-quality-followups.md`, item 3, step 6.

## Why

About one in five accepted lines whose Japanese hedges (だろう, かも, らしい, 気がする, んじゃないか…) lost the hedge in English, some strengthened ("clearly", "definitely"). One sentence in Review's "line without earlier English" paragraph repaired 14 of 20 loss outcomes with 0 false changes on 86 controls (step 6, check 1: pass). It was not adopted because Review and re-review share one system prompt, and with the sentence present re-review caught real Fluency regressions 4 of 12 times against 9 of 12 (check 2: fail). The owner approved rendering the sentence only into requests with no earlier English, so re-review prompts stay byte-identical to today.

## What changes

- **Variable `{{certainty_rule}}`** for the review stage (added to `VARIABLES`, `_VARIABLE_ORDER` and the review stage's `STAGE_VARIABLES`, so Prompt Studio shows its chip). The default Review system prompt (`REVIEW_SYSTEM`) holds it right after `or a glossary or style guide violation.` with no space before it: `…style guide violation.{{certainty_rule}} Flag what you cannot settle alone…`.
- **What it renders to** (`certainty_rule_text(lines_data)` in `prompt.py` or `review.py`): when no line in the request carries `earlier`, a space followed by the measured sentence, verbatim:
  `Keep the speaker's degree of certainty: when the Japanese presents something as a guess, supposition, hearsay, appearance or impression (だろう, かもしれない, かも, らしい, みたい, ようだ, 気がする, んじゃないか), English that states it as fact or more firmly (for example with "clearly" or "definitely") has dropped meaning; rewrite it with a natural hedge. A set phrase or retort that expresses no doubt in context is not a hedge.`
  Otherwise (any line has `earlier`, including a mixed chunk) the empty string.
- **Byte identity.** A first-Review request renders exactly the step 6 template (today's system text with ` ` + sentence inserted after `or a glossary or style guide violation.`); a request with any earlier English renders exactly today's system text. Tests pin both.
- **Upgrade.** `open_db` upgrades an active Review template whose system prompt is exactly the old default (today's `REVIEW_SYSTEM`) and whose user prompt is the current default to the new default; the old text is kept as `REVIEW_SYSTEM_PRE_CERTAINTY` for that match. An edited template stays; the owner can add `{{certainty_rule}}` in Prompt Studio.
- Any other stage that names `{{certainty_rule}}` is refused by `check_template` (review only).

## Approaches

- **Template variable filled by code (picked):** visible and editable in Prompt Studio, the same pattern as `{{term_rule}}`.
- Code appends the sentence whatever the template: invisible, and changes edited templates without the owner.
- A separate first-Review template: two templates to keep in step.

## Not in scope

No new model calls: first Review and re-review each render text already measured (step 6 check 1 and today's re-review), checked by the byte-identity tests. Draft, Fluency and Escalate are unchanged.

## Checks

- First-Review request (no earlier) renders the sentence once, in the "line without earlier English" paragraph, and its system text equals the step 6 construction.
- A re-review request (every line has earlier) and a mixed chunk render today's `REVIEW_SYSTEM` text exactly (after `with_semantic_rules`, same as today).
- `open_db` upgrades the untouched old default, leaves an edited one, and is idempotent.
- `check_template` accepts `{{certainty_rule}}` for review and refuses it for draft.
- Field check: Prompt Studio's Review tab shows the variable chip; the render of a fresh drafted line shows the sentence, and of a line with earlier English does not; a normal pipeline run on one file completes.
