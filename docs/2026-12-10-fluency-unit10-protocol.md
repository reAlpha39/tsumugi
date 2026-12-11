# Fluency at 10 lines per call: protocol (2026-12-10)

**Question:** on today's pipeline, is Fluency at 10 lines per call no worse than today's default of 5 lines per call? A 10-line call makes about half as many Fluency calls.

**Background:** the 2026-11-28 unit-size pilot (`docs/2026-11-28-fluency-unit-results.md`) compared 5 lines per call against 30, with the old Fluency template. The owner read 8–4 for 5 lines, all slight. The stacked defaults (2026-11-30) then shipped 5 lines per call (`chunker.FLUENCY_LINES`) with 15 lines of context on each side. No one has tried 10.

**Owner's choices (2026-12-10, before any model call):**
- compare 10 against 5 on today's code and defaults, with Fluency on `vertex-gemini-3.8-flash` in both arms;
- the read shows only the differing lines;
- the bar is "no worse" (below).

## Why not a replay of 2026-11-28

- Its re-review ran on agy `gemini-3.8-flash-medium`, which agy no longer serves.
- Its code and defaults are gone: the Fluency template is now the recompose brief, and the review, Auto-fix, Escalate and Judge runners are now Gemini 4.

## Arms

- **Control `unit5-now`:** today's default: 5 lines per call, 15 before and 15 after.
- **Candidate `unit10`:** 10 lines per call (`pipeline.FLUENCY_LINES` set to 10 in the harness process), 15 before and 15 after.
- **Shared:**
  - Windows checkout `b008022f` (the same as local `main`);
  - today's templates, which `open_db` upgrades on the copy;
  - dc5fl's live runner slots copied into each copy: Review and Auto-fix `gemini-4-hydrogen-medium`; Escalate, Judge and the re-review check `gemini-4-neon-medium`; Fallback `vertex-deepseek-4.1-flash`;
  - live quota setting and re-review check setting;
  - Fluency `vertex-gemini-3.8-flash` in both arms.
- **Material:** the 2026-11-27 checkpoint (job 39, `db/checkpoint.db`, sha256 `ef8d1f1c…`: dc5fl's 12 frozen windows' files, Draft and Review done) and the same 12 windows (`windows.json`).
- **Order:** one pipeline job per arm (Fluency, QC, Auto-fix, re-review with its check, Escalate), control first, run as a hidden scheduled task under `%TEMP%\tsumugi-fx4` by `win/unit10_harness.py`. That harness reuses the frozen `fx_harness.py`.

## Checks before and during the run

- Live dc5fl's slots must equal the map above, or the run stops. Live dc5fl is read only through read-only sqlite, and its hash is recorded before and after.
- Each copy must equal the checkpoint (the SQLite version stamp in the header is ignored).
- Draft and Review must select nothing.
- Fluency must select the same lines in both arms (919 in the local dry run).
- The active Fluency system prompt must be today's default.
- Active templates must be equal in both arms.
- A Fluency call over the arm's lines per call stops the run.
- **Local dry run:** fake runner, Fluency only: 188 calls with at most 5 lines against 98 calls with at most 10, 919 lines each.

## Gates

- No candidate-only export omissions.
- Triage at most control + 3.
- A window that reads the same in both arms is scored "same" without a read. There is no differing-window gate, because this is a no-worse test.

## Read

- **Packet:** 12 windows, blind, sides balanced 6/6, order and sides from `SEAL-read-do-not-share.json` (seed 20261210). It shows only the differing lines, with the full windows in a second file for context.
- **Answers per window:** `A, B or same | slight or clear | <optional line>`.

## Decision (owner, frozen before any model call)

Switch the default to 10 lines per call only if all of these hold:

1. the gates pass;
2. the 5-line arm wins fewer than 8 of 12 windows;
3. the meaning gate finds no more candidate-only material errors than control-only ones.

**Meaning gate:**
- runs only after a read that passes;
- two Codex assessors (`gpt-6-luna`, high) plus an adjudicator;
- whole 30-line windows with their Japanese, plus scene context, so referent questions can be settled;
- X/Y from `SEAL-xy-do-not-share.json` (seed 20261211);
- briefs from the 2026-11-27 pilot (`prompts/`), with "material" defined as there.

**Failures:** no regeneration. One restart only, for an infrastructure interruption.

## Recorded, descriptive

- Fluency calls and their largest size; rewrites requested and saved; QC and guard refusals.
- Re-review restores with their denominator; re-review check counts; Auto-fix and Escalate counts.
- Words per line; lines changed from the checkpoint; Triage; wall time; tokens.
- Any quota fallback, per arm and stage.

## Limits

- The owner has read these 12 windows before: in the 2026-11-28 unit pilot, with the old template, and including the 5-line versions of that time.
- One game, 12 windows, one run per arm. On 2026-11-28, two runs of the same arm differed on 159 of 922 lines, so the read is coarse.
- Re-review and Auto-fix run on agy. A quota hit in one arm only would treat the arms unequally; it is recorded and reported.

## Amendment 1 (2026-12-10, before any arm's English was read)

**What happened:** the owner's agy quota ran out at 15:02Z, during `unit5-now`, and resets in about 55 hours. It hit both `gemini-4-hydrogen-medium` and `gemini-4-neon-medium`. The project's quota rule (fallback, 60 min) sent the rest of that arm's re-review and Escalate to `vertex-deepseek-4.1-flash`, and 3 re-review checks failed. `unit10` ran entirely after the hit, so its Auto-fix, re-review and Escalate ran on DeepSeek, and every re-review check failed. The stages after Fluency differ between the arms.

**Change (owner, 2026-12-10):** the 5-line arm is re-run now, while the quota is still empty, as `unit5-fb`: same checkpoint, same harness and settings, 5 lines per call. Its agy stages then hit the same quota and the same DeepSeek fallback as `unit10`. The read and the decision compare `unit5-fb` (control) with `unit10` (candidate). `unit5-now` is kept but not read.

**Unchanged:** the seals, gates, read, bar and meaning gate.

**Limit added:** the stages after Fluency run on DeepSeek (fallback) and the re-review check does not run, so neither arm is exactly today's pipeline. Fluency, the variable under test, is on vertex in both arms.
