# KrkrPatch install path Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Kirikiri project can install its patch through crskycode's KrkrPatch loader instead of `version.dll`, chosen per project, for games such as `dc5t4lm` that reject `version.dll` ("malformed exe/dll detected").

**Architecture:** A new column `Project.install_method` (`version_dll` default, `krkrpatch`). A new module `app/engines/kirikiri/krkrpatch.py` places four files (loader, DLL, generated `KrkrPatch.json`, our plain `patch.xp3`) through the existing `loose_install` helpers, which already give per-file hash ownership, staged renames, rollback and leftover cleanup. `app/patching.py` branches to it for install, uninstall and launch; the abstract `EngineAdapter.install_patch` signature (shared by seven adapters) is not changed. Settings > Game gets a "Patch loader" card on a Kirikiri project that needs a DLL.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest (backend); React, TypeScript, vitest (frontend).

**Spec:** `docs/superpowers/specs/2026-12-13-krkrpatch-install-design.md`. Read it first; background in the AGENTS.md architecture section (Kirikiri install) and in the spec's "Why".

## Calls made in this plan

The spec's three open questions, and the rest of what the plan decides beyond it:

1. **GPL-3.0 (owner, 2026-12-13): bundle, with the source.** `tools/KrkrPatch/` holds the unmodified v1.2 release assets, `LICENSE-KrkrPatch.txt` (the GPL-3.0 text from the upstream repo) and `KrkrPatch-1.2-source.zip` (GitHub's source archive of tag `v1.2`), with a README section. Tsumugi only copies the files and runs the loader as a separate process; nothing links to it. Task 5 lands them; Tasks 1–4 do not need them (a missing tool raises `ToolMissing`, answered 424 as for any bundled tool).
2. **Locale Emulator: wrap the loader**, as the spec says (`<LE> -run <game>\KrkrPatchLoader.exe`). The field check settles whether the locale reaches the game the loader spawns; if not, a one-line follow-up drops the wrap for KrkrPatch games (see "Field check", step 4).
3. **Where the control shows:** on a Kirikiri project with `needs_unencrypted_dll`, **and also whenever the stored method is `krkrpatch`**, so a re-import that clears the flag never hides a live setting that could then not be changed back. Hidden on every other engine.
4. **No hint line under the select (owner, 2026-12-13).** The option label carries it: "KrkrPatch loader (for games that reject version.dll)". (Standing rule: no explainer lines.)
5. **The select is never disabled.** A change while a patch is installed is refused by the server (409) and `SaveRow` shows its message.
6. **Install refuses any `version.dll` or `unencrypted.xp3` in the game folder**, ours or not: under the KrkrPatch method neither can be recorded as ours, and one present means two loaders at once.
7. **A KrkrPatch file present but not recorded as ours is refused even when byte-identical to the bundled one.** `loose_install.install` alone would adopt an identical file (its crash-recovery rule) and a later Uninstall would delete a file the owner placed; `krkrpatch.install` checks first. Known limit: an install that crashed between two renames leaves a file the next Install refuses; the owner moves it out.
8. **`installed_patch_sha256` is `loose_install`'s manifest hash**, not the spec's `sha256(json.dumps(files))`. Same role (one value standing for the install); nothing compares it across methods.
9. **Uninstall dispatches on the install record** (`installed_patch_name == "krkrpatch"`), not on the current method, so it always removes what was actually placed. A file a person changed is left; its name is logged as a warning (the route still answers 204).
10. **`KrkrPatch.json` is written with `ensure_ascii=True`**, so a Japanese exe name becomes `\u` escapes; which encoding KrkrPatch reads raw text in is unverified.
11. **A KrkrPatch install needs `game_exe` set, existing, and directly in the game folder** (`bin\game.exe` is refused): the loader sits in the folder root and takes a bare file name.
12. **Re-import skips our installed `patch.xp3`.** Today `api/projects.py` excludes `installed_patch_name` when it is ours; `"krkrpatch"` names no file, so without a change our English archive would be read as the game's own. Extract jobs already skip archives named `patch*` (`extract_attempts.SKIP_PREFIXES`); nothing else reads it.

## Global Constraints

- `install_method` values, exact: `version_dll` (default) and `krkrpatch`. Column `server_default="version_dll"` so `open_db` adds it to an older database.
- Record name, exact: `installed_patch_name = "krkrpatch"`; `installed_dll` stays `False`.
- Placed file names, exact (the loader hardcodes the DLL and JSON names): `KrkrPatchLoader.exe`, `KrkrPatch.dll`, `KrkrPatch.json`, `patch.xp3`. Bundled under `tools/KrkrPatch/`.
- `KrkrPatch.json` keys and values, exact: `gameExecutableFile` (base name of `game_exe`), `gameCommandLine` `""`, `logLevel` `0`, `patchProtocols` `["arc://", "archive://"]`, `patchArchives` `["patch.xp3"]`, `patchNoProtocol` `true`.
- UI copy, exact: card title `Patch loader`; select label `Loader for the patch`; options `version.dll (built-in)` and `KrkrPatch loader (for games that reject version.dll)`; save button `Save loader`.
- Server messages, exact:
  - `uninstall the patch before changing the loader` (409)
  - `finish the dump before changing the loader` (409)
  - `KrkrPatch is for Kirikiri games only` (422)
  - `KrkrPatch needs the game exe set` (422)
  - `KrkrPatch needs the game exe directly in the game folder` (422)
  - `the game folder has a {name}; uninstall the version.dll patch or move it out first` (409)
  - `the game folder already has a {name} that is not ours; move it out first` (409, from `loose_install`'s wording)
  - `install the patch first: KrkrPatchLoader.exe is not in the game folder` (422, Launch)
  - `uninstall the patch first` (422, Install when the record names the other method)
- The `version.dll` path's behaviour, tests and messages are unchanged.
- Never touch the live `dc5t4lm` game folder: the owner's manual KrkrPatch test files are there so they can play. Only the owner runs the field check.
- Tests: `cd backend && .venv/bin/python -m pytest <file>`; frontend `cd frontend && npx vitest run <file>`. Known flakes in AGENTS.md "Known limits"; rerun before blaming a change.
- Commits: `<type>: <description>`. Work on branch `feat/krkrpatch-install` in a worktree (other sessions share this checkout). Do not push.

## Review Focus

1. **Re-import while a KrkrPatch install is in place** — our `patch.xp3` is not read as a game archive (every line `kept`, none `new`). Test in Task 3 (`test_reimport_skips_our_krkrpatch_archive`).
2. **The owner's own byte-identical `KrkrPatchLoader.exe` already in the folder** (dc5t4lm today) — Install refuses rather than adopting it, so Uninstall can never delete it. Test in Task 2 (`test_an_identical_but_unrecorded_loader_is_refused`).
3. **Changing the loader while a Kirikiri install is running** — refused 409 (the project lock is held), never a method change that strands the install's record. Test in Task 1 (`test_method_change_is_refused_while_the_project_lock_is_held`).
4. **Rebuild and Install again over our own KrkrPatch install** — the new `patch.xp3` replaces ours, the loader/DLL/JSON stay recorded, no conflict. Test in Task 2 (`test_install_again_replaces_our_own_files`).
5. **A project switched back to `version_dll` with the old KrkrPatch record still set** (hand-edited row, engine change) — Install refuses with `uninstall the patch first`; Uninstall still removes the four KrkrPatch files. Test in Task 3 (`test_uninstall_follows_the_record_not_the_method`).

---

### Task 1: `install_method` column and the PATCH route

**Files:**
- Modify: `backend/app/db/models.py` (`Project`, after `installed_files`)
- Modify: `backend/app/api/projects.py` (`ProjectPatch`, `update`)
- Test: `backend/tests/api/test_install_method_api.py` (new); `backend/tests/test_projects_store.py` (one test)

**Interfaces:**
- Produces: `Project.install_method: Mapped[str]` (`"version_dll"` | `"krkrpatch"`); `install_method` in every `project_out` reply (it is not in `_HIDDEN_COLUMNS`); `PATCH /api/projects/{slug}` accepting `{"install_method": ...}`.

- [ ] **Step 1: Write the failing tests** (use `client`, `project_slug`, `session_for` as `tests/api/test_projects_api.py` does)

```python
def test_a_project_defaults_to_version_dll(client, project_slug):
    assert client.get(f"/api/projects/{project_slug}").json()["install_method"] == "version_dll"

def test_the_method_can_be_set_and_set_back(client, project_slug):
    r = client.patch(f"/api/projects/{project_slug}", json={"install_method": "krkrpatch"})
    assert r.status_code == 200 and r.json()["install_method"] == "krkrpatch"
    assert client.patch(f"/api/projects/{project_slug}", json={"install_method": "version_dll"}).json()["install_method"] == "version_dll"

def test_an_unknown_method_is_422(client, project_slug):
    assert client.patch(f"/api/projects/{project_slug}", json={"install_method": "proxy"}).status_code == 422

def test_krkrpatch_is_refused_on_another_engine(client, project_slug):  # set project.engine = "bgi" first
    r = client.patch(...)
    assert r.status_code == 422 and r.json()["detail"] == "KrkrPatch is for Kirikiri games only"

@pytest.mark.parametrize("record", [{"installed_patch_name": "unencrypted.xp3"}, {"installed_dll": True},
                                    {"installed_patch_name": "krkrpatch"}])
def test_method_change_is_refused_while_a_patch_is_installed(client, project_slug, record):
    ...  # 409, detail "uninstall the patch before changing the loader", method unchanged in the DB

def test_method_change_is_refused_during_a_dump(client, project_slug):
    ...  # dump_state = {...}: 409 "finish the dump before changing the loader"

def test_sending_the_current_method_while_installed_is_allowed(client, project_slug):
    ...  # installed_patch_name set, PATCH {"install_method": "version_dll"}: 200 (no change, nothing to refuse)

def test_method_change_is_refused_while_the_project_lock_is_held(client, project_slug):
    ...  # hold app.api.projects._import_lock(<project dir>) : 409 with detail BUSY, method unchanged

def test_a_semantic_parser_change_and_a_method_change_in_one_patch(client, project_slug):
    ...  # parser_config turning semantic_macros on + install_method krkrpatch in one body: 200, not BUSY
```

In `backend/tests/test_projects_store.py`, beside `test_open_db_adds_installed_files_to_an_older_database`:

```python
def test_open_db_adds_install_method_to_an_older_database(tmp_path):
    ...  # a project table without the column: after open_db, the project reads install_method == "version_dll"
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_install_method_api.py -v`
Expected: FAIL (`KeyError: 'install_method'` / 422 extra field ignored).

- [ ] **Step 3: Implement**

- `models.py`: `install_method: Mapped[str] = mapped_column(String, default="version_dll", server_default="version_dll")`, with a one-line comment (Kirikiri patch loader: version_dll | krkrpatch).
- `ProjectPatch.install_method: Literal["version_dll", "krkrpatch"] | None = None`.
- In `update`: when `install_method` is in `changes` and differs from the stored value, enter `_project_lock(ctx)` (409 BUSY when held), `db.refresh(project)` so the checks read state written under that lock, then refuse in this order: `krkrpatch` on `project.engine != "kirikiri"` → 422; `installed_patch_name is not None or installed_dll` → 409; `dump_state is not None` → 409. A value equal to the stored one passes without the lock. The route takes `_project_lock` at most once: when the semantic `parser_config` branch already entered it, the method change reuses it (a second non-blocking acquire would answer a spurious 409 BUSY).

- [ ] **Step 4: Run to verify they pass**, plus `tests/api/test_projects_api.py` (the column appears in `project_out`; nothing else changes).

- [ ] **Step 5: Commit** `feat: store the patch loader per project`

---

### Task 2: `krkrpatch.py`: config, install, uninstall, launch arguments

**Files:**
- Create: `backend/app/engines/kirikiri/krkrpatch.py`
- Modify: `backend/tests/conftest.py` (`fake_tools`: also write `KrkrPatch/KrkrPatchLoader.exe` = `b"MZ loader"` and `KrkrPatch/KrkrPatch.dll` = `b"MZ krkrpatch dll"`)
- Test: `backend/tests/engines/test_krkrpatch.py` (new)

**Interfaces:**
- Consumes: `app.engines.loose_install.install(files, game_path, installed_files) -> InstallResult` and `.uninstall(game_path, installed_files)`; `app.core.tools.tool_path`; `kirikiri.adapter.DLL` imported as `VERSION_DLL` (`"version.dll"`), and `OVERRIDE_ARCHIVE`.
- Produces (module constants and functions Task 3 calls):
  - `RECORD_NAME = "krkrpatch"`, `LOADER = "KrkrPatchLoader.exe"`, `KRKRPATCH_DLL = "KrkrPatch.dll"`, `CONFIG = "KrkrPatch.json"`, `PATCH = "patch.xp3"`, `FILES = (LOADER, KRKRPATCH_DLL, CONFIG, PATCH)` (never a bare `DLL`: the adapter's `DLL` is `version.dll`); bundled as `tool_path(settings, f"KrkrPatch/{name}")`.
  - `config_json(game_exe: str) -> str`
  - `install(settings: Settings, patch: Path, game_path: Path, game_exe: str | None, installed_files: dict[str, str] | None, build_dir: Path) -> InstallResult` (name `RECORD_NAME`, `dll_installed=False`, `files` = the four hashes)
  - `uninstall(game_path: Path, installed_files: dict[str, str] | None) -> list[str]` (names left because a person changed them)
  - `our_archives(game_path: Path, installed_files: dict[str, str] | None) -> frozenset[str]` (`{"patch.xp3"}` while ours, else empty)
  - `launch_args(game_path: Path, locale_emulator: str | None) -> list[str]`

- [ ] **Step 1: Write the failing tests** (a `game` folder holding `Game.exe` and `data.xp3`; a `build/patch.xp3` with known bytes; `fake_tools`)

```python
def test_config_json_holds_the_specs_fields():
    assert json.loads(config_json("DC5t4LM.exe")) == {
        "gameExecutableFile": "DC5t4LM.exe", "gameCommandLine": "", "logLevel": 0,
        "patchProtocols": ["arc://", "archive://"], "patchArchives": ["patch.xp3"], "patchNoProtocol": True}

def test_config_json_escapes_a_japanese_exe_name():
    assert "\\u" in config_json("ゲーム.exe") and json.loads(config_json("ゲーム.exe"))["gameExecutableFile"] == "ゲーム.exe"

def test_install_places_the_four_files_and_records_their_hashes(...):
    result = install(settings, patch, game, "Game.exe", None, build)
    assert result.name == "krkrpatch" and result.dll_installed is False
    assert set(result.files) == {"KrkrPatchLoader.exe", "KrkrPatch.dll", "KrkrPatch.json", "patch.xp3"}
    assert (game / "patch.xp3").read_bytes() == patch.read_bytes()
    assert all(sha256((game / n).read_bytes()) == h for n, h in result.files.items())

def test_install_again_replaces_our_own_files(...):  # Review Focus 4
    first = install(...); patch.write_bytes(b"new"); second = install(..., first.files, ...)
    assert (game / "patch.xp3").read_bytes() == b"new" and second.files["KrkrPatchLoader.exe"] == first.files["KrkrPatchLoader.exe"]

@pytest.mark.parametrize("name", ["KrkrPatchLoader.exe", "KrkrPatch.dll", "KrkrPatch.json", "patch.xp3"])
def test_a_file_that_is_not_ours_is_refused_and_nothing_is_written(name, ...):
    ...  # (game / name).write_bytes(b"theirs"): InstallConflict naming it; the other three are absent; theirs untouched

def test_an_identical_but_unrecorded_loader_is_refused(...):  # Review Focus 2
    (game / "KrkrPatchLoader.exe").write_bytes((tools / "KrkrPatch" / "KrkrPatchLoader.exe").read_bytes())
    with pytest.raises(InstallConflict): install(settings, patch, game, "Game.exe", None, build)

@pytest.mark.parametrize("name", ["version.dll", "unencrypted.xp3"])
def test_a_version_dll_install_blocks_krkrpatch(name, ...):
    ...  # InstallConflict "the game folder has a {name}; uninstall the version.dll patch or move it out first"

@pytest.mark.parametrize("exe, message", [(None, "KrkrPatch needs the game exe set"),
                                          ("bin/Game.exe", "KrkrPatch needs the game exe directly in the game folder")])
def test_the_game_exe_must_be_set_and_in_the_folder_root(exe, message, ...):
    ...  # ValueError(message); nothing written

def test_a_failed_copy_leaves_no_file(..., monkeypatch):
    ...  # make shutil.copyfile raise on the third file: no KrkrPatch file and no *.tsumugi-new left in game

def test_uninstall_removes_only_files_still_ours(...):
    result = install(...); (game / "KrkrPatch.json").write_text("{}")  # the owner edited it
    assert uninstall(game, result.files) == ["KrkrPatch.json"]
    assert sorted(p.name for p in game.iterdir()) == ["Game.exe", "KrkrPatch.json", "data.xp3"]

def test_our_archives_names_patch_xp3_only_while_ours(...): ...

def test_launch_args_run_the_loader_wrapped_by_locale_emulator_when_set(...):
    assert launch_args(game, None) == [str(game / "KrkrPatchLoader.exe")]
    assert launch_args(game, "C:/LE/LEProc.exe") == ["C:/LE/LEProc.exe", "-run", str(game / "KrkrPatchLoader.exe")]

def test_launch_args_refuse_without_the_loader(...):
    ...  # ValueError "install the patch first: KrkrPatchLoader.exe is not in the game folder"
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/test_krkrpatch.py -v`
Expected: FAIL (`ModuleNotFoundError: app.engines.kirikiri.krkrpatch`).

- [ ] **Step 3: Implement `krkrpatch.py`**

`config_json`: `json.dumps(<the six keys in the spec's order>, indent=2, ensure_ascii=True)`. `install`, in this order, before anything is written: the `game_exe` checks (`Path(game_exe).parent != Path(".")` is the folder-root test; the exe must be a file, else `ValueError(f"game executable not found: {exe}")`); the `version.dll`/`unencrypted.xp3` refusal; for each of `FILES` present in the game folder, `InstallConflict` unless its hash equals `installed_files.get(name)`; the bundled loader and DLL via `tool_path` (so `ToolMissing` comes before any write). Then write `config_json(...)` to `build_dir / CONFIG`, call `loose_install.install([(LOADER, ...), (KRKRPATCH_DLL, ...), (CONFIG, build_dir / CONFIG), (PATCH, patch)], game_path, installed_files)` and return `dataclasses.replace(result, name=RECORD_NAME)`. `uninstall`: the names in `installed_files` that are present with another hash, then `loose_install.uninstall`. `launch_args`: the loader must be a file.

- [ ] **Step 4: Run to verify they pass**, plus `tests/engines/test_loose_install.py` and `tests/engines/test_kirikiri_patch.py` (the `fake_tools` change).

- [ ] **Step 5: Commit** `feat: install a Kirikiri patch through the KrkrPatch loader`

---

### Task 3: Route install, uninstall, launch and re-import through it

**Files:**
- Modify: `backend/app/patching.py` (`_install`, `uninstall`, `launch`)
- Modify: `backend/app/api/projects.py` (the import's `excluded` set, near `name = project.installed_patch_name`)
- Modify: `docs/known-limits.md` (new section "KrkrPatch install": Calls 2, 7, 9 and the stale crash-recovery file)
- Test: `backend/tests/test_krkrpatch_patching.py` (new); `backend/tests/api/test_projects_api.py` (one test)

**Interfaces:**
- Consumes: Task 1's `Project.install_method`; Task 2's `krkrpatch.install`, `.uninstall`, `.our_archives`, `.launch_args`, `.RECORD_NAME`.
- Produces: `patching.uses_krkrpatch(project: Project) -> bool` (`engine == "kirikiri" and install_method == "krkrpatch"`).

- [ ] **Step 1: Write the failing tests** (a Kirikiri project with a built `build/patch.xp3` and a matching build policy, as `tests/test_patching.py` sets one up; `fake_tools`; `subprocess.Popen` monkeypatched to record its arguments)

```python
def test_install_with_krkrpatch_records_the_four_files(...):
    patching.install(ctx, settings)
    # project row: installed_patch_name == "krkrpatch", installed_dll is False, set(installed_files) == the four names
    # no version.dll and no unencrypted.xp3 in the game folder, even with needs_unencrypted_dll True

def test_install_with_version_dll_is_unchanged(...):
    ...  # needs_unencrypted_dll True, method version_dll: unencrypted.xp3 + version.dll as before

def test_install_refuses_when_the_record_names_the_other_method(...):
    ...  # installed_patch_name "unencrypted.xp3" + method krkrpatch -> ValueError "uninstall the patch first"; and the reverse

def test_uninstall_follows_the_record_not_the_method(...):  # Review Focus 5
    ...  # install with krkrpatch, then set install_method "version_dll" in the row, uninstall:
    # the four files are gone; installed_patch_name None, installed_files {}, installed_dll False

def test_uninstall_logs_a_file_a_person_changed(..., caplog):
    ...  # edit KrkrPatch.json after install: it stays, its name is in a WARNING, the record is cleared

def test_launch_with_krkrpatch_runs_the_loader(...):
    ...  # Popen args == [str(game / "KrkrPatchLoader.exe")], cwd == game

def test_launch_with_krkrpatch_wraps_the_loader_in_locale_emulator(...):
    ...  # settings.locale_emulator_path set: [le, "-run", str(game / "KrkrPatchLoader.exe")]

def test_krkrpatch_on_another_engine_is_ignored(...):
    ...  # engine "bgi" with install_method "krkrpatch" (a game folder changed after): uses_krkrpatch is False
```

In `tests/api/test_projects_api.py`, beside `test_reimport_skips_our_installed_patch`:

```python
def test_reimport_skips_our_krkrpatch_archive(client, project_slug, sample_game):  # Review Focus 1
    patch = sample_game / "patch.xp3"
    write_xp3(patch, {"first.ks": ks_bytes("Ours[p]\r\n", "cp932")})
    # installed_patch_name "krkrpatch", installed_files {"patch.xp3": sha256(patch)}
    assert client.post(f"/api/projects/{project_slug}/import", json={}).json()["new"] == 0
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_krkrpatch_patching.py tests/api/test_projects_api.py -k "krkrpatch" -v`
Expected: FAIL (`AttributeError: uses_krkrpatch`; re-import reads `new == 1`).

- [ ] **Step 3: Implement**

- `_install`: after the existing guards and `check_inputs`, refuse `ValueError("uninstall the patch first")` when `installed_patch_name` is set and names the other route (`(installed_patch_name == RECORD_NAME) != uses_krkrpatch(project)`). Under `uses_krkrpatch`, call `krkrpatch.install(settings, patch, game_path, project.game_exe, project.installed_files, ctx.dir / "build")`; otherwise the adapter call as now. The record write after it is shared (`installed_dll` stays `False` for KrkrPatch).
- `uninstall`: `installed_patch_name == krkrpatch.RECORD_NAME` → `krkrpatch.uninstall(game_path, project.installed_files)`, logging each returned name with `logger.warning`; otherwise the adapter call.
- `launch`: keep the `game_exe` checks; under `uses_krkrpatch` the args come from `krkrpatch.launch_args(game_path, settings.locale_emulator_path)`.
- `api/projects.py` import: when `name == krkrpatch.RECORD_NAME`, `excluded = krkrpatch.our_archives(game_path, project.installed_files)`.
- `docs/known-limits.md`: the section above, four short bullets.

- [ ] **Step 4: Run to verify they pass**, plus `tests/test_patching.py`, `tests/api/test_patch_api.py`, `tests/test_dumping.py`, `tests/api/test_projects_api.py`.

- [ ] **Step 5: Commit** `feat: install, uninstall and launch a KrkrPatch project`

---

### Task 4: Settings > Game "Patch loader" card

**Files:**
- Modify: `frontend/src/types.ts` (`ProjectOut.install_method: 'version_dll' | 'krkrpatch'`)
- Modify: `frontend/src/services/api.ts` (`ProjectPatch` gains `install_method?: 'version_dll' | 'krkrpatch'`)
- Modify: `frontend/src/test/factories.ts` (default `install_method: 'version_dll'`)
- Modify: `frontend/src/pages/settings/GamePage.tsx` (new `LoaderSection`, rendered after `GameSection`)
- Test: `frontend/src/pages/settings/LoaderSection.test.tsx` (new)

**Interfaces:**
- Consumes: Task 1's `install_method` field and PATCH body; `updateProject(slug, body)`; `useProjectSave`, `SaveRow`, `PartCard`, `fieldLabel`, `control` from `components/settings/`; `useBaseline`/`useReportDirty` from `useDirty`.
- Produces: `export function LoaderSection({ project, onDirtyChange }: { project: ProjectOut; onDirtyChange?: (dirty: boolean) => void }): JSX.Element | null`.

- [ ] **Step 1: Write the failing tests**

```tsx
it('shows on a Kirikiri project that needs a DLL, set to version.dll', () => {
  // render LoaderSection with project({ engine: 'kirikiri', needs_unencrypted_dll: true })
  // getByRole('heading', { name: 'Patch loader' }); getByLabelText('Loader for the patch') has value 'version_dll'
  // options read 'version.dll (built-in)' and 'KrkrPatch loader (for games that reject version.dll)'
})
it('is absent on a Kirikiri project that needs no DLL', () => { /* container empty */ })
it('shows when the method is krkrpatch even without the DLL flag', () => { /* needs_unencrypted_dll false */ })
it('is absent on another engine', () => { /* engine 'bgi', needs_unencrypted_dll true: container empty */ })
it('saves the chosen loader', async () => {
  // select 'krkrpatch', click 'Save loader': updateProject called with (id, { install_method: 'krkrpatch' }); 'Saved' shown
})
it('shows the server refusal', async () => {
  // updateProject rejects with detail 'uninstall the patch before changing the loader': role alert shows it
})
it('reports unsaved changes', () => { /* onDirtyChange(true) after a change, false after Save */ })
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/pages/settings/LoaderSection.test.tsx`
Expected: FAIL (`LoaderSection` is not exported).

- [ ] **Step 3: Implement `LoaderSection`** in `GamePage.tsx`: returns `null` unless `project.engine === 'kirikiri' && (project.needs_unencrypted_dll || project.install_method === 'krkrpatch')`; a `PartCard id="loader" title="Patch loader"` holding one labelled `<select>` (class `control`) and `SaveRow label="Save loader"`. No hint line (Call 4). Render it in `GamePage` after `GameSection`, with `onDirtyChange={reportToSettings}`.

- [ ] **Step 4: Run to verify they pass**, then `npx vitest run src/pages/settings`, `npm run build`, `npm run lint` (only the three existing warnings), and `npm run build && npx playwright test e2e/layout.spec.ts -g "game"` (the Game section is already in the sweep; the seeded project shows the card only if it needs a DLL, so no layout entry is added).

- [ ] **Step 5: Commit** `feat: choose the patch loader in Settings > Game`

---

### Task 5: Bundle KrkrPatch v1.2 with its license and source

**Files:**
- Create: `tools/KrkrPatch/KrkrPatchLoader.exe`, `tools/KrkrPatch/KrkrPatch.dll` (from `https://github.com/crskycode/KrkrPatch/releases/download/v1.2/KrkrPatch_v1.2.zip`, unmodified)
- Create: `tools/KrkrPatch/LICENSE-KrkrPatch.txt` (the `LICENSE` file at tag `v1.2`)
- Create: `tools/KrkrPatch/KrkrPatch-1.2-source.zip` (`https://github.com/crskycode/KrkrPatch/archive/refs/tags/v1.2.zip`)
- Modify: `tools/README.md` (new `## KrkrPatch` section after `## xp3-brute`)
- Modify: `.gitattributes` if needed so the `.zip`, `.exe`, `.dll` are binary (check how `tools/xp3-brute` is covered; follow it)
- Test: `backend/tests/test_bundled_tools.py` (one test)

**Interfaces:**
- Produces: the two files Task 2 reads through `tool_path(settings, "KrkrPatch/<name>")`.

- [ ] **Step 1: Write the failing test**

```python
def test_krkrpatch_is_bundled_with_its_license_source_and_provenance():
    tool_dir = Path(__file__).resolve().parents[2] / "tools"
    readme = (tool_dir / "README.md").read_text(encoding="utf-8")
    sizes = {"KrkrPatchLoader.exe": 224_768, "KrkrPatch.dll": 391_680}
    for name in ("KrkrPatchLoader.exe", "KrkrPatch.dll", "LICENSE-KrkrPatch.txt", "KrkrPatch-1.2-source.zip"):
        path = tool_dir / "KrkrPatch" / name
        assert path.is_file(), name
        assert f"{hashlib.sha256(path.read_bytes()).hexdigest()}  tools/KrkrPatch/{name}" in readme, name
        if name in sizes:
            assert path.stat().st_size == sizes[name], name
    assert "GNU GENERAL PUBLIC LICENSE" in (tool_dir / "KrkrPatch" / "LICENSE-KrkrPatch.txt").read_text(encoding="utf-8")
    assert "crskycode/KrkrPatch" in readme and "v1.2" in readme
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_bundled_tools.py -k krkrpatch -v`
Expected: FAIL (`KrkrPatchLoader.exe` not a file).

- [ ] **Step 3: Download into a fresh scratch folder, unzip there, copy the four files in.** Stop and tell the owner if either binary's size differs from the spec's (224,768 and 391,680 bytes): the release asset changed. Write the README section: upstream repo and tag `v1.2` (published 2026-02-25), GPL-3.0 (`LICENSE-KrkrPatch.txt`), "the author's prebuilt release asset, unmodified, not our build", the source archive of the same tag beside it, what it does in one sentence (a loader that injects `KrkrPatch.dll` into the game and serves reads from a plain `patch.xp3`; used for Kirikiri games that reject `version.dll`), and a `shasum -a 256` block of the four files in the house format.

- [ ] **Step 4: Run to verify it passes**, then the full backend suite: `cd backend && .venv/bin/python -m pytest -n auto` (expected: the nine known Siglus failures and `test_xp3_brute_is_bundled_with_its_license_and_provenance` only).

- [ ] **Step 5: Update AGENTS.md** ("Where the plan stands": a short entry for this part, branch, test counts, field check outstanding; the Engine layer paragraph: one sentence on `krkrpatch.py` and `install_method`) **and commit** `feat: bundle KrkrPatch v1.2 with its license and source`

---

## Field check (the owner, on the Windows box, after merge and deploy)

Agents do not touch `dc5t4lm`'s game folder. Order matters: the live row still records the old `version.dll` install (`unencrypted.xp3`, `installed_dll` True) and the owner's manual KrkrPatch files are in the folder.

1. Hash `DC5t4LM.exe` and `data.xp3`. On `dc5t4lm`, Uninstall (version.dll mode): it removes our `unencrypted.xp3` and leaves the manual KrkrPatch files. Hash the manual `KrkrPatchLoader.exe` and `KrkrPatch.dll` and compare them with the README's SHA-256 lines (report a difference before going on: the bundled bytes are not the ones tested in game). Then move the manual `KrkrPatchLoader.exe`, `KrkrPatch.dll`, `KrkrPatch.json` and `patch.xp3` out (Install refuses each while present: check one refusal first).
2. Settings > Game: the Patch loader card shows; pick the KrkrPatch loader, Save. Install: the four files appear, no `version.dll` or `unencrypted.xp3`. Try switching back: refused with "uninstall the patch before changing the loader".
3. Launch (Locale Emulator off): the game starts through `KrkrPatchLoader.exe`, dialogue in English, no "malformed exe/dll detected".
4. Set Locale Emulator in Settings > Host and access, Launch again: the game still starts and shows English with Japanese text intact (the locale reached the spawned game). If it fails or text is garbled, report it: the follow-up drops the `-run` wrap for KrkrPatch games (`krkrpatch.launch_args` ignores the LE path) and records it in `docs/known-limits.md`.
5. Uninstall: exactly the four files go; the exe and `data.xp3` hashes match step 1. Switching the loader is allowed again.
6. On `dc5` or `dc5fl`: the card shows version.dll, Install, Launch and Uninstall work as before.
7. Settings > Game in Light and Dark at 896 and 1440 px: the card on `dc5t4lm`, absent on a BGI project (`hpywkd`).
