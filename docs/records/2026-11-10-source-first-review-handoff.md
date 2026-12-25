# Next session: Japanese interpretation before English Review

**Status: completed 2026-11-10 after the owner resumed it.** Japanese-first missed all four repeated error opportunities; current Review repaired one. The feasibility gate failed, so no fresh-set expansion or deployment. See [results](2026-11-10-source-first-review-results.md) and [frozen execution protocol](2026-11-10-source-first-review-protocol.md). The proposal below records the original handoff; the owner initially saved it without starting it.

## Why this is next

The generic fact checklist showed no added accuracy benefit in the held-out tests. Current Review and the checklist each repaired all six independently constructed errors in both repetitions, with no judged meaning regressions. The new natural sample had no jointly material Draft errors, so it could not measure serious-error recall. Keep the live Review runner and template.

The earlier pilot's fatigue/boredom and resource-degree errors were independently confirmed by two fresh Sol assessors. Current Review kept both; the checklist fixed the resource-degree case but kept fatigue/boredom. These are specific English versions of those lines, not a claim that every translation of those Japanese rows is wrong.

**Hypothesis to test:** seeing fluent English early may anchor Review's interpretation. This is a hypothesis, not an established root cause.

## Proposed experiment

1. Interpret the Japanese target and Japanese context **without showing the target English**. Record concise factual commitments and supporting source spans: participants/actions, conditions, negation, degree, timing, uncertainty and intent. Approved character/glossary facts may be supplied consistently; prevent target translations from leaking through history or examples.
2. Freeze that interpretation. In a separate call, reveal the English and compare it with the Japanese and frozen interpretation. Flag or repair source-supported meaning changes using the existing Review reply format and guards.
3. Keep the current Review model (`agy-gemini-medium`) for the initial comparison, so a model swap does not confound the workflow comparison. Sol agents here are the independent assessors, not an automatic replacement for the product's Review runner.

Start with the two known misses and their faithful counterparts, with repeated runs. If this feasibility check helps, test a small frozen set of independently labelled fresh meaning errors plus faithful controls. Include actual error-bearing examples; an all-faithful sample cannot measure error detection. Report constructed errors separately if they are used.

Two calls also add compute. Any gain alone would not establish English anchoring as the cause; consider a matched two-call control with English visible from the start before making that causal claim. Keep the first feasibility test small rather than immediately repeating a large study.

## Measures and adoption gate

- Count faithful repairs, protective flags, misses, incorrect repairs, false flags/meaning changes on faithful controls, and unresolved replies separately. A rewrite count is not a quality score.
- Measure extra latency, CLI invocations and reported usage; do not invent unavailable cost estimates.
- Require repeated detection of the known misses and a measurable benefit on fresh independently labelled errors, without material regressions on faithful controls. Report uncertain/disputed labels rather than promoting them to gold.
- Keep live prompts, assignments, translations and acceptance/QC/re-review safeguards unchanged during the experiment. Do not deploy merely because a known example improves.

## Execution and evidence rules

Use **fresh native Sol agents here, not Claude**, for independent labels and final blind assessments. Freeze scores, packet/key mappings, requests and condition/repeat assignments before unblinding. Verify the hashes when aggregating. Preserve failures/unavailable outcomes and one application-visible attempt per scheduled experimental call; any alternative retry policy must be declared before calls.

Run on database copies. Keep all AGY calls serial and avoid overlapping project jobs; the saved Windows AGY configurations were set to concurrency 1. Log raw evidence privately, with public IDs/hashes/aggregates only. Never persist credentials or access tokens.

Carry forward the previous measurement fixes: glossary Judge questions and invalid/unapplied replies remain unresolved, all minor/disputed-line outcomes stay visible, and successes must use the actual guarded applied English. Do not bypass the glossary Judge and then credit an unsettled question as a completed decision.

## Where to resume

- Decision and links to completed evidence: `docs/2026-11-09-review-generalization-summary.md`.
- Confirmed original error/control fixtures: git-ignored `.superpowers/review-wrap-eval-2026-11-09/protocol.json`, fixtures `fatigue-error`, `fatigue-faithful`, `resource-error`, `resource-faithful`. Source cases: `dc5-referent-2` (#26156) and `dc5-long-1` (#36492).
- Independent original labels: `.superpowers/label-validation-2026-11-09/`, including the frozen Sol scores and hidden fixture mapping.
- New preservation/challenge inputs and audited helpers: `.superpowers/heldout-review-eval-2026-11-09/` and `.superpowers/heldout-review-challenge-2026-11-09/`. These are private artifacts; verify availability and hashes rather than assuming temporary files survived.
- Windows host: SSH `realpha39@rec39`; repo `D:\Code\oss\game-translator`; interpreter `backend\.venv\Scripts\python.exe`. Last verified deployed product checkout: `2d15b45`. The later SSH recheck timed out, so check connectivity first in the new session. The owner starts/restarts the real server from the desktop; do not replace it with an SSH-started server.

Saving the original note made no product changes or model calls. The subsequently authorized run completed 40 serial calls on copies, with live inputs/settings unchanged; see the results above.
