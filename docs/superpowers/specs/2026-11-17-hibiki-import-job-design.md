# Hibiki Live Import Job (SSE Stream)

**Date:** 2026-11-17
**Status:** draft (supersedes synchronous `events` display in `2026-11-17-hibiki-import-log-design.md` for Hibiki UI)

## Intent and why

When importing a real Hibiki game (hundreds of `.ks` scripts and tens of thousands of lines), reading archives, parsing scripts, and committing lines to SQLite takes several seconds. Returning `events` only at the end of synchronous `POST /api/projects/{slug}/import` leaves the UI blank until completion.

Every other archive-reading engine (`bgi`, `yuris`, `artemis`, `siglus`, `advhd`) runs its import as a background `Job` writing `JobEvent` rows, streamed live to `<ActivityLog />` via `openJobStream` (`GET /jobs/{id}/stream`) inside `GetScriptsPanel`, with **Stop** support and reload recovery (`GET /extract`). Moving Hibiki onto that same job path streamlines both the backend and UI.

## Design

### Backend
- **New `backend/app/hibiki_extract.py` (`start_hibiki_extract`, `run_hibiki_extract`):**
  - Follows the `bgi_extract.py` lifecycle: `start_hibiki_extract` acquires `_project_lock`, rejects if another run or active extract is open (`409`), checks `game_path` via `check_inputs`, creates `Job(stage="extract", runner={"name": "cxdec"}, scope={}, options={"extract": True, "method": "cxdec"}, log=[])`, and spawns `run_hibiki_extract` in a daemon thread.
  - `run_hibiki_extract` transitions the job to `"running"`, invokes `run_import(ctx, settings, None, except_job_id=job_id, on_event=..., cancelled=...)`, and finishes the job as `"done"`, `"failed"`, or `"cancelled"`.
- **Route `POST /api/projects/{slug}/extract/cxdec` (`backend/app/api/extract.py`):**
  - Routes `engine == "hibiki"` to `_host_action(hibiki_extract.start_hibiki_extract, ctx, request)` (no host-action gate, matching `bgi`/`yuris`/`artemis`/`siglus`/`advhd`).
  - `POST /extract` (agent extract) and `POST /dump/start` (dump by playing) continue refusing Hibiki via `nothing_to_extract()`.
- **Streaming & cancellation in `HibikiAdapter.import_scripts` (`backend/app/engines/hibiki/adapter.py`) & `app/api/projects.py`:**
  - `HibikiAdapter.import_scripts` accepts optional keyword-only `on_event: Callable[[dict], None] | None = None` and `cancelled: Callable[[], bool] | None = None`.
  - `_EventLog.add` calls `on_event(event)` immediately if provided; `hibiki_extract.py` commits each event as a `JobEvent` via `record(..., decision=event["decision"])` (adding optional `decision: bool | None = None` to `app/translation/events.py:record`).
  - Inside the `.ks` parsing loop, emit a progress `info` event every 50 scripts (`parsed N/M scripts...`) when `on_event` is set, and check `cancelled()` (raising internal `ImportCancelled`, cleaning up `source.new/`, and ending the job as `"cancelled"` without touching `source/` or the DB).
  - Right before `_apply` in `_import`, emit an `info` event (`saving N script(s), M line(s) to the project`) when `on_event` is set.
  - After `run_import` returns `summary`, `hibiki_extract.py` records the final `"Imported: {new} new, {kept} kept, {moved} moved, {orphaned} orphaned lines"` `info` event with `data=summary` (matching `_import_dump` so `GetScriptsPanel.tsx`'s `importedBy(events)` reads `summary` cleanly).
  - Synchronous `POST /api/projects/{slug}/import` stays intact for direct API callers/tests.

### Frontend
- **`extractsByJob('hibiki') === true` (`frontend/src/context.ts`):**
  - `NewProjectFlow` uses `GetScriptsPanel` with `autoStart` on Step 2.
  - `Settings > Game` (`GamePage.tsx`) hides `ReimportSection` and shows `GetScriptsSection` (`GetScriptsPanel`) instead, with `extracted_dir` help text noting it is unused for Hibiki.
  - `PatchPage.tsx` keeps linking stale-export errors to `#get-scripts` with Hibiki-appropriate wording (`import again first` / `Import again`).
- **`GetScriptsPanel.tsx` (`JobWays`):**
  - Add optional `buttonLabel`, `workingText`, and `failureText` props to `JobWays` (keeping existing defaults for `bgi`/`yuris`/`artemis`/`siglus`/`advhd`).
  - Add `engine === 'hibiki'` branch rendering `JobWays` with button `"Import raw scripts"`, working text `"Reading and importing the scripts. Stop ends it without importing anything."`, failure text `"No story script could be imported."`, and intro `"Reads the game's executable and .dat archives directly and imports each .ks script, without running or changing the game."`.

## Non-goals
- Changing synchronous `POST /api/projects/{slug}/import` or Kirikiri's `ImportPanel` flow.
- Adding agent extraction or `version.dll` dump support for Hibiki.
