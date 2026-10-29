# X2: Extract with Cxdec_Tools button Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A third way in Get the scripts runs the bundled Cxdec_Tools as an app job (no agent): copy exe and `data*.xp3`, `recover xp3hnp`, take the scripts, clean up, import.

**Architecture:** New backend module `app/cxdec_extract.py` (start, run) beside `extracting.py`, reusing X1's checks (made public) and the agent run's job bookkeeping and import. One new route `POST /extract/cxdec`; `GET /extract` gains `method`. Frontend: `AgentExtract` becomes a shared `ExtractJob` used for both ways; `GetScriptsPanel` owns the lock.

**Tech Stack:** Python 3.12 (FastAPI, SQLAlchemy, subprocess), pytest; React, TypeScript, vitest.

**Spec:** `docs/superpowers/specs/2026-10-29-cxdec-extract-button-design.md`

## Global Constraints

- Command: `[tool_path(settings, "Cxdec_Tools/cxdec-tools.exe"), "recover", "xp3hnp", str(work / "in"), str(work / "out")]`, argument list, no shell, `**procs.NEW_GROUP`, inside `procs.tracked(proc)`.
- Work folder: `ctx.dir / "cxdec-work"` with `in/` and `out/`. Job: `stage="extract"`, `options={"extract": True, "method": "cxdec"}`.
- Archives: names whose lower-case form starts with `data` and ends with `.xp3`, sorted by the adapter's archive order.
- Constants in `cxdec_extract.py`: `POLL_S = 1.0`, `CXDEC_TIMEOUT_S = 600`, `COPY_CHUNK = 64 * 1024 * 1024`, `OUTPUT_CAP = 300`, `TAIL_LINES = 10`, `SPACE_FACTOR = 2.2`, `REMOVE_TRIES = 3`.
- `dump/` is never cleared. A stopped run imports nothing. Cleanup of `cxdec-work` runs after every run.
- UI rules (AGENTS.md): no all-caps, no emoji, IBM Plex Sans, existing tokens and button classes.
- Tests first; every subagent on sonnet. Do not commit the unrelated `.gitignore` change.

## Review Focus

- Stop pressed during the 700 MB copy: the copy stops within one chunk, nothing imported, `cxdec-work` removed (Task 3 test `test_stop_during_the_copy`).
- The tool killed on Stop still holds `cxdec-work` on Windows: removal retries, then warns, never fails the job (Task 4 test `test_removal_retries_then_warns`).
- A page opened while a cxdec job runs: the agent section must not show it as "The agent is working" (Task 5 test `follows a running cxdec job in its own section`).
- Two archives with the same script name: the later one in load order wins (Task 4 test `test_later_archive_wins`).
- An old extract job with no `method`: still shown in the agent section (Task 2 test `test_get_extract_reports_the_method`, Task 5 test `an extract with no method is the agent's`).

---

### Task 1: Public helpers for reuse

**Files:**
- Modify: `backend/app/extract_checks.py`, `backend/app/engines/kirikiri/adapter.py`, `backend/app/dumping.py:41`
- Test: `backend/tests/test_extract_checks.py`, `backend/tests/test_dumping.py` (or wherever the dump refusal is tested)

**Interfaces:**
- Produces:
  - `extract_checks.scan_unnamed(output: Path) -> tuple[int, bool]` (today's `_scan`), `extract_checks.size_mb(folder: Path) -> int` (today's `_size`)
  - `extract_checks.remove_leftover(parent: Path, name: str) -> tuple[str, str, dict] | None`: one iteration of today's removal loop (None when nothing is there); `after_run_events` calls it in its loop.
  - `adapter.archive_order(path: Path) -> tuple` (today's `_archive_order`; keep `_archive_order` as an alias only if other code imports it).

- [ ] **Step 1:** Add tests that call the public names directly: `scan_unnamed` on a folder with one `PSB\0` suffix-less file returns `(1, False)`; `remove_leftover(tmp_path, "x")` returns None when `x` is absent and `("info", "The app removed x (0 MB)", {"removed": "x"})` for an empty folder. Change the dump refusal test to expect `"an extract is running; stop it or let it finish first"`.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/test_extract_checks.py -q` and the dump test. Expected: FAIL (names missing, old text).
- [ ] **Step 3:** Rename and extract; X1's messages and order stay byte for byte. Change the `DumpRefused` text.
- [ ] **Step 4:** Run the full backend suite. Expected: PASS (X1 tests unchanged).
- [ ] **Step 5:** Commit: `refactor: share the extract checks and archive order`.

---

### Task 2: Start route, refusals, `GET /extract` method

**Files:**
- Create: `backend/app/cxdec_extract.py`, `backend/tests/test_cxdec_extract.py`, `backend/tests/fake_cxdec.py`
- Modify: `backend/app/api/extract.py`, `backend/app/queries.py`

**Interfaces:**
- Consumes: `extracting._project_lock`-style start pattern (`start_extract`), `tools.tool_path`, `check_inputs`.
- Produces:
  - `cxdec_extract.start_cxdec(ctx: ProjectContext, settings: Settings) -> int` (queues the job, starts `run_cxdec` in a daemon thread).
  - `cxdec_extract.run_cxdec(ctx, settings, job_id: int) -> None` (Task 3 fills it; here a stub that finishes the job `done`).
  - `cxdec_extract.data_archives(game_path: Path) -> list[Path]`.
  - `cxdec_extract.tool_command(settings: Settings, work: Path) -> list[str]`: the patchable command builder; tests replace it with `[sys.executable, str(Path(__file__).parent / "fake_cxdec.py"), "recover", "xp3hnp", in, out]`.
  - `queries.active_extract(db) -> tuple[int | None, str | None]`: `(job_id, method)`, method `"agent"` when the job's options have no `method`.
  - Route `POST /api/projects/{slug}/extract/cxdec` → 201 `{"job_id": n}`; `GET /extract` → `{"job_id", "method"}`.
- `fake_cxdec.py`: reads env `FAKE_CXDEC_PLAN` (a JSON path) describing files to write under `out/<archive name>/...` (with bytes), lines to print, a sleep and an exit code; prints `final summary game=Cxdec HxCrypt ... restored_files=N unrestored_files=M` unless told not to. Later tasks reuse it.

- [ ] **Step 1: Write the failing tests**:
  - `test_start_refuses_while_a_job_is_active` (409 `a run is already active`), `test_start_refuses_while_a_dump_is_running` (409), `test_start_needs_the_game_exe` (409 `set the game exe first`), `test_start_needs_a_data_archive` (409 `no data*.xp3 in the game folder`), `test_start_needs_free_space` (monkeypatch `shutil.disk_usage` in the module to report less than 2.2 × the archive bytes → 409 whose detail names both numbers in MB), `test_start_without_the_tool_is_424` (a `tool_dir` with no `Cxdec_Tools/cxdec-tools.exe`).
  - `test_start_creates_the_job_and_its_thread` (options `{"extract": True, "method": "cxdec"}`, stage `extract`, thread started; monkeypatch `threading.Thread` as `test_start_extract_creates_the_job_and_its_thread` does).
  - `test_data_archives_match_case_insensitively_in_load_order` (`DATA.XP3`, `data2.xp3`, `bgimage.xp3`, `patch.xp3` → only the two data ones, in `archive_order`).
  - `test_get_extract_reports_the_method` (agent job → `"agent"`, cxdec job → `"cxdec"`, a job whose options lack `method` → `"agent"`, none → `{"job_id": None, "method": None}`).
  - The route test goes through the API client like the existing extract route tests, including a LAN session with the host-actions switch off → 403.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/test_cxdec_extract.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement. 409s as `HTTPException` (not `ValueError`); `check_inputs(game_path, None, project.game_exe)` after the "set the game exe first" check; the space check sums the archives' sizes.
- [ ] **Step 4:** Run the backend suite. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: start an Extract with Cxdec_Tools job`.

---

### Task 3: The run: copy and the tool

**Files:**
- Modify: `backend/app/cxdec_extract.py`
- Test: `backend/tests/test_cxdec_extract.py`

**Interfaces:**
- Consumes: Task 2's `tool_command`, `data_archives`; `extracting._fails_job_on_error`, `_finish_job`, `_locked_job`, `_log`; `procs.tracked`, `procs.kill_tree`, `procs.NEW_GROUP`.
- Produces: `_copy_inputs(ctx, job_id, game_exe: Path, archives: list[Path], into: Path) -> bool` (False when stopped), `_run_tool(ctx, job_id, command: list[str]) -> tuple[str | None, list[str], dict | None]` (outcome `None`/`"cancelled"`/`"failed"`, the last `TAIL_LINES` lines, the parsed summary `{"restored": N, "unrestored": M}` or None).

- [ ] **Step 1: Write the failing tests** (fake tool via `tool_command` monkeypatch):
  - `test_copy_logs_what_it_copied` — event `"Copied game.exe and data.xp3 (… MB) into the work folder; other archives are not read"`.
  - `test_stop_during_the_copy` — monkeypatch `COPY_CHUNK` small and set the job `cancelled` after the first chunk (patch the status read) → job `cancelled`, the tool never started, no import.
  - `test_a_full_disk_ends_the_run_with_its_reason` — the copy raises `OSError(28, "No space left on device")` → `done_with_errors`, a `failed` event containing "No space left on device", not "Internal error".
  - `test_tool_output_is_logged_without_colour_codes` — the fake prints `"\x1b[32m INFO\x1b[0m stage done"` and `"a\rb"` → `output` events `" INFO stage done"`-equivalent text with no `\x1b`, and `a`, `b` as two events.
  - `test_output_is_capped` — `OUTPUT_CAP` patched to 3, the fake prints 6 lines with one containing `warn` after the cap → 3 lines, the `warn` line, and `"2 more lines not shown"`.
  - `test_summary_becomes_an_info_event` — `"Cxdec_Tools named 1219 of 2561 entries"`.
  - `test_deadline_kills_the_tool` — `CXDEC_TIMEOUT_S` patched to 1, the fake sleeps 30 s → job `failed`, a `failed` event starting `"Cxdec_Tools timed out after"` (the message is `f"Cxdec_Tools timed out after {CXDEC_TIMEOUT_S // 60} minutes"`, which reads "10 minutes" for the real constant), the process killed (use the existing `kills` fixture pattern).
  - `test_stop_kills_the_tool` — status set `cancelled` while the fake sleeps → `kill_tree` called, job `cancelled`.
  - `test_a_failed_tool_quotes_its_last_lines` — exit 1 after 12 lines → `done_with_errors`, a `failed` event whose message ends `"Try Let an agent extract or Dump by playing."` and whose `data["detail"]` holds the last 10 lines.
  - `test_nothing_restored_is_a_failure` — summary `restored_files=0` → `done_with_errors`, same failure event.
- [ ] **Step 2:** Run the new tests. Expected: FAIL.
- [ ] **Step 3:** Implement `run_cxdec` up to the tool's end: remove a leftover `cxdec-work` first (Task 4's cleanup helper may be written here and finished there), copy in `COPY_CHUNK` pieces with a status check between chunks, then `Popen(command, stdout=PIPE, stderr=STDOUT, text=True, encoding="utf-8", errors="replace", **procs.NEW_GROUP)` under `procs.tracked`, a reader thread splitting on `\r`/`\n` and stripping `\x1b\[[0-9;]*m`, the poll loop every `POLL_S` checking status and the deadline. The summary regex: `restored_files=(\d+) unrestored_files=(\d+)`.
- [ ] **Step 4:** Run the backend suite. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: run Cxdec_Tools as an app job with Stop and a deadline`.

---

### Task 4: Take the scripts, clean up, import

**Files:**
- Modify: `backend/app/cxdec_extract.py`
- Test: `backend/tests/test_cxdec_extract.py`

**Interfaces:**
- Consumes: `extract_checks.scan_unnamed`, `remove_leftover`, `size_mb`; `extracting._import_dump`; `dumping.dump_dir`, `count_scripts`.
- Produces: `_take_scripts(out: Path, archives: list[Path], dump: Path) -> tuple[int, str, int]` (scripts taken, the kind taken `".scn"`/`".ks"`, scripts left out); `_cleanup(ctx, job_id) -> None`.

- [ ] **Step 1: Write the failing tests:**
  - `test_happy_path_takes_scn_and_imports` — fake writes `out/data.xp3/scn/a.ks.scn`, `out/data.xp3/scn/b.ks.scn`, `out/data.xp3/main/custom.ks` (real `.scn` bytes from `tests.fakes.fake_scn`; use the `vntextpatch` fixture as `test_run_extract_success` does) → events `"2 .scn taken; 1 .ks left out (a game with .scn keeps its story there)"`, the import line, job `done`, `dump/` holds the two `.scn` and not `custom.ks`, `extracted_dir` is `dump/`.
  - `test_ks_only_takes_ks` → `"N .ks taken"`.
  - `test_later_archive_wins` — `out/data.xp3/scn/a.ks.scn` and `out/data2.xp3/scn/a.ks.scn` with different bytes, `data2.xp3` later in load order → `dump/a.ks.scn` has `data2`'s bytes; the out folder matched case-insensitively (`out/DATA2.XP3/...` also works).
  - `test_dump_keeps_earlier_scripts` — `dump/old.ks.scn` exists before → still there, and the log says `"1 script was already in dump\\"` (wording builder's choice; assert the count).
  - `test_no_scripts_is_a_failure` — out holds only `.png` → `done_with_errors`, failure event as in Task 3, no import.
  - `test_unnamed_scenes_warn` — a suffix-less `PSB\0` file in out → X1's guard message with `cxdec-out` replaced by `cxdec-work` (the message names the folder that was scanned).
  - `test_cleanup_after_every_run` — after done, failed, cancelled: `cxdec-work` gone and `"The app removed cxdec-work (… MB)"` logged.
  - `test_a_link_in_the_work_folder_is_not_followed` — `cxdec-work/in` replaced by a symlink to an outside folder before cleanup → outside files intact.
  - `test_removal_retries_then_warns` — `remove_leftover` patched to leave the folder → called `REMOVE_TRIES` times, the "could not remove" guard event, job outcome unchanged.
  - `test_leftover_work_folder_is_removed_first`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement: walk `out/` per archive folder in load order (match `name.lower()`), collect `.scn` (else `.ks`), copy flat by basename (later wins), count what was left out and what was already in `dump/`; scan; cleanup with retries (`time.sleep(1)` between tries, patchable); then `_import_dump` unless stopped or failed. Cleanup runs in a `finally` so a failed or stopped run cleans up too.
- [ ] **Step 4:** Run the backend suite. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: take the scripts, clean up and import after Cxdec_Tools`.

---

### Task 5: The screen

**Files:**
- Modify: `frontend/src/services/api.ts`, `frontend/src/components/projects/GetScriptsPanel.tsx`, `frontend/src/types.ts` (if the extract types live there)
- Test: `frontend/src/components/projects/GetScriptsPanel.test.tsx` (and update `ImportPanel.test.tsx`, `SettingsPage.test.tsx` mocks of `getExtract` to the new shape where they break)

**Interfaces:**
- Consumes: `GET /extract` → `{job_id: number | null, method: 'agent' | 'cxdec' | null}`; `POST /extract/cxdec` → `{job_id}`.
- Produces: `startCxdecExtract(slug)` in `api.ts`; `getExtract` typed with `method`; an `ExtractJob` component with props `{ method, slug, title, intro, buttonLabel, workingText, failureText, showNotes, start, onImported, locked, onBusyChange, followJobId }`.

- [ ] **Step 1: Write the failing tests** (in the style of the existing agent tests in `GetScriptsPanel.test.tsx`):
  - `shows Extract with Cxdec_Tools and starts it` — the intro text from the spec, the button, a click calls `startCxdecExtract`, the live log appears.
  - `locks the other two ways while the cxdec job runs` and `is locked while the agent or a dump runs`.
  - `follows a running cxdec job in its own section` — `getExtract` → `{job_id: 7, method: 'cxdec'}` on load: the cxdec section shows the log and Stop, the agent section does not say "The agent is working", its button is disabled.
  - `an extract with no method is the agent's` — `{job_id: 7}` → the agent section follows it.
  - `the cxdec outcome has no agent notes` — a failed cxdec job shows "Cxdec_Tools could not extract the scripts." and no "The agent's notes".
  - `calls onImported when the cxdec job ends done`.
  - On a LAN session with host actions off, the cxdec button is disabled with the agent button's note.
- [ ] **Step 2:** Run `cd frontend && npx vitest run src/components/projects`. Expected: FAIL.
- [ ] **Step 3:** Implement: turn `AgentExtract` into `ExtractJob` (behaviour of the agent section unchanged; its existing tests keep passing), lift the `getExtract` call into `GetScriptsPanel`, compute the lock from the followed job, the dump state and each section's busy flag. Section texts: title "Extract with Cxdec_Tools", intro "Unpacks the scripts from the game's archives with the bundled Cxdec_Tools, without playing the game. Works for games protected the way D.C.5 is.", working text "Cxdec_Tools is working. Stop ends it without importing anything.".
- [ ] **Step 4:** Run `cd frontend && npm test && npm run build && npm run lint`. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: Extract with Cxdec_Tools in Get the scripts`.

---

### After the tasks

- Full suites: backend `cd backend && .venv/bin/python -m pytest -q` (baseline 2,047 passed, 2 skipped), frontend `npm test`, `npm run build`, `npm run lint`, `npm run e2e`.
- Final whole-branch review (sonnet).
- Field check on dc5fl in both themes (spec "Done when"): needs the owner's pull and restart.
