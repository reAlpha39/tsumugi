# Fluency on another model: pilot protocol (draft for the owner; frozen before any model call)

**Question:** with everything else unchanged, does Fluency read better to the owner on another model than on Gemini 3.8 Flash, without more meaning errors?

**Why:**
- Five attempts to change Gemini's style through the guide or prompts had no effect, and no test has changed the Fluency model itself.
- The outside research ranks a Fluency model swap first for readability, with re-review kept as it is as the meaning guard (it caught 20 of 20 known losses).
- The owner ruled out `gpt-oss`, and set the candidates (2026-12-01):
  - `vertex-deepseek-4.1-flash` (API);
  - `gemini-4-hydrogen-medium` on agy, because agy no longer serves Gemini 3.8 Flash.

## Arms

All arms fork from one shared Draft and Review checkpoint, so only Fluency differs.

| Arm | Fluency runner | Every other stage |
|---|---|---|
| control | `vertex-gemini-3.8-flash` (the shipped default) | as below |
| deepseek | `vertex-deepseek-4.1-flash` | as below |
| hydrogen | `gemini-4-hydrogen-medium` (agy) | as below |

- **Every other stage, in every arm:**
  - Draft, Review, re-review, Escalate and the Judge on `vertex-gemini-3.8-flash`;
  - Auto-fix on `gemini-4-hydrogen-medium`;
  - the live Fallback.
- **The rest is identical in every arm:** the Fluency template (the shipped recompose brief), 5 lines per call with 15 lines of context on each side, Japanese-only Draft history, and the live guide.
- **Procedure:**
  1. A fresh backup of live `dc5fl` (sqlite backup API, read-only).
  2. **Checkpoint:** Draft (`include_drafted`) and first Review over the scope.
  3. **Fork:** three copies. Check that Fluency selects the same lines in each.
  4. Each arm runs the normal pipeline, in a seeded order, in one scheduled task.
- **Harness:** adapted from `.superpowers/fluency-recompose/win/` (checkpoint, fork, arm), under `%TEMP%`. Live `dc5fl` is never written.

## Material (drawn before any model call)

- **Game:** dc5fl, which has no official English, so there is no contamination.
- **Windows:** 24 windows of 10 consecutive lines: 12 files in seeded order, 2 non-overlapping windows each. This keeps the run scope near the budget.
  - Excluded: files with H-scene keywords (the recompose pilot's screen) and every dc5fl line or file used in earlier pilots or the owner's reads (the recompose pilot's inventory, plus later pilots' windows).
  - Every line has Japanese text, and each window has at least 3 speaker lines.
  - Seeded draw (seed 20261250). Packet 1 is 12 of them, packet 2 the other 12, split by seed.
- **Scope:** the files holding the windows, whole. Drawn: 12 files, 1,428 lines; 98 of 283 files were eligible.

## Screen (no owner read; each candidate against control)

A candidate is screened out if any of these fails:
1. **Meaning:** the Codex gate on packet 1's 12 windows, as in earlier pilots (A, B, C, arm-blind). The candidate may have at most control + 1 confirmed errors.
2. **Restore rate:** re-review restores at most 20% of the candidate's Fluency rewrites.
3. **Tighter lines:** the candidate's final words per line, over all 24 windows, are no higher than control's.

**Promotion:**
- If both candidates pass, the one with fewer words per line goes forward; a tie goes to fewer confirmed errors.
- If neither passes, stop without a read.

## Owner read (the promoted candidate against control)

- **Packet:** the short form, as before, with sides seeded.
- **Sequential rule** (the research's operating characteristics: one-sided α about 4%, power about 77% if the owner truly prefers it 3 times in 4):
  - **Packet 1, 12 windows:** at least 10 wins means it holds up; 6 or fewer means stop; 7 to 9 means read packet 2.
  - **Packets 1 and 2, 24 windows:** at least 17 wins means it holds up; otherwise stop.
  - Ties are not wins.

## Decision

**If it holds up:**
- No code change is needed: Fluency's runner is a per-project stage setting.
- The owner decides which projects switch, and the field check is the next live run.
- Record the result and the restore rate for that runner.

**Otherwise:** keep Fluency on Gemini 3.8 Flash. A model swap at Fluency is then closed alongside the guide and prompt attempts.

## Budget

- **API:** about $14–16 on the OpenRouter key, out of about $30 left this week. That covers the checkpoint, the control arm, the DeepSeek arm, and re-review and Escalate in the hydrogen arm.
- **The hydrogen arm's Fluency** runs on agy, with no OpenRouter cost, but it is slow: about 1–2 hours for about 1,000 lines at 5 lines per call.
- **Codex:** 2 meaning gates.
- **Owner:** 1 or 2 short packets.
