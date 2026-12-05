# Hibiki Import Log Implementation Plan

**Status: done.** Implemented 2026-11-17 (`1243777e` the backend events, `76f3f7a3` the `ActivityLog` in
`ImportPanel`); every step below was checked against the code and tests on 2026-12-05.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Record structured import step events (`.exe`, key recovery, `init.txt` archives, patch slot, script/message counts, and error steps) in `HibikiAdapter.import_scripts` and render `<ActivityLog />` inside `ImportPanel` on both success and failure.

**Architecture:** `HibikiAdapter.import_scripts` builds a list of `EventOut`-shaped dicts (`stage="import"`) and attaches them to `ImportResult.events` on success or `ImportFailed.events` on failure. `POST /api/projects/{slug}/import` includes `"events"` in its 200 and 422 responses only when non-empty (leaving Kirikiri responses unchanged), and `ImportPanel.tsx` displays `<ActivityLog />` whenever `events.length > 0`.

**Tech Stack:** Python 3.12+ (`dataclasses`, `datetime`), FastAPI, React/TypeScript (`ActivityLog`), `pytest`, `vitest`.

**Spec:** `docs/superpowers/specs/2026-11-17-hibiki-import-log-design.md`

## Global Constraints

- `EventOut` fields on every emitted event: `id: int` (1-based), `created_at: str` (UTC ISO-8601), `stage: "import"`, `kind: "info" | "guard" | "failed"`, `decision: bool`, `message: str`, `line_ids: []`, `data: dict`.
- `POST /api/projects/{slug}/import` 200 JSON must NOT include `"events"` when `result.events` is empty (preserves exact response equality for Kirikiri and existing tests such as `test_projects_api.py:297`).
- `POST /api/projects/{slug}/import` 422 JSON (`import_error_body` for `ImportFailed`) includes `"events": e.events` when `e.events` is non-empty.
- `ImportPanel` renders `<ActivityLog />` only when `events.length > 0` (existing non-hibiki tests without `events` must keep passing unchanged), defaulting `view` to `'verbose'`.
- Every new rule/branch has a passing and failing test (TDD: RED → GREEN → refactor).

## Review Focus

1. **Key recovery failure leaves a failed event, not an empty log:** When `_bundle(game_path)` finds `bride.exe` (or finds no `.exe` / no `IDI_ARC` / `recover_key` raises), `ImportFailed` carries both the preceding step events (e.g. which `.exe` was opened) AND the terminal `kind="failed"` event.
2. **Per-script CP932 / `ParseError` failure includes the archive/script context:** When decoding or parsing one `.ks` fails after reading archives, `ImportFailed` carries the exe, archive count, and the failing script's `kind="failed"` event.
3. **Skipped message-less `.ks` scripts are logged without spamming one line per script:** Summarize skipped empty scripts in one `kind="info"` or `kind="guard"` event (`skipped N message-less scripts`), rather than emitting hundreds of lines.
4. **Re-clicking `Import raw scripts` clears stale events before the new attempt:** Starting a new `run()` in `ImportPanel` clears previous `events` immediately while busy so an earlier failure/success log never lingers under a new result.
5. **Switching `ActivityLog` views (`Decisions` / `Errors` / `Verbose`) works:** `HibikiAdapter` sets `decision=True` on key/slot/summary milestones and `kind="failed"` on errors so all three `ActivityLog` tabs filter meaningfully.

---

### Task 1: Backend import events on `ImportResult` / `ImportFailed`, `HibikiAdapter`, and `/import` route

**Files:**
- Modify: `backend/app/engines/base.py`
- Modify: `backend/app/engines/hibiki/adapter.py`
- Modify: `backend/app/api/projects.py`
- Modify: `backend/tests/engines/hibiki/test_adapter.py`
- Modify: `backend/tests/api/test_projects_api.py`

**Interfaces:**
- `ImportResult` (`backend/app/engines/base.py`): add `events: list[dict] = field(default_factory=list)`
- `ImportFailed` (`backend/app/engines/base.py`): `def __init__(self, relative_path: str, line_no: int, reason: str, events: list[dict] | None = None)` storing `self.events: list[dict] = list(events or ())`
- `import_error_body(e)` (`backend/app/api/projects.py`): for `ImportFailed`, include `"events": e.events` in the returned 422 dict only when `e.events` is truthy.
- `_import(...)` (`backend/app/api/projects.py`): include `"events": result.events` in the returned 200 dict only when `result.events` is truthy.

- [x] **Step 1: Write failing tests in `backend/tests/engines/hibiki/test_adapter.py` and `backend/tests/api/test_projects_api.py`**
  - In `test_adapter.py`:
    - `test_import_records_structured_events_on_success`: asserts `result.events` is non-empty, every item has keys `{"id", "created_at", "stage", "kind", "decision", "message", "line_ids", "data"}` with `stage == "import"`, includes `.exe` / key length / archive count / patch slot / imported summary, and has `decision=True` milestones.
    - `test_import_records_failed_event_on_exe_or_script_error`: covers both missing/corrupt `IDI_ARC` and non-CP932 `.ks` payload; catches `ImportFailed` and asserts `e.events` ends with `kind == "failed"` naming the failure reason (and after a valid exe/archive read, precedes it with the `info` steps).
    - `test_import_summarizes_skipped_empty_scripts_in_events`: confirms comment-only `.ks` scripts produce one summary event instead of per-script spam.
  - In `test_projects_api.py`:
    - `test_hibiki_import_returns_events_on_200_and_422_while_kirikiri_omits_them`: tests a hibiki project's `POST /api/projects/{slug}/import` returns `events` on 200 and on 422 (`ImportFailed` when `.ks` is corrupt), while verifying an ordinary Kirikiri import still omits `"events"`.
- [x] **Step 2: Run pytest and verify RED**
  - Run: `cd backend && .venv/Scripts/python.exe -m pytest tests/engines/hibiki/test_adapter.py tests/api/test_projects_api.py -q --basetemp=../.pytest-basetemp -k "events"`
  - Expected: FAIL (`AttributeError` / missing `events`).
- [x] **Step 3: Implement backend changes**
  - Update `ImportResult` and `ImportFailed` in `backend/app/engines/base.py`.
  - Add a tiny `_EventLog` helper in `backend/app/engines/hibiki/adapter.py` emitting `EventOut`-shaped dicts and use it across `_bundle`, `read_archive_scripts`, script parsing loop, `_choose_slot`, and failure `ImportFailed(..., events=log.events)` raises (wrapping `HibikiFormatError` / `ParseError` / `UnicodeDecodeError` / `no .ks scripts found` / missing `IDI_ARC`).
  - Update `import_error_body` and `_import` in `backend/app/api/projects.py` to attach `"events"` when non-empty.
- [x] **Step 4: Run tests to verify GREEN**
  - Run: `cd backend && .venv/Scripts/python.exe -m pytest tests/engines/hibiki/ tests/api/test_projects_api.py tests/test_patching.py -q --basetemp=../.pytest-basetemp`
  - Expected: all pass (remove `../.pytest-basetemp`).
- [x] **Step 5: Commit**
  - `git add backend/app/engines/base.py backend/app/engines/hibiki/adapter.py backend/app/api/projects.py backend/tests/engines/hibiki/test_adapter.py backend/tests/api/test_projects_api.py`
  - `git commit -m "feat: emit import step events for hibiki"`

---

### Task 2: Render `ActivityLog` in `ImportPanel` on success and error

**Files:**
- Modify: `frontend/src/types.ts`
- Modify: `frontend/src/components/projects/ImportPanel.tsx`
- Modify: `frontend/src/components/projects/ImportPanel.test.tsx`

**Interfaces:**
- Consumes: `events?: EventOut[]` on `ImportSummary` (`frontend/src/types.ts`) and `err.body?.events` on `ApiError` (`frontend/src/services/api.ts`), plus `<ActivityLog events={events} view={view} onViewChange={setView} slug={slug} />` (`frontend/src/components/run/ActivityLog.tsx`).

- [x] **Step 1: Write failing tests in `frontend/src/components/projects/ImportPanel.test.tsx`**
  - `test_shows_live_log_when_import_returns_events`: mocks `importProject` resolving with `events: [ev(...)]`, asserts `Live log` heading (`ActivityLog`) and event message are rendered alongside `ImportResult`.
  - `test_shows_live_log_when_failed_import_returns_events`: mocks `importProject` rejecting with `ApiError(422, { detail: 'parse_error', file: 'a.ks', line: 2, reason: 'bad', events: [ev({ kind: 'info', ... }), ev({ kind: 'failed', ... })] })`, asserts both the alert and `Live log` with its error/info events are rendered, and switching `Errors` / `Decisions` filters works.
  - `test_restarting_import_clears_previous_events_while_busy`: rejects with `events` once, clicks `Import raw scripts` with a pending promise, asserts `Live log` is hidden while busy, then resolves without `events` and asserts `Live log` stays hidden.
- [x] **Step 2: Run vitest and verify RED**
  - Run: `cd frontend && npx vitest run src/components/projects/ImportPanel.test.tsx`
  - Expected: FAIL (`Live log` not found).
- [x] **Step 3: Implement frontend changes**
  - Add `events?: EventOut[]` to `ImportSummary` in `frontend/src/types.ts`.
  - Update `ImportPanel.tsx`: track `events: EventOut[]` and `view: LogView` (default `'verbose'`); clear `events` at the start of `run()`; set `events` from `summary.events ?? []` on success and `(err.body as { events?: EventOut[] } | null)?.events ?? []` on `ApiError`; render `<div className="flex h-96 border border-rule"><ActivityLog events={events} view={view} onViewChange={setView} slug={slug} /></div>` when `events.length > 0`.
- [x] **Step 4: Run frontend checks to verify GREEN**
  - Run: `cd frontend && npx vitest run src/components/projects/ImportPanel.test.tsx src/components/projects/NewProjectFlow.test.tsx && npm run build && npm run lint`
  - Expected: all tests pass, build passes, zero new lint warnings.
- [x] **Step 5: Commit**
  - `git add frontend/src/types.ts frontend/src/components/projects/ImportPanel.tsx frontend/src/components/projects/ImportPanel.test.tsx`
  - `git commit -m "feat: show ActivityLog in ImportPanel when import returns events"`
