# Hibiki Live Import Job Implementation Plan

**Status: done.** Implemented 2026-11-17 (`70317615` the streaming hooks, `29feac5b` the background
job and route, `6c99f56f` the UI routing); every step below was checked against the code and tests on 2026-12-05.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run Hibiki script import as a background `Job` behind `POST /api/projects/{slug}/extract/cxdec` and `GetScriptsPanel`, streaming `JobEvent` rows live over SSE (`openJobStream`) with Stop and reload persistence just like BGI, Yu-ris, Artemis, Siglus, and AdvHD.

**Architecture:** `HibikiAdapter.import_scripts` accepts optional `on_event` and `cancelled` callbacks so each step emits immediately and Stop aborts mid-parse cleanly. `hibiki_extract.py` runs `run_import` inside a background `Job(stage="extract", options={"extract": True, "method": "cxdec"})` that commits each callback event as a `JobEvent` and finishes with an `"Imported: ..."` summary event (`data` holding `ImportSummary`). Setting `extractsByJob('hibiki') === true` routes both `NewProjectFlow` and `Settings > Game` through `GetScriptsPanel` (`JobWays`), while keeping `POST /api/projects/{slug}/import` working synchronously for direct callers.

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy, React/TypeScript, `pytest`, `vitest`.

**Spec:** `docs/superpowers/specs/2026-11-17-hibiki-import-job-design.md`

## Global Constraints

- `POST /api/projects/{slug}/extract/cxdec` starts `hibiki_extract.start_hibiki_extract` for `engine == "hibiki"` with no host-action gate; `POST /extract` and `POST /dump/start` continue returning `409` with `NOTHING_TO_EXTRACT`.
- `record()` in `backend/app/translation/events.py` preserves existing `kind in DECISION_KINDS` behavior whenever `decision` is omitted (`None`), and uses the explicit boolean when passed.
- Synchronous `POST /api/projects/{slug}/import` keeps working identically (including returning `events` on 200 and 422 `ImportFailed`, and omitting `"events"` when empty).
- `extractsByJob(engine)` returns `true` for `'hibiki'`; `JobWays` defaults for `bgi`, `yuris`, `artemis`, `siglus`, and `advhd` remain unchanged (`Extract with bundled tools`).
- Every new rule/branch has a passing and failing test (TDD: RED → GREEN → refactor).

## Review Focus

1. **Stop during script parsing leaves DB and `source/` untouched:** When `Job.status` flips to `"cancelled"` mid-loop in `HibikiAdapter.import_scripts`, `source.new/` is deleted, `source/` and `Line` rows are unchanged, no `"failed"` event is emitted, and `Job.status` finishes `"cancelled"`.
2. **Errors inside the background job show in `Live log` and `Outcome` without duplicating the `failed` event:** When `HibikiAdapter.import_scripts` raises `ImportFailed` (bad `.exe`, corrupt `.dat`, bad CP932/parse), `on_event` has already written the terminal `kind="failed"` event, so `run_hibiki_extract` finishes `"failed"` without appending a second `"failed"` event.
3. **Final `"Imported: ..."` event satisfies `importedBy(events)` in `GetScriptsPanel`:** The final job event sets `data` with numeric `kept`, `moved`, `new`, `orphaned`, `needs_unencrypted_dll`, and `unreadable`, unlocking `ImportResult` and `Step 3: Open the project`.
4. **Periodic progress emits cleanly without flooding small games:** When `on_event` is supplied, parsing progress (`parsed N/M scripts...`) emits every 50 scripts (not for <50 scripts, and not on synchronous `/import` where `on_event` is `None`).
5. **`GamePage` and `PatchPage` copy match Hibiki:** `Settings > Game` hides `Re-import`, explains `extracted_dir` is unused for Hibiki, and `PatchPage` stale-export link directs Hibiki to `#get-scripts` with `"Import again"` rather than `"Extract again"`.

---

### Task 1: Streaming `on_event` / `cancelled` hooks in `HibikiAdapter`, `events.py`, and `projects.py`

**Files:**
- Modify: `backend/app/translation/events.py`
- Modify: `backend/app/engines/hibiki/adapter.py`
- Modify: `backend/app/api/projects.py`
- Modify: `backend/tests/engines/hibiki/test_adapter.py`

**Interfaces:**
- `record(db, job_id, stage, kind, message, *, line_ids=(), data=None, chunk_index=None, decision: bool | None = None) -> JobEvent` (`backend/app/translation/events.py`)
- `ImportCancelled(Exception)` (`backend/app/engines/hibiki/adapter.py`)
- `HibikiAdapter.import_scripts(..., *, on_event: Callable[[dict], None] | None = None, cancelled: Callable[[], bool] | None = None) -> ImportResult`
- `run_import(ctx, settings, encrypted, *, except_job_id=None, on_event=None, cancelled=None) -> dict` (`backend/app/api/projects.py`)

- [x] **Step 1: Write failing tests in `backend/tests/engines/hibiki/test_adapter.py`**
  - `test_import_streams_events_and_periodic_progress_via_on_event`: creates a game with 55 `.ks` scripts, calls `adapter().import_scripts(..., on_event=seen.append)`, asserts `seen` received events in order (`seen == result.events`), includes a `"parsed 50/55 .ks script(s)"` progress event, and asserts a 5-script import without `on_event` emits no `"parsed "` progress event.
  - `test_import_aborts_cleanly_when_cancelled_raises_import_cancelled`: passes `cancelled` returning `True` after 2 scripts, expects `ImportCancelled`, asserts `source.new/` does not exist, and `seen` contains no `kind == "failed"` event.
  - `test_record_accepts_explicit_decision_override`: calls `app.translation.events.record(..., kind="info", decision=True)` and `record(..., kind="info")` on a job session, asserting `decision is True` vs `False`.

- [x] **Step 2: Run pytest and verify RED**
  - Run: `cd backend && .venv/Scripts/python.exe -m pytest tests/engines/hibiki/test_adapter.py -q --basetemp=../.pytest-basetemp -k "on_event or import_cancelled or explicit_decision"`
  - Expected: FAIL (`ImportError` / unexpected keyword argument `on_event`).

- [x] **Step 3: Implement backend hooks**
  - In `backend/app/translation/events.py`: add `decision: bool | None = None` to `record(...)`, setting `decision=kind in DECISION_KINDS if decision is None else decision`.
  - In `backend/app/engines/hibiki/adapter.py`:
    - Define `class ImportCancelled(Exception): pass` and `PROGRESS_EVERY = 50`.
    - Extend `_EventLog.__init__(self, on_event=None)` so `add(...)` appends the event and calls `self._on_event(event)` when present.
    - Add `*, on_event: Callable[[dict], None] | None = None, cancelled: Callable[[], bool] | None = None` to `HibikiAdapter.import_scripts` (checking `cancelled()` before reading archives, inside the `.ks` parsing loop, and before `_choose_slot`; emitting periodic `info` progress every `PROGRESS_EVERY` scripts when `on_event is not None`).
    - Ensure `except ImportCancelled:` cleans up `stage` (`source.new`) and re-raises without hitting `except ImportFailed:`.
  - In `backend/app/api/projects.py`:
    - Add optional `on_event: Callable[[dict], None] | None = None, cancelled: Callable[[], bool] | None = None` to `run_import` and `_import`.
    - Pass `on_event=on_event, cancelled=cancelled` when calling `adapter.import_scripts` if `isinstance(adapter, HibikiAdapter)` (or check `on_event`/`cancelled` only for `HibikiAdapter`, keeping other adapters' `import_scripts` signatures unchanged).
    - When `on_event` is provided, emit `{"id": 0, "created_at": ..., "stage": "import", "kind": "info", "decision": False, "message": f"saving {len(result.files)} script(s), {sum(len(f.messages) for f in result.files)} line(s) to the project", "line_ids": [], "data": {}}` right before `_apply(...)`.

- [x] **Step 4: Run tests to verify GREEN**
  - Run: `cd backend && .venv/Scripts/python.exe -m pytest tests/engines/hibiki/ tests/api/test_projects_api.py -q --basetemp=../.pytest-basetemp`
  - Expected: all pass (remove `../.pytest-basetemp`).

- [x] **Step 5: Commit**
  - `git add backend/app/translation/events.py backend/app/engines/hibiki/adapter.py backend/app/api/projects.py backend/tests/engines/hibiki/test_adapter.py`
  - `git commit -m "feat: add live event and cancel callbacks to hibiki import"`

---

### Task 2: `hibiki_extract.py` background job and `POST /extract/cxdec` route

**Files:**
- Create: `backend/app/hibiki_extract.py`
- Modify: `backend/app/api/extract.py`
- Create: `backend/tests/api/test_hibiki_extract_job_api.py`
- Modify: `backend/tests/engines/hibiki/test_adapter.py`

**Interfaces:**
- Produces: `start_hibiki_extract(ctx: ProjectContext, settings: Settings) -> int` and `run_hibiki_extract(ctx: ProjectContext, settings: Settings, job_id: int) -> None` (`backend/app/hibiki_extract.py`)
- Consumes: `run_import` (`app/api/projects.py`), `ImportCancelled` (`app/engines/hibiki/adapter.py`), `ImportFailed` (`app/engines/base.py`), `record` (`app/translation/events.py`), `_finish_job` / `_locked_job` / `_fails_job_on_error` (`app/translation/pipeline.py`), `active_extract_job_id` (`app/queries.py`).

- [x] **Step 1: Write failing tests**
  - In `backend/tests/api/test_hibiki_extract_job_api.py` (mirroring `test_bgi_extract_job_api.py`):
    - `test_a_lan_device_without_host_actions_starts_hibiki_import_job`: `lan_client.post(f"{url}/extract/cxdec")` returns `201`, stores `Job(options={"extract": True, "method": "cxdec"})`, targets `run_hibiki_extract`.
    - `test_get_extract_reports_the_hibiki_job_as_cxdec`: `GET /extract` returns `job_id` and `method == "cxdec"`.
    - `test_start_refuses_while_a_run_is_active`: second `POST /extract/cxdec` returns `409`.
    - `test_run_hibiki_extract_streams_job_events_and_imports_lines`: runs `run_hibiki_extract` inline on a real synthetic Hibiki project, asserts `Job.status == "done"`, `JobEvent` rows include `exe`/`key_method`/`patch slot`/final `"Imported: ..."` event with `data["new"] == 1`, `data["kept"] == 0`, and `Line` rows exist in DB.
    - `test_run_hibiki_extract_logs_single_failed_event_on_import_error`: corrupts `.ks` to non-CP932, runs `run_hibiki_extract`, asserts `Job.status == "failed"` and exactly one `kind == "failed"` `JobEvent` exists (naming the script).
    - `test_run_hibiki_extract_stops_cleanly_when_cancelled`: flips `Job.status` to `"cancelled"` via `on_event` after the first event, runs `run_hibiki_extract`, asserts `Job.status == "cancelled"`, zero `Line` rows written, and no `kind == "failed"` event.
  - In `backend/tests/engines/hibiki/test_adapter.py`:
    - Replace `test_extract_cxdec_refuses_a_hibiki_project` with `test_agent_extract_and_dump_still_refuse_a_hibiki_project` asserting `POST /extract` and `POST /dump/start` still return `409` with `NOTHING_TO_EXTRACT`.

- [x] **Step 2: Run pytest and verify RED**
  - Run: `cd backend && .venv/Scripts/python.exe -m pytest tests/api/test_hibiki_extract_job_api.py tests/engines/hibiki/test_adapter.py -q --basetemp=../.pytest-basetemp`
  - Expected: FAIL (`ModuleNotFoundError: No module named 'app.hibiki_extract'`).

- [x] **Step 3: Implement `hibiki_extract.py` and wire `extract.py`**
  - Create `backend/app/hibiki_extract.py`:
    - `start_hibiki_extract(ctx, settings)`: under `_project_lock(ctx)`, verify no active job (`INTERRUPTED_STATUSES` or `active_extract_job_id`) else `409 "a run is already active"`, call `check_inputs(Path(project.game_path), None, None)`, create `Job(stage="extract", runner={"name": "cxdec"}, scope={}, options={"extract": True, "method": "cxdec"}, log=[])`, commit, start `threading.Thread(target=run_hibiki_extract, args=(ctx, settings, job_id), daemon=True)`, return `job_id`.
    - `run_hibiki_extract(ctx, settings, job_id)`: wrapped in `_fails_job_on_error(ctx, job_id)`; transition `queued -> running` with `started_at`; define `_emit(ev)` committing a `JobEvent` via `record(db, job_id, "extract", ev["kind"], ev["message"], data=ev.get("data"), decision=bool(ev.get("decision")))` and `_is_cancelled()` reading `Job.status == "cancelled"`; run `run_import(ctx, settings, None, except_job_id=job_id, on_event=_emit, cancelled=_is_cancelled)`.
    - On `ImportCancelled`: `outcome = "cancelled"`.
    - On `ImportFailed as e`: if no `failed` event was emitted yet, record one via `_emit`; `outcome = "failed"`.
    - On success (unless cancelled): record `"Imported: {new} new, {kept} kept, {moved} moved, {orphaned} orphaned lines"` `info` event with `decision=True` and `data=summary` (`kept`, `moved`, `new`, `orphaned`, `needs_unencrypted_dll`, `unreadable`) matching `_import_dump`; `outcome = "done"`.
    - Finish job via `_locked_job` + `_finish_job(db, job, "cancelled" if job.status == "cancelled" else outcome)`.
  - In `backend/app/api/extract.py`: add `if engine == 'hibiki': return {'job_id': _host_action(hibiki_extract.start_hibiki_extract, ctx, request)}` in `start_cxdec` before `extraction_refusal(engine)`.

- [x] **Step 4: Run tests to verify GREEN**
  - Run: `cd backend && .venv/Scripts/python.exe -m pytest tests/api/test_hibiki_extract_job_api.py tests/engines/hibiki/ tests/api/test_projects_api.py tests/test_patching.py -q --basetemp=../.pytest-basetemp`
  - Expected: all pass (remove `../.pytest-basetemp`).

- [x] **Step 5: Commit**
  - `git add backend/app/hibiki_extract.py backend/app/api/extract.py backend/tests/api/test_hibiki_extract_job_api.py backend/tests/engines/hibiki/test_adapter.py`
  - `git commit -m "feat: run hibiki import as a streaming extract job"`

---

### Task 3: Route Hibiki UI through `extractsByJob` and `GetScriptsPanel`

**Files:**
- Modify: `frontend/src/context.ts`
- Modify: `frontend/src/context.test.ts`
- Modify: `frontend/src/components/projects/GetScriptsPanel.tsx`
- Modify: `frontend/src/components/projects/GetScriptsPanel.test.tsx`
- Modify: `frontend/src/pages/settings/GamePage.tsx`
- Modify: `frontend/src/pages/settings/engineCopy.test.tsx`
- Modify: `frontend/src/pages/PatchPage.tsx`
- Modify: `frontend/src/pages/PatchPage.test.tsx`

**Interfaces:**
- Consumes: `POST /api/projects/{slug}/extract/cxdec` (`startCxdecExtract`), `GET /api/projects/{slug}/extract` (`getExtract`), `GET /api/projects/{slug}/jobs/{id}/stream` (`openJobStream`).

- [x] **Step 1: Write failing frontend tests**
  - `frontend/src/context.test.ts`: assert `extractsByJob('hibiki')` is `true`.
  - `frontend/src/components/projects/GetScriptsPanel.test.tsx`: add test for `EngineContext` `'hibiki'` rendering `"Import raw scripts"` button, starting `startCxdecExtract`, streaming `JobEvent` lines live into `Live log`, and rendering `ImportResult` + firing `onImported` when `"Imported: ..."` arrives.
  - `frontend/src/pages/settings/engineCopy.test.tsx`: assert `hibiki` renders `"Import raw scripts"` inside `GetScriptsSection` even with `hostActions={false}`, hides `ReimportSection`, and `<GameSection project={{ ...project(), engine: 'hibiki' }} />` shows `'Not used for Hibiki: scripts are read directly from the game folder.'` for `extracted_dir`.
  - `frontend/src/pages/PatchPage.test.tsx`: assert `PatchPage` with `engine="hibiki"` on a `409 stale` build error renders `"Settings changed since import: import again first."` and link `"Import again"` to `/p/s/settings/game#get-scripts`.

- [x] **Step 2: Run vitest and verify RED**
  - Run: `cd frontend && npx vitest run src/context.test.ts src/components/projects/GetScriptsPanel.test.tsx src/pages/settings/engineCopy.test.tsx src/pages/PatchPage.test.tsx`
  - Expected: FAIL (`extractsByJob('hibiki')` returns `false`, button not found).

- [x] **Step 3: Implement frontend changes**
  - `frontend/src/context.ts`: include `|| engine === 'hibiki'` in `extractsByJob`.
  - `frontend/src/components/projects/GetScriptsPanel.tsx`:
    - Add optional `buttonLabel = 'Extract with bundled tools'`, `workingText = 'The bundled tools are working. Stop ends it without importing anything.'`, `failureText = 'No story script could be extracted.'` props to `JobWays`.
    - Add `if (engine === 'hibiki') return <JobWays slug={slug} onImported={onImported} onFailed={onFailed} autoStart={autoStart} intro={HIBIKI_INTRO} buttonLabel="Import raw scripts" workingText="Reading and importing the scripts. Stop ends it without importing anything." failureText="No story script could be imported." />` in `GetScriptsPanel`.
  - `frontend/src/pages/settings/GamePage.tsx`: export `GameSection`, and set `extracted_dir` `help` for `project.engine === 'hibiki'` to `'Not used for Hibiki: scripts are read directly from the game folder.'` (and `extractsByJob(project.engine)` for the other job engines).
  - `frontend/src/pages/PatchPage.tsx`: in `buildError`, when `engine === 'hibiki'`, show `'import again first'` and `'Import again'` linking to `#get-scripts`.

- [x] **Step 4: Run frontend checks to verify GREEN**
  - Run: `cd frontend && npx vitest run src/context.test.ts src/components/projects/GetScriptsPanel.test.tsx src/components/projects/NewProjectFlow.test.tsx src/pages/settings/engineCopy.test.tsx src/pages/PatchPage.test.tsx && npm run build && npm run lint`
  - Expected: all tests pass, build passes, zero new lint warnings.

- [x] **Step 5: Commit**
  - `git add frontend/src/context.ts frontend/src/context.test.ts frontend/src/components/projects/GetScriptsPanel.tsx frontend/src/components/projects/GetScriptsPanel.test.tsx frontend/src/pages/settings/GamePage.tsx frontend/src/pages/settings/engineCopy.test.tsx frontend/src/pages/PatchPage.tsx frontend/src/pages/PatchPage.test.tsx`
  - `git commit -m "feat: stream hibiki import through GetScriptsPanel job flow"`
