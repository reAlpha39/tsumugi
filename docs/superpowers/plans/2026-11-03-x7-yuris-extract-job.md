# X7: Yu-ris extraction as a job Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Yu-ris project gets its raw scripts through Extract with bundled tools (a job with a live log and Stop), and its import only reads the extracted folder, as BGI's does since X6.

**Architecture:** Archive reading and the per-script VNTextPatch call move out of `YurisAdapter.import_scripts` into a new `app/engines/yuris/extract.py` that takes a `run(command, cwd)` callback (the shape of `app/engines/bgi/extract.py`). A new `app/yuris_extract.py` job (the shape of `app/bgi_extract.py`, reusing its `job_runner` and `Stopped`) runs it, stages the tree, copies it into `dump/` after the last tool call, then ends in `extracting._import_dump`. `YurisAdapter.import_scripts` reads `<rel>` + `<rel>.json` pairs from `extracted_dir` and runs no subprocess. `POST /extract/cxdec` picks the job by engine; the UI treats Yu-ris like BGI.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React/TypeScript, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-03-yuris-extract-job-design.md` (read it with this plan; every "Decided" bullet is a requirement). Read `docs/superpowers/specs/2026-11-02-bgi-extract-job-design.md` too: X7 copies X6's decisions.

## Global Constraints

- Every subprocess gets an argument list, never a shell.
- Yu-ris extraction writes nothing to the game folder; only under the project folder.
- Staged relative paths stay the archive entry names with `/` (`ysbin/yst00001.ybn`). Never flatten.
- BGI and Kirikiri behaviour must not change. Reuse `bgi_extract.job_runner` / `Stopped` rather than copying them; do not edit `run_bgi_extract`.
- Job statuses: `cancelled` (shown "Stopped"), `done`, `done_with_errors`, `failed`. 600 s per tool call (`TOOL_TIMEOUT_S`), no job deadline.
- A re-extraction never loses translations. Files the new run did not write stay in `dump/`.
- UI copy: no all-caps labels, no emoji. Commit messages `<type>: <description>`; never `git add .` or `git commit -a`; never commit `tools/VNTextPatch/names.xml`.
- Tests first (RED, GREEN); each new rule or branch gets a passing and a failing test. Match the surrounding code's comment density and naming.

## Review Focus

1. **Stop during a VNTextPatch call, and between calls.** Tool killed, no further tool spawns, job `cancelled`, `dump/` and `extracted_dir` as before, work folder removed. (Task 2)
2. **An existing Yu-ris project re-extracted.** Line files keep `ysbin/...` paths, translations kept. (Tasks 1, 2)
3. **Our installed `updateN.ypf`.** Never read by the job while its hash is ours; read when it is not ours. (Task 1, 2)
4. **A `.ybn` with no JSON or a malformed one in the folder.** In `unreadable`; the rest import. (Task 1)
5. **A LAN device with host actions off.** Yu-ris extraction starts (201); dump and agent extract refused. (Task 2)

---

### Task 1: Extraction leaves the adapter; the import reads pairs

**Files:**
- Create: `backend/app/engines/yuris/extract.py`
- Modify: `backend/app/engines/yuris/adapter.py` (import rewritten; `_archive_scripts`, `_folder_scripts`, `_extract`, `_vntextpatch`, `_TOTAL_LINES` move or go; module docstring updated; export/build/install untouched)
- Modify: `backend/app/dumping.py` (`SCRIPT_SUFFIXES` gains `.ybn`; `seed_dump_from` copies a `.ybn.json` beside a `.ybn`)
- Test: `backend/tests/engines/yuris/test_yuris_extract.py` (new), `backend/tests/engines/yuris/test_yuris_import.py` (rewritten), `backend/tests/engines/yuris/test_yuris_export.py` and `test_yuris_patch.py` (set up through extract-then-import), any `tests/api/*` or `tests/test_patching.py` / `tests/test_projects_store.py` test that imports a Yu-ris game from its archive.

**Interfaces (produced):**
- `extract.Run = Callable[[list[str], Path], tuple[int, list[str]]]`; default runner: reuse `app.engines.bgi.extract.subprocess_run`.
- `@dataclass(frozen=True) class Extracted: scripts: dict[str, bytes]` (rel to raw bytes, every story script that parsed), `entries: dict[str, list[dict]]` (rel to VNTextPatch entries, `[]` for no text), `command_list: tuple[str, bytes]`, `archives: list[Path]`, `unreadable: list[str]` (sorted rels).
- `extract.extract_scripts(settings, game_path, exclude_archives: frozenset[str], work: Path, log: Callable[[str], None], run: Run = subprocess_run) -> Extracted`. Raises `ImportFailed` exactly where today's import does (unreadable archive, duplicate name, no story script, no `ysc.ybn`, every script unreadable naming the command list with the tool's message). The command is `[str(tool_path(settings, VNTEXTPATCH)), "extractlocal", script_dir, json_dir]`; one call per script, its folder holding the script and `ysc.ybn`. Logs one line per archive read (`Read N scripts from data.ypf`) and one per unreadable script with the tool's message (`_tool_message`).
- `YurisAdapter.import_scripts` signature unchanged. `extracted_dir` None, missing, or with no story `.ybn` (recursive, engine files skipped) raises `NeedsExtraction`. Pairs: `<rel>` + `<rel>.json`; missing / malformed / non-list JSON puts `rel` in `unreadable`; `[]` gives an `ExtractedFile` with no messages; entries go through `_messages` (an entry with no `message` is still `ImportFailed`). Stages `<rel>`, `<rel>.json` (only when non-empty, as today), the `ysc.ybn` found in the folder (missing: `ImportFailed(..., "no ysc.ybn to read the scripts with")`), and `archives.json` from the folder root when present. Unique basenames checked. Every script unreadable: `ImportFailed`. `source.new` removed on any exception. No subprocess.

- [ ] **Step 1: Tests.** Move the archive-reading tests of `test_yuris_import.py` (later archive wins, update wins, excluded archive, archive without scripts, unsafe entry name, duplicate name, one call per script with ysc beside it, unreadable script, bad command list, no command list) to `test_yuris_extract.py` against `extract_scripts`, with a `run` that strips `command[0]` and calls `tests.fakes.fake_vntextpatch` (return `(0, (stdout + stderr).splitlines())`). Add: an empty script gives `entries[rel] == []`; `archives` lists only archives that held scripts, in read order. Rewrite `test_yuris_import.py` around a helper that writes pairs (`<rel>`, `<rel>.json`, `ysbin/ysc.ybn`, `archives.json`) into a folder: speaker, empty script, forward slashes, sidecar staged, JSON missing / malformed is unreadable and the rest import, every script unreadable fails, `NeedsExtraction` for None / missing / no `.ybn` / only `ysc.ybn`, no `ysc.ybn` fails, `archives.json` staged, runs no subprocess (`subprocess.run` and `subprocess.Popen` monkeypatched to raise). Add a shared test helper (for example in `tests/helpers/ypf.py`) that extracts a fake game into a folder in the job's layout and imports it, and move the export/patch/API tests onto it. A dumping test: `.ybn` counts as a script; `seed_dump_from` carries `.ybn.json`.
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/yuris tests/test_dumping*.py -q` (find the dumping test file with `ls tests | grep -i dump`).
- [ ] **Step 3: Implement.** Keep the moved code's comments where they still hold.
- [ ] **Step 4: Run `cd backend && .venv/bin/python -m pytest -n auto -q`; expect PASS** except tests listed as flaky in `docs/known-limits.md` (rerun those).
- [ ] **Step 5: Commit** `feat: a Yu-ris import reads the extracted folder, not the archives` (explicit paths in `git add`).

### Task 2: The extraction job and its route

**Files:**
- Create: `backend/app/yuris_extract.py`
- Modify: `backend/app/api/extract.py` (`start_cxdec` dispatches `engine == 'yuris'` to the Yu-ris job, ungated like BGI), `backend/app/engines/__init__.py` (`extraction_refusal` gives Yu-ris a refusal naming Extract with bundled tools; keep BGI's `NOTHING_TO_EXTRACT` text unchanged), and the yuris adapter module if the refusal constant lives there.
- Test: `backend/tests/engines/yuris/test_yuris_extract_job.py` (new, shaped like `tests/engines/bgi/test_extract_job.py`), `backend/tests/api/test_yuris_extract_job_api.py` (new, shaped like `tests/api/test_bgi_extract_job_api.py`), update `tests/api/test_bgi_extract_refused.py` / any test pinning the old Yu-ris refusal wording.

**Interfaces (produced):**
- `start_yuris_extract(ctx, settings) -> int`: under `_project_lock`; 409 `a run is already active` as BGI's; `check_inputs(game_path, None, None)`; 409 `no .ypf archive in the game folder` when `YurisAdapter(settings).identify` finds none (or no `is_ypf` archive); `tool_path(settings, VNTEXTPATCH)` (424 through `ToolMissing`); a `Job(stage="extract", runner={"name": "cxdec"}, scope={}, options={"extract": True, "method": "cxdec"}, log=[])`; thread `run_yuris_extract`.
- `run_yuris_extract(ctx, settings, job_id)`: the skeleton of `run_bgi_extract` with work folder `yuris-work`. Its `_extract` computes the excluded slot as `projects._import` does (`installed_patch_name` only while `_is_ours`), checks Stop between archives / scripts via the `job_runner` (reused from `bgi_extract`), calls `extract.extract_scripts` with `log` wired to `_log(..., "info", ...)`, logs `Read N messages from M scripts`, logs unreadable as `guard` with `{"unreadable": [...]}`, turns an `ImportFailed` into a `failed` log line and `done_with_errors`, writes the stage (`<rel>`, `<rel>.json` always, command list, `archives.json` with absolute paths), and copies it into `dump_dir(ctx)` keeping subfolders (refuse a symlink target as `_copy_flat` does). Then `_import_dump(..., unreadable=...)`.

- [ ] **Step 1: Tests.** A CLI fake that handles `.ybn` for the real `cx._run_tool` (for example `tests/fake_yuris_vntextpatch.py` calling `tests.fakes.fake_vntextpatch` in-process and printing its output; mind `sys.path`), wired the way `faked_tools` does in the BGI job test. Cover: writes the tree into `dump/` (`ysbin/yst00001.ybn`, `.json`, `ysbin/ysc.ybn`, `archives.json`), sets `extracted_dir`, imports, lines keep `ysbin/` paths; an unreadable script is logged and in the summary's `unreadable`; Stop mid-call ends `cancelled`, `dump/` and `extracted_dir` unchanged, no further tool spawned; game folder byte-for-byte unchanged (hash every file before and after); our installed slot not read, a slot whose hash is not ours is read; nothing readable ends `done_with_errors` with no import; a re-extraction after a translation keeps it. API: LAN without host actions gets 201; 409 while a run is active; 409 with no `.ypf`; 424 without VNTextPatch; `POST /extract` and the dump route refuse a Yu-ris project with the new refusal.
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/yuris tests/api -k "yuris or refused" -q`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `cd backend && .venv/bin/python -m pytest -n auto -q`; expect PASS.**
- [ ] **Step 5: Commit** `feat: Extract with bundled tools for a Yu-ris game, as a job`.

### Task 3: The UI treats Yu-ris like BGI

**Files:**
- Modify: `frontend/src/context.ts` (a helper, for example `extractsByJob(engine: string): boolean`, true for `bgi` and `yuris`; update the `EngineContext` comment), `frontend/src/components/projects/GetScriptsPanel.tsx` (Yu-ris gets the BGI panel with its own intro: reads the game's `.ypf` archives and each story script with VNTextPatch, saves them for import, without running the game, the game folder is not changed), `ImportPanel.tsx`, `NewProjectFlow.tsx`, `frontend/src/pages/settings/GamePage.tsx` (help text and `GetScriptsSection`), and their doc comments that say Yu-ris reads at import.
- Test: the matching `*.test.tsx` files (`GetScriptsPanel.test.tsx` line ~431 pins today's "Yu-ris gets no panel"; flip it).

- [ ] **Step 1: Tests.** Yu-ris: Get the raw scripts shows only Extract with bundled tools with the Yu-ris intro and is enabled without host actions; a new Yu-ris project auto-starts it and does not show "its raw scripts were not imported"; `needs_extraction` from `ImportPanel` shows the panel without host actions; `GamePage` shows the Get the raw scripts card and the "Set by Extract with bundled tools below." help. BGI and Kirikiri tests unchanged and passing.
- [ ] **Step 2: Run, expect FAIL.** `cd frontend && npx vitest run src/components/projects src/pages/settings`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `cd frontend && npm test && npm run build && npm run lint`; expect PASS** (lint: only the three existing `set-state-in-effect` warnings).
- [ ] **Step 5: Commit** `feat: show Extract with bundled tools for a Yu-ris project`.

### Task 4: Docs (controller)

- [ ] Update `AGENTS.md` (Yu-ris bullet and architecture paragraph: extraction is a job now; X7 in the field-check list; test counts), `docs/known-limits.md` (Yu-ris entries that mention extraction at import), `docs/handoff-detail.md` (X7 section), and the master plan's part list. Commit `docs: record X7, Yu-ris extraction as a job`.
