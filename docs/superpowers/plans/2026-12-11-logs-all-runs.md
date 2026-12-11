# Logs: every run kind Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Logs page lists Pipeline, Reference, Audit terms, Name speakers and Extract runs, and shows each run's result counts and failure reason.

**Architecture:** The server derives a run's `kind` from `Job.options` and lists those five kinds. Name speakers and Extract also write their result to `job.summary`. The frontend adds kind chips, a per-kind result strip read from `job.summary`, and a `?run=<id>` deep link that the Reference header uses.

**Tech Stack:** FastAPI + SQLAlchemy (SQLite JSON), React + Vite + Tailwind, vitest, pytest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-11-logs-all-runs-design.md`

## Global Constraints

- UI: no explainer lines, captions or hints; labels, data and actions only. No gradients, shadows, emoji or all-caps. IBM Plex Sans.
- Kinds and labels, exactly: `pipeline` "Pipeline", `prepare` "Reference", `audit` "Audit terms", `names` "Name speakers", `extract` "Extract".
- Out of the list: the assistant job (`options.assistant`) and single-stage `POST /jobs` runs (no kind flag).
- Tests first (RED, GREEN). Commit messages `<type>: <description>`.
- Never run a script that calls `open_db` against a live project.

## Review Focus

1. A run from before this change (no `summary.names` / `summary.import`): the strip shows no result counts and does not crash or show "0".
2. A Reference run that failed before any batch (`summary` holds only `runners`): strip shows status and the Failures view shows the `failed` event's message; no "undefined".
3. `?run=<id>` naming a run that does not exist, or one filtered out by the chips: the page falls back to the first visible run, as `pickRun` does now.
4. Kind chip and status chip together leave nothing: the list shows its empty state, not a stale selection.
5. A Pipeline run's strip is unchanged byte for byte (Lines, Failed chunks, Average reply, Tokens).

---

### Task 1: Server: run kind and the wider list

**Files:**
- Modify: `backend/app/queries.py` (next to `PIPELINE_RUN`, `PREPARE_RUN`, `AUDIT_RUN`)
- Modify: `backend/app/api/jobs.py` (`run_item`, `list_jobs`)
- Test: `backend/tests/api/test_jobs_api.py`

**Interfaces:**
- Produces: `NAMES_RUN = Job.options["name_speakers"].as_boolean()`, `EXTRACT_RUN = Job.options["extract"].as_boolean()`, `LISTED_RUN = or_(PIPELINE_RUN, PREPARE_RUN, AUDIT_RUN, NAMES_RUN, EXTRACT_RUN)` in `app/queries.py`; `run_kind(options: dict) -> str | None` in `app/api/jobs.py` returning `"pipeline" | "prepare" | "audit" | "names" | "extract" | None` (checked in that order). `run_item` gains `"kind"`; `list_jobs` selects `Job.options` and filters on `LISTED_RUN` for both the page and `total`.

- [ ] **Step 1: Write failing tests** in `test_jobs_api.py`:
  - `test_list_includes_every_run_kind`: seed one job each with options `{"pipeline": True}`, `{"prepare": True}`, `{"audit": True}`, `{"name_speakers": True}`, `{"extract": True}`; `GET /jobs` returns `total == 5` and kinds `["extract", "names", "audit", "prepare", "pipeline"]` (id desc).
  - `test_list_leaves_out_assistant_and_single_stage_jobs`: seed `{"assistant": True}` and `{}`; neither listed, `total == 0`.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/api/test_jobs_api.py -k "every_run_kind or assistant_and_single" -v`. Expected: FAIL (`kind` missing / total 1).
- [ ] **Step 3: Implement** the interfaces above. `run_item` reads `options` with the same `get` helper it uses for `summary`.
- [ ] **Step 4: Run** the whole file: `.venv/bin/python -m pytest tests/api/test_jobs_api.py -v`. Expected: PASS (existing pipeline list tests unchanged).
- [ ] **Step 5: Commit** `feat: Logs list carries every run kind`.

### Task 2: Server: Name speakers and Extract results in the summary

**Files:**
- Modify: `backend/app/translation/name_job.py` (`_record_batch`)
- Modify: `backend/app/extracting.py` (`_import_dump`, around the "Imported:" log)
- Modify: `backend/app/hibiki_extract.py` (the "Imported:" emit, line ~74)
- Test: `backend/tests/translation/test_name_job.py` (or the existing Name speakers job test file; find it with `grep -rl run_name_speakers backend/tests`), `backend/tests/test_extracting.py` (or the file covering `_import_dump`), `backend/tests/api/test_hibiki_extract_job_api.py`

**Interfaces:**
- Produces: `job.summary["names"] = {"named": int, "unnamed": int}`, where `named` accumulates `len(naming.named)` across batches and `unnamed` is the count of tags still unnamed when the job ends (`len(unnamed_tags(...))` after the last batch). `job.summary["import"] = {"new": int, "kept": int, "moved": int, "orphaned": int, "unreadable": list[str]}`, the same values the "Imported:" message prints.

- [ ] **Step 1: Write failing tests**: a Name speakers job with a fake runner that names 2 of 3 tags ends with `summary["names"] == {"named": 2, "unnamed": 1}`; an extract job (use an existing fake-tool extract test as the template) ends with `summary["import"]` equal to the import's counts and its `unreadable` list; the Hibiki job test asserts the same key.
- [ ] **Step 2: Run** them. Expected: FAIL (`KeyError: 'names'` / `'import'`).
- [ ] **Step 3: Implement**: write the dicts with `job.summary = {**job.summary, ...}` (immutable update), in the same transaction as the existing event.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -n auto tests/translation tests/api tests/test_extracting.py -q`. Expected: PASS apart from the known Siglus failures.
- [ ] **Step 5: Commit** `feat: Name speakers and Extract keep their result in the job summary`.

### Task 3: Frontend: kind chips and kind on each row

**Files:**
- Modify: `frontend/src/types.ts` (`RunListItem`)
- Modify: `frontend/src/components/logs/filters.ts`, `RunList.tsx`, `frontend/src/pages/LogsPage.tsx`
- Test: `frontend/src/components/logs/filters.test.ts`, `RunList.test.tsx`

**Interfaces:**
- Produces: `export type RunKind = 'pipeline' | 'prepare' | 'audit' | 'names' | 'extract'`; `RunListItem.kind: RunKind`; in `filters.ts`: `export type KindFilter = 'all' | RunKind`, `KIND_LABELS: Record<RunKind, string>` (labels from Global Constraints), `kindChips(runs: RunListItem[]): Chip[]` (All first, then the five in the order above, each with its count), and `filterRuns(runs, filter: RunFilter, kind: KindFilter = 'all')`. `RunList` takes `kind: KindFilter` and `onKind: (k: KindFilter) => void` and shows the kind label on each row.

- [ ] **Step 1: Write failing tests**: `kindChips` counts per kind; `filterRuns(runs, 'failed', 'prepare')` keeps only failed Reference runs; `RunList` renders "Audit terms" on an audit row and calls `onKind('audit')` when that chip is clicked; both filters leaving nothing shows the list's empty state (Review Focus 4).
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/logs`. Expected: FAIL.
- [ ] **Step 3: Implement**. `LogsPage` holds `kind` state next to `filter` and resets it on slug change, like `filter`.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat: Logs filters runs by kind`.

### Task 4: Frontend: result strip by kind

**Files:**
- Create: `frontend/src/components/logs/resultCells.ts`
- Modify: `frontend/src/components/logs/RunDetail.tsx` (the strip `<dl>`), `frontend/src/types.ts` (job detail type gains `kind` if needed; else derive from `options`; the detail route already returns `summary`)
- Test: `frontend/src/components/logs/resultCells.test.ts`, `RunDetail.test.tsx`

**Interfaces:**
- Consumes: `RunKind` (Task 3); `summary.names`, `summary.import` (Task 2).
- Produces: `resultCells(kind: RunKind, summary: Record<string, unknown>): { label: string; value: string; tone?: 'crimson' }[]`. Returns `[]` for `pipeline` (RunDetail keeps today's cells) and for any missing block. Cells:
  - `prepare`: Asked (`asked`), Proposed (`proposed`), Declined (`declined`); then, only when `summary.judge` exists: Judge accepted, Judge edited, Judge flagged, Judge failed (crimson when > 0).
  - `audit` (from `summary.audit`): Checked, Accepted, Settled by the Judge (`judged`), Declined, Left for you (`waiting`), Sent back (`sent_back`).
  - `names` (from `summary.names`): Named, Left unnamed.
  - `extract` (from `summary.import`): New, Kept, Moved, Orphaned, Unreadable (count, crimson when > 0).
  Numbers formatted with `toLocaleString('en-US')`.
  The detail strip for a non-pipeline run shows Started, Runner, then `resultCells`, and leaves out Lines and Failed chunks; Average reply and Tokens stay. Unreadable script names render as a list under the strip when `summary.import.unreadable` is non-empty.

- [ ] **Step 1: Write failing tests** in `resultCells.test.ts`: one per kind with its exact labels and values; `resultCells('names', {runners: {}})` returns `[]` (Review Focus 1); `resultCells('prepare', {runners: {}})` returns `[]` (Review Focus 2). In `RunDetail.test.tsx`: a pipeline job's strip still shows Lines, Failed chunks, Average reply, Tokens (Review Focus 5); an audit job shows "Sent back" and no "Failed chunks"; an extract job with `unreadable: ['setup']` shows "setup".
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/logs`. Expected: FAIL.
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run** the same. Expected: PASS.
- [ ] **Step 5: Commit** `feat: Logs shows each run kind's result`.

### Task 5: Deep link and the Reference header

**Files:**
- Modify: `frontend/src/pages/LogsPage.tsx`, `frontend/src/components/reference/runLine.ts`, `ReferenceHeader.tsx`
- Modify: `frontend/e2e/layout.spec.ts` (Logs with a Reference and an Extract run selected, both themes, 896 and 1440 px, phone), `frontend/e2e/seed.py` (seed one failed Reference run and one Extract run with `summary.import`)
- Test: `frontend/src/pages/LogsPage.test.tsx`, `frontend/src/components/reference/ReferenceHeader.test.tsx`

**Interfaces:**
- Consumes: `pickRun(visible, picked)` (existing).
- Produces: `LogsPage` reads `run` from `useSearchParams` as the initial `picked` (a number, ignored when not an integer); picking a row writes `?run=<id>` with `replace`. `RunLine` gains `jobId: number | null`; the header's Logs link is `/p/${slug}/logs?run=${jobId}`.

- [ ] **Step 1: Write failing tests**: `/p/s/logs?run=7` selects run 7; `?run=999` (absent) selects the first visible run (Review Focus 3); the header link for a failed Reference job 12 is `/p/s/logs?run=12`.
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/pages/LogsPage.test.tsx src/components/reference/ReferenceHeader.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement**, then add the e2e seed rows and layout cases.
- [ ] **Step 4: Run** `npm test`, `npm run build`, `npm run lint`, `npm run e2e -- e2e/layout.spec.ts`. Expected: all pass apart from the known narrow-log failure; lint only the three existing warnings.
- [ ] **Step 5: Commit** `feat: Reference opens its run on Logs`.

### Task 6: Hand-off

- [ ] Backend full run `cd backend && .venv/bin/python -m pytest -n auto -q`: only the nine known Siglus failures and listed flakes.
- [ ] Update `AGENTS.md` "Where the plan stands" with this part (branch, tests, field check: on the Windows box, Logs lists a Reference, an Audit terms and an Extract run; a failed Reference run's header link opens it; Light and Dark at 896 and 1440 px and on a phone). Commit `docs: Logs every run kind in AGENTS.md`.
