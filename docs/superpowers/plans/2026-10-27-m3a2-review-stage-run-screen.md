# M3a2 Review Stage (Run screen, labels, flags) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Every subagent runs on sonnet (owner rule, 2026-10-23).

**Goal:** The Run header, strip and nav card name every stage the run has (Draft, Review, QC, Auto-fix, Re-review); status `reviewed` reads "Edited"; a Run checkbox sends `review_accepted`; the All lines inspector lists flags; review and auto-fix events show their note once.

**Architecture:** The backend records the current stage and each stage's selected count on the job (`summary["stage"]`, `summary["draft"]`), and `job_out` gains `stages`, a ready-made list the strip, header and card render. No stored id changes. M3a1 (merged) built the stage itself.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React, Vite, Tailwind, vitest.

**Spec:** `docs/superpowers/specs/2026-10-27-review-stage-design.md` (sections 6 and 7). Read it first. Two corrections to it, found while planning: the All lines grid already shows a flag mark and an agent-note mark (`LineGrid.tsx:47-48`), so no grid icons are built; and the strip's Re-review item shows a line count, not "n of m" (a second pass cannot be told apart from the first by `AiResponse` stage).

## Global Constraints

- Stored ids never change: `Line.status` values (`reviewed` stays), stage names, `stage_runners` keys, revision stages, event `stage` values (both review passes keep event stage `review`).
- `Job.stage` stays `draft` for the whole job. Do not change it: `select_lines` raises on any other value and the Logs page and pruning read it.
- Old jobs (no `summary["stage"]`, no `summary["draft"]`) must still render a Draft and QC strip.
- UI: IBM Plex Sans, no gradients, shadows, emoji or all-caps labels; reuse the existing strip, pill and chip classes.
- Tests first (RED, GREEN, refactor); each new rule has a passing and a failing test. Commit messages `<type>: <description>`. Never commit `tools/VNTextPatch/names.xml`.
- Backend: `cd backend && .venv/bin/python -m pytest <path> -v`. Frontend: `cd frontend && npm test -- <file>`, then `npm run lint` and `npm run build` at the end.

## Review Focus

1. An old job without the new summary keys still gives a Draft and QC strip (Task 2).
2. A run with no review runner shows no Review item and the header names Draft then Auto-fix (Tasks 2, 4).
3. A paused, stopped or failed job keeps its current stage, ticked stages are only those that finished, and only a done job shows every stage done (Tasks 2, 4).
4. The checkbox is hidden without a review runner, and unchecked sends `review_accepted: false` (Task 6).
5. Copy log shows a rewrite's or flag's note once, not twice (Task 3).

## File Structure

- Create `backend/app/run_strip.py` (the `stages` list). Modify `backend/app/translation/pipeline.py`, `backend/app/api/jobs.py`.
- Modify `frontend/src/types.ts`, `services/api.ts`, `components/run/{stages.ts,PipelineStrip.tsx,RunHeader.tsx,useRunStream.ts}`, `components/layout/{useRunStatus.ts,RunCard.tsx}`, `pages/RunPage.tsx`, `components/lines/{FilterBar.tsx,LineGrid.tsx,LineInspector.tsx}`, `test/factories.ts`.

---

### Task 1: Record the current stage and each stage's count

**Files:** Modify `backend/app/translation/pipeline.py` (`_start` and its stage helper), `backend/app/api/jobs.py` (`_start`); Test `backend/tests/translation/test_pipeline_review.py`, `backend/tests/api/test_jobs_api.py`

**Interfaces:** Produces on `Job.summary`: `"stage"` is `"draft"`, `"review"`, `"autofix"` or `"rereview"` (set when that stage's job starts, after the earlier keys, never dropped by later `{**job.summary, ...}` writes); `"draft": {"selected": int}` written by the draft stage. Produces on `Job.options`: `"review": bool`, true when a pipeline was started with a review runner.

- [ ] **Step 1: Failing tests:** a pipeline run records `summary["draft"] == {"selected": n}` and `summary["stage"] == "draft"` after the draft job starts; with a review runner `summary["stage"]` reads `review`, then `autofix`, then `rereview` at each stage's start (capture it from inside a fake runner call); `summary["stage"]` survives to the end of the run; `POST /pipeline` stores `options["review"] is True` with a review runner set and `False` without.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** in the draft branch of `_start` and the shared review and auto-fix helper (`repairs_only` maps to `"rereview"`); in `api/jobs.py` extend the `pipeline` options merge.
- [ ] **Step 4: Run `tests/translation` and `tests/api/test_jobs_api.py`, expect PASS.**
- [ ] **Step 5: Commit** `feat: record the current stage and each stage's count on the job`

### Task 2: The strip data

**Files:** Create `backend/app/run_strip.py`; Modify `backend/app/api/jobs.py` (`job_out`); Test `backend/tests/test_run_strip.py`, `backend/tests/api/test_jobs_api.py`

**Interfaces:** Produces `strip_stages(db: Session, job: Job) -> list[dict]`, each `{"key": "draft"|"review"|"qc"|"autofix"|"rereview", "label": "Draft"|"Review"|"QC"|"Auto-fix"|"Re-review", "state": "waiting"|"current"|"done", "done": int | None, "total": int | None}`, and `job_out` gains `"stages": strip_stages(db, job)`.
Rules: order is draft, review, qc, autofix, rereview. QC always; Draft always except when `summary["draft"]["selected"]` is 0 (a run that only reviews or repairs, such as review of accepted lines, shows no Draft item); Review when `job.options.get("review")` or `"review"` in the summary; Auto-fix when `"autofix"` is in the summary; Re-review when `"rereview"` is. Every stage is `done` only when the job's status is `done` or `done_with_errors`. For any other status (queued, running, paused, cancelled, failed, finished or not) the current stage is `summary.get("stage", "draft")`: earlier stages `done`, it `current`, later `waiting`; QC is `waiting` unless the job is done. (Corrected after review: a stopped or failed run also has `finished_at`, and must not show stages it never ran as done.) A stage whose summary `selected` is 0 is left out, as Draft is; a stage that selects 0 lines still writes `summary[<stage>] = {"selected": 0}`. A summary with no `"draft"` key (an old run) lists Draft only if the job has draft rows or no review, auto-fix or re-review key. Counts: Draft `done` = distinct lines with an `AiResponse(stage="draft")` in the job, `total` = `summary["draft"]["selected"]`, else the sum of `summary["files"]`; Review and Auto-fix `done` = distinct lines with an `AiResponse` of that stage, `total` = the summary's `selected`; QC `done` = distinct lines with any `AiResponse` in the job, `total` None; Re-review `done` None, `total` = `summary["rereview"]["selected"]`.

- [ ] **Step 1: Failing tests** (one each): an old job (empty summary) gives Draft and QC only, Draft total from `files`; a review run lists Draft, Review, QC; a run whose draft selected 0 lists no Draft item; Auto-fix appears once `summary["autofix"]` exists and Re-review once `summary["rereview"]` does; current stage per `summary["stage"]` with earlier `done` and later `waiting`; a paused job keeps its current stage; a finished job is all `done`; counts per the rules above, including a review `AiResponse` on a line the draft did not touch; `GET /jobs/{id}` carries `stages`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** `strip_stages` with one grouped `AiResponse` query per job, not one per stage.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: give the job a stages list for the strip and header`

### Task 3: Show a stage note once

**Files:** Modify `backend/app/translation/pipeline.py` (`_save_review` messages near `"Rewrote #"` and `"Flagged #"`, `_save_autofix` kept message near `"Kept #"`); Test `backend/tests/translation/test_pipeline_review.py`, `test_autofix_stage.py`, `test_pipeline_autofix.py`, `frontend/src/components/logs/logText.test.ts`

**Interfaces:** Event messages become `Rewrote #{id}`, `Flagged #{id}` and `Kept #{id} as it was`; the note stays in `data.note`, which the Run row and the Copy log text already print once.

- [ ] **Step 1: Failing tests:** the rewrote and flagged events' `message` equals `f"Rewrote #{id}"` and `f"Flagged #{id}"` with the note only in `data["note"]`; the auto-fix kept event message is `Kept #{id} as it was` with the note in `data["note"]`; update every existing test that quotes the old messages; a `logText` test shows a rewrite's note once in the copied text.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `tests/translation` and `npm test -- logText`, expect PASS.**
- [ ] **Step 5: Commit** `fix: show a review or auto-fix note once in the log`

### Task 4: The strip, header and nav card name every stage

**Files:** Modify `frontend/src/types.ts` (`JobStage`, `JobOut.stages`), `test/factories.ts`, `components/run/stages.ts`, `PipelineStrip.tsx`, `RunHeader.tsx`, `components/layout/useRunStatus.ts`, `RunCard.tsx`; Test their `.test.tsx` files

**Interfaces:** Consumes `JobOut.stages` from Task 2. Produces `interface JobStage { key: 'draft'|'review'|'qc'|'autofix'|'rereview'; label: string; state: 'waiting'|'current'|'done'; done: number | null; total: number | null }`, `STAGES.review = { label: 'Review', text: 'text-indigo', bar: 'border-indigo' }`, and `currentStage(job: JobOut | null): JobStage | null` exported from `components/run/stages.ts`.
Item text: Draft, Review and Auto-fix `"{label} {done} of {total}"`, or just the label while `total` is null; QC `"QC {done} checked"`; Re-review `"Re-review {total} lines"`, or just the label while `total` is null. The current item uses the existing highlighted classes only while the job is running or queued (as the old strip did); a `done` item gets the existing check icon and no other item does. The nav card takes its figures only from the current stage, and shows no count when that stage has none (Re-review): never another stage's figures. The header says `Running, {currentStage.label.toLowerCase()} stage` and falls back to `job.stage` when `stages` is empty. The nav card's stage word is the current stage's label, and its bar uses the current stage's `done` and `total` when both exist, else the old figures.

- [ ] **Step 1: Failing tests:** strip renders Draft, Review, QC, Auto-fix, Re-review items from a `stages` fixture with the right text, one highlighted; a done job shows checks and no highlight; no Review item when `stages` lacks it (Review Focus 2); header word is "Running, review stage" while Review is current and "Running, auto-fix stage" for Auto-fix; the card shows "Review" and the current stage's counts; `stages: []` keeps the old "Draft n of m" and QC text.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Add `stages` (default `[]`) to the job factory.
- [ ] **Step 4: Run `npm test -- PipelineStrip RunHeader RunCard useRunStatus stages`, expect PASS.**
- [ ] **Step 5: Commit** `feat: name every stage in the Run strip, header and nav card`

### Task 5: The "Edited" label

**Files:** Modify `frontend/src/components/lines/FilterBar.tsx:13`, `LineGrid.tsx:22`; Test `LineGrid.test.tsx` and any test quoting `Reviewed`

**Interfaces:** The stored value `reviewed` and the `LineStatus` type do not change; only the displayed word does.

- [ ] **Step 1: Failing tests:** the grid pill for a `reviewed` line reads "Edited"; the status filter offers "Edited" and sends `status=reviewed`; no visible text "Reviewed" remains for that status (grep `frontend/src` and `frontend/e2e` for `'Reviewed'` and `Reviewed` in tests; update them).
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `npm test`, expect PASS.**
- [ ] **Step 5: Commit** `feat: show the reviewed status as Edited`

### Task 6: The Run checkbox for `review_accepted`

**Files:** Modify `frontend/src/services/api.ts` (`runPipeline`), `components/run/useRunStream.ts` (`start`), `RunHeader.tsx`, `pages/RunPage.tsx`; Test `RunHeader.test.tsx`, `RunPage.test.tsx`, `api.test.ts`

**Interfaces:** Produces `runPipeline(slug, scope = {}, options: { review_accepted?: boolean } = {})` posting `{ scope, options }`; `start(options?)` on `useRunStream`; `RunHeader` props `reviewReady: boolean` and `onStart: (options: { review_accepted: boolean }) => Promise<void> | void`. `RunPage` sets `reviewReady` from `project.stage_runners?.review` being a non-empty string (read with the project it already loads). The checkbox label is "Also review lines already accepted", unchecked by default, shown only while idle and `reviewReady`. The header's error map gains `'no review runner': 'Choose a review runner in Settings, or turn Review off.'`.

- [ ] **Step 1: Failing tests:** checkbox hidden without a review runner and while a run is live (Review Focus 4); checking it sends `{ review_accepted: true }`; unchecked sends `{ review_accepted: false }`; `runPipeline` posts the options in its body; a 409 `no review runner` shows the message.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** the checkbox beside the Run pipeline button using the existing control classes.
- [ ] **Step 4: Run `npm test -- RunHeader RunPage api`, expect PASS.**
- [ ] **Step 5: Commit** `feat: let a run also review accepted lines`

### Task 7: Flags in the All lines inspector

**Files:** Modify `frontend/src/components/lines/LineInspector.tsx`; Test `LineInspector.test.tsx`

**Interfaces:** Consumes `line.flags: { stage: string; author: string; note: string; created_at: string }[]`. A "Flags" block is shown only when the list is not empty, one row each: the stage word (`review` as "Review", `spot-check` as "Spot-check", anything else capitalised) and the note. Place it near the QC section; reuse its heading and row classes.

- [ ] **Step 1: Failing tests:** no block for a line without flags; a review flag shows "Review" and its note; a Spot-check flag shows "Spot-check"; two flags show two rows.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `npm test -- LineInspector`, then `npm run lint` and `npm run build`, expect PASS.**
- [ ] **Step 5: Commit** `feat: list a line's flags in the inspector`

### Task 8: Field check on D.C.5 (the owner and Claude, not agy)

- [ ] **Step 1:** pull, restart, open Run. Review runner `agy-gemini-medium` set. The Run screen has no scope control, so a bounded run goes through the API from DevTools (AGENTS.md routes): `POST /api/projects/dc5/pipeline` with `{scope:{file_ids:[29,9]},options:{review_accepted:true}}` for file 29 (`dc5_pro19601021b`, #3366) and file 9 (`dc5_com19601024a2`, #1325 and the Spot-check-flagged #1478); the Run screen then shows that run live. Tick the "Also review lines already accepted" checkbox separately only to check it sends `review_accepted` (a whole-game run: Stop it at once).
- [ ] **Step 2:** check, in both themes: the header says "Running, review stage", the strip shows Draft, Review, QC with the Review count moving; later Auto-fix and Re-review appear when lines are repaired; the nav card names the stage; a rewrite shows its note once with the diff; a flag lands in Needs you under `Flag` with its note and in the inspector's Flags block; a `reviewed` line shows "Edited". Read whether #3366 and #1325 are caught, and #1478 is skipped (it holds a flag).
- [ ] **Step 3:** record the numbers (kept, rewrote, flagged, time, tokens) and anything unexercised in the master plan and AGENTS.md, and set M3a done.

---

**Done when:** Tasks 1 to 7 pass their tests, `cd backend && .venv/bin/python -m pytest` and `cd frontend && npm test && npm run lint && npm run build` pass, and the Task 8 check shows the strip, header, card, checkbox, Edited label, flags block and single notes on D.C.5.
