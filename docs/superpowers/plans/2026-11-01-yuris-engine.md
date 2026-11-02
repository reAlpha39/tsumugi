# Yu-ris as a second engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Yu-ris game imports, translates and ships a translated patch as a drop-in `.ypf`, without touching the files the game shipped.

**Architecture:** A new `backend/app/engines/yuris/` package holds the `.ypf` reader/writer and the adapter. The text layer is the already-bundled VNTextPatch, driven the way `.scn` already is (one script per call, a JSON sidecar beside each). Three shared changes land first, because BGI needs them too: `Project.engine` is set from `detect()`, `_adapter` dispatches on it, and the "is this rel a sidecar script" predicate plus the cp932 export check move into the adapter interface.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React/TypeScript, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-01-yuris-engine-design.md`.

## Global Constraints

- Every subprocess gets an argument list, never a shell.
- Nothing is ever written to the game folder except the patch archive on install, and uninstall removes only a file whose hash matches ours.
- `pac/data.ypf` and every other file the game shipped stay byte-for-byte unchanged.
- YPF entry names are `\`-separated in the archive and `/`-separated in `ExtractedFile.relative_path`; convert at both boundaries.
- The per-entry blocks between payloads are carried over verbatim and never regenerated or parsed.
- Kirikiri and BGI behaviour is unchanged; an unknown or missing `Project.engine` falls back to Kirikiri.
- Scripts are extracted one file per VNTextPatch call, never as a batch.
- Every subagent runs on sonnet.
- Do not commit `tools/VNTextPatch/names.xml`. Never `git add .` or `git commit -a`.
- Tests first (RED, GREEN); each new branch gets a passing and a failing test.

## Review Focus

1. **A `.ybn` reaching the Kirikiri export path.** Expected: it exports through the sidecar, not a 500 from `NotText`. Pinned in Task 4.
2. **An archive whose name key guesses wrong.** Expected: a named failure, never a silent half-import of mojibake names. Pinned in Task 1.
3. **A script with zero messages (108 of the 188 in the test game).** Expected: recorded as empty, not an error and not a dropped scene. Pinned in Task 5.
4. **Re-installing twice.** Expected: the second install reuses `update1.ypf` instead of taking `update2.ypf` and orphaning the first. Pinned in Task 8.
5. **An unencodable character in a translation (an em dash, an emoji).** Expected: the build fails naming the line, never ships `?`. Pinned in Task 7.

---

### Task 1: The `.ypf` reader

**Files:**
- Create: `backend/app/engines/yuris/__init__.py`, `backend/app/engines/yuris/ypf.py`
- Create: `backend/tests/engines/yuris/__init__.py`, `backend/tests/engines/yuris/test_ypf.py`
- Create: `backend/tests/helpers/ypf.py` (a test-only writer, the way `tests/helpers/xp3.py` is)

**Interfaces:**
- Produces: `YpfEntry` frozen dataclass with `name: str` (`/`-separated), `payload: bytes`, `packed: bool`, `trailer: bytes` (the per-entry block after the payload, verbatim), `file_type: int`, `name_hash: int`, `checksum: int`.
- Produces: `YpfArchive` frozen dataclass with `version: int`, `key: int`, `entries: list[YpfEntry]`.
- Produces: `read_ypf(path: Path) -> YpfArchive`, raising `YpfFormatError(str)`.
- Produces: `YpfFormatError(Exception)`.

`read_ypf` walks the directory: `YPF\0`, version, count, directory size at `0x04/0x08/0x0C`; entry size `0x12 + 4 if version >= 0x1D9 + 8 if version == 0xDE`; name length byte is `^0xFF` then swapped through `_SWAP_TABLE`; the name key is guessed from the first entry as `raw_name[-4] ^ ord('.')`; a name that will not decode as cp932 after unkeying is `YpfFormatError("cannot guess the archive's name key")`. Payloads are `zlib.decompress`ed when the packed byte is non-zero. The walk must land exactly on the stated directory size or raise.

There is no `script_key` field: the YPF-level 32-bit key is not read in this cut (see "What this plan does not cover").

- [ ] **Step 1: Write the failing tests**

```python
def test_reads_a_two_entry_archive(tmp_path):
    build_ypf(tmp_path / "data.ypf", {"ysbin/yst00001.ybn": b"YSTB" + b"\x00" * 8,
                                      "ysbin/yst00002.ybn": b"YSTB" + b"\x01" * 8})
    archive = read_ypf(tmp_path / "data.ypf")
    assert [e.name for e in archive.entries] == ["ysbin/yst00001.ybn", "ysbin/yst00002.ybn"]
    assert archive.entries[0].payload.startswith(b"YSTB")

def test_a_wrong_name_key_is_a_named_failure(tmp_path):
    path = build_ypf(tmp_path / "data.ypf", {"ysbin/yst00001.ybn": b"YSTB"}, key=0x11)
    with pytest.raises(YpfFormatError, match="name key"):
        read_ypf(path)   # names keyed with 0x11 but the header's guess lands elsewhere
```

Write `tests/helpers/ypf.py` `build_ypf(path, files: dict[str, bytes], *, version=0x1EE, key=0xFF, trailer=b"")`
first, following `tests/helpers/xp3.py`: it emits the real header layout so the reader is tested against the format,
not against itself. It is named `build_ypf`, not `write_ypf`, because Task 2 puts the production `write_ypf` in scope
of the same test file.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/yuris/test_ypf.py -v`
Expected: FAIL, `ModuleNotFoundError: app.engines.yuris.ypf`

- [ ] **Step 3: Implement `read_ypf` in `backend/app/engines/yuris/ypf.py`**

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/yuris/test_ypf.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/yuris/__init__.py backend/app/engines/yuris/ypf.py backend/tests/engines/yuris/ backend/tests/helpers/ypf.py
git commit -m "feat: read Yu-ris YPF archives"
```

---

### Task 2: The `.ypf` writer

**Files:**
- Modify: `backend/app/engines/yuris/ypf.py`
- Modify: `backend/tests/engines/yuris/test_ypf.py`

**Interfaces:**
- Produces: `write_ypf(path: Path, entries: list[YpfEntry], *, version: int, key: int) -> None`
- Consumes: `YpfEntry`, `read_ypf` from Task 1.

The writer emits a fresh archive: header, directory, then each payload with its `trailer` appended. Offsets are computed from the header's own directory size. Payloads are re-compressed with `zlib.compress` when `packed`. Names are `\`-separated in the archive. `name_hash` and `checksum` are written through unchanged.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_written_archive_reads_back_identically(tmp_path):
    entries = [YpfEntry(name="ysbin/yst00001.ybn", payload=b"YSTB" + b"\x00" * 8, packed=True,
                        trailer=b"\x00\x04\x00\x00\x05\x00\x00\x00" + b"\xaa" * 16,
                        file_type=0, name_hash=0, checksum=0)]
    write_ypf(tmp_path / "out.ypf", entries, version=0x1EE, key=0xFF)
    back = read_ypf(tmp_path / "out.ypf")
    assert back.entries[0].name == "ysbin/yst00001.ybn"
    assert back.entries[0].payload == b"YSTB" + b"\x00" * 8
    assert back.entries[0].trailer == entries[0].trailer   # carried, never regenerated

def test_the_trailer_survives_a_round_trip(tmp_path):
    ...  # two entries, distinct trailers, both read back byte-for-byte
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/yuris/test_ypf.py -k written -v`
Expected: FAIL, `ImportError: cannot import name 'write_ypf'`

- [ ] **Step 3: Implement `write_ypf` in `backend/app/engines/yuris/ypf.py`**

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/yuris/test_ypf.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/yuris/ypf.py backend/tests/engines/yuris/test_ypf.py
git commit -m "feat: write Yu-ris YPF archives"
```

---

### Task 3: `Project.engine` is set and used

**Files:**
- Modify: `backend/app/projects.py` (`create_project`, signature and body)
- Modify: `backend/app/api/projects.py` (the create route and `_checked_adapter`)
- Modify: `backend/app/patching.py:24` (`_adapter`), `:52` (`collect_exports`), `:86` (`build`), `:102` (`install`)
- Modify: `backend/app/engines/base.py` (`EngineAdapter`, two new abstract members)
- Modify: `backend/app/engines/kirikiri/adapter.py` (implement them)
- Test: `backend/tests/test_projects_store.py`, `backend/tests/api/test_projects_api.py`, `backend/tests/test_patching.py`

**Interfaces:**
- Produces: `create_project(settings, *, title, game_path, extracted_dir, game_exe, engine: str = "kirikiri") -> ProjectContext`
- Produces: `patching._adapter(settings: Settings, engine: str | None) -> EngineAdapter`
- Produces: `EngineAdapter.is_sidecar(rel: str) -> bool` (Kirikiri: `rel.lower().endswith(".scn")`)
- Produces: `EngineAdapter.patch_filename() -> str` (Kirikiri: `"patch.xp3"`)
- Produces: `patching.adapter_for(engine: str | None) -> type[EngineAdapter]` — the registry mapping, so `patching` never imports a concrete adapter.

`_adapter(settings, engine)` returns `adapter_for(engine)(settings)`, where an unknown or `None` engine gives `KirikiriAdapter`. `collect_exports` takes the adapter and calls `adapter.is_sidecar(rel)` instead of `is_scn`. `build` passes `project.engine`; `install` resolves the artefact as `ctx.dir / "build" / _adapter(settings, project.engine).patch_filename()`.

- [ ] **Step 1: Write the failing tests**

```python
def test_create_project_records_the_engine(tmp_path, settings):
    ctx = create_project(settings, title="T", game_path=tmp_path, extracted_dir=None, game_exe=None, engine="yuris")
    with ctx.Session() as db:
        assert db.get_one(Project, ctx.slug).engine == "yuris"

def test_an_unknown_engine_falls_back_to_kirikiri(settings):
    assert isinstance(patching._adapter(settings, "nope"), KirikiriAdapter)
    assert isinstance(patching._adapter(settings, None), KirikiriAdapter)

def test_install_looks_for_the_engines_own_artefact_name(tmp_path, ...):
    ...  # a yu-ris project whose build holds patch.ypf installs instead of "build the patch first"
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_projects_store.py -k engine -v`
Expected: FAIL, `TypeError: create_project() got an unexpected keyword argument 'engine'`

- [ ] **Step 3: Implement the engine plumbing**

The create route passes the detected adapter's engine name (add `EngineAdapter.engine_name() -> str`, `"kirikiri"` for Kirikiri) from `_checked_adapter`'s `detect()`. Re-detection on later imports corrects a row whose engine changed; `_checked_adapter` already runs `detect()` and discards it.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_projects_store.py tests/api/test_projects_api.py tests/test_patching.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/projects.py backend/app/api/projects.py backend/app/patching.py backend/app/engines/base.py backend/app/engines/kirikiri/adapter.py backend/tests/
git commit -m "feat: choose the engine adapter from Project.engine"
```

---

### Task 4: The sidecar predicate replaces `is_scn` in the export

**Files:**
- Modify: `backend/app/patching.py` (`collect_exports`)
- Test: `backend/tests/test_patching.py`

**Interfaces:**
- Consumes: `EngineAdapter.is_sidecar` from Task 3.

- [ ] **Step 1: Write the failing test**

```python
def test_a_binary_sidecar_script_does_not_crash_the_export(yuris_project_with_lines):
    messages = collect_exports(db, project)   # a .ybn rel, which decode_script would reject
    assert messages  # exported through the sidecar path, not NotText
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_patching.py -k binary_sidecar -v`
Expected: FAIL, `NotText`

- [ ] **Step 3: Replace `is_scn(rel)` with the adapter's `is_sidecar(rel)` in `collect_exports`**

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_patching.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/patching.py backend/tests/test_patching.py
git commit -m "fix: export a sidecar script through its adapter"
```

---

### Task 5: The Yu-ris adapter imports a game

**Files:**
- Create: `backend/app/engines/yuris/adapter.py`
- Modify: `backend/app/engines/__init__.py` (`ADAPTERS`)
- Test: `backend/tests/engines/yuris/test_yuris_import.py`

**Interfaces:**
- Consumes: `read_ypf` (Task 1), `EngineAdapter` (Task 3).
- Produces: `YurisAdapter(settings)` with `engine_name() -> "yuris"`, `is_sidecar(rel) -> rel.lower().endswith(".ybn")`, `patch_filename() -> "patch.ypf"`.

`identify` returns true when the folder or one of its subfolders holds a `*.ypf` whose header parses as YPF and an `.exe` is present. `import_scripts` finds the archives holding `.ybn` entries (probing entries, not trusting the name `data`), reads each with `read_ypf`, and stages each script with its JSON sidecar. Scripts are extracted **one VNTextPatch call per file**; a script yielding zero messages is recorded as empty, not an error. Speaker comes from the JSON `name` field onto `speaker_raw`; `scn.to_kag` is **not** used, and the message is the JSON `message` verbatim. `needs_unencrypted_dll` is `False`, `blank_lines` is `None`.

- [ ] **Step 1: Write the failing tests**

```python
def test_identify_finds_an_archive_in_a_subfolder(tmp_path):
    (tmp_path / "pac").mkdir()
    write_ypf(tmp_path / "pac" / "data.ypf", {"ysbin/yst00001.ybn": b"YSTB"})
    (tmp_path / "game.exe").write_bytes(b"MZ")
    assert YurisAdapter(settings).identify(tmp_path)

def test_a_script_with_no_messages_is_empty_not_an_error(...):
    ...  # 2 scripts, one with zero WORD messages: both files imported, one with no lines

def test_entry_names_are_staged_with_forward_slashes(...):
    ...  # source/ holds ysbin/yst00001.ybn, never a literal backslash name

def test_a_name_in_two_archives_is_taken_from_the_later_one(...):
    ...  # two archives both holding ysbin/yst00001.ybn with different text: the later archive's wins
```

Extend `backend/tests/fakes.py` `fake_vntextpatch` to honour `.ybn` the way it honours `.scn` (its contract already is "JSON entries for a script that has them").

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/yuris/test_yuris_import.py -v`
Expected: FAIL, `ImportError: cannot import name 'YurisAdapter'`

- [ ] **Step 3: Implement `YurisAdapter.identify` and `import_scripts`**

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/yuris/ -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/yuris/adapter.py backend/app/engines/__init__.py backend/tests/engines/yuris/ backend/tests/fakes.py
git commit -m "feat: import a Yu-ris game through its YPF archive"
```

---

### Task 6: The Yu-ris adapter exports a game

**Files:**
- Modify: `backend/app/engines/yuris/adapter.py`
- Test: `backend/tests/engines/yuris/test_yuris_export.py`

**Interfaces:**
- Consumes: `write_ypf` (Task 2), the sidecar layout from Task 5.
- Produces: `YurisAdapter.export_scripts(...) -> list[Path]`, `build_patch(scripts_dir, out_dir) -> Path`.

`export_scripts` writes each script's sidecar JSON with the translated `message` and, where the line has a speaker, the `name`, then `insertlocal` per script. `build_patch` reads the exported `.ybn` files and writes `out_dir / "patch.ypf"` with `write_ypf`, carrying each entry's original `trailer`.

- [ ] **Step 1: Write the failing tests**

```python
def test_export_writes_the_translation_into_the_sidecar(...):
    ...  # insertlocal called once per script, never batched

def test_build_writes_a_patch_ypf_holding_only_changed_scripts(...):
    ...  # read_ypf(build/patch.ypf) holds the translated script and its original trailer
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/yuris/test_yuris_export.py -v`
Expected: FAIL

- [ ] **Step 3: Implement `export_scripts` and `build_patch`**

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/yuris/ -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/yuris/adapter.py backend/tests/engines/yuris/
git commit -m "feat: export a Yu-ris patch archive"
```

---

### Task 7: cp932 validation at export

**Files:**
- Modify: `backend/app/patching.py` (`build`, before `export_scripts`)
- Test: `backend/tests/test_patching.py`

**Interfaces:**
- Produces: `validate_cp932(messages: dict[str, list[ExportMessage]]) -> None`, raising `ValueError` naming the line ids.

- [ ] **Step 1: Write the failing test**

```python
def test_an_unencodable_character_fails_the_build_naming_the_line(...):
    ...  # a translation holding "\u2014" raises ValueError mentioning the line id
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_patching.py -k unencodable -v`
Expected: FAIL

- [ ] **Step 3: Implement `validate_cp932` and call it from `build`**

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_patching.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/patching.py backend/tests/test_patching.py
git commit -m "feat: refuse to build a patch with text cp932 cannot encode"
```

---

### Task 8: Install and uninstall the patch archive

**Files:**
- Modify: `backend/app/engines/yuris/adapter.py`
- Test: `backend/tests/engines/yuris/test_yuris_patch.py`

**Interfaces:**
- Produces: `YurisAdapter.install_patch(...) -> InstallResult`, `uninstall_patch(...) -> None`.

Two arms, as Kirikiri has: reuse `installed_name` when the file still hashes to `installed_sha`, else take the lowest free `update1.ypf` … `update9.ypf` in the game root **or** `pac/` (whichever holds the existing slot), and fail loudly when all nine are taken by files that are not ours. Uninstall deletes only a file whose hash matches.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_second_install_reuses_its_own_slot(...):
    ...  # install, install again, exactly one updateN.ypf exists and it is update1.ypf

def test_install_refuses_when_every_slot_is_someone_elses(...):
    ...  # nine foreign files -> InstallConflict

def test_uninstall_leaves_a_foreign_update1_ypf_alone(...):
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/yuris/test_yuris_patch.py -v`
Expected: FAIL

- [ ] **Step 3: Implement `install_patch` and `uninstall_patch`**

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/yuris/ -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/yuris/adapter.py backend/tests/engines/yuris/
git commit -m "feat: install a Yu-ris patch into an update slot"
```

---

### Task 9: The UI stops claiming every game is Kirikiri

**Files:**
- Modify: `frontend/src/components/setup/NewProjectFlow.tsx:118` (the help text naming `.xp3`)
- Modify: `frontend/src/components/setup/GetScriptsPanel.tsx` (hide the dump/DLL copy for a non-Kirikiri engine)
- Test: the matching `*.test.tsx` files

**Interfaces:**
- Consumes: the project payload's `engine` field.

- [ ] **Step 1: Write the failing tests**

```tsx
it('does not tell a yu-ris project to look for .xp3 files', () => { ... });
it('hides the dump panel for a yu-ris project', () => { ... });
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd frontend && npx vitest run src/components/setup/ -t "yu-ris"`
Expected: FAIL

- [ ] **Step 3: Implement the copy and visibility changes**

- [ ] **Step 4: Run the tests and the build to verify they pass**

Run: `cd frontend && npx vitest run src/components/setup/ && npm run build`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/setup/
git commit -m "feat: show engine-appropriate setup copy"
```

---

### Task 10: Field check on the owner's box

**Files:** none.

- [ ] Import `あまねぇ`; the log names the archive read, 188 scripts, 80 with messages, 108 without, and 11,189 lines.
- [ ] Translate one scenario and build.
- [ ] Install, launch, confirm the English shows in-game.
- [ ] Confirm `pac/data.ypf` is unchanged; uninstall leaves no file behind; a second install reuses `update1.ypf`.
- [ ] If the game shows Japanese, copy the original `data.ypf` to `update1.ypf` to prove the override, then fall back to bundling `ypf-repacker` rather than trying more layouts.
- [ ] A game that ships an official `updateN.ypf` above our slot would shadow the patch (the highest update wins) and the patch would silently do nothing; check `あまねぇ` has no official update above the slot we take.
- [ ] Commit the master plan and `AGENTS.md` status updates.

---

## What this plan does not cover

The YPF `ScriptKey` layer: the second XOR some games apply over a script's data regions, on top of the key the script
carries itself. The test game declares no key, so there is nothing to build or test against, and guessing where it
lives would ship unverified code. It is a separate part when a second Yu-ris game with a key arrives; the spec's section
on it stands as the design when that happens.
