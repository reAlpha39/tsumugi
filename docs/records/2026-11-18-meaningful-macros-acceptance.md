# Meaningful first-person macros: Task 7 acceptance (2026-11-21)

Matched real-runner run on copies of `niizumalc`, blind assessment, and a production Build and Install into a disposable game copy. Protocol frozen 2026-11-18T22:11:47Z before any call; frozen code revision `5b3589da`. Raw replies, packets and labels stay private in `.superpowers/niizumalc-macro-acceptance/`.

## Setup

- Two copies of `niizumalc` that differ only in `parser_config.semantic_macros` (baseline: none; candidate: `{"一人称": "first_person"}`). File 3, the opening scene, 299 lines; 28 `[一人称]` occurrences including the contextual plurals #311 and #312; name controls `[名前]` #238 and `[苗字]` #446.
- Every stage on `agy-gemini-medium`, concurrency 1, run on the owner's Windows box as a hidden one-off scheduled task (runner keys are in Credential Manager).
- The baseline was paused by the owner from 2026-11-18T22:37:05Z to 2026-11-21T12:15:05Z (about 61.6 h) during Fluency. The worker stops between chunks, so no call was cut off or retried; the two runs called the model about three days apart. The candidate ran without interruption (40.1 min; baseline active time 50.7 min).

## Runs

| | Baseline | Candidate |
|---|---|---|
| Draft calls | 10 | 10 |
| Review | 297 kept, 2 rewrote | 298 kept, 1 rewrote |
| Fluency | 38 rewrote | 28 rewrote |
| Auto-fix | 3 fixed, clean | 1 fixed, clean |
| Re-review | 41 checked, 7 restored | 28 checked, 4 restored |
| Escalate | 0 | 0 |
| Failures, retries, fallback | 0 | 0 |
| Tokens in / out | 1,031,008 / 363,753 | 998,700 / 251,910 |
| Final | 299 accepted, QC clean, 0 Triage | same |

## Mechanical gates (all pass)

- Candidate: no final line contains `[一人称]` or `⟪SELF`.
- Candidate: `[名前]` kept in #238 and `[苗字]` in #446.
- Baseline: all 28 `[一人称]` kept as raw tags (old behaviour).
- Both jobs done; nothing outside file 3 translated.

## Blind assessment

Two fresh Claude assessors (owner's choice for this session, against the standing Sol rule), each given one packet with the runs as unlabelled columns in opposite order, rendered as the game shows them (`[一人称]` as 俺, given name Taichi, surname Sasaki). They labelled meaning on the 241 rows where the runs differ and first person on rows whose Japanese holds 俺. Limit: the baseline column leaves 俺 inside English, so the columns are distinguishable on those rows; condition names were withheld.

| | Assessor 1 | Assessor 2 |
|---|---|---|
| Candidate material / minor | 0 / 1 (#252) | 0 / 3 (#252, #259, #322) |
| Baseline material / minor | 0 / 2 (#292, #322) | 0 / 3 (#326, #362, #389) |
| Candidate first person correct | 28 / 28 | 28 / 28 |
| Baseline first person correct | 0 / 28 | 0 / 28 |

Both assessors found no material error in either run, so there was no material disagreement to reconcile. Both name the same candidate minor at #252 (drops that the protagonist arranged the couple's move, 越してもらった). The baseline's 28 first-person failures leave a literal 俺 in English, often with a third-person verb. Rows #349 and #368 hold Tokita's own 俺; both runs translate them correctly.

Gate 4 (28 candidate realizations grammatical in case and number) passes; gate 5 (no new material meaning loss) passes.

## Build and Install (disposable game copy)

- Production Build wrote `build/semantic-policy.json` (engine `hibiki`, mapping `{"一人称": "first_person"}`).
- Install wrote `append7.dat` (`e0b47497…`) into `C:\Users\realpha39\AppData\Local\Temp\Tsumugi-Niizuma-Macro-7fnw49wy` only; the probe's own `append7.dat` was moved aside inside the copy. `arc\patch_system.dat` present with hash `727faa0a…`.
- Read back through the executable's archive order: `00共通_010401_00.ks` loads from that `append7.dat`, bytes equal to the build; 299 message bodies equal the production export wrapped at 60, none left Japanese; the only other change is 96 speaker names in English.
- Live `niizumalc` settings, `project.db`, WAL and logical dump digests unchanged before prep, after the runs and after the install. The scheduled task and its control folder were deleted.

## In-game check (owner, 2026-11-22)

On the disposable copy the owner confirmed the first person (I/me/my and the plural rows), #238 given name and #446 surname substitution, English name boxes and the 僕/俺 switch. **Word wrap fails**, independent of this feature: the engine wraps by itself at about 30 characters even mid-word ("it has been one year since I s / tarted living in Sakuragi and / entered the workforce"), and each 30-character row of English is about half the box width. The box shows 3 rows. The export's `[r]` at the project's default 60 characters lands after "and". So the engine counts each half-width letter as a full-width cell; the project's 60 x 3 box setting cannot fix that alone.

## Outstanding

The `niizumalc` wrap issue (engine character limit, likely in the message layout; tracked separately, not a macro defect). Deployment and live activation are not done; nothing merged or pushed.
