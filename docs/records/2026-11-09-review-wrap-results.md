# Review configuration and wrap-feedback probes — 2026-11-09

Keep the current Review assignment. Both configured Review runners kept both observed problem translations in both available repeats. Detailed wrapped-row feedback showed no benefit on the tested shortening case: all proposals fit, but both measured-feedback Auto-fix replies lost a source detail. The plain failed-candidate retry preserved all judged meaning in four of four attempts.

A separate operational issue needs attention in this Windows environment: eight of sixteen concurrent calls exited unsuccessfully, whereas all thirty subsequent serial calls completed. Serial execution is the demonstrated working setup for these probes. Restart/time effects and the underlying CLI mechanism remain unresolved; this does not establish a universal AGY concurrency limit.

No production code, templates, translations, runner assignments or concurrency settings changed.

## What was fixed before calls

The owner authorized these probes after the [pipeline follow-up](2026-11-09-pipeline-followup.md). At checkout `e047e63`, the Review comparison used ten frozen five-line inputs: the two observed problem translations and faithful counterparts, two faithful control versions, and two faithful/synthetic pairs. Each synthetic pair changed only one English line: #9868's conditional health into definite attendance, and #5168's uncertain impression into certainty. All Japanese, references and other English stayed identical. Six original/control requests exactly matched the prior pipeline captures.

The current `agy-gemini-medium` (`gemini-3.8-flash-medium`) and configured `agy-gemini-4-medium` (`gemini-4-argon-medium`) each received two repeats per input: forty planned Review calls. Production request building and `apply_review` were used on copies, with fresh Draft boundaries. This isolated Review capability; it did not invoke Judge, fallback, pipeline retries or acceptance. Neither runner asked for Judge routing or returned an unresolved action in the complete replies. These compare configured runners; served model weights/version were not independently verified.

The wrap comparison reused the failed dc5 #36492 Auto-fix and Escalate requests and their rejected candidates. Their existing runners were retained. Both conditions received the same failed candidate and notification that overflow remained. Only the measured condition additionally received actual row breaks, row lengths and the 46×3 constraint. Two repeats per condition per stage: eight calls. Thus “plain retry” already includes the failed candidate and its failed-QC context; it is not an identical resend of the original prompt.

[Protocol](2026-11-09-review-wrap-protocol.md), [input/configuration manifest](2026-11-09-review-wrap-manifest.json), [aggregate evidence](2026-11-09-review-wrap-aggregates.json).

## Availability and execution change

| Execution cohort | Complete replies | Process-exit failures | Interrupted |
| --- | ---: | ---: | ---: |
| Concurrent | 8 | 8 | 0 |
| Stopped outstanding calls | 0 | 0 | 2 |
| Serial, remaining Review and all wrap calls | 30 | 0 | 0 |

The concurrent failures repeatedly finished almost exactly alongside a successful partner, including pairs on the same model. The private evaluation process and its child CLI processes were stopped. The two outstanding calls were journaled as interrupted and not repeated. Only remaining scheduled calls resumed serially; prompts, conditions, repeats and scoring rules stayed frozen. No completed failure was replaced. The experiment produced 38 complete replies from 48 scheduled outcomes: 30 of 40 Review and all eight wrap calls.

This adaptation makes availability unequal by reviewer. It limits comparisons of reliability, latency and synthetic-probe coverage. It also cannot isolate concurrency from restarting the CLI processes, time or external service state. The observed exit classification is not a root-cause diagnosis. Earlier repo field checks did successfully use concurrent AGY calls, so do not apply a global product restriction from this session alone.

## Review: no observed gain on the original cases

The columns count correct repairs or flags against complete opportunities; unavailable calls remain shown separately.

| Configuration | Observed-case repairs/flags | Synthetic repairs | Synthetic unavailable | Initially faithful line versions changed/flagged |
| --- | ---: | ---: | ---: | ---: |
| Current Gemini 3.8 medium | 0/4 | 2/2 | 2 | 0/54 |
| Configured Gemini 4 medium | 0/4 | 3/3 | 1 | 0/83 |

Both configurations answered keep on #26156's fatigue/boredom wording and #36492's insufficiency/exhaustion wording, twice each. There was no protective flag. This now measures direct Review behavior on the resource example whose previous full-pipeline run failed before Review completed.

Both configurations repaired the available unconditional-health foils. Gemini 4 also repaired both definite-impression foils. Both current-runner attempts for that second synthetic phenomenon failed in the concurrent cohort, so there is no current-versus-challenger comparison for it. The five completed synthetic corrections were judged faithful. All 137 initially faithful line versions in complete replies were unchanged, unflagged and had no new judged meaning errors.

Serial-only results tell the same narrow observed-case story: current Review kept all four observed-case opportunities; Gemini 4 kept its two remaining serial opportunities. Its other two observed-case keeps occurred concurrently. The serial cohort contained eleven complete Review calls per configuration; case composition differed because earlier failures were retained.

The original labels came from one AI judge. Keeping these phrases across both Review configurations is not independent bilingual validation of those labels. The English readings and their importance warrant independent bilingual confirmation before treating them as gold for broad prompt tuning. The synthetic probes are assessor-authored examples, not a production error rate. This evidence does not support a Review runner upgrade as the fix for the reported cases.

## Wrap: plain failed-candidate feedback was sufficient here

All eight calls returned candidates, all eight wrapped to three rows, and all eight passed the current QC rules with no manual line breaks. Fit alone would hide a loss of meaning:

| Retrying stage | Plain: fits, QC-clean and fully faithful | Detailed rows: fits, QC-clean and fully faithful |
| --- | ---: | ---: |
| Auto-fix, current low runner | 2/2 | 0/2 |
| Escalate, configured Gemini 4 low | 2/2 | 2/2 |
| Total | 4/4 | 2/4 |

Both measured-row Auto-fix replies produced the same shortened wording and omitted the explicit immediacy/lack of hesitation in offering the lifespan. The judge marked that as a minor source-detail loss. The other six proposals retained the source's shortage of magical energy and mana, lifespan cost, immediate/unhesitating decision, protection motive and fixed terms.

This is one Japanese source line and two repeats per condition/stage. It is not evidence that detailed row data generally harms translation or that a plain retry will always work. It shows no demonstrated advantage for the extra row payload here. No subsequent re-review or pipeline acceptance was run on these new wrap candidates; their final accepted-patch behavior is unmeasured.

A practical implementation candidate is **one bounded overflow retry carrying the rejected candidate and failed-QC message**, preserving current strict-progress checks, restoration protection and re-review. The baseline option to retain the line for the owner must remain when it still fails or loses meaning. Extra row-break payloads are not supported by this probe. No new retry feature was added during this experiment.

## Judgment and integrity

Nineteen unique wordings were scored in six shuffled packets. Identical outputs shared one text judgment; mappings back to all individual calls were revealed afterward. Reviewer names, input type, action histories, timing and multiplicity were hidden from the packets. The assessor knew the cases and authored two foils; this is one AI judge, not an independent blind or human evaluation. Scores and packet hashes were frozen before opening the mapping and actions. Score SHA-256: `1ee64eec533d82f9640681fe8ffe053f54943d777ab6067ae8d1c019160f600b`.

All 48 request hashes and each single-line synthetic mutation were checked; the five Review packet hashes stayed identical when the final wrap packet was added. Original pilot scores were preserved. Successful CLI usage fields reported 272,298 input and 36,825 output tokens across 38 calls; accounting semantics were not independently verified. Usage for failed/interrupted calls and USD cost are unknown.

Live input/settings digests and configuration metadata were verified separately. The evaluation processes exited and no tracked-child PID file remained. Raw game text, requests, replies, application copies, scores and identity keys remain private in ignored storage and Windows Temp. Public artifacts contain IDs, hashes and aggregate conclusions. No gameplay, general quality-rate or production deployment claim follows from these probes.
