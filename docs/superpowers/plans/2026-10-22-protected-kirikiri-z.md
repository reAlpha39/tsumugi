# Protected Kirikiri Z Games Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make a protected Kirikiri Z game (D.C.5) translatable end to end: get its scripts out by dumping or by an agent, import and export `.scn` scenarios through VNTextPatch, and install a patch the game loads.

**Architecture:** `.scn` text is converted to KAG-style markup at the adapter boundary (`scn.py`), so tags, QC, prompts and the grid work unchanged. Dumping (`dumping.py`) and agent extraction (`extracting.py`) both end by filling `<workspace>/<slug>/dump/` and running the existing import. Install switches to `unencrypted.xp3` for DLL games.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy 2 (SQLite, `create_all`), pytest; React + Vite + vitest; VNTextPatch v0.0.41 (.NET Framework 4.8); `agy` CLI.

**Spec:** `docs/superpowers/specs/2026-10-22-protected-kirikiri-z-design.md` (extends `docs/superpowers/specs/2026-10-21-game-translator-design.md`). Read both.

## Global Constraints

- Windows 10/11 is the runtime target; tests run on macOS too, with external tools faked.
- External tools are always run with argument lists, never through a shell (`run_tool` or `subprocess.Popen([...])`).
- Anything that writes to the game folder or launches a program is host-only (`require_host`).
- VNTextPatch is pinned to v0.0.41: zip `https://github.com/arcusmaximus/VNTranslationTools/releases/download/v0.0.41/VNTranslationTools.zip`, SHA-256 `37FC44F2C2FB73190B783DF44BB58B60CE44E70131942F262EE3BF17DFA12439`, MIT.
- `VNTextPatch.exe.config`: `ProportionalLineWidth` = `1000000`, `SecondaryProportionalLineWidth` = `1000000`. Nothing else changed.
- File names: dump trigger `extract-unencrypted.txt`; override folder `unencrypted`; override archive `unencrypted.xp3`; dumps go to `<workspace>/<slug>/dump/`; agent works in `<workspace>/<slug>/agent-extract/`, downloads in `agent-extract/downloads/`, notes in `agent-extract/extract-notes.md`.
- Agent extraction timeout: 30 minutes (`EXTRACT_TIMEOUT_S = 1800`).
- UI labels, exact: "Dump by playing", "Let an agent extract", "Finish dump". Copy follows the product rules: plain sentences, no all-caps, no emoji, no cards or shadows.
- Never commit game files (dumped scripts, `.scn`, `.xp3`) as fixtures. Test `.scn` files are fakes.
- Never delete or overwrite a file in `<game>/unencrypted/` or an `unencrypted.xp3` the app did not create.
- Existing project databases on disk must keep opening after the schema gains columns.

## Review Focus

- **Game and workspace on different drives** (game `E:\`, workspace under `C:\Users\…`): moving dumped files must not use `os.replace`/`os.rename` alone. Pinned in Task 6 (`test_finish_moves_across_devices`).
- **Finish while the game still has a file open:** Windows raises `PermissionError`. Expect 409 "close the game first", nothing lost, and a retry that completes. Pinned in Task 6 (`test_finish_with_locked_file_can_be_retried`).
- **Paths with spaces and Japanese** (`ゲーム フォルダ`) reaching VNTextPatch and `agy`: each path must be one list item. Pinned in Task 2 (`test_extract_passes_paths_as_single_arguments`) and Task 8 (`test_agy_command`).
- **A second dump after translating:** the new dump replaces same-name files and re-import keeps existing translations. Pinned in Task 6 (`test_second_dump_keeps_translations`).
- **Server restart mid-dump:** dump state lives in the project DB, so Finish works in a fresh app. Pinned in Task 6 (`test_finish_after_restart`).

---

### Task 1: Schema upgrade for existing project databases, and `Project.dump_state`

**Files:**
- Modify: `backend/app/db/session.py` (`open_db`)
- Modify: `backend/app/db/models.py` (`Project`)
- Modify: `backend/app/api/projects.py` (`_HIDDEN_COLUMNS`)
- Test: `backend/tests/test_projects_store.py`

**Interfaces:**
- Produces: `Project.dump_state: Mapped[dict | None]` (JSON, default `None`), shaped `{"started_at": str, "preexisting": list[str], "folder_existed": bool}`; `_add_missing_columns(engine) -> None` in `app.db.session`.

- [ ] **Step 1: Write the failing test** `test_open_db_adds_missing_columns`: create a SQLite file with `CREATE TABLE projects (...)` holding today's columns only (copy them from `Project.__table__` minus `dump_state`) plus one row; call `open_db(path)`; assert `Project.dump_state` reads back as `None` for that row and a write of `{"started_at": "x", "preexisting": [], "folder_existed": False}` round-trips.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_projects_store.py -k missing_columns -v`. Expected: FAIL (`no such column: projects.dump_state`).
- [ ] **Step 3: Implement.** Add `dump_state` to `Project`. In `open_db`, after `create_all`, call `_add_missing_columns(engine)`: for each table in `Base.metadata`, compare against `PRAGMA table_info(<table>)` and run `ALTER TABLE <table> ADD COLUMN <name> <type compiled for sqlite>` for each missing nullable column (raise `RuntimeError` naming the column for a missing NOT NULL column without a server default). Add `"dump_state"` to `_HIDDEN_COLUMNS` in `api/projects.py`.
- [ ] **Step 4: Run** the test, then the full backend suite (`.venv/bin/python -m pytest -q`). Expected: all pass.
- [ ] **Step 5: Commit** `feat: add missing columns to existing project databases, and Project.dump_state`

### Task 2: Bundle VNTextPatch and add the `.scn` text layer

**Files:**
- Create: `tools/VNTextPatch/` (the release zip's `VNTextPatch/` folder), `tools/LICENSE-VNTranslationTools.txt`
- Modify: `tools/README.md`
- Create: `backend/app/engines/kirikiri/scn.py`
- Modify: `backend/tests/fakes.py`
- Test: `backend/tests/engines/test_scn.py`

**Interfaces:**
- Produces, in `app.engines.kirikiri.scn`:
  - `VNTEXTPATCH = "VNTextPatch/VNTextPatch.exe"` (name for `tool_path`/`run_tool`)
  - `to_kag(message: str) -> str`: VNTextPatch message to KAG markup (ruby `[X]Y` → `[ruby text="X"]Y`, `\r\n` → `[r]`, each other control code → one keep tag `[scn c="…"]`, a literal `[` → `[[`)
  - `from_kag(text: str) -> str`: inverse for translated text (`[r]` → `\r\n`, `[scn c="…"]` → the code, `[ruby …]` tags dropped, `[[` → `[`)
  - `entry_hash(name: str | None, message: str) -> str`: `hashlib.sha1(json.dumps([name, message], ensure_ascii=False).encode("utf-8")).hexdigest()`
  - `extract(settings: Settings, scn_dir: Path, json_dir: Path) -> None` and `insert(settings: Settings, scn_dir: Path, json_dir: Path, out_dir: Path) -> None`, wrapping `run_tool(settings, VNTEXTPATCH, ["extractlocal", str(scn_dir), str(json_dir)])` and `["insertlocal", str(scn_dir), str(json_dir), str(out_dir)]`. Both raise `subprocess.CalledProcessError` from `run_tool` unchanged.
- Produces, in `tests/fakes.py`: `FAKE_SCN_MAGIC = b"FAKESCN\n"`; `fake_scn(entries: list[dict]) -> bytes` (magic + UTF-8 JSON); `fake_vntextpatch(settings, name, args, cwd=None)`, a stand-in for `run_tool` that implements `extractlocal` (each `*.scn` in the folder → `<basename without .scn>.json`) and `insertlocal` (each JSON → `fake_scn(entries)` at `<out>/<name>.scn`).
- The control-code list is the spec's 2.3 list (VNTextPatch `KirikiriScnScript.ControlCodeRegex`).

- [ ] **Step 1: Add the tool.** Download the zip, check its SHA-256 equals the pinned value, copy its `VNTextPatch/` folder to `tools/VNTextPatch/`, set the two config values (Global Constraints), copy the repository's MIT license to `tools/LICENSE-VNTranslationTools.txt`, and add a VNTranslationTools section to `tools/README.md` in the KirikiriTools section's format: release link, license file, the zip's SHA-256, and a note that `VNTextPatch.exe.config` sets the two line widths.
- [ ] **Step 2: Write the failing tests** in `tests/engines/test_scn.py`:
  - `test_to_kag_ruby_and_breaks`: `to_kag("　少女は[とう]滔[とう]々と\r\n旋律")` == `'　少女は[ruby text="とう"]滔[ruby text="とう"]々と[r]旋律'`.
  - `test_to_kag_masks_codes_and_ruby`: for `msg = "%f明朝;「#ff0000;はい%r」[とう]滔"`, `mask(to_kag(msg), ParserConfig())` has exactly 3 keep placeholders and its view contains `滔《とう》`.
  - `test_from_kag_round_trip`: `from_kag(to_kag(s)) == s` for each of `"a\r\nb"`, `"%p50;x%r"`, `"$eval(1);y"`, `"&img;z"`, `"\\nq"`, `'#ff0000;"q"]'`; and `from_kag('A[ruby text="とう"]B[r]C') == "AB\r\nC"`.
  - `test_entry_hash_covers_speaker`: `entry_hash("少女", "x") != entry_hash(None, "x")`.
  - `test_extract_passes_paths_as_single_arguments`: monkeypatch `app.engines.kirikiri.scn.run_tool` to record args; `extract(settings, tmp_path / "ゲーム フォルダ", tmp_path / "j")` records `["extractlocal", str(tmp_path / "ゲーム フォルダ"), str(tmp_path / "j")]` with name `VNTEXTPATCH`.
- [ ] **Step 3: Run** `.venv/bin/python -m pytest tests/engines/test_scn.py -v`. Expected: FAIL (module missing).
- [ ] **Step 4: Implement `scn.py` and the fake.** Encode a code inside `[scn c="…"]` so the KAG tokenizer reads it back intact (percent-encode at least `%`, `"`, `]`; decode with `urllib.parse.unquote`).
- [ ] **Step 5: Run** the tests. Expected: PASS.
- [ ] **Step 6: Commit** `feat: bundle VNTextPatch 0.0.41 and add the .scn text layer`

### Task 3: Import `.scn` scenarios

**Files:**
- Modify: `backend/app/engines/kirikiri/adapter.py` (`_import`, `_archive_scripts`, `_folder_scripts`, `_stage_and_parse`, new `_stage_scn_files`)
- Modify: `backend/app/api/projects.py` (`ENCRYPTED_MESSAGE`)
- Test: `backend/tests/engines/test_kirikiri_import.py`

**Interfaces:**
- Consumes: Task 2 (`scn.extract`, `scn.to_kag`, `scn.entry_hash`, `fake_scn`, `fake_vntextpatch`).
- Produces: after import, each staged `.scn` has a sidecar `<rel>.json` next to it in `source/` (VNTextPatch's JSON, unchanged), which Task 4 reads. `ExtractedFile.relative_path` is the `.scn` path; `source_sha256` is the hash of the `.scn` bytes.

- [ ] **Step 1: Write the failing tests** (monkeypatch `app.engines.kirikiri.scn.run_tool` with `fake_vntextpatch`):
  - `test_import_scn_from_folder`: extracted folder holds `a.ks.scn` = `fake_scn([{"message": "　花[はな]が\r\n舞う"}, {"name": "少女", "message": "「え？」"}])` plus `first.ks`. Result has one file `a.ks.scn` (the `.ks` is skipped) with messages `(0, "narration", None, to_kag("　花[はな]が\r\n舞う"), entry_hash(None, …))` and `(1, "dialogue", "少女", "「え？」", entry_hash("少女", "「え？」"))`; `source.new/a.ks.scn.json` exists.
  - `test_import_scn_from_plain_archive`: archive entry `scenario/a.ks.scn` imports the same way, `needs_unencrypted_dll` false.
  - `test_hidden_names_with_dump_folder_imports_scn`: archive with hidden names plus a folder of `.scn` imports and sets `needs_unencrypted_dll`.
  - Replace `test_scn_only_not_supported` with `test_no_scripts_message`: an archive with only `bg.png` fails with reason `"no .ks or .scn scripts found"`.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/engines/test_kirikiri_import.py -v`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.** Collect `.scn` alongside `.ks` in both collectors (same basename rules, same later-archive-wins order). If any `.scn` is present, drop the `.ks` entries. `.scn` entries skip descrambling and the text and encryption check. Stage `.scn` files, copy them flat into a temp folder under the stage, run `scn.extract` once, and build each `ExtractedFile` from `<basename minus .scn>.json`; write the sidecar. Map `CalledProcessError` to `ImportFailed(rel, 0, "VNTextPatch failed: …")`. Change `ENCRYPTED_MESSAGE` to: "The game's scripts are encrypted. Get them with Dump by playing or Let an agent extract, or extract them with GARbro or KrkrExtract and set the extracted folder."
- [ ] **Step 4: Run** the full backend suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: import .scn scenarios through VNTextPatch`

### Task 4: Export `.scn` scenarios

**Files:**
- Modify: `backend/app/engines/kirikiri/adapter.py` (`export_scripts`)
- Modify: `backend/app/patching.py` (`collect_exports`, `_region_kinds`)
- Test: `backend/tests/engines/test_kirikiri_patch.py`, `backend/tests/api/test_patch_api.py`

**Interfaces:**
- Consumes: Task 3 sidecars; Task 2 `scn.insert`, `scn.from_kag`, `scn.entry_hash`.
- Produces: `export_scripts` writes `<out_dir>/<basename>.scn` for each `.scn` with at least one `ExportMessage`; `CalledProcessError` from VNTextPatch becomes `RuntimeError` (the build route already maps it to 424).

- [ ] **Step 1: Write the failing tests:**
  - `test_export_scn_replaces_only_translated_messages`: after importing the two-entry fake from Task 3, export `{"a.ks.scn": [ExportMessage(1, entry_hash("少女", "「え？」"), None, "“Huh?”[r]Who")]}`; the written fake `.scn` decodes to `[{"message": "　花[はな]が\r\n舞う"}, {"name": "少女", "message": "“Huh?”\r\nWho"}]`.
  - `test_export_scn_stale_source`: a hash that doesn't match the sidecar entry raises `StaleExport("a.ks.scn")`.
  - `test_build_route_with_scn_project`: a project with one translated `.scn` line builds without a 500 (`_region_kinds` not called for `.scn`).
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.** In `collect_exports`, treat every `.scn` line as kind `message` (no re-parse). In `export_scripts`, for `.scn`: load the sidecar, check each exported ordinal's `entry_hash` against the sidecar entry, replace that entry's `message` with `from_kag(body)` (speaker untouched until M2), write the JSON to a temp folder with the source `.scn` copied beside it, and run `scn.insert` into `out_dir`. `.ks` handling is unchanged.
- [ ] **Step 4: Run** the full backend suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: export .scn scenarios through VNTextPatch`

### Task 5: Install as `unencrypted.xp3` for DLL games

**Files:**
- Modify: `backend/app/engines/kirikiri/adapter.py` (`install_patch`; constants `OVERRIDE_ARCHIVE = "unencrypted.xp3"`, `OVERRIDE_DIR = "unencrypted"`, `DUMP_TRIGGER = "extract-unencrypted.txt"`)
- Modify: `backend/app/patching.py` (`install`)
- Test: `backend/tests/engines/test_kirikiri_patch.py`, `backend/tests/api/test_patch_api.py`

**Interfaces:**
- Produces: the three constants (Tasks 6 and 8 use them). `install_patch` signature unchanged.

- [ ] **Step 1: Write the failing tests:**
  - `test_dll_game_installs_unencrypted_xp3`: `needs_dll=True` installs `unencrypted.xp3`, and a reinstall over our own `unencrypted.xp3` reuses the name.
  - `test_foreign_unencrypted_xp3_conflicts`: an existing `unencrypted.xp3` that isn't ours raises `InstallConflict`.
  - `test_loose_scripts_block_install`: `<game>/unencrypted/x.ks.scn` present raises `InstallConflict` whose message names `x.ks.scn`; nothing is copied.
  - `test_install_keeps_dll_ownership`: with `project.installed_dll` already true (placed by a dump) and an identical `version.dll` in the game folder, install leaves `installed_dll` true.
  - `test_plain_game_still_uses_patch_xp3`: `needs_dll=False` still picks `patch.xp3`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement** in `install_patch`: when `needs_dll`, the target name is `OVERRIDE_ARCHIVE` (conflict if present and not ours), and any `.ks`/`.scn` under `<game>/OVERRIDE_DIR` raises `InstallConflict("… loose scripts in unencrypted\\ would hide the patch: <names>; move them out first")`. In `patching.install`, set `project.installed_dll = project.installed_dll or result.dll_installed`.
- [ ] **Step 4: Run** the full backend suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: install DLL games' patch as unencrypted.xp3, refusing loose scripts`

### Task 6: Dump by playing (backend)

**Files:**
- Create: `backend/app/dumping.py`
- Create: `backend/app/api/dump.py` (router included like the others, session required)
- Modify: `backend/app/api/projects.py` (factor out `run_import`, `import_error_body`; `_refuse_if_job_active(db, except_job_id=None)`)
- Test: `backend/tests/test_dumping.py`, `backend/tests/api/test_dump_api.py`

**Interfaces:**
- Consumes: Task 1 `dump_state`; Task 5 constants; `patching.launch(ctx, settings)`; `tool_path(settings, DLL)`.
- Produces:
  - `app.api.projects.run_import(ctx, settings, encrypted: bool | None, *, except_job_id: int | None = None) -> dict` (takes the project lock, raises `HTTPException(409, BUSY)` when held, otherwise raises the import's own exceptions) and `import_error_body(e: Exception) -> tuple[int, dict] | None` (the import route's existing status/body mapping). The import route becomes these two.
  - `app.dumping`: `SCRIPT_SUFFIXES = (".ks", ".scn")`; `dump_dir(ctx) -> Path` (`ctx.dir / "dump"`); `start_dump(ctx, settings) -> dict`; `dump_status(ctx) -> dict` = `{"running": bool, "started_at": str | None, "scripts_seen": int}`; `finish_dump(ctx, settings) -> dict` = `{"moved": int, "copied": int, "deleted": int}`; exceptions `DumpRefused(message)` and `DumpLocked(message)`.
  - Routes: `GET /api/projects/{slug}/dump` → `dump_status`; `POST …/dump/start` (host) → status, 409 on `DumpRefused`/`InstallConflict`, 422 on `ValueError` from launch; `POST …/dump/finish` (host) → `{"dump": {...}, "import": <run_import result>}`, 409 `{"detail": "close the game first"}` on `DumpLocked`, import errors through `import_error_body`.

- [ ] **Step 1: Write the failing tests** (game folder from `sample_game`; `app.patching.subprocess.Popen` monkeypatched; `fake_tools` fixture):
  - `test_start_dump`: places the bundled DLL (sets `installed_dll`), creates the trigger, records `preexisting` and `folder_existed`, launches once.
  - `test_start_refuses_while_patch_installed` and `test_start_refuses_when_running`: `DumpRefused`, nothing written.
  - `test_start_with_foreign_dll`: `InstallConflict`, no trigger.
  - `test_start_undoes_when_launch_fails`: no `game_exe` → `ValueError`, and the trigger and our DLL are gone.
  - `test_finish_collects_and_cleans`: files appeared under `unencrypted/` (`a.ks.scn`, `b.ks`, `bg.tlg`, `sub/c.ks.scn`) plus a pre-existing `old.ks.scn` and `mine.png`. After finish: trigger gone; `dump/` has `a.ks.scn`, `b.ks`, `c.ks.scn`, `old.ks.scn`; `unencrypted/` keeps only `old.ks.scn` and `mine.png`; counts `{"moved": 3, "copied": 1, "deleted": 1}`; `dump_state` is `None`; `extracted_dir == str(dump_dir(ctx))`.
  - `test_finish_removes_folder_it_created`: no `unencrypted/` before start → gone after finish.
  - `test_finish_moves_across_devices`: monkeypatch `os.rename` and `os.replace` to raise `OSError(errno.EXDEV, …)`; finish still moves the scripts.
  - `test_finish_with_locked_file_can_be_retried`: deleting `bg.tlg` raises `PermissionError` once → `DumpLocked`; the second finish completes with every script in `dump/`.
  - `test_finish_after_restart`: start, build a fresh app on the same workspace (clear `open_db`'s cache), finish succeeds.
  - `test_second_dump_keeps_translations` (API, fake VNTextPatch): dump and finish with `a.ks.scn`, translate line 0, dump again adding `b.ks.scn` and a same-content `a.ks.scn`; import summary has `kept` ≥ 1 and line 0 still has its translation.
  - `test_dump_routes_host_only`: `lan_client` gets 403 on start and finish, 200 on `GET …/dump`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement `dumping.py` and the routes.** Start: refuse when `installed_patch_name` is set or `dump_state` is set; handle the DLL like `install_patch` (copy if absent → `installed_dll = True`; identical → leave the flag; different → `InstallConflict`); record `dump_state`; write the trigger; launch, undoing the trigger and a DLL we just placed if launch raises. Status counts `SCRIPT_SUFFIXES` files under `unencrypted/` not in `preexisting`. Finish, under the project lock: delete the trigger; copy every new script to `dump/<basename>` (`shutil.copy2`) and every pre-existing script too; then delete the new scripts and other new files (`PermissionError` → `DumpLocked`, leaving `dump_state` set so a retry repeats safely); remove empty folders and `unencrypted/` itself if `folder_existed` was false; clear `dump_state`, set `extracted_dir`, commit, then `run_import`.
- [ ] **Step 4: Run** the full backend suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: dump by playing (start, status, finish and import)`

### Task 7: Dump by playing and the get-scripts panel (frontend)

**Files:**
- Modify: `frontend/src/services/api.ts`, `frontend/src/types.ts`
- Create: `frontend/src/components/projects/GetScriptsPanel.tsx` (+ `.test.tsx`)
- Modify: `frontend/src/components/projects/ImportPanel.tsx`, `frontend/src/pages/SettingsPage.tsx` (+ `SettingsPage.test.tsx`)

**Interfaces:**
- Consumes: Task 6 routes.
- Produces: `getDump(slug): Promise<DumpStatus>`, `startDump(slug): Promise<DumpStatus>`, `finishDump(slug): Promise<DumpFinish>` in `api.ts`; types `DumpStatus = {running: boolean; started_at: string | null; scripts_seen: number}` and `DumpFinish = {dump: {moved: number; copied: number; deleted: number}; import: ImportSummary}` (reuse the import result type `importProject` returns). `<GetScriptsPanel slug={string} onImported={() => void} />`, which Task 9 extends with the agent option.

- [ ] **Step 1: Write the failing tests** (`GetScriptsPanel.test.tsx`, API mocked with `vi.spyOn`):
  - not running: shows a "Dump by playing" button; clicking calls `startDump` and shows "Dump running since …, 0 scripts so far. Skip through every route, then close the game." with a "Finish dump" button;
  - running with `scripts_seen: 4` shows "4 scripts so far" (status polled every 5 s while running);
  - "Finish dump" calls `finishDump`, shows the import counts and calls `onImported`;
  - a 409 `close the game first` shows that message and keeps "Finish dump";
  - `SettingsPage.test.tsx`: the section order gains "Get the scripts" right after "Re-import"; for a LAN viewer it shows "Getting the scripts works only on the machine that runs the server." and no buttons.
  - `ImportPanel`: an `encrypted` error on the host renders `GetScriptsPanel` under the message.
- [ ] **Step 2: Run** `cd frontend && npm test`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** with the existing `request`/`ApiError`/`detailMessage` helpers and `IsHostContext`; reuse the Settings section markup.
- [ ] **Step 4: Run** `npm test && npm run build && npm run lint`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: dump by playing in the UI`

### Task 8: Agent extraction (backend)

**Files:**
- Modify: `backend/app/core/config.py` (`Settings.agy_path: str | None = None`, `Settings.user_tools_dir: str | None = None`), `backend/app/api/settings.py` (`HostBody`, `_host_view`)
- Modify: `backend/app/engines/kirikiri/adapter.py` (`describe_archives`)
- Modify: `backend/app/translation/events.py` (`DECISION_KINDS` gains `"extracted"`)
- Create: `backend/app/extracting.py`, `backend/app/api/extract.py`
- Test: `backend/tests/test_extracting.py`, `backend/tests/api/test_extract_api.py`, `backend/tests/api/test_settings_api.py`

**Interfaces:**
- Consumes: Task 6 `run_import`, `import_error_body`, `dump_dir`, `SCRIPT_SUFFIXES`; Task 5 `OVERRIDE_DIR`; `events.record`; the jobs `_TRANSITIONS`/stop route and SSE stream (unchanged).
- Produces:
  - `KirikiriAdapter.describe_archives(game_path: Path) -> list[str]`: one line per `.xp3` (entry count; "names hidden" when `_hides_names`; "index unreadable" on `Xp3FormatError`).
  - `app.extracting`: `EXTRACT_TIMEOUT_S = 1800`; `KNOWN_TOOLS` (the spec 2.6 table as Markdown, verbatim); `write_instructions(ctx, settings, project) -> Path`; `agy_command(settings, ctx, game_path: Path) -> list[str]`; `snapshot(game_path: Path) -> dict[str, tuple[int, int]]` (relative path → size, mtime_ns; top level plus everything under `unencrypted/`); `diff_snapshots(before, after) -> list[str]` (sorted "added x", "removed x", "changed x"); `kill_tree(proc: subprocess.Popen) -> None`; `start_extract(ctx, settings) -> int`; `run_extract(ctx, settings, job_id: int) -> None`.
  - Route `POST /api/projects/{slug}/extract` (host) → 201 `{"job_id": int}`; 422 `"set the agy path in Settings"` when `agy_path` is unset or not a file; 409 when any job is active.
  - The job: `Job(stage="extract", runner="agy", options={"extract": True}, …)`, so `latest_pipeline_job` never returns it. Stop through the existing stop route; Pause is not offered.

- [ ] **Step 1: Write the failing tests** (`subprocess.Popen` faked with a scripted process object):
  - `test_agy_command`: equals `[agy_path, "-p", "Follow INSTRUCTIONS.md in the current folder.", "--output-format", "stream-json", "--dangerously-skip-permissions", "--add-dir", str(game_path), "--add-dir", str(settings.tool_dir), "--add-dir", str(dump_dir(ctx))]`, plus `"--add-dir", user_tools_dir` when set; the game path `ゲーム フォルダ` is one item.
  - `test_instructions_content`: `INSTRUCTIONS.md` contains the dump folder path, the game path, every `describe_archives` line, the sentence "The game folder is read-only.", the download rule ("Record every download in extract-notes.md: URL, file name, SHA-256 and why."), and `KNOWN_TOOLS`.
  - `test_snapshot_diff`: adding `unencrypted/x.scn` and changing `data.xp3`'s size yields `["added unencrypted/x.scn", "changed data.xp3"]`.
  - `test_run_extract_success`: the fake process prints two lines and writes `dump/a.ks.scn` (fake) and `extract-notes.md`; the job ends `done`; events include two `output` events, one `extracted` decision holding the notes, and an import summary; `extracted_dir` is the dump folder.
  - `test_run_extract_no_scripts`: no files → `done_with_errors`, an event saying "The agent found no scripts. Try Dump by playing."
  - `test_run_extract_reports_game_folder_changes_and_downloads`: the fake adds `<game>/foo.txt` and `agent-extract/downloads/t.exe`; a `guard` event lists `added foo.txt`, and an event lists `t.exe` with its SHA-256.
  - `test_run_extract_timeout_and_stop`: with `EXTRACT_TIMEOUT_S` monkeypatched to 0, `kill_tree` is called and the job is `failed` with "timed out after 30 minutes"; setting the job to `cancelled` mid-run calls `kill_tree` and leaves it `cancelled`.
  - `test_extract_route`: 422 without `agy_path`, 403 for `lan_client`, 201 with a job id when set.
  - `test_host_settings_agy_fields`: `PUT /api/settings/host` saves `agy_path` and `user_tools_dir`; `GET /api/settings` returns them.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.** `start_extract` refuses while a job is active (same check as the pipeline start), creates the job, and starts `threading.Thread(target=run_extract, daemon=True)`. `run_extract`: make `agent-extract/` and `downloads/`, write the instructions, snapshot, `Popen(agy_command(...), cwd=agent_dir, stdout=PIPE, stderr=STDOUT, text=True, encoding="utf-8", errors="replace", start_new_session=True on POSIX / creationflags=CREATE_NEW_PROCESS_GROUP on Windows)`; read lines on a reader thread and record each as an `output` event (truncated to 2000 characters, committed in small batches); every second check the timeout and the job's status (`cancelled` → kill). `kill_tree`: `taskkill /T /F /PID <pid>` on Windows, `os.killpg` elsewhere. Afterwards: snapshot diff → one `guard` event when non-empty; downloads listing with SHA-256; notes → `extracted` event (first 4000 characters); scripts in `dump/` → set `extracted_dir` and `run_import(ctx, settings, None, except_job_id=job_id)`, recording its summary or `import_error_body` message; finish the job (`done`, `done_with_errors`, `failed` or `cancelled`) with `finished_at` written last.
- [ ] **Step 4: Run** the full backend suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat: agent extraction job with agy`

### Task 9: Agent extraction and agy settings (frontend)

**Files:**
- Modify: `frontend/src/services/api.ts`, `frontend/src/types.ts` (`HostSettings` gains `agy_path: string | null`, `user_tools_dir: string | null`)
- Modify: `frontend/src/components/projects/GetScriptsPanel.tsx` (+ test)
- Modify: `frontend/src/components/settings/HostAccess.tsx` (+ test; the actual path of `HostAccess.tsx`)

**Interfaces:**
- Consumes: Task 8 route; `openJobStream`, `ActivityLog`, the existing stop-job API function.
- Produces: `startExtract(slug): Promise<{job_id: number}>`.

- [ ] **Step 1: Write the failing tests:**
  - `GetScriptsPanel`: a "Let an agent extract" button calls `startExtract`, then shows the job's live log (`ActivityLog`, Verbose view by default) and a "Stop" button that calls the stop API; when the job ends `done`, it shows the `extracted` notes and calls `onImported`; on `done_with_errors` it shows the message and keeps both options.
  - A 422 "set the agy path in Settings" shows that message.
  - `HostAccess`: two new fields, "agy path" and "Extra tools folder", saved through `putHostSettings`, under the existing "Takes effect after restart" note.
- [ ] **Step 2: Run** `npm test`. Expected: FAIL.
- [ ] **Step 3: Implement** by reusing `openJobStream` and `ActivityLog`.
- [ ] **Step 4: Run** `npm test && npm run build && npm run lint`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: let an agent extract, and agy settings, in the UI`

### Task 10: Field check on D.C.5 (owner and implementer together)

Not code. The implementer prepares over `ssh realpha39@192.168.1.2` (PowerShell; repo `D:\Code\oss\game-translator`); the owner starts the game on the desktop. Record each result in this plan under the step.

- [ ] **Step 1: Clean the field-check leftovers.** In `E:\tl_project\D.C.5`: `extract-unencrypted.txt` must already be gone; move the scripts left in `unencrypted\` from the 2026-10-22 test into the project's `dump\` (they are the startup scripts and one scene), delete the rest of that test dump, and leave `version.dll` (the dump marks it ours on Start only if absent, so record that it was placed by hand).
- [ ] **Step 2: Dump by playing.** Pull the branch on the Windows machine, restart the server, run Start, play into the prologue, Finish. Expected: the scene `.scn` files appear in All lines with speakers.
- [ ] **Step 3: Translate and install.** Run the pipeline on one scene, Build, Install. Expected: `unencrypted.xp3` installed. Owner starts the game. Record: does the English show? Does the text wrap correctly (if the engine already wraps, record it, since the spec then wants `wrap.py` skipped for `.scn`)?
- [ ] **Step 4: If `unencrypted.xp3` does not load:** stop and report. The loose-file fallback (spec 2.5) becomes a new task.
- [ ] **Step 5: Uninstall** and confirm `unencrypted.xp3` is gone and the game shows Japanese.
- [ ] **Step 6: Let an agent extract.** Set the agy path in Settings, restart, run it on D.C.5, and record what it tried, what it downloaded and whether it got more scenes than the dump.
