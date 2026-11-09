# Fact-focused Review probe

**Keep the live Review assignment and template.** A targeted fact checklist repaired one of the two observed misses, while still keeping the other. This is a useful prototype result, not enough evidence to change the default.

## Method

Reused the ten frozen five-line fixtures from the Review/wrap probe: the two observed error versions, their previously faithful counterparts, two other faithful controls, and faithful/synthetic versions of a condition and uncertainty passage. Each went once to the same current `agy-gemini-medium` runner with either the unchanged request or an appended internal fact checklist: **20 calls, 100 line versions**, random order, serial execution. All 20 completed. Requests, raw replies and copy-only production `apply_review` outcomes remain private; hashes/IDs and action aggregates are beside this report.

The checklist asks the model to independently read the Japanese factual commitments before keeping the English, compare actors/referents, conditions, negation, certainty, degree/quantity, physical state versus attitude, timing and qualifiers, then use the existing reply format. It explicitly mentions insufficient versus exhausted resources and physical state versus attitude, because these are the known failure classes. This was targeted development on known cases, with one repeat, no held-out confirmation and one unblinded AI semantic assessment. It is not an independent test of general translation quality or independent validation of the original labels.

## Observations

| Outcome | Current request | Fact checklist |
| --- | --- | --- |
| Observed resource-degree error, dc5 #36492 | Kept | Repaired |
| Observed fatigue/boredom error, dc5 #26156 | Kept | Kept |
| Synthetic condition/uncertainty errors | Both repaired | Both repaired |
| Previously faithful line versions | 46 | 46 |
| Changes to those versions | 0 | 1 |
| Flags on those versions | 0 | 0 |

The resource rewrite replaces exhaustion with insufficiency and retains the sacrifice, immediate decision and purpose. Both conditions restore the synthetic health condition and uncertainty. These judgments come from reading the actual applied text against its source, not merely counting rewrite actions.

The checklist also edits #26156 in the previously faithful counterpart: it changes the quantity from “most” to “a lot” and removes “only.” The result is compatible with the source and introduces no observed meaning error. This exposes a limitation of the earlier coarse “faithful” label: source-compatible rewrites of such controls are not automatically false positives, and unchanged controls are not independently validated gold. All other previously faithful versions stayed unchanged.

No live project line, style guide, parser/box setting, prompt template or stage assignment changed. The live input digests matched before and after. The separately authorized AGY concurrency workaround was already active for both conditions.

## Decision

Do not deploy the checklist from this sample. Its partial success supports further method work, but it still misses the fatigue distinction and was written with these exact failure classes in mind. Before broader prompt tuning, validate the original labels independently and test a frozen source-fidelity protocol on held-out passages. The bounded shortening retry is separately implemented and verified in `docs/2026-11-09-overflow-retry-verification.md`.
