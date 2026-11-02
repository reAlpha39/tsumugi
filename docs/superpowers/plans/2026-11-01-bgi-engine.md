# BGI/Ethornell Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A BGI/Ethornell game imports, translates, exports and installs like a Kirikiri project, with every story script imported and nothing silently dropped.

**Architecture:** A new `BgiAdapter` in `backend/app/engines/bgi/` implementing the existing `EngineAdapter` ABC, registered in `ADAPTERS`. It reuses the `.scn` sidecar pattern (VNTextPatch `extractlocal`/`insertlocal`) rather than the `.ks` parser, and installs by copying loose scripts into the game folder. `Project.engine` starts being written so `patching._adapter()` can pick the right adapter.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React/TypeScript, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-01-bgi-engine-design.md`.

**Already done before this plan starts:** the VNTextPatch fork adding the six missing BGI opcodes is built, verified and
committed at `D:\Code\oss\VNTranslationTools`, branch `tsumugi/bgi-opcodes` (commit `cb53d2e`), and the resulting
`VNTextPatch.Shared.dll` is installed in `tools/VNTextPatch/`. Its provenance is in `tools/README.md`. No task here
rebuilds it; Task 9 only verifies the note.

## Global Constraints

- Every subprocess gets an argument list, never a shell.
- Never write to the game folder except during install/uninstall.
- `extractlocal` is **all-or-nothing**: one unreadable script aborts the batch and writes no JSON for any file. Call it **one file per call**, always.
- BGI scripts are Shift-JIS. Every string leaving the export is validated against cp932 first; an unencodable string fails the build naming the lines.
- Kirikiri behaviour must not change: no edit to `engines/kirikiri/*` except where a task says so explicitly.
- Every subagent runs on sonnet.
- Do not commit `tools/VNTextPatch/names.xml`. Never `git add .` or `git commit -a`.
- Tests first (RED, GREEN); each new branch gets a passing and a failing test.
- Engine ids are lowercase strings in `Project.engine`: `"kirikiri"`, `"bgi"`.

## Review Focus

1. **A BGI message containing a literal `\n` or `\r\n`** (two exist in the test games). Expected: it survives import and export as a real break. BGI's break is a newline; `[r]` is a Kirikiri token and must never be written. Pinned in Task 5.
2. **A translation containing `–` (en dash), `é`, or an emoji.** Expected: the build fails naming the lines. VNTextPatch otherwise writes `?` or produces a file it cannot read, both with exit code 0. Pinned in Task 6.
3. **A game whose archive holds one unreadable script.** Expected: the other scripts still import, and the run names the ones it could not read. Pinned in Task 3.
4. **A second import after lines are translated.** Expected: translations survive, exactly as for Kirikiri. Pinned in Task 4.
5. **Two archives holding the same entry name** (73 such names in Happy Weekend). Expected: a deterministic winner, not a failed import. Pinned in Task 3.

---

### Task 1: Detect BGI and record the engine

**Files:**
- Create: `backend/app/engines/bgi/__init__.py` (empty), `backend/app/engines/bgi/adapter.py`
- Modify: `backend/app/engines/__init__.py`, `backend/app/projects.py:41-84` (`create_project`)
- Test: `backend/tests/engines/bgi/test_detect.py`

**Interfaces:**
- Consumes: `EngineAdapter` from `app.engines.base`.
- Produces: `BgiAdapter(settings)` with `identify(game_path: Path) -> bool`; `bgi_archives(game_path: Path) -> list[Path]` returning every `BURIKO ARC20` archive in the folder or one level down, sorted by path; `create_project` gains no new parameter but writes `Project.engine` from `detect()`.

- [ ] **Step 1: Write the failing tests**

`backend/tests/engines/bgi/test_detect.py`:

```python
def test_identifies_a_bgi_game_with_archives_in_a_subfolder(tmp_path):
    # root holds the exe and system.arc; story archives are in Archive/
    (tmp_path / "game.exe").write_bytes(b"MZ")
    (tmp_path / "system.arc").write_bytes(ARC20_HEADER + b"\x00" * 8)
    (tmp_path / "Archive").mkdir()
    (tmp_path / "Archive" / "data01000.arc").write_bytes(ARC20_HEADER + b"\x00" * 8)
    assert BgiAdapter(settings).identify(tmp_path) is True

def test_does_not_identify_a_folder_without_a_buriko_archive(tmp_path):
    (tmp_path / "game.exe").write_bytes(b"MZ")
    assert BgiAdapter(settings).identify(tmp_path) is False

def test_does_not_identify_a_buriko_archive_with_no_exe(tmp_path):
    (tmp_path / "data01000.arc").write_bytes(ARC20_HEADER + b"\x00" * 8)
    assert BgiAdapter(settings).identify(tmp_path) is False

def test_kirikiri_still_wins_a_folder_with_both(tmp_path):
    # a .xp3 folder must keep detecting as kirikiri, whatever else is present
    ...

def test_create_project_writes_the_detected_engine(...):
    # a bgi game folder -> Project.engine == "bgi"; a kirikiri one -> "kirikiri"
```

where `ARC20_HEADER = b"BURIKO ARC20"`.

- [ ] **Step 2: Run to verify failure**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/bgi/test_detect.py -v`
Expected: FAIL, `ModuleNotFoundError: app.engines.bgi`

- [ ] **Step 3: Implement**

`bgi/adapter.py`: `BGI_MAGIC = b"BURIKO ARC20"`; `bgi_archives` globs `*.arc` and `*/*.arc`, keeps those whose first 12 bytes are `BGI_MAGIC`, returns them sorted. `identify` returns `bool(bgi_archives(game_path)) and any(p.suffix.lower() == ".exe" for p in game_path.iterdir())`.

`engines/__init__.py`: append `BgiAdapter` to `ADAPTERS` **after** `KirikiriAdapter`, so a folder with both keeps detecting as Kirikiri.

`projects.create_project`: compute `engine = type(detect(settings, game_path)).engine_id if ...` — simplest is to add a class attribute `engine_id = "bgi"` / `"kirikiri"` to each adapter and pass `engine=detected.engine_id` into `Project(...)`. `detect` returns an instance, so reuse it rather than calling twice.

- [ ] **Step 4: Run to verify pass**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/bgi/test_detect.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/bgi backend/app/engines/__init__.py backend/app/projects.py backend/tests/engines/bgi/test_detect.py
git commit -m "feat: detect BGI/Ethornell games and record the engine"
```

---

### Task 2: Bundle a BGI test fixture and a fake GARbro mode (fixtures are a controller step)

**Files:**
- Create: `backend/tests/fixtures/bgi/` — `make_arc.py` (writes a synthetic `BURIKO ARC20` archive from a dict of name→bytes), plus four committed files: `scene_a.bgi`, `scene_b.bgi`, `scene_a.json`, `scene_b.json`.
- Modify: `backend/tests/fake_garbro.py` (it is driven by the `FAKE_GARBRO_PLAN` JSON file — see its docstring — so a BGI archive needs no code change: the plan maps the archive name to `{"entries": {"<name>": <bytes>}}`, and the fake already writes each requested entry under the current directory and prints `<size> [<hex offset>] <name>` for a listing. Only extend it if a test needs the fake to report a non-`BurikoCompiledScript` first entry.)
- Test: `backend/tests/engines/bgi/test_fixture.py`

**Interfaces:**
- Produces: `make_arc(entries: dict[str, bytes]) -> bytes`; fixture files `scene_a.bgi`, `scene_b.bgi` (each a real `BurikoCompiledScriptVer1.00` blob with known messages) and `scene_a.json`, `scene_b.json` (the JSON VNTextPatch produces for them). The fake needs no new mode; see the Modify line.

**Controller step, before the implementer starts:** the four fixture files are generated **on the owner's Windows box**
from a real game — copy two small scripts out of
`E:\OFFICELOVE\トリプルペアリング -Triple Pairing-\Archive\data01520.arc` with GARbro, then run
`tools/VNTextPatch/VNTextPatch.exe extractlocal` to get their JSON. Commit those four files, then hand Task 2 to the
implementer. Do not synthesise `.bgi` bytes by hand: the format is disassembled bytecode, and a hand-made one would
test nothing.

- [ ] **Step 1: Write the failing test**

```python
def test_fake_garbro_extracts_a_bgi_archive(tmp_path):
    archive = tmp_path / "data01000.arc"
    archive.write_bytes(make_arc({"scene_a": FIXTURES["scene_a.bgi"]}))
    run = fake_run()
    attempt_files = fake_garbro.extract(archive, tmp_path / "out")
    assert (tmp_path / "out" / "scene_a").read_bytes() == FIXTURES["scene_a.bgi"]
```

- [ ] **Step 2: Run to verify failure** — `pytest tests/engines/bgi/test_fixture.py -v`, expect `ImportError`/`AttributeError`.

- [ ] **Step 3: Implement `make_arc` and the fake's BGI mode.** `make_arc` writes `BGI_MAGIC`, a little-endian u32 count, then 128-byte entries: 64-byte NUL-padded name, 8 zero bytes, two u32 at offset 96 (relative offset, size), 8 zero bytes for the hash fields, 16 zero bytes. Entry data follows the index, offsets relative to the end of the index.

- [ ] **Step 4: Run to verify pass.**

- [ ] **Step 5: Commit** `test: add BGI fixtures and a fake GARbro mode`.

---

### Task 3: Archive selection and extraction, one file per VNTextPatch call

**Files:**
- Create: `backend/app/engines/bgi/extract.py`
- Modify: `backend/app/garbro.py` (`pick_scripts` currently returns `[]` for extensionless names, which is every BGI entry; add a BGI-aware picker rather than changing `pick_scripts`, whose Kirikiri behaviour two existing tests pin), `backend/app/script_check.py` (`check_scripts` accepts a BGI set)
- Test: `backend/tests/engines/bgi/test_extract.py`

**Interfaces:**
- Consumes: `bgi_archives` (Task 1), `garbro.list_command`/`extract_commands`, `scn.extract`.
- Produces:
  - `is_script_archive(settings, archive: Path, work: Path) -> bool` — decompresses the **first entry** only and checks it starts with `b"BurikoCompiledScript"`.
  - `SYSTEM_ARCHIVES = frozenset({"system.arc", "sysprg.arc", "sysgrp.arc"})`
  - `extract_scripts(settings, game_path: Path, work: Path, log: Callable[[str], None]) -> tuple[dict[str, bytes], list[str]]` — returns `{entry_name: bgi_bytes}` for every script it could read, and the names it could not, in that order.
  - `read_one(settings, bgi_bytes: bytes, work: Path) -> list[dict] | None` — runs `extractlocal` on **exactly one** file; returns the parsed JSON, or `None` when VNTextPatch could not read it. `[]` means "read fine, no strings".

- [ ] **Step 1: Write the failing tests**

```python
def test_only_archives_whose_first_entry_is_a_script_are_extracted(...)
def test_system_archives_are_skipped_by_name(...)
def test_one_unreadable_script_does_not_lose_the_others(...)   # Review Focus 3
def test_a_script_with_no_strings_returns_an_empty_list_not_none(...)
def test_duplicate_entry_names_are_resolved_by_the_later_archive(...)  # Review Focus 5
def test_the_unreadable_names_are_reported(...)
```

- [ ] **Step 2: Run to verify failure.**

- [ ] **Step 3: Implement.** Selection: for each archive not in `SYSTEM_ARCHIVES`, call `is_script_archive`; for the winners, `garbro` list then extract all entries. Deduplicate by name with the later archive winning (sort archives by name; `data01000` < `data01002`, matching Kirikiri's later-wins convention) — document that this is the assumption and that the field check confirms it. Then `read_one` per script.

**Do not batch `extractlocal`.** One file per call, in its own temp folder, cleaned after.

- [ ] **Step 4: Run to verify pass.**

- [ ] **Step 5: Commit** `feat: extract BGI story scripts one file per VNTextPatch call`.

---

### Task 4: `BgiAdapter.import_scripts`, and reporting what could not be read

**Files:**
- Modify: `backend/app/engines/bgi/adapter.py`, `backend/app/engines/base.py` (add `ImportResult.unreadable: list[str] = ()`), `backend/app/api/projects.py` (the import route's answer)
- Test: `backend/tests/engines/bgi/test_import.py`, `backend/tests/api/test_import_unreadable.py`

**Interfaces:**
- Consumes: `extract_scripts` (Task 3), `ExtractedMessage`/`ExtractedFile`/`ImportResult`, `promote_source`.
- Produces: `BgiAdapter.import_scripts(...) -> ImportResult` where each `ExtractedFile.relative_path` is `<entry_name>.bgi`, `source_sha256` is the sha256 of the `.bgi` bytes, and each message is `ExtractedMessage(ordinal=index, line_type="dialogue" if name else "narration", speaker_raw=name, source_raw=message, source_hash=scn.entry_hash(name, message))`. The import route's JSON answer gains `"unreadable": [<entry names>]`, present for every engine (empty for Kirikiri), so the anti-goal "never claim success while dropping a scene" is visible in the API.

- [ ] **Step 1: Write the failing tests**

```python
def test_messages_keep_their_speaker_and_type(...)          # name -> dialogue/speaker_raw; no name -> narration
def test_source_raw_is_the_message_verbatim(...)            # no KAG masking: "「a[b]」" stays byte-identical
def test_the_sidecar_json_is_staged_beside_the_script(...)  # source/<name>.bgi and source/<name>.bgi.json
def test_unreadable_scripts_are_reported_and_the_rest_import(...)   # Review Focus 3
def test_the_import_answer_lists_unreadable_scripts(...)   # the route surfaces result.unreadable
def test_a_reimport_keeps_translations(...)                 # Review Focus 4
def test_import_failure_leaves_source_untouched(...)        # workdir/source never partially written
```

- [ ] **Step 2: Run to verify failure.**

- [ ] **Step 3: Implement**, mirroring `KirikiriAdapter._stage_scn_files` but writing the JSON sidecar as `<rel>.json` next to the staged `<rel>` and staging into `workdir/source.new`, renamed by `promote_source` only after the DB commit (the route already does that). The route's answer dict already merges `asdict(summary)` and `needs_unencrypted_dll`; add `unreadable` the same way.

- [ ] **Step 4: Run to verify pass.**

- [ ] **Step 5: Commit** `feat: import BGI scripts through the scn sidecar path`.

---

### Task 5: Export, with a real newline as the break

**Files:**
- Modify: `backend/app/engines/bgi/adapter.py`, `backend/app/patching.py` (`collect_exports`: `is_scn(rel)` becomes a check that covers `.bgi`; `_adapter()` picks by `Project.engine`)
- Test: `backend/tests/engines/bgi/test_export.py`

**Interfaces:**
- Consumes: `ExportMessage`, `scn.insert`.
- Produces: `BgiAdapter.export_scripts(workdir, config, messages, out_dir) -> list[Path]`; `BGI_BREAK = "\r\n"`; `wrap_for_export(text, width)` is **not** used for BGI — a new `wrap_bgi(text: str, width: int) -> str` joins with `BGI_BREAK` instead of `[r]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_export_replaces_only_translated_messages(...)
def test_a_wrapped_message_uses_a_real_newline_not_the_r_token(...)   # Review Focus 1
def test_an_existing_newline_in_a_message_survives_a_round_trip(...)  # Review Focus 1
def test_a_stale_hash_fails_the_export(...)
def test_collect_exports_sends_bgi_lines_to_the_bgi_adapter(...)
def test_a_kirikiri_project_still_gets_the_kirikiri_adapter(...)
```

- [ ] **Step 2: Run to verify failure.**

- [ ] **Step 3: Implement.** `wrap_bgi` reuses `wrap.wrap_lines` and joins with `BGI_BREAK`. `_adapter(settings, engine)` takes the engine string; every caller passes `project.engine`. Keep `is_scn` untouched for Kirikiri and add `is_bgi(rel)`.

- [ ] **Step 4: Run to verify pass.**

- [ ] **Step 5: Commit** `feat: export BGI scripts with a real newline break`.

---

### Task 6: Shift-JIS validation at build time

**Files:**
- Create: `backend/app/engines/bgi/encoding.py`
- Modify: `backend/app/engines/bgi/adapter.py` (`export_scripts` validates before writing)
- Test: `backend/tests/engines/bgi/test_encoding.py`

**Interfaces:**
- Produces: `unencodable(messages: dict[str, list[ExportMessage]]) -> list[tuple[str, int]]` returning `(relative_path, ordinal)` for every exported body cp932 cannot represent; `BgiAdapter.export_scripts` raises `ValueError` listing them.

- [ ] **Step 1: Write the failing tests**

```python
def test_en_dash_is_rejected(...)          # "–" raises UnicodeEncodeError under cp932
def test_emoji_is_rejected(...)
def test_ellipsis_and_curly_quotes_are_accepted(...)   # "…" and "“ ”" do encode
def test_the_error_names_every_offending_line(...)
def test_nothing_is_written_when_validation_fails(...)  # Review Focus 2
```

- [ ] **Step 2: Run to verify failure.**

- [ ] **Step 3: Implement** with `text.encode("cp932")` in a `try/except UnicodeEncodeError`. Validate the **wrapped** text, since that is what is written.

- [ ] **Step 4: Run to verify pass.**

- [ ] **Step 5: Commit** `feat: refuse BGI exports that Shift-JIS cannot encode`.

---

### Task 7: Install and uninstall loose scripts

**Files:**
- Modify: `backend/app/engines/bgi/adapter.py`, `backend/app/patching.py` (`install`/`uninstall` no longer assume `patch.xp3`), `backend/app/db/models.py` (`Project.installed_files: dict` JSON column)
- Test: `backend/tests/engines/bgi/test_install.py`

**Interfaces:**
- Consumes: `InstallResult`.
- Produces: `BgiAdapter.build_patch(scripts_dir, out_dir) -> Path` returns the **folder**; `install_patch(patch: Path, game_path, ...) -> InstallResult` copies each `<entry>.bgi` to `game_path/<entry>` and returns `InstallResult(name=f"{n} files", sha256=<sha of the sorted name+hash manifest>, dll_installed=False)`; `uninstall_patch` deletes only files whose current sha256 matches the recorded one.

`Project.installed_files` is `{"<entry name>": "<sha256>"}`. `open_db` picks the column up like every other.

- [ ] **Step 1: Write the failing tests**

```python
def test_install_copies_each_script_under_its_entry_name(...)
def test_install_refuses_when_the_game_folder_has_a_matching_loose_file_that_is_not_ours(...)
def test_uninstall_removes_only_our_files(...)
def test_uninstall_leaves_a_file_the_user_changed(...)
def test_install_records_a_hash_per_file(...)
```

- [ ] **Step 2: Run to verify failure.**

- [ ] **Step 3: Implement.** `build/` holds the scripts; install reads `build/scripts/*`. The `.bgi` suffix is stripped for the on-disk name, because archive entries are extensionless.

- [ ] **Step 4: Run to verify pass.**

- [ ] **Step 5: Commit** `feat: install BGI patches as loose scripts`.

---

### Task 8: Engine-aware UI copy, and showing unreadable scripts

**Files:**
- Modify: `frontend/src/pages/*` and `frontend/src/components/*` wherever the dump/DLL/`.xp3` copy appears (grep `unencrypted.dll`, `Dump by playing`, `patch.xp3`); the import result panel for the `unreadable` list
- Test: the nearest existing Vitest file for each component touched

**Interfaces:**
- Consumes: `Project.engine` (already on the API payload) and the import answer's `unreadable` (Task 4).
- Produces: no new API. A BGI project hides Dump by playing, the DLL notice and `.xp3` wording; an import that could not read scripts shows them, named, as a warning — not as success.

- [ ] **Step 1: Write the failing tests** — one per component: `it("hides the dump and DLL copy for a bgi project")`, `it("lists the scripts an import could not read")`.
- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement** with the existing conditional patterns in each component.
- [ ] **Step 4: Run `npm test` and `npm run build`.**
- [ ] **Step 5: Commit** `feat: hide Kirikiri-only copy for BGI projects and show unreadable scripts`.

---

### Task 9: Documentation and provenance

**Files:**
- Modify: `AGENTS.md` (engine list, `Project.engine` now written, BGI limits), `docs/handoff-detail.md`, `docs/known-limits.md`, `tools/README.md` (already holds the VNTextPatch fork note from the fork commit — verify it matches `D:\Code\oss\VNTranslationTools` branch `tsumugi/bgi-opcodes`).

- [ ] **Step 1: Write the notes** — the six opcodes and why, one-file-per-call, the archive-probe rule, duplicate-name precedence being an assumption, loose-file install being unverified until the field check.
- [ ] **Step 2: Commit** `docs: BGI engine notes and limits`.

---

## Field check (owner's box)

1. Import `E:\Sharing\ハッピーウィークエンド_Ver101` and `E:\OFFICELOVE\トリプルペアリング -Triple Pairing-`.
2. Confirm no script is reported unreadable (the fork makes all 331 readable) and that `com03`/`com04`/`nasuka_01` appear with text.
3. Translate one archive's worth, build, install, launch.
4. Confirm the translated text shows in-game; if it does not, try `Archive\` as the install subfolder before falling back to bundling a packer.
5. Uninstall; confirm the game is Japanese again with no leftovers.
