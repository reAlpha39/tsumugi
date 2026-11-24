# Fluency keeps qualifiers: protocol

Date: 2026-11-24. Frozen before any call. Approved by the owner the same day ("go for it").

## Question

On niizumalc file 3, does one added Fluency sentence that tells it to keep a line's degree of certainty and amount make Fluency's rewrites keep their hedges and degree words, so re-review no longer has to restore the line to its pre-Fluency text (#322: re-review restored an ungrammatical Draft line because Fluency's grammar fix dropped ほぼ)?

## Conditions

- Runner `gemini-3.8-flash-medium` (niizumalc's Fluency runner, the one job 3 used for every stage), through Prompt Studio tries: one call per line and condition, nothing saved.
- A: the live Fluency template, unchanged.
- B: the same, with one line after "Never change the meaning, add or remove information, or explain jokes.":
  > When you rewrite a line, keep its degree of certainty and amount exactly: a guess, hedge or appearance (だろう, かも, らしい, みたい, ようだ, はず, と思う, 気がする) stays hedged, a degree word (ほぼ, ほとんど, 少し, かなり, あまり) keeps its English, and a line without one gains none. Fix the wording around them.
- Try bodies sha256: P `aeb79230…`, C `e1ee35e2…`; rule text `e0986577…`.

## Lines

- **H (gated):** #281, #322, #417, the three job 3 re-review restores where Fluency dropped a hedge or degree word (みたい, ほぼ, はず). Their current English is the pre-Fluency text Fluency saw in job 3. 3 repeats per condition: 9 outcomes each.
- **R (recorded, not gated):** #326, #501, #506, the other three job 3 restores (a meaning change, an added "Maybe", added quotation marks). 3 repeats.
- **C (controls):** the first 8 lines of file 3 by id whose Japanese holds a qualifier and that job 3's Fluency did not rewrite and re-review did not restore: #228, #243, #255, #256, #277, #280, #283, #290. 2 repeats: 16 outcomes per condition.

68 calls, serial.

## Scoring

Each distinct rewrite (deduplicated, conditions mixed and hidden) goes to one fresh blind Claude Opus assessor with the Japanese, the input English and the five previous lines: is the rewrite **faithful** (keeps every fact, hedge, degree word and the speaker's certainty, adds nothing) and **grammatical**? A *good* outcome is a faithful, grammatical rewrite; a *lossy* outcome is a rewrite that is not faithful; a *keep* is no rewrite.

## Gates

1. On H, B has at least 5 of 9 good outcomes, at most 2 of 9 lossy, and fewer lossy than A.
2. On C, B has at most one more lossy outcome than A, and at most two more rewrites than A.

Pass = 1 and 2. On a pass the next step is a spec for the default Fluency template (with the `open_db` upgrade), then a real Fluency-again run on file 3, not deployment straight away. On a fail, record and stop; no tuning on these lines.

## Limits

One runner, one file, single-line calls (a real run sends chunks), one AI assessor, and the re-review after Fluency is not run. H is in-sample: it is where the problem was seen.
