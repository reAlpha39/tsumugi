# Held-out Review checklist results

Study started 2026-11-09; report finalized 2026-11-10.

**Keep the live Review assignment and template.** This source-only held-out sample contained no jointly confirmed material Draft error, so it cannot establish an improvement in serious-error detection or recall. The paired outcomes below measure preservation, edits, flags and regressions.

## What was frozen

Twelve new five-line passages (60 targets) from copies of `daunyasan` and `dc5`, six per project, across ten scripts. Both complete context windows and targets avoid recorded previous exposure. Strict exclusions and non-explicit source screening left four eligible daunyasan scripts, so two supplied a second disjoint passage; dc5 contributed six distinct scripts. The source-only amendments and content rejection preceded all provider calls. Cue groups are heuristic sampling aids, not gold phenomenon labels. See [protocol](2026-11-09-heldout-review-protocol.md).

One Draft per passage used the current project assignment. The exact previously tested checklist was frozen unchanged. Each frozen Draft went twice to the current Review request and twice to that request plus the checklist, in randomized serial order. This is a Review-only probe, without downstream glossary Judge, Fluency or repair. Questions for Judge remain unresolved rather than being credited as completed Review decisions.

## Independent labels

The separate [original-label check](2026-11-09-independent-labels-results.md) confirmed the two organic misses and two synthetic errors in both fresh Sol assessments, with agreement on all 50 original/control line versions.

For the new Drafts, two further fresh `gpt-6.1-sol` assessors labelled all 60 targets before Review outputs existed. Their byte hashes were frozen before Review began. They agreed on 59 faithful lines; one line (#30516, H11) was faithful/minor-disputed over a certainty nuance. They jointly marked **zero material errors**. The disputed line stays outside the primary error/preservation gold and its outcomes are recorded separately.

After Review, two new fresh Sol assessors independently judged 16 deduplicated five-line applied candidates, including the initial versions. They saw Japanese context and English with anonymous labels, without condition, repetition, earlier scores or each other's results. Final mapping hashes froze before assessment; scores froze before unblinding. These are independent AI contexts from the same model family, not human bilingual validation.

## Applied-text outcomes

Draft calls: 12/12 reply-complete. Review calls: 48/48 reply-complete; 48 attempted. A reply-complete call contains all requested IDs; the separate application counts exclude unresolved questions and invalid/unapplied decisions.

| Outcome | Current request | Fact checklist |
| --- | --- | --- |
| Reply-complete calls | 24 | 24 |
| Calls with all five lines applied | 24 | 24 |
| Unresolved line applications | 0 | 0 |
| Initially faithful line versions evaluated | 118 | 118 |
| Changes to those versions | 7 | 4 |
| Flags on those versions | 0 | 0 |
| New jointly judged material errors | 0 | 0 |
| New jointly judged minor errors | 0 | 0 |
| New uncertain changed versions | 0 | 0 |
| New disputed changed versions | 0 | 0 |
| Late material concerns outside primary gold | 0 | 0 |

Both final assessors labelled all 80 deduplicated line versions faithful. The current request made seven applied changes and the checklist four among their 118 jointly faithful repeated line versions each; no flags or new jointly judged meaning errors occurred. Observed edits concerned narration tense and laughter wording. The fidelity rubric did not score style-guide adherence or naturalness separately; fewer edits alone do not establish better translation quality.

There are zero primary material-error opportunities, so neither method has a measurable repair rate here. Action and wording changes alone do not count as semantic improvements. All per-passage/repetition outcomes and disputed-line judgments are retained in the aggregate artifact; repeated versions are correlated, not independent samples.

Initial/final assessor disagreements on unchanged wording: 4 observed line versions, recorded separately as label instability. These cannot be credited as repairs or counted as new errors when the text did not change.

## Integrity and operational limits

The native Sol method reviewer found three Important measurement issues, corrected before final scoring: unresolved Judge asks/unapplied actions could be miscounted, initially disputed/minor outcomes were insufficiently retained, and score/mapping hashes needed enforcement. All provider replies were journaled. Corrected application replay used fresh copies and cached replies, with zero extra provider calls. Offline checks proved baseline preservation for ask+rewrite, missing and invalid actions, and rejection of changed score/key bytes.

The initial packet mapping hash supplement was added during this integrity audit; regenerated packets/keys matched the original content and recorded creation hash exactly. Final mappings froze before final assessment. No source, English outcome or checklist was selected or changed after Draft labels. A post-Draft temporary-directory fix reused all twelve recorded replies without repeating a provider call.

Live project input digests unchanged: **True**. Tested runner metadata matches the frozen configuration: **True**. Saved settings unchanged during Review: **True**. Product code and live prompts/assignments/translations were not modified by the experiment.

## Decision

This experiment provides no estimate of serious-error recall because its initial confirmed-error denominator is zero. The earlier targeted checklist correction remains a known-case result; it is not evidence of general accuracy improvement. Keep the live Review setup. The separate [controlled meaning challenge](2026-11-09-heldout-review-challenge-results.md) supplies an error-bearing test: both methods repaired all six constructed errors in both repetitions. That shows no additional checklist benefit on these examples; naturally occurring error-bearing translations would still be needed to estimate natural serious-error recall. Public IDs/hashes and aggregates accompany this report; raw game text, replies, scores and databases remain private.
