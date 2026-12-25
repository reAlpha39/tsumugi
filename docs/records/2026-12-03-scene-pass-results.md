# Scene pass pilot: results (2026-12-03)

This was an experiment only, on copies; nothing in the product changed. The protocol is in `docs/2026-12-03-scene-pass-protocol.md`, frozen at 05:58Z. Scripts, records and seals are in `.superpowers/scene-pass/` (git-ignored).

## Verdict

**The pilot stopped at Gate 1, under its frozen rule.** After the check job, 36 of 840 lines differ from control; the bar was at least 60. The meaning gate and the owner's read were not run.

## Mechanism

| Measure | Value |
|---|---|
| Scene-pass calls (hydrogen, one per 30-line window) | 28 |
| Windows whose reply was "keep every line" (`{}`) | 2 (windows 23 and 27) |
| Lines the pass rewrote | 50 (52 answered; the save kept the old text on 2) |
| Rewrites per window | 0 to 4, median 2 |
| Restored by the check job's re-review | 14 of 50 (28%; bar: at most half) |
| Lines differing from control after the check job | **36** (bar: at least 60) |
| Windows with at least one differing line | 26 of 28 |

- **Self-check (window 1):** passed. The reply parsed, one line was rewritten, re-review showed control's English as the earlier English, and nothing outside the window changed.
- **The restore bar held.** Re-review restored 28% of the pass's rewrites, so the research agent's warning (re-review fighting the scene pass) applied only in part. The gate failed because the pass made too few edits.
- **What the model chose to edit**, by the reason it gave (one reason can name several of the four things):
  - repetition across lines: 34 of 52;
  - lines that answer each other: 12;
  - voice and register: 13;
  - who is acting ("I" or "we"): 5.
  - The "we" against "I" choice was the owner's reason in the whole-scene read and the research agent's first operation, yet it is the one the model touched least.
- **Live dracuriot unchanged** (hash before and after). The OpenRouter key had $32.10 of its weekly limit left before the run. The run made no OpenRouter call: no fallback was needed.

## Reading

- **The model holds back.** With "Most lines should stay as they are" in the brief, hydrogen edited under 2 lines per 30-line scene. The whole-scene read lost 0–5 on differences that run through every scene: word choice, idiom, and the group's "we". Two edits per scene cannot close that gap, whatever their quality.
- **This matches earlier pilots.** Every guide or prompt change on Gemini has left most lines as they were (recompose kept 78%; the Draft liberties guide gave 43 against 41 hedges kept). A light-touch editing brief on Gemini does not move the text much.
- **Not tested:** a stronger brief (no "most lines stay", a quota per scene, or a full scene rewrite). It would edit more, and it would also raise the meaning risk that the material-only gate exists to catch. Any retry needs a new protocol, frozen before any call.

## Deviation

**Deviation 1 (07:18Z, recorded in `FROZEN.txt`):** window 23 replied `{}` ("keep every line"), which the brief allows. The harness treated that as a runner failure and stopped.
- **Fix:** an empty reply now counts as no rewrite (`sp_harness.py`, new hash in `FROZEN.txt`).
- **Resume:** the `resume` command continued on the same copy from window 23. Windows 1–22 kept the replies they had already got.
- **Unchanged:** the brief, the gates and the decision rule.
- **Effect on the result:** none expected. Windows 1–22 were already saved, and windows 23–28 ran under the same brief and runner; they added 9 rewrites.

## Records

- `.superpowers/scene-pass/records/`: `candidate-calls.jsonl` (28 scene calls and 6 re-review calls), `candidate-job.json` (pipeline job 8), `selfcheck-calls.jsonl`, `state.json`, `inputs.json`, `run.log`.
- The Windows task and temp folders were deleted after the records were fetched.
