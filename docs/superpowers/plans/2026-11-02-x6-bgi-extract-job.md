# X6: BGI extraction as a job Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A BGI project gets its raw scripts through the same job as Kirikiri (Extract with bundled tools, live log, Stop), and its import only reads the extracted folder.

**Architecture:** A new `app/bgi_extract.py` runs the existing `engines/bgi/extract.extract_scripts` under a stop-aware `run` callback built on `cxdec_extract._run_tool`, stages `<entry>.bgi` + `<entry>.bgi.json` pairs, copies them into `dump/` after the last tool call, then ends in `extracting._import_dump` like every Kirikiri method. `BgiAdapter.import_scripts` reads the pairs from `extracted_dir` and runs no subprocess. `POST /extract/cxdec` picks the job by engine; the UI lists only the engine's methods.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React/TypeScript, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-02-bgi-extract-job-design.md` (read it with this plan; every "Decided" and "(My call.)" bullet is a requirement).

## Global Constraints

- Every subprocess gets an argument list, never a shell.
- BGI extraction writes nothing to the game folder; it writes only under the project folder.
- Job statuses: `cancelled` (shown "Stopped"), `done`, `done_with_errors`, `failed`.
- BGI extraction and import need no host: not behind `require_host_action`. Kirikiri's `POST /extract/cxdec` keeps its gate. `start_dump` and `start_extract` keep their `NOTHING_TO_EXTRACT` guard.
- `extract_scripts` stays one VNTextPatch call per script (`extractlocal` is all-or-nothing).
- Time limits: 600 s per tool call (`TOOL_TIMEOUT_S`), no job deadline.
- A re-extraction never loses translations: matching onto existing lines is unchanged. Pairs the new run did not write stay in `dump/`.
- UI copy: no all-caps labels, no emoji. Commit messages `<type>: <description>`; never `git add .` or `git commit -a`; never commit `tools/VNTextPatch/names.xml`.
- Every subagent runs on sonnet. Tests first (RED, GREEN); each new rule or branch gets a passing and a failing test.

## Review Focus

1. **Stop during a tool call, and between calls.** Expected: the tool is killed, no further tool spawns, job `cancelled`, `dump/` and `extracted_dir` as before, work folder removed. Pinned in Task 3.
2. **A script GARbro lists but writes no file for (a name its console decoded differently), or one VNTextPatch cannot read.** Expected: named in a warning and in the import's `unreadable`, never dropped silently; the rest import. Pinned in Task 3.
3. **A `.bgi` in the extracted folder with no JSON, or a malformed one.** Expected: in `unreadable`, import continues. Pinned in Task 1.
4. **A second extraction after lines are translated, with one script gone from the archives.** Expected: the gone script's pair stays in `dump/`, so its lines are not orphaned; translations kept. Pinned in Task 3 and Task 1.
5. **A LAN device with host actions off.** Expected: BGI extraction starts (201), Kirikiri's is refused (403). Pinned in Task 4.

---

### Task 1: BGI import reads the extracted folder

**Files:**
- Modify: `backend/app/engines/base.py` (`class NeedsExtraction(Exception)`).
- Modify: `backend/app/engines/bgi/adapter.py` (`import_scripts` rewritten; `_stage`, the `run` parameter and `self.run` removed; docstring; `_nothing_read` kept).
- Modify: `backend/app/api/projects.py` (`NEEDS_EXTRACTION_MESSAGE`; `import_error_body` maps `NeedsExtraction`).
- Test: `backend/tests/engines/bgi/test_import.py` (rewritten), `backend/tests/api/test_import_unreadable.py`.

**Interfaces:**
- Produces: `NeedsExtraction` (no arguments); `import_error_body(NeedsExtraction())` returns `(409, {"detail": "needs_extraction", "message": NEEDS_EXTRACTION_MESSAGE})` with `NEEDS_EXTRACTION_MESSAGE = "This game's raw scripts have not been extracted yet. Use Extract with bundled tools to get them."`; `BgiAdapter(settings)` (one parameter); `import_scripts` signature unchanged.

`import_scripts`: `extracted_dir` None, missing, or holding no `*.bgi` (top level, case-insensitive suffix) raises `NeedsExtraction`. Each `<entry>.bgi` is paired with `<entry>.bgi.json`; a missing, malformed or non-list JSON puts `entry` in `unreadable`; an empty list is skipped (not imported, not unreadable); the rest stage into `workdir/source.new` as today (`_stage_bytes`, same sidecar name, `ExtractedFile`, `_messages`). `_check_unique_basenames` still runs over the staged names. No files at all after reading raises `ImportFailed("", 0, _nothing_read(unreadable))`. The `source.new` cleanup on any exception and the `unreadable` warning stay. No subprocess is started.

- [ ] **Step 1: Rewrite the tests.** Replace the fake-tool fixtures with `write_pairs(folder, {entry: (bytes, entries | None)})` (writes `<entry>.bgi`, and the JSON when `entries` is not None). Keep each test's name and assertions where the behaviour is unchanged (`test_messages_keep_their_speaker_and_type`, `test_source_raw_is_the_message_verbatim`, `test_the_sidecar_json_is_staged_beside_the_script`, `test_a_reimport_keeps_translations`, `test_import_failure_leaves_source_untouched`, `test_a_real_import_then_export_round_trip_does_not_raise_stale`, `test_an_import_that_reads_nothing_does_not_orphan_existing_lines`). New or changed:
  - `test_a_bgi_with_no_json_is_unreadable_and_the_rest_import`: `result.unreadable == ["broken"]`, files `["scene_a.bgi"]`, no `broken.bgi` in `source.new`.
  - `test_a_malformed_json_is_unreadable` (text `{"a":`).
  - `test_a_pair_with_an_empty_json_is_not_imported_and_not_unreadable`.
  - `test_no_extracted_folder_needs_extraction`, `test_a_folder_with_no_bgi_needs_extraction` (holds an extensionless file and a `.json`; `pytest.raises(NeedsExtraction)`).
  - `test_every_script_unreadable_fails_naming_them` (`ImportFailed`, `match="broken"`).
  - `test_import_runs_no_subprocess`: `monkeypatch` `subprocess.run` and `subprocess.Popen` to raise; the import of two pairs succeeds.
  - `test_names_differing_only_in_case_fail_the_import`: write `scene.bgi` and `SCENE.bgi`; `pytest.skip("case-insensitive filesystem")` if the folder lists fewer than two; else `ImportFailed, match="duplicate script name"`.
  - In `test_import_unreadable.py`: `test_a_bgi_import_with_nothing_extracted_answers_needs_extraction`: a BGI project (as `bgi_game` there) posts `/import`; `r.status_code == 409` and `r.json() == {"detail": "needs_extraction", "message": NEEDS_EXTRACTION_MESSAGE}`.
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/bgi/test_import.py tests/api/test_import_unreadable.py -q`
- [ ] **Step 3: Implement** as above.
- [ ] **Step 4: Run the same command, then `cd backend && .venv/bin/python -m pytest tests/engines tests/api -n auto -q`; expect PASS.** (Until Task 3 a BGI project has no way to extract; this is a branch-only intermediate state.)
- [ ] **Step 5: Commit** `git add backend/app/engines backend/app/api/projects.py backend/tests` then `git commit -m "feat: a BGI import reads the extracted folder, not the archives"`

### Task 2: What the job needs from `extract_scripts` and `_run_tool`

**Files:**
- Modify: `backend/app/engines/bgi/extract.py` (`Script`; `extract_scripts` return type; drop the per-script "Read N messages" log; module docstring says the job passes a stop-aware runner).
- Modify: `backend/app/cxdec_extract.py` (`ToolRun.returncode`; `quiet` on `_run_tool`/`_follow_tool`; the wait in `_follow_tool`).
- Modify: `backend/app/engines/kirikiri/adapter.py` (`_check_unique_basenames` names both files).
- Test: `backend/tests/engines/bgi/test_extract.py`, `backend/tests/test_cxdec_extract.py`, `backend/tests/engines/test_kirikiri_import.py` (only if a message assertion breaks).

**Interfaces:**
- Produces: `@dataclass(frozen=True) class Script: data: bytes; entries: list[dict]` (`entries == []` when VNTextPatch read the script and found no strings); `extract_scripts(...) -> tuple[dict[str, Script], list[str]]` (same parameters; readable scripts by entry name, then the unreadable names).
- Produces: `ToolRun.returncode: int | None = None` (last field, set from `proc.returncode`); `_run_tool(..., quiet: bool = False)`: with `quiet` the output still fills `tail` and `lines` but no `output` event is recorded and no "more lines not shown" event is logged (a timeout or "failed" event is still logged). `_run_tool(..., decode: Callable[[bytes], str] | None = None)`: when given, the reader decodes each raw output line with it instead of today's decoding (default unchanged for Kirikiri). The BGI runner passes `engines.bgi.extract._decode` (UTF-8, else cp932 with `surrogateescape`), so a cp932 entry name from a Japanese Windows console still matches the file GARbro wrote; losing that fallback would report real scenes unread. Test: `test_a_decode_hook_reads_cp932_output` (a python command writing `'シーン'.encode('cp932')` to stdout's buffer, `decode=_decode`: `lines == ['シーン']`).
- Produces: `_check_unique_basenames` raises `ImportFailed(rel, 0, f"duplicate script name: {key} ({first} and {rel})")` (still starting with `duplicate script name: <key>`).

`_follow_tool`: replace the fixed `time.sleep(min(POLL_S, ...))` with `reader.join(timeout=<same bound>)` while the reader is alive, and a 10 ms sleep once the reader has ended but the process has not yet been reaped, so a call that finishes at once returns at once. The job makes about 200 calls; at one second each that was minutes of waiting.

- [ ] **Step 1: Write the failing tests**
  - `test_extract.py`: update existing assertions to `scripts["scene_a"].data == SCENE_A`, `scripts["scene"].data == SCENE_B`; add `test_extract_scripts_returns_each_scripts_entries` (`scripts["scene_a"].entries == json.loads(scene_a.json)`, the `flow` script has `entries == []`), `test_extract_scripts_calls_vntextpatch_once_per_script` (`tools.calls == [["scene_a"], ["scene_b"]]` after one `extract_scripts`, which the old import doubled), `test_extract_scripts_does_not_log_each_readable_script` (no log line starts with `Read `).
  - `test_cxdec_extract.py` (uses the `worker` fixture's `ctx`, `job_id`): `test_a_quiet_call_records_no_output_events` (a python `-c "print('a'); print('b')"` command with `quiet=True`: `ToolRun.lines == ["a", "b"]`, no `output` event); `test_the_return_code_is_reported` (`-c "raise SystemExit(3)"` with `fails=lambda *a: False` gives `outcome is None`, `returncode == 3`); `test_a_call_that_ends_at_once_is_not_held_for_poll_s` (`monkeypatch.setattr(cx, "POLL_S", 30)`, an instant command, `time.monotonic()` delta below 5 s).
  - `test_kirikiri_import.py` or `bgi/test_import.py`: the collision message holds both names (`match=r"scene\.bgi and SCENE\.bgi"` in the BGI skip-if-case-insensitive test from Task 1, extended).
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/bgi/test_extract.py tests/test_cxdec_extract.py -q`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `cd backend && .venv/bin/python -m pytest -n auto -q`; expect PASS** (nine known failures from AGENTS.md aside).
- [ ] **Step 5: Commit** `feat: extract_scripts returns each script's entries; tool calls can run quiet`

### Task 3: The BGI extraction job

**Files:**
- Create: `backend/app/bgi_extract.py`.
- Modify: `backend/app/cxdec_extract.py` (`_cleanup(ctx, job_id, name="cxdec-work")`).
- Modify: `backend/app/extracting.py` (`_import_dump(..., secrets=(), unreadable=())`; neutral "No raw scripts were found.").
- Modify: `backend/app/dumping.py` (`SCRIPT_SUFFIXES = (".ks", ".scn", ".bgi")`; `seed_dump_from` copies a `.bgi`'s `<name>.bgi.json` beside it when present).
- Modify: `backend/app/engines/bgi/adapter.py` (factor `named(unreadable: list[str]) -> str`, the "first five and N more" text of `_nothing_read`).
- Move: the `tools` and `bgi_game` fixtures from `backend/tests/engines/bgi/test_extract.py` into `backend/tests/engines/bgi/conftest.py` (cut and paste; tests unchanged).
- Test: `backend/tests/engines/bgi/test_extract_job.py` (new), `backend/tests/test_dumping.py`, `backend/tests/test_extracting.py` (line 299's message).

**Interfaces:**
- Consumes: Task 2's `Script`, `extract_scripts`, `ToolRun.returncode`, `quiet`; Task 1's `NeedsExtraction` is not used here.
- Produces: `bgi_extract.WORK = "bgi-work"`; `class Stopped(Exception)`; `job_runner(ctx: ProjectContext, job_id: int) -> Run` (the `extract.Run` callback); `start_bgi_extract(ctx, settings) -> int`; `run_bgi_extract(ctx, settings, job_id) -> None`.
- Produces: `_import_dump(..., unreadable: Sequence[str] = ())` merges these names into the summary's `unreadable` (de-duplicated, order kept) before logging `Imported: ...` with the summary as the event data.

`job_runner(ctx, job_id)` returns `run(command, cwd) -> (returncode, lines)`: raises `Stopped` first if the job is `cancelled`; calls `cx._run_tool` (through the module attribute, so tests can wrap it) with `label=Path(command[0]).stem`, `cwd`, `deadline=math.inf`, `timeout_s=TOOL_TIMEOUT_S`, `quiet=True`, `listing=True`, `fails=lambda *a: False`; outcome `cancelled` raises `Stopped`; `timed_out` returns `(-1, [])` (that script is skipped, as `subprocess_run` did; `_follow_tool` already logged the timeout); otherwise returns `(done.returncode, done.lines)`.

`start_bgi_extract`, under `_project_lock(ctx)`: 409 `a run is already active` when any job is in `INTERRUPTED_STATUSES` or `active_extract_job_id` is set; `check_inputs(game_path, None, None)`; 409 `no BGI archive in the game folder` when `bgi_archives` is empty; every tool (`GARBRO`, `VNTEXTPATCH`) through `tool_path` (missing raises `ToolMissing`); creates `Job(stage='extract', runner={'name': 'cxdec'}, scope={}, options={'extract': True, 'method': 'cxdec'}, log=[])` and starts `threading.Thread(target=run_bgi_extract, args=(ctx, settings, job_id), daemon=True)`.

`run_bgi_extract` follows `run_cxdec`'s frame (`_fails_job_on_error`; conditional `queued -> running`; `_cleanup(..., WORK)` before and in `finally`, skipped when `cx._ToolStillRunning` escapes; `_finish_job` last, `cancelled` always kept). The work step, in order:
1. `extract_scripts(settings, game_path, work/"tmp", log, run)` with `log` writing `info` events.
2. Log one `info` "Read M messages from K scripts"; when `unreadable` is non-empty log one `guard` event (message `f"{n} could not be read: {named(unreadable)}"`, data `{"unreadable": [...]}`).
3. A readable script with `entries == []` is not written. An entry name holding `/` or `\` is not written and is added to `unreadable` (log line says it has a folder in its name).
4. Nothing left to write: log `failed` `_nothing_read(unreadable)`, end `done_with_errors`, no import.
5. `_check_unique_basenames` over the `<entry>.bgi` names; an `ImportFailed` logs `failed` with its reason and ends the job `failed`, nothing written.
6. Write each pair into `work/"stage"` (JSON `ensure_ascii=False`, UTF-8), then `cx._copy_flat({name: path, ...}, dump_dir(ctx))` only if the job is not `cancelled`; then `_import_dump(ctx, settings, job_id, unreadable=unreadable)`.

- [ ] **Step 1: Write the failing tests** (`test_extract_job.py`; `faked_tools` fixture wraps `cx._run_tool` to run `[sys.executable, FAKE_GARBRO or FAKE_VNTEXTPATCH, *command[1:]]` through the real function, counts `extractlocal` calls, and sets `app.cxdec_extract.POLL_S` to 0.02; the project comes from `create_project` on a `bgi_game`)
  - `test_a_run_writes_the_pairs_sets_extracted_dir_and_imports`: job `done`; `dump/` holds `scene_a.bgi`, `scene_a.bgi.json`; `project.extracted_dir == str(dump_dir(ctx))`; 35 lines; an `info` event whose data has `kept`/`new`.
  - `test_vntextpatch_is_called_once_per_script`: two scripts give two `extractlocal` calls.
  - `test_tool_output_is_not_logged`: no `output` event.
  - `test_an_unreadable_script_is_warned_about_and_reported_by_the_import`: archive with `scene_a`, `broken` (`BROKEN_SCRIPT`) and `lost` (`{"missing": True}`): job `done`; one `guard` event names both; the `Imported` event's `data["unreadable"] == ["broken", "lost"]`.
  - `test_nothing_readable_ends_done_with_errors_without_importing`: only `broken`; status `done_with_errors`; last `failed` event names `broken`; `dump/` absent and `extracted_dir is None`.
  - `test_a_script_with_no_strings_is_not_written`; `test_an_entry_with_a_folder_part_is_unread_and_not_written` (`"sub/scene_a"`).
  - `test_case_colliding_entries_fail_the_job_naming_both_and_write_nothing` (status `failed`; message holds both names; `dump/` absent). (Entries are fake-GARbro plan keys, so this needs no case-sensitive disk.)
  - `test_stop_kills_the_tool_and_leaves_dump_and_extracted_dir`: a fake GARbro plan with `"sleep": 30`; thread the run, set `cancelled` after the first tool starts; the killed process has exited, status `cancelled`, `dump/` absent, `extracted_dir is None`, `bgi-work` removed (as `test_stop_kills_the_tool`).
  - `test_a_cancelled_job_spawns_no_further_tool`: `job_runner(...)` after the status is set to `cancelled` raises `Stopped`, and the wrapped `_run_tool` was not called.
  - `test_the_game_folder_is_unchanged`: snapshot of names, sizes and mtimes before and after a full run.
  - `test_each_call_has_the_600_s_timeout_and_no_job_deadline`: spy kwargs `timeout_s == 600`, `deadline == math.inf`.
  - `test_a_timed_out_call_skips_that_script_and_the_job_continues`: the wrapped `_run_tool` returns `ToolRun("timed_out", [], None, [])` for one `extractlocal` call; that script is in `unreadable`, the other imports, job `done`.
  - `test_a_failed_kill_keeps_the_work_folder` (as `test_failed_kill_does_not_remove_a_live_tool_work_folder`).
  - `test_a_second_run_keeps_the_pair_of_a_script_that_vanished`: run with `scene_a`+`scene_b`, then with only `scene_a`: `scene_b.bgi` and its JSON are still in `dump/`.
  - `test_dumping.py`: `count_scripts` counts a `.bgi`; `seed_dump_from` copies `x.bgi` with `x.bgi.json` and copies no JSON for a `.bgi` that has none.
  - `test_extracting.py`: the no-scripts event is `No raw scripts were found.`; a new `unreadable` argument is merged and de-duplicated in the logged data.
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/bgi/test_extract_job.py tests/test_dumping.py tests/test_extracting.py -q`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `cd backend && .venv/bin/python -m pytest -n auto -q`; expect PASS** (known failures aside).
- [ ] **Step 5: Commit** `feat: BGI extraction runs as a job with Stop and a live log`

### Task 4: The route picks the job by engine

**Files:**
- Modify: `backend/app/api/extract.py` (`start_cxdec`).
- Modify: `backend/app/cxdec_extract.py` (remove the `NOTHING_TO_EXTRACT` guard and its import in `start_cxdec`).
- Test: `backend/tests/api/test_bgi_extract_refused.py`, `backend/tests/api/test_bgi_extract_job_api.py` (new).

**Interfaces:**
- Consumes: `bgi_extract.start_bgi_extract`, `cxdec_extract.start_cxdec` (both `(ctx, settings) -> int`).
- Produces: `POST /api/projects/{slug}/extract/cxdec` with no route-level `require_host_action`: the handler reads the project's engine; `bgi` calls `_host_action(bgi_extract.start_bgi_extract, ctx, request)`; any other engine first calls `require_host_action(request)`, then `_host_action(cxdec_extract.start_cxdec, ctx, request)`. The answer is `{'job_id': id}` with 201 either way.

- [ ] **Step 1: Write the failing tests**
  - `test_bgi_extract_refused.py`: parametrize only `["dump/start", "extract"]`.
  - `test_bgi_extract_job_api.py` (a BGI project via `POST /api/projects`, fake tool files in `app.state.settings.tool_dir`, `threading.Thread` stubbed as in `test_cxdec_extract.ready`): `test_a_lan_device_without_host_actions_starts_bgi_extraction` (`lan_client` gets 201, the job's `options == {'extract': True, 'method': 'cxdec'}`, the thread target is `run_bgi_extract`, `args[2] == job_id`); `test_get_extract_reports_the_bgi_job_as_cxdec`; `test_start_refuses_while_a_run_is_active` (409); `test_start_needs_a_bgi_archive` (409, `no BGI archive in the game folder`); `test_start_without_a_bundled_tool_is_424`; `test_kirikiri_extraction_from_a_lan_device_is_still_403` (the project from `project_slug`, `lan_client.post(.../extract/cxdec)`).
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/api/test_bgi_extract_refused.py tests/api/test_bgi_extract_job_api.py tests/test_cxdec_extract.py -q`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `cd backend && .venv/bin/python -m pytest -n auto -q`; expect PASS.**
- [ ] **Step 5: Commit** `feat: Extract with bundled tools starts the BGI job on a BGI project`

### Task 5: Get the raw scripts panel, per engine

**Files:**
- Modify: `frontend/src/components/projects/GetScriptsPanel.tsx` (`BgiWays`; `ExtractJob` gains `needsHost`, `autoStart`; `GetScriptsPanel` takes `autoStart?: boolean`; the stale doc comments).
- Modify: `frontend/src/components/projects/ImportPanel.tsx` (state flag `needsScripts` for `encrypted` or `needs_extraction`; the panel shows for BGI without host actions).
- Modify: `frontend/src/components/common/errors.ts` (`importErrorMessage` returns `body.message` for `needs_extraction` too).
- Test: `frontend/src/components/projects/GetScriptsPanel.test.tsx`, `ImportPanel.test.tsx`.

**Interfaces:**
- Produces: `GetScriptsPanel({slug, onImported, autoStart?})`: `engine === 'bgi'` renders `BgiWays` (calls `getExtract`, follows an active job, renders one `ExtractJob method="cxdec"` with `needsHost={false}`, `buttonLabel="Extract with bundled tools"`, `intro="Reads the game's archives with GARbro and VNTextPatch and saves each story script for import, without running the game. The game folder is not changed."`, `workingText="The bundled tools are working. Stop ends it without importing anything."`, `failureText="No story script could be extracted."`, `showNotes={false}`); any other engine renders `KirikiriWays` unchanged. `BgiWays` never calls `getDump` or `getSettings`.
- `ExtractJob`: `needsHost?: boolean` (default true): when false the button ignores `HostActionsContext` and the `LAN_HINT` is not shown. `autoStart?: boolean`: calls `start()` once after `BgiWays` has read `getExtract` and found no job to follow (a ref guards React's double effect).

- [ ] **Step 1: Write the failing tests** (the `render` helper in `GetScriptsPanel.test.tsx` gains a `hostActions = true` option)
  - Replace `a bgi project is offered none of the Kirikiri ways...` with `a bgi project is offered only Extract with bundled tools` (enabled button; no Dump by playing or Let an agent extract; `getDump` not called; `getExtract` called).
  - `a bgi project on a LAN device without host actions can start the extraction` (`hostActions` false: button enabled, `LAN_HINT` text absent, click calls `startCxdecExtract`).
  - `a kirikiri project without host actions keeps Extract with bundled tools disabled and shows the hint`.
  - `a finished bgi job lists its unreadable scripts` (stream gives a `done` job and an `info` event with `data: {kept: 1, moved: 0, new: 5, orphaned: 0, needs_unencrypted_dll: false, unreadable: ['broken']}`: the text `1 script could not be read.` and `broken` appear; `onImported` called once).
  - `autoStart starts the bgi extraction once` (`startCxdecExtract` called once; not called when `getExtract` answers an active job).
  - `ImportPanel.test.tsx`: `needs_extraction opens the panel for a bgi project` (`importProject` rejects `new ApiError(409, {detail: 'needs_extraction', message: 'Not extracted yet'})`; engine `bgi`, host actions off: the alert text `Not extracted yet` and the button `Extract with bundled tools`); `needs_extraction does not open the Kirikiri panel without host actions` (same rejection, engine kirikiri, host actions off: alert only).
- [ ] **Step 2: Run, expect FAIL.** `cd frontend && npx vitest run src/components/projects`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `cd frontend && npx vitest run src/components/projects && npm run lint`; expect PASS.**
- [ ] **Step 5: Commit** `feat: Get the raw scripts offers a BGI project Extract with bundled tools`

### Task 6: Settings page, new-project flow and copy

**Files:**
- Modify: `frontend/src/pages/settings/GamePage.tsx` (`ReimportSection` always renders; `GetScriptsSection` BGI branch renders `GetScriptsPanel` for any host-actions state; the BGI help under "Raw scripts folder"; doc comments).
- Modify: `frontend/src/components/projects/NewProjectFlow.tsx`.
- Test: `frontend/src/pages/settings/engineCopy.test.tsx`, `frontend/src/components/projects/NewProjectFlow.test.tsx`.

**Interfaces:**
- Consumes: Task 5's `GetScriptsPanel({slug, onImported, autoStart})`.
- Copy: BGI "Raw scripts folder" help `Set by Extract with bundled tools below.`; BGI Get the raw scripts card text `The raw scripts are imported as soon as you have them.` above the panel (Kirikiri keeps `For encrypted games. ...`).
- `NewProjectFlow` keeps the `engine` of the created project (`createProject` answers `ProjectOut`): for `bgi`, step 2 renders `<GetScriptsPanel slug autoStart onImported={() => navigate(overview)} />` instead of `ImportPanel`, and never sets `importFailed` or shows "its raw scripts were not imported"; other engines are unchanged.

- [ ] **Step 1: Write the failing tests**
  - `engineCopy.test.tsx`: `gives a bgi project Extract with bundled tools in the Get the raw scripts card` (replaces the first test; no `read straight out of its archives` text; no `Import raw scripts` button there); `keeps the Re-import card for bgi` (replaces the hide test: the `Import raw scripts` button is present); `shows a bgi project the card on a LAN device without host actions` (the extract button, no `works only on the machine that runs the server`); the two Kirikiri tests stay as they are.
  - `NewProjectFlow.test.tsx`: `a new bgi project starts Extract with bundled tools by itself` (`createProject` resolves `{id: 'b', engine: 'bgi'}`; `startCxdecExtract` called once; `importProject` not called); `a failed bgi extraction does not claim the import failed` (job `failed` event: no text `were not imported`); the existing Kirikiri import test still passes.
- [ ] **Step 2: Run, expect FAIL.** `cd frontend && npx vitest run src/pages/settings/engineCopy.test.tsx src/components/projects/NewProjectFlow.test.tsx`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the same command; expect PASS.**
- [ ] **Step 5: Commit** `feat: BGI projects get the extract job in Settings and on creation`

### Task 7: Full suites and docs

**Files:**
- Modify: `AGENTS.md`, `docs/known-limits.md`, `docs/superpowers/plans/2026-10-23-master-plan.md` (X6 line beside X5, same wording style).
- Modify: `backend/app/engines/bgi/adapter.py`, `backend/app/engines/bgi/extract.py` docstrings only if still stale.

- [ ] **Step 1: Run every suite.** `cd backend && .venv/bin/python -m pytest -n auto`; `cd frontend && npm test && npm run build && npm run lint && npm run e2e`. Expected: only the failures AGENTS.md lists as existing on `main` (nine backend, flaky `NeedsYou.test.tsx`), lint warnings unchanged at three. Fix anything new.
- [ ] **Step 2: `AGENTS.md`.** Under "Built, field check outstanding" add **X6** (2026-11-02; one line of what: BGI extraction is the Extract with bundled tools job, import reads `extracted_dir`; spec and plan paths) with the spec's field check, verbatim in substance: on Happy Weekend and Triple Pairing create the project, import (answers `needs_extraction`), Extract with bundled tools (log shows each archive; `com03`/`com04`/`nasuka_01` present; Stop during a run ends it and leaves the game folder unchanged), run again to completion, Re-import (fast, no tool calls in the log), then the outstanding BGI check; also record how long a full run takes and whether the 1 s-per-call wait is gone; on `dc5` Extract with bundled tools and Re-import behave as before. Rewrite the BGI/Ethornell entry's check to start from this flow; update the Architecture sentence for `engines/bgi/` (import reads `.bgi` pairs from `extracted_dir`; `app/bgi_extract.py` is the job); refresh "Last test counts".
- [ ] **Step 3: `docs/known-limits.md`.** Rewrite the two BGI lines that go false: the one saying `import_scripts` ignores `extracted_dir` (now it reads only that folder; a hand-made folder of extensionless GARbro output is unsupported and answers `needs_extraction`), and the one saying no import path is Stop-killable (extraction is now; the import runs no tool). Add: Kirikiri's agent-found-no-scripts message no longer suggests Dump by playing. Edit the New project help line if the engine-specific copy changed.
- [ ] **Step 4: Commit** `docs: X6 built, field check outstanding`
