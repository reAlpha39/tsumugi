# Review checklist generalization: decision

Study started 2026-11-09; report finalized 2026-11-10.

**Keep the current Review runner and template. The new tests show no added translation-accuracy benefit from the checklist.** This is a small AI-assessed evaluation, not a general accuracy estimate.

| Check | Result |
| --- | --- |
| Original error labels | Two fresh Sol assessors agreed on all 50 original/control versions: the two observed pilot errors and two synthetic errors were material; 46 other versions were faithful. |
| New natural Drafts | Twelve passages, 60 targets: both assessors accepted 59; one had a faithful/minor disagreement. No jointly confirmed material error, so natural serious-error recall is unmeasurable. |
| Natural Review preservation | 48/48 calls complete. Both final assessors judged all 80 deduplicated line versions faithful. Current Review made seven changes, checklist four, with no meaning regressions or flags. Edits chiefly addressed tense and laughter wording; fewer edits are not an accuracy gain. |
| Separate constructed-error challenge | Six independently authored and independently validated meaning errors on six of the new passages, two repeats per condition. Current Review repaired 12/12; checklist repaired 12/12. Neither introduced a judged meaning error. |
| Operations | All 84 scheduled AGY CLI invocations completed serially: 12 Draft, 48 natural Review, 24 challenge Review. No application retries/fallback; internal provider retries were not instrumented. |

The six controlled errors covered relationship status, obligation versus desire, sudden versus gradual change, worry versus disappointment, difficulty reaching an answer, and interviewer versus interviewee. Both methods corrected all six in both repetitions. These were deliberately constructed errors, not live project mistakes. Source passages and repeated variants are correlated; repeated outcomes are not independent samples.

The earlier checklist correction of the resource-degree error remains a targeted known-case result. The earlier fatigue/boredom miss remains unresolved by that method. The held-out tests provide no reason to deploy a generic checklist or replace the current Review runner. They also do not prove the current pipeline catches every rare semantic error.

All reported label/final assessments used fresh native Sol agents as requested. Separate AI contexts from one model family still share biases; no bilingual human validation occurred. The original Claude assessments were excluded unread. An independent Sol method review found three measurement gaps; all were corrected before final scoring and checked offline. Final score/mapping/request hashes and live-data/settings integrity checks passed.

No live translation, prompt, assignment, runner setting or product code changed. The last verified Windows checkout was the deployed retry build `2d15b45`; this work adds evidence reports only, so no server restart is needed.

Details: [independent labels](2026-11-09-independent-labels-results.md), [natural held-out comparison](2026-11-09-heldout-review-results.md), [separate meaning challenge](2026-11-09-heldout-review-challenge-results.md). Protocols, IDs/hashes and complete aggregates accompany each report. Raw game text, replies, scores and database copies remain private.

Post-collection note: a later fresh SSH recheck timed out. The source/settings integrity results above were captured successfully at completion of both comparison phases; current SSH availability could not be reconfirmed. This does not change the frozen evaluation outcomes.

Next-session bookmark (2026-11-10): the owner asked to save a two-call Japanese-before-English Review experiment without starting it now. See the [handoff](2026-11-10-source-first-review-handoff.md) for the hypothesis, controls, success criteria and private evidence locations.

Follow-up completed 2026-11-10: the [Japanese-before-English feasibility test](2026-11-10-source-first-review-results.md) found no benefit (Japanese-first 0/4 repairs, current 1/4; no control regressions). Its predeclared expansion gate failed. Keep the current Review runner/template.
