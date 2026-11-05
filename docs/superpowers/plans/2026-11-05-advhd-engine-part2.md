# AdvHD engine, part 2: export, build, install, and the two odd scripts

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A translated AdvHD project builds a patch (its script archives repacked with the English `.ws2` scripts), installs it over the game's archives with each original kept beside it, uninstalls cleanly, re-extracts from the originals while a patch is installed, and reads 虜ノ桜's two odd scripts.

**Architecture:** The export writes each translated script with one `insertlocal` call through the no-wrap tool copy Yu-ris already uses, then reads it back with `extractlocal` to prove the translation landed. The build repacks every archive that holds a translated script from the original archive the extraction job copied into `dump/`, carrying every other entry through byte for byte, and records each archive's original and patch hashes. Install and uninstall reuse Siglus's one-archive backup logic, first moved into a shared module, once per archive.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; the bundled VNTextPatch (tests use a fake); React/TypeScript, Vitest; C# in the VNTranslationTools fork (Task 7 only).

**Spec:** `docs/superpowers/specs/2026-11-04-advhd-engine-design.md`. Part 1's plan, `docs/superpowers/plans/2026-11-04-advhd-engine-part1.md`, says what already exists. Read both.

## Start condition

- Branch `feat/advhd-part2` from the tip of `feat/advhd-engine` (part 1 with its six review fixes, `b8d3235` or later). If part 1 has been merged into `main` by then, branch from `main` instead.
- Part 1's field check has run and part 1 is merged (or its branch is the base). Nothing it found changes this plan
  unless it showed the import itself wrong; then stop and report.
- **Task 0 (the spike) runs first and gates everything after it.** It answers whether the game reads a `.ws2` from an
  archive we rebuilt, which no part-1 check could.
- **Review stops.** After Task 1 and after Task 5, stop and report (commits, test counts, deviations), and wait for
  the go-ahead. Task 1 changes the merged Siglus engine; Task 5 is where a bug would leave a game folder half patched.
- **Task 7 is a separate run.** Do Tasks 0–6 in one run; Task 7 only when asked.

## Global Constraints

- **One `insertlocal` call per script**, never per archive, through `yuris.adapter._nowrap_settings` (the tool folder copied with `MonospaceCharactersPerLine` turned off). This departs from the spec's "one call per archive": a batch names no failing script, and the Yu-ris export already settled per script. Task 6 updates the spec line.
- **`insertlocal` exits 0 when it fails** (spec finding 3). Every written script is read back with `extractlocal`. Its entry count must equal the sidecar's, and each translated entry's `message` and `name` must equal what was written, after both sides drop a space before a CR LF (spec finding 4: the tool writes ` \n` where the source had `\n`). Otherwise the build fails naming the script.
- **A message goes back through `markup.from_plain`** with the tokens of that entry's raw sidecar message (`to_plain(entry["message"])[1]`), so a `%XS20` code comes back and a `《reading》` hint is dropped. An entry whose `name` is a `<@…>` macro keeps it: `ExportMessage.speaker` is None there, and None leaves the entry's own name.
- **The stale check** is `scn.entry_hash(entry.get("name"), entry["message"]) != m.source_hash` on the staged sidecar, raising `StaleExport(rel)`, as Yu-ris does.
- **The build rebuilds only archives holding at least one exported script**, from `workdir/source/<stem>.arc`, the original archive the extraction copied. That file's sha256 must equal the one in `archives.json`. Every entry that is not a replaced `.ws2` is carried through as `read_arc` returned it, so `write_arc` re-encodes it byte for byte (part 1 proved a rebuild of an untouched archive is byte-identical).
- **Install replaces each archive, keeping `<name>.tsumugi-orig` beside it**, made once and never overwritten, with Siglus's rules: the archive in place must be the one the patch was built from, or our last patch, and nothing else; uninstall restores only while the file in place is still ours. The rules move to `app/engines/archive_swap.py` in Task 1, Siglus calls them, and **Siglus's tests pass unchanged**.
- **`installed_files`** holds `{rel: patch sha256, rel + ".tsumugi-orig": original sha256}` for each installed archive, `rel` being the archive's path relative to the game folder with `/` separators. `installed_patch_name` is `"advhd"` and names no path. `installed_patch_sha256` is the sha256 of `json.dumps(files, sort_keys=True)`.
- `export_scripts` and `build_patch` refusals stay `RuntimeError` (the build route reads a `ValueError` as "nothing to export"); install and uninstall refusals are `InstallConflict`, or `ValueError` for a missing or stale build (422).
- Every subprocess gets an argument list. Owner's rules: tests first (RED, GREEN), immutable updates, small files, `<type>: <description>` commits, `git add` explicit paths, never `tools/VNTextPatch/names.xml`. Fixtures are invented text.
- Kirikiri, BGI, Yu-ris, Artemis and Siglus behaviour must not change. The only shared code this part edits is Siglus's install, uninstall and `original_scene_pck` (Task 1, a move with its tests as the guard).

## Review Focus

1. **A partial install.** The second of three archives refuses, or the copy fails mid-way. Expected: nothing installed and the first archive put back, with no record pointing at a file that is not ours. (Task 5)
2. **A rebuild that drops an archive.** A new build no longer touches an archive the last install replaced (every translation in it discarded). Expected: install puts that archive's original back, and the record forgets it, rather than leaving stale English in place with nothing tracking it. (Task 5)
3. **Re-extracting while installed.** Extract after an install. Expected: the job reads each `.tsumugi-orig`, `dump/` holds Japanese, and the copied originals carry the original hashes. A backup beside a file nothing in the record explains is refused, as Siglus refuses it. (Task 2)
4. **A build from a part-1 dump or a changed game.** `archives.json` has no `rel`/`sha256`, or `source/<stem>.arc` is missing or hashes differently. Expected: `RuntimeError` saying to extract again, and nothing left in `build/scripts/` that Install would take. (Task 4)
5. **A truncated or unchanged write.** `insertlocal` writes fewer entries than the sidecar, or writes the script without the translation. Expected: `RuntimeError` naming the script, and no archive built. (Task 3)

---

## File Structure

- `backend/app/engines/archive_swap.py` — new: `BACKUP_SUFFIX`, `backup_of`, `require_backup`, `check_install`, `make_backup`, `check_uninstall`, `finish_uninstall`, `original_for_read`. Siglus's backup rules, file by file, split into a check that writes nothing and an act, so a caller can check every file before changing any.
- `backend/app/engines/siglus/adapter.py` — install, uninstall and `original_scene_pck` call `archive_swap`.
- `backend/app/engines/advhd/arc.py` — `parse_arc(raw, label)` split out of `read_arc`.
- `backend/app/engines/advhd/extract.py` — reads each archive through a `read_from` callback; returns the archive bytes it read.
- `backend/app/advhd_extract.py` — copies each original archive into the stage, records `rel` and `sha256`, reads the backup while a patch is installed.
- `backend/app/engines/advhd/adapter.py` — import stages the archives and the manifest; export, build, install, uninstall.
- `backend/app/engines/advhd/export.py` — new: sidecar replacement, the `insertlocal` call, the read-back.
- `backend/app/engines/advhd/build.py` — new: repack per archive, check, record.
- `backend/tests/engines/advhd/fake_tool.py` — new: a fake `scn.run_tool` for `insertlocal` and the read-back `extractlocal`.
- `backend/tests/engines/test_archive_swap.py`, `backend/tests/engines/advhd/test_export.py`, `test_build.py`, `test_install.py` — new.
- `frontend/src/pages/PatchPage.tsx` (+ test) — the install note.
- Docs: `AGENTS.md`, `docs/handoff-detail.md`, `docs/known-limits.md`, the master plan, the spec.
- `tools/VNTextPatch/VNTextPatch.Shared.dll`, `tools/README.md` — Task 7.

---

### Task 0: Spike — does the game read a rebuilt archive? (Windows, owner launches the game)

No repo code changes. Everything here is a throwaway script in `%TEMP%`, built from part 1's code. **This task is the
one exception to "never write under `E:\`"**: it replaces one archive in the eromanga folder, keeps the original
beside it, and puts it back at the end with the hash checked.

Game: `E:\OFFICELOVE\[v53124] Ero Manga Onee-chan!! ~Damedame na Ane to no Amaama Cosplay Ecchi na Hibi~\eromanga`.
The eromanga project from part 1's field check has `dump/Rio1/01_00.ws2` and its `.json`; use those. If there is no
such project, unpack `01_00.ws2` from `Rio1.arc` with `read_arc` and read it with one `extractlocal` call.

- [ ] **Step 1: Build the spike archive in `%TEMP%\advhd-spike`** with Python, argument lists only:
  - Load `01_00.ws2.json`. Change the first three entries' `message` (keep every `name`):
    - entry 0: `SPIKE ONE: the archive was read.`;
    - entry 1: `SPIKE TWO first line\r\nSPIKE TWO second line, after a real break.`;
    - entry 2: a 120-character English sentence with no break (`SPIKE THREE ` then `long text ` repeated), to see how
      the game wraps it.
  - Write the script with one `insertlocal` call through `app.engines.yuris.adapter._nowrap_settings(load_settings())`
    and `app.engines.kirikiri.scn.run_tool`. Read it back with `extractlocal` and print entries 0–2, so the report shows
    the ` \r\n` space if the tool wrote one.
  - Repack: `entries = read_arc(game / "Rio1.arc")`, replace the `01_00.ws2` entry's data with the written script
    (`dataclasses.replace`), `write_arc(%TEMP%\advhd-spike\Rio1.arc, entries)`. Re-read it and check every other entry is
    byte-identical to the original's.
  - Print the sha256 of the game's `Rio1.arc` and of the spike archive.
- [ ] **Step 2: Put it in place.** Copy the game's `Rio1.arc` to `Rio1.arc.spike-orig` (refuse if that name already
  exists), check the copy's hash, then copy the spike archive over `Rio1.arc`.
- [ ] **Step 3: HARD STOP — wait for the owner.** Report: "Spike installed. Launch the game, start a new game (or load
  the scene `01_00` plays in), and tell me: (a) does SPIKE ONE / TWO / THREE show, (b) is there a visible space or
  gap before the break in SPIKE TWO, (c) how does SPIKE THREE wrap, (d) does the game run normally otherwise."
  Do nothing else until the owner answers.
- [ ] **Step 4: Restore.** Copy `Rio1.arc.spike-orig` back over `Rio1.arc`, check the hash equals Step 1's original
  hash, then delete `Rio1.arc.spike-orig` and `%TEMP%\advhd-spike`. Report the hash check.
- [ ] **Step 5: Gate.**
  - (a) is **no**: stop. Part 2's install design (replace the archive) is wrong; report and wait.
  - (b) is **yes** (the space shows): stop and report. Task 3's export changes before it is written.
  - Otherwise carry on with Task 1, and put the owner's answers to (a)–(d) in Task 6's known-limits and handoff
    notes.

No commit: nothing in the repo changed.

---

### Task 1: Move Siglus's backup rules into `archive_swap`

**Files:**
- Create: `backend/app/engines/archive_swap.py`
- Modify: `backend/app/engines/siglus/adapter.py` (`install_patch`, `uninstall_patch`, `original_scene_pck`, `BACKUP_SUFFIX`)
- Test: `backend/tests/engines/test_archive_swap.py`

**Base:** `main` from 2bc20ca on (the Siglus English font merge). That merge already split Siglus's install into
"check every file, then act" (`_check_scene_pck`, `_make_backup`, `_require_backup`, and the check-then-swap in
`uninstall_patch`, beside the `Gameexe.dat` plan). This task lifts those per-file pieces out as they are; it does not
reshape them.

**Interfaces:**
- Produces, in `app/engines/archive_swap.py`:
  - `BACKUP_SUFFIX = ".tsumugi-orig"`. Siglus's adapter imports it from here; `siglus.adapter.BACKUP_SUFFIX` stays importable, because tests import it.
  - `backup_of(target: Path) -> Path`: `target` with `BACKUP_SUFFIX` appended to its name.
  - `require_backup(backup: Path, original: str | None, reason: str) -> None`: Siglus's `_require_backup`, moved.
  - `check_install(target: Path, original: str, installed_sha: str | None, recorded_original: str | None, label: str) -> bool`: Siglus's `_check_scene_pck` with `label` where its messages say `Scene.pck`. It raises `InstallConflict` in exactly the same cases, writes nothing, and returns True when the backup is still to be made.
  - `make_backup(target: Path, original: str) -> None`: Siglus's `_make_backup`, moved (copy, check the copy hashes to `original`, delete it and raise `InstallConflict` if not).
  - `check_uninstall(target: Path, installed_sha: str, recorded_original: str | None, label: str) -> bool`: the check half of Siglus's `uninstall_patch`. True when the file is still ours (the backup checked with `require_backup`, so it can be restored); False when the original was put back by hand; `InstallConflict` naming `label` otherwise. Writes nothing. The caller returns early when nothing is recorded, as Siglus does today.
  - `finish_uninstall(target: Path, restore: bool, recorded_original: str | None) -> None`: the act half. `restore` moves the backup over `target` with `os.replace`; otherwise the backup is deleted only when it hashes to `recorded_original`.
  - `original_for_read(target: Path, installed_sha: str | None, label: str) -> Path`. This is `original_scene_pck`'s logic after it has found the file: the backup while ours, an `ImportFailed` when the backup is missing, and an `ImportFailed` naming the three ways out when a backup sits beside a file the record does not explain.
- Siglus keeps its own `_built_from`, `_recorded_target`, `NO_SCENE_PCK`, the whole `Gameexe.dat` plan and the `InstallResult` it returns. Its `Scene.pck` steps call the functions above with `label="Scene.pck"`, so every message reads as it does today; its `Gameexe.dat` helpers call `require_backup` and `make_backup` from here instead of their own copies.

- [ ] **Step 1: Write the failing tests** in `backend/tests/engines/test_archive_swap.py`, independent of any engine (plain files in `tmp_path`, `label="Rio1.arc"`):
  - `test_first_install_needs_a_backup_and_make_backup_copies_the_original`: the target equals the original, so `check_install` returns True and writes nothing; after `make_backup` the backup holds the original bytes.
  - `test_reinstall_needs_no_backup`: the target is our last patch and the backup is the original, so `check_install` returns False and nothing changes.
  - `test_a_target_that_is_neither_is_refused_and_untouched`: the target is a third file. `check_install` raises `InstallConflict` naming `Rio1.arc`, and no file changes.
  - `test_a_foreign_backup_is_never_overwritten`: the backup exists and is not the original. `check_install` raises, and the backup is unchanged.
  - `test_a_backup_copy_that_does_not_match_is_deleted_and_refused`: monkeypatch the copy to write other bytes; `make_backup` raises and leaves no backup.
  - `test_uninstall_restores_and_deletes_the_backup`: `check_uninstall` True, then `finish_uninstall(restore=True)` leaves the original in place and no backup.
  - `test_uninstall_after_a_hand_restore_deletes_only_our_backup`: `check_uninstall` False; `finish_uninstall` deletes a backup that hashes to the original and leaves one that does not.
  - `test_uninstall_of_a_changed_file_raises_and_changes_nothing`, `test_uninstall_with_a_missing_backup_raises`.
  - `test_original_for_read_is_the_backup_while_ours`, `test_original_for_read_is_the_file_when_not_installed`, `test_original_for_read_refuses_an_unexplained_backup`, `test_original_for_read_refuses_a_missing_backup_while_ours`.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/test_archive_swap.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.engines.archive_swap'`.

- [ ] **Step 3: Implement `archive_swap.py` by moving the bodies out of `siglus/adapter.py`**, then make Siglus call them. Take `_is_ours`, `_sha256` and `_copy_in_place` from `app.engines.yuris.adapter`, as Siglus does. Do not rewrite the logic, and keep Siglus's order of checks and acts (every file checked before any is changed; the `Gameexe.dat` rollback untouched). Drop imports Siglus no longer uses. The test is Siglus's own suite, unchanged.

- [ ] **Step 4: Run the new tests and every Siglus test**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/test_archive_swap.py tests/engines/siglus tests/api -k "siglus or swap" -v`
Expected: the new tests PASS. Every Siglus test that passed before Step 3 still passes. On a Mac, record the Siglus tests that already fail on `main` (the extract-job and `\` separator ones) as unchanged.

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/archive_swap.py backend/app/engines/siglus/adapter.py backend/tests/engines/test_archive_swap.py
git commit -m "refactor: move the one-archive backup rules out of the Siglus adapter"
```

- [ ] **Step 6: REVIEW STOP.** Report the commit, the Siglus test results before and after, and any deviation. Wait.

---

### Task 2: Keep each original archive, and read it while a patch is installed

**Files:**
- Modify: `backend/app/engines/advhd/arc.py`, `backend/app/engines/advhd/extract.py`, `backend/app/advhd_extract.py`, `backend/app/engines/advhd/adapter.py` (`import_scripts`, `_stage`)
- Test: `backend/tests/engines/advhd/test_arc.py`, `test_extract.py`, `test_extract_job.py`, `test_import.py`

**Interfaces:**
- Consumes: `archive_swap.original_for_read` (Task 1).
- Produces:
  - `arc.parse_arc(raw: bytes, label: str) -> list[ArcEntry]`. `read_arc(path)` becomes `parse_arc(path.read_bytes(), path.name)` and keeps the same errors.
  - `extract.extract_scripts(settings, game_path, work, log, run=subprocess_run, read_from: Callable[[Path], Path] = lambda p: p) -> Extracted`. Each script archive is read from `read_from(archive)`. `Extracted` gains `originals: dict[str, bytes]`, keyed by archive stem: the raw bytes of the file that was read. Only archives that held a readable script are in it.
  - `dump/` layout additions: `dump/<stem>.arc`, a byte copy of the archive that was read, and `archives.json` entries `{"path": …, "folder": stem, "rel": "<path relative to the game folder, / separators>", "sha256": "<sha256 of that copy>"}`.
  - `import_scripts` stages `source/<stem>.arc` for every archive the manifest names and `source/archives.json`. A part-1 dump without them still imports, with no archives staged. The build refuses it (Task 4).

- [ ] **Step 1: Write the failing tests**
  - `test_arc.py::test_parse_arc_reads_bytes_as_read_arc_reads_the_file`.
  - `test_extract.py::test_read_from_picks_the_file_each_archive_is_read_from`: `read_from` maps `Rio1.arc` to a `Rio1.arc.tsumugi-orig` holding different script bytes, and the result carries the backup's scripts and `originals["Rio1"] == backup bytes`.
  - `test_extract_job.py::test_dump_keeps_each_original_archive_and_its_hash`: after a run, `dump/Rio1.arc` equals the game's `Rio1.arc`, and the manifest entry has `rel == "Rio1.arc"` and `sha256` equal to its hash. `Chip0.arc` (media only) is not copied.
  - `test_extract_job.py::test_an_installed_patch_is_not_read`: set `installed_files = {"Rio1.arc": sha(patched), "Rio1.arc.tsumugi-orig": sha(original)}` on the project, put patched bytes in `Rio1.arc` and the original in `Rio1.arc.tsumugi-orig`. After the run, `dump/Rio1/01_00.ws2` is the original script, and `dump/Rio1.arc` is the original archive.
  - `test_extract_job.py::test_an_unexplained_backup_fails_the_run`: a backup beside an archive the record does not explain ends `done_with_errors`, naming the archive, and `dump/` is unchanged.
  - `test_extract_job.py::test_an_archive_folder_may_not_be_another_archives_copy`: archives `Rio.arc` and `Rio.arc.arc` (stem `Rio.arc`, folder `dump/Rio.arc/`, which collides with `dump/Rio.arc`) end `done_with_errors`, and `dump/` is unchanged. Compare case-insensitively.
  - `test_import.py::test_the_import_stages_the_archives_and_the_manifest`, and `test_import.py::test_a_part_one_dump_still_imports`.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd -v`
Expected: the new tests FAIL. Part 1's tests still pass.

- [ ] **Step 3: Implement.** In the job, `read_from` is `lambda p: archive_swap.original_for_read(p, installed_files.get(rel(p)), rel(p))`. Read `installed_files` from the project row at the start of the run, and compute `rel(p)` with `p.relative_to(game_path).as_posix()`. `original_for_read` raises `ImportFailed`, and the job's existing handler turns that into a failed event and `done_with_errors`. `_write_stage` writes `<stem>.arc` from `got.originals`. Extend `_check_stage_keys` with the stem/copy collision.

- [ ] **Step 4: Run all AdvHD tests**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/advhd/arc.py backend/app/engines/advhd/extract.py backend/app/advhd_extract.py backend/app/engines/advhd/adapter.py backend/tests/engines/advhd/test_arc.py backend/tests/engines/advhd/test_extract.py backend/tests/engines/advhd/test_extract_job.py backend/tests/engines/advhd/test_import.py
git commit -m "feat: keep each AdvHD script archive and read the original while a patch is installed"
```

---

### Task 3: Export, with each script read back

**Files:**
- Create: `backend/app/engines/advhd/export.py`, `backend/tests/engines/advhd/fake_tool.py`, `backend/tests/engines/advhd/test_export.py`
- Modify: `backend/app/engines/advhd/adapter.py` (`export_scripts` calls `export.export_scripts`)
- Modify: `backend/tests/engines/advhd/test_import.py` (`test_part_two_refusals_…`: drop the export assertion)

**Interfaces:**
- Consumes: `yuris.adapter._nowrap_settings`, `scn.run_tool`, `scn.VNTEXTPATCH`, `scn.entry_hash`, `markup.to_plain` / `from_plain`, `StaleExport`, `ExportMessage(ordinal, source_hash, speaker, body)`.
- Produces: `export.export_scripts(settings: Settings, workdir: Path, messages: dict[str, list[ExportMessage]], out_dir: Path) -> list[Path]`. It writes `out_dir/<stem>/<entry name>` for each script with a translated message. It raises `RuntimeError("nothing to export")` when none was written, `StaleExport(rel)` on a changed source, and `RuntimeError` naming the script when the read-back fails. The adapter's `export_scripts` delegates to it and ignores `config` and `names`.
- The fake (`fake_tool.py`) replaces `app.engines.kirikiri.scn.run_tool`, with the same signature. `insertlocal <script_dir> <json_dir> <out_dir>` writes `out_dir/<name>.ws2` as `MAGIC + json(entries)`, with every `"\r\n"` in a message written as `" \r\n"` (the real tool's finding 4). Module flags `TRUNCATE` (write only the first entry) and `SKIP_WRITE` (write nothing) are reset by an autouse fixture. `extractlocal <script_dir> <json_dir>` returns the embedded entries for a `MAGIC` script and prints `Total lines: N`. Both return a `subprocess.CompletedProcess` with return code 0, as the real tool does on failure.

- [ ] **Step 1: Write the fake and the failing tests.** In `test_export.py`, use an imported workdir built with part 1's `dump()` helper and `import_scripts`, then `promote_source`, and `load_settings()` (the real tool folder carries the config `_nowrap_settings` rewrites):
  - `test_a_translated_message_is_written_and_read_back`: `out_dir/Rio1/01_00.ws2` exists, and the fake's read-back of it has the English at ordinal 0 and the other two entries unchanged.
  - `test_a_break_is_a_real_crlf_and_the_tool_space_is_tolerated`: body `"A\r\nB"` passes even though the fake writes `"A \r\nB"`.
  - `test_a_control_code_comes_back_and_the_ruby_hint_is_dropped`: the source `%XS20「{茜:あかね}だ」` exported with body `[T0]"Akane《あかね》"` is written as `%XS20"Akane"`.
  - `test_a_speaker_replaces_the_name_and_a_macro_name_stays`: `speaker="Shoujo"` writes `name: "Shoujo"`, and a `<@FIRNAME>` entry with `speaker=None` keeps `<@FIRNAME>`.
  - `test_a_changed_source_is_stale`: the hash differs, so `StaleExport("Rio1/01_00.ws2")`.
  - `test_a_truncated_write_fails_naming_the_script` (`TRUNCATE`) and `test_a_missing_write_fails_naming_the_script` (`SKIP_WRITE`): `RuntimeError` matching `01_00.ws2`.
  - `test_only_scripts_with_translations_are_written`, and `test_nothing_translated_is_nothing_to_export`.
  - `test_the_bundled_tool_folder_is_untouched`: after an export, `settings.tool_dir`'s `VNTextPatch.exe.config` is byte-identical.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_export.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.engines.advhd.export'`.

- [ ] **Step 3: Implement `export.py`**, following the shape of `YurisAdapter.export_scripts`:
  - Clear `out_dir`, then take one `_nowrap_settings` copy for the whole export (deleted in `finally`).
  - For each `rel` with messages: build the replaced entries (stale check; `{**entry, **({"name": m.speaker} if m.speaker else {}), "message": from_plain(m.body, to_plain(entry["message"])[1])}`).
  - Then `insertlocal` on a temp folder holding just that script and its JSON (named `<stem>.json`), writing to a temp out folder.
  - Then `extractlocal` on the written script into another temp folder, and compare under the normalisation in Global Constraints.
  - Then copy the written script to `out_dir/<rel>`.
  - Name the tool's output in every failure message (use part 1's `extract._tool_message`).

- [ ] **Step 4: Run the tests**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/advhd/export.py backend/app/engines/advhd/adapter.py backend/tests/engines/advhd/fake_tool.py backend/tests/engines/advhd/test_export.py backend/tests/engines/advhd/test_import.py
git commit -m "feat: export AdvHD scripts one VNTextPatch call each and read every one back"
```

---

### Task 4: Build: repack each archive that changed

**Files:**
- Create: `backend/app/engines/advhd/build.py`, `backend/tests/engines/advhd/test_build.py`
- Modify: `backend/app/engines/advhd/adapter.py` (`build_patch`), `backend/tests/engines/advhd/test_import.py`, `backend/tests/api/test_patch_api.py` (`test_build_on_an_advhd_project_says_part_two` goes; see Step 1)

**Interfaces:**
- Consumes: `arc.read_arc`, `arc.write_arc`, `arc.ArcEntry`; `workdir/source/<stem>.arc` and `source/archives.json` (Task 2); `out_dir/<stem>/<name>.ws2` (Task 3).
- Produces:
  - `build.build_archives(scripts_dir: Path, workdir: Path) -> Path`, returning `scripts_dir`. For each archive folder under `scripts_dir` holding at least one `.ws2`, it writes `scripts_dir/arc/<rel>` and then `scripts_dir/advhd-build.json` = `{"archives": [{"rel": …, "original_sha256": …, "patch_sha256": …, "patch": "arc/<rel>"}]}`. The record is written last, so a refused build leaves no record.
  - `BUILD_MANIFEST = "advhd-build.json"`. `AdvhdAdapter.build_patch(scripts_dir, out_dir, workdir)` delegates to it, and `patch_filename()` stays `""` (the patch is `build/scripts/`).
  - Each written archive is checked before the record is written. It is re-read with `read_arc`; it must hold the same entry names in the same order as the original; every replaced entry must equal the exported bytes; every other entry must equal the original's. Any difference raises `RuntimeError` naming the archive and the entry.

- [ ] **Step 1: Write the failing tests** in `test_build.py`. Build the workdir by hand: `source/archives.json`, `source/Rio1.arc` built with part 1's `build_arc`, holding `01_00.ws2`, `02_00.ws2` and `a.png`, plus `scripts/Rio1/01_00.ws2` holding new bytes:
  - `test_one_changed_script_repacks_its_archive`: `arc/Rio1.arc` has `01_00.ws2` replaced, and `02_00.ws2` and `a.png` byte-identical. The record's hashes match the files.
  - `test_an_archive_with_no_change_is_not_rebuilt`: a second archive in the manifest with no exported scripts gets no `arc/` file and no record entry.
  - `test_an_archive_in_a_subfolder_keeps_its_relative_path`: `rel == "data/Scn.arc"` writes `arc/data/Scn.arc`.
  - `test_a_part_one_dump_says_extract_again`: a manifest without `rel`/`sha256`, so `RuntimeError` matching `extract again`, and no record.
  - `test_a_changed_original_says_extract_again`: `source/Rio1.arc` no longer hashes to the manifest's `sha256`.
  - `test_an_exported_script_the_archive_lacks_fails`: `scripts/Rio1/99_99.ws2` is not an entry of `Rio1.arc`, so `RuntimeError` naming it.
  - `test_entry_names_match_case_insensitively`: `scripts/Rio1/01_00.WS2` replaces `01_00.ws2`, and the stored name stays `01_00.ws2`.
  - In `test_patch_api.py`, replace `test_build_on_an_advhd_project_says_part_two` with `test_build_on_an_advhd_project_with_nothing_translated_is_nothing_to_export` (409, `nothing_to_export`). In `test_import.py`, drop the `build_patch` assertion from the part-two test.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_build.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.engines.advhd.build'`.

- [ ] **Step 3: Implement `build.py`.** Read the manifest once, refuse what the tests refuse, and replace entries with `dataclasses.replace(entry, data=new)`, never mutating. Write each archive into `scripts_dir/arc/<rel>` (parents made). The `rel` comes from the manifest, so check that it resolves inside `scripts_dir/arc` (the `yuris.adapter._inside` helper) and refuse it otherwise.

- [ ] **Step 4: Run the tests, then the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd tests/api/test_patch_api.py -v && .venv/bin/python -m pytest -n auto -q`
Expected: PASS, apart from the failures `main` already has.

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/advhd/build.py backend/app/engines/advhd/adapter.py backend/tests/engines/advhd/test_build.py backend/tests/engines/advhd/test_import.py backend/tests/api/test_patch_api.py
git commit -m "feat: build an AdvHD patch by repacking each changed script archive"
```

---

### Task 5: Install and uninstall, archive by archive

**Files:**
- Modify: `backend/app/engines/advhd/adapter.py` (`install_patch`, `uninstall_patch`; remove `PART_TWO` and its last test)
- Create: `backend/tests/engines/advhd/test_install.py`

**Interfaces:**
- Consumes: `archive_swap.check_install`, `make_backup`, `backup_of`, `check_uninstall`, `finish_uninstall` (Task 1); `BUILD_MANIFEST` (Task 4); `yuris.adapter._inside`, `_sha256`, `_copy_in_place`.
- Produces:
  - `install_patch(patch, game_path, needs_dll, installed_name, installed_sha, installed_files) -> InstallResult("advhd", sha256(json.dumps(files, sort_keys=True)), False, files)`.
  - `uninstall_patch(game_path, installed_name, installed_sha, installed_dll, installed_files) -> None`.

**The install, in order** (this is the part tests do not determine on their own):
1. Read `patch/advhd-build.json`. A missing record, or a patch archive whose sha256 differs from `patch_sha256`, is `ValueError("build the patch again")`.
2. **Preflight, writing nothing.** For every archive in the record, take `target = game_path / rel`. It must be inside the game folder and exist, or `InstallConflict`. Then `needs_backup = check_install(target, original_sha256, installed_files.get(rel), installed_files.get(rel + BACKUP_SUFFIX), rel)`. For every archive `installed_files` names (keys without the suffix) that the record does not (an **orphan**), `restore = check_uninstall(target, installed_files[rel], installed_files.get(rel + BACKUP_SUFFIX), rel)`. Any refusal raises before a file changes.
3. **Backups.** `make_backup` for each archive that needs one. If one raises, delete the backups this run made and re-raise.
4. **Copies.** `_copy_in_place(patch archive, target)` for each archive in the record. If one raises, copy the backup back over every archive this run wrote to (the failing one included), delete the backups this run made, and re-raise. A backup an earlier install made stays: the record still names it, and the next install or uninstall takes the "put back by hand" branch.
5. **Orphans.** `finish_uninstall` for each orphan, and drop its two keys from the files. The project record is only written when `install_patch` returns, so it never names a file left half done.

**The uninstall:** `check_uninstall` for every recorded archive, collecting conflicts rather than stopping at the first; `finish_uninstall` for each that passed; then raise one `InstallConflict` naming every archive that was not restored. A second run is a no-op on the archives already restored (the "put back by hand" branch, with the backup gone).

- [ ] **Step 1: Write the failing tests** in `test_install.py`, with a game folder from part 1's `advhd_game` and a `build/scripts` built by Task 4's `build_archives`:
  - `test_install_replaces_each_archive_and_keeps_the_originals`: two archives; both are replaced, both `.tsumugi-orig` files hold the originals, and `files` has four keys.
  - `test_uninstall_puts_every_archive_back_and_removes_the_backups`: the game folder ends byte-identical to before the install (compare a snapshot).
  - `test_a_second_archive_that_refuses_leaves_the_first_untouched`: the second target is a third file, so `InstallConflict`, and the first archive is unchanged with no backup created.
  - `test_a_copy_that_fails_mid_way_restores_what_was_replaced`: monkeypatch the adapter's `_copy_in_place` to raise `OSError` when it writes the second archive's patch, so both archives are the originals again, the backups this run made are gone, and the error propagates.
  - `test_an_orphan_that_refuses_stops_the_install_before_any_change`: the orphan archive was changed by hand, so `InstallConflict` naming it, and no archive or backup changed.
  - `test_reinstall_after_a_new_build_swaps_only_the_patches`: the backups are unchanged.
  - `test_an_archive_the_new_build_no_longer_touches_is_restored`: install patches for `Rio.arc` and `Rio1.arc`, rebuild with only `Rio1.arc`, and install. `Rio.arc` is the original again, and `files` no longer names it.
  - `test_a_stale_build_is_refused`: edit `arc/Rio1.arc` after the build, so `ValueError` matching `build the patch again`.
  - `test_a_rel_outside_the_game_folder_is_refused`: a hand-edited record with `rel` `../x.arc`, so `InstallConflict`, and nothing is written.
  - `test_uninstall_reports_every_archive_it_could_not_restore`: two archives changed after install, so one `InstallConflict` naming both. The record is untouched, because `patching.uninstall` only clears it on success.
  - `test_uninstall_with_nothing_recorded_does_nothing`.
  - Through the routes, in `tests/api/test_patch_api.py`: `test_advhd_build_install_and_uninstall_round_trip` (translate one line in the DB, `POST /patch/build`, `/patch/install`, `/patch/uninstall`, and the game folder ends byte-identical). Use the fake tool from Task 3 and the host-action setting the other install route tests use.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_install.py -v`
Expected: FAIL, because `install_patch` still raises `PART_TWO`.

- [ ] **Step 3: Implement** in the order above. Delete `PART_TWO` and the rest of `test_part_two_refusals_use_the_exception_each_route_reads`.

- [ ] **Step 4: Run the AdvHD tests, then the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd tests/api/test_patch_api.py -v && .venv/bin/python -m pytest -n auto -q`
Expected: PASS, apart from the failures `main` already has.

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/advhd/adapter.py backend/tests/engines/advhd/test_install.py backend/tests/engines/advhd/test_import.py backend/tests/api/test_patch_api.py
git commit -m "feat: install and uninstall an AdvHD patch archive by archive with the originals kept"
```

- [ ] **Step 6: REVIEW STOP.** Report the commits since the last stop, test counts, and deviations. Wait.

---

### Task 6: The patch screen and the docs

**Files:**
- Modify: `frontend/src/pages/PatchPage.tsx` and its test
- Modify: `AGENTS.md`, `docs/handoff-detail.md`, `docs/known-limits.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`, `docs/superpowers/specs/2026-11-04-advhd-engine-design.md`

- [ ] **Step 1: Write the failing test.** In the PatchPage test file, beside the Siglus install-note test: an AdvHD project's install result shows `The game's script archives were replaced. Each original is kept beside it as <name>.tsumugi-orig; Uninstall puts them back.`

- [ ] **Step 2: Run it to verify it fails**

Run: `cd frontend && npx vitest run src/pages/PatchPage.test.tsx -t "AdvHD"`
Expected: FAIL.

- [ ] **Step 3: Implement** the `engine === 'advhd'` block beside Siglus's, with that sentence.

- [ ] **Step 4: Run the frontend checks**

Run: `cd frontend && npx vitest run src/pages/PatchPage.test.tsx && npm run build && npm run lint`
Expected: PASS. Lint shows only the three existing `set-state-in-effect` warnings.

- [ ] **Step 5: Update the docs**
  - **Spec:** set Status to built; change "one `insertlocal` call per archive" to per script, with the reason; replace the "installed_patch_name" paragraph's last sentence with the sha256-of-files rule; record that the export reads every script back.
  - **known-limits:** the extra space before a break that `insertlocal` writes (finding 4) ships in every translated message; whether the game shows it is the field check's answer. A script name in two archives is patched in each, separately. A 2.1.x game's text is still checked against cp932. Install replaces whole archives, so an official game update after install makes Install refuse until you extract and build again.
  - **handoff-detail:** the build layout (`build/scripts/<stem>/`, `arc/<rel>`, `advhd-build.json`), the install record's shape, and the re-extract-from-backup rule.
  - **AGENTS.md:** the engine paragraph (export, build, install), the patch path line (`build/scripts/arc/`), and the field-check list entry. Remove "export, build and install are part 2".
  - **Master plan:** mark AdvHD part 2 built, with its field check.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/pages/PatchPage.tsx frontend/src/pages/PatchPage.test.tsx AGENTS.md docs/handoff-detail.md docs/known-limits.md docs/superpowers/plans/2026-10-23-master-plan.md docs/superpowers/specs/2026-11-04-advhd-engine-design.md
git commit -m "docs: AdvHD part 2 built, and the patch screen says what install replaced"
```

---

### Task 7: The two odd 虜ノ桜 scripts (Windows, the VNTextPatch fork)

`T26_s1_15` and `T26_s4_05` open with a numeric preamble (`01 02 8c 00`, `00 00 80 3f` = `1.0f`, `00 00 00 00`, a count such as `3a 00 00 00`) instead of the `bg01` string table. None of `AdvHdDisassemblerV1/V2/V3` accepts that, so VNTextPatch reports `Failed to read file`. Their text is ordinary UTF-16LE `"char"`-marked strings. This task is investigation first, the same shape as the six BGI opcodes. It does not depend on Tasks 1–6 and may run in parallel with them.

**Files:**
- The fork: `D:\Code\oss\VNTranslationTools`, new branch `tsumugi/advhd-odd-preamble` from `tsumugi/advhd-wide-strings`, `VNTextPatch.Shared/Scripts/AdvHd/`
- Modify: `tools/VNTextPatch/VNTextPatch.Shared.dll`, `tools/README.md`

- [ ] **Step 1: Measure before writing code.** Using Python with argument lists, unpack both scripts from `Scn.arc` with our own `read_arc`. Dump the first 256 bytes of each, and of one ordinary 2.1.x script, as hex. For each numeric field, find what it counts or points at, with the ordinary script's disassembly as the reference. Write the findings (offset, size, meaning, evidence) into the fork commit message.
- [ ] **Step 2: Hard stop.** If after Step 1 a field's meaning is still a guess, stop and report the hex and the candidates. Do not ship a template that reads the scripts by luck.
- [ ] **Step 3: Add the preamble** as a fourth case in `AdvHdScript`'s try-list, reading and writing that header, with the opcode table unchanged.
- [ ] **Step 4: Prove it.** Rebuild with the restore and build commands part 1's Task 1 used, and copy the DLL in. Then:
  - Extract all 151 `Scn.arc` scripts one call each: expect 151 read.
  - Translate every message of the two scripts to an invented marker, `insertlocal`, re-extract, and compare: every message round-trips.
  - Rerun eromanga, toriko and oreno: their message counts are unchanged (4,636 / 3,577 / 17,753).
  - Run the backend suite.
- [ ] **Step 5: Record and commit.**
  - **`tools/README.md`:** a third "Our change" subsection, with the branch, the commit, what the preamble is and the measurements. The AdvHD section's hash line becomes "superseded by …".
  - **`docs/known-limits.md`:** drop the two-odd-scripts line.

```bash
git add tools/VNTextPatch/VNTextPatch.Shared.dll tools/README.md docs/known-limits.md
git commit -m "chore: read the two AdvHD scripts with a numeric preamble"
```

---

## Field check (after Task 6; Task 7's part after Task 7)

On the owner's box, with the real server started from `start.bat`:

1. On `eromanga`: translate one short scene in `Rio1/` (draft only is fine). Build: expect `build/scripts/arc/Rio1.arc` and the record. Install: expect `Rio1.arc` replaced and `Rio1.arc.tsumugi-orig` beside it.
2. Launch and read the scene in English. Note (Task 0 answered the first two for one script; confirm them on a real
   translation):
   - whether the extra space before each line break shows (spec finding 4);
   - how the box wraps at the project's `chars_per_line`;
   - whether a `%XS20` line (in `02_00`) still changes size;
   - whether `<@FIRNAME>` lines still show the player's name.
3. Re-extract while installed: `dump/` holds Japanese, and the lines keep their translations.
4. Uninstall: `Rio1.arc` hash equals the original's, there is no `.tsumugi-orig` left, and the game is Japanese again.
5. 虜ノ桜 after Task 7: 151 of 151 scripts read; translate a line in `T26_s1_15`, then build, install, read it in game, and uninstall.

If the extra space shows in game, the fix is to write only the changed messages' bytes (the spec's deferred option). Record it in known-limits and the master plan as the next part; do not patch around it here.
