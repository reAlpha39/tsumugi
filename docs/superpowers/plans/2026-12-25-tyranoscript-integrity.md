# TyranoScript File Hashes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Install patches a TyranoScript game whose archive carries file hashes, and a game whose exe checks the archive is refused at the import.

**Architecture:** `asar.rewrite` gives a changed file a new `integrity` when its entry had one. A new `electron.py` reads the switch from the game's exe, and the import and Install both ask it first.

**Tech Stack:** Python 3.12 standard library, pytest.

**Spec:** `docs/superpowers/specs/2026-12-25-tyranoscript-integrity-design.md`

## Global Constraints

- The refusal, word for word: `this game's exe checks app.asar and would not start with a patched one, so Tsumugi cannot patch this game`
- The archive of a game without hashes is byte for byte what it was.
- The game's exe is only read. No new dependency.
- One docs commit at the end. Local commits only; no push.

## Review Focus

- A changed script larger than 4 MiB: one hash per 4 MiB piece.
- A script that Build makes empty: one block, the hash of nothing.
- More than one exe in the folder (an uninstaller first): the game's own is still found.
- A second Install over our own patch of a hashed game: the hashes are made again from the original's table.
- An exe cut off right after the 32-byte text: no switch, no exception.

---

### Task 1: New hashes for changed files

**Files:** Modify `backend/app/engines/tyranoscript/asar.py`. Test `backend/tests/engines/tyranoscript/test_asar.py`, `test_install.py`.

**Interfaces:** Produces nothing new: `rewrite(source, files, target) -> str` keeps its signature.

- [x] **Step 1: Failing tests.** In `test_asar.py`:
  - `test_a_changed_file_gets_a_new_hash_when_it_had_one`: a table where `data/a.ks` and `b` have `integrity`; rewrite `data/a.ks` with `THE PATCHED TEXT\n` and add `tsumugi.json`. `data/a.ks` has exactly the object the real packer writes for those bytes (values taken from `@electron/asar`), `b` keeps its old one, `tsumugi.json` has none.
  - `test_the_hash_has_a_block_for_every_four_megabytes`: parametrized over 0 bytes (one block, equal to `hash`), exactly 4 MiB (one) and 4 MiB + 1 (two, the second the hash of the last byte).
  - `test_a_file_stored_another_way_is_not_patched`: drop the `integrity` case.
- [x] **Step 2:** In `test_install.py`, turn `test_a_script_stored_another_way_is_refused` around: a game whose `title.ks` has `integrity` installs, installs again with another English line and uninstalls to the shipped folder; the patched entry's `hash` is the sha256 of the script inside.
- [x] **Step 3:** Run both files. Expected: the new tests fail with `is stored in a way Tsumugi cannot patch (integrity)`.
- [x] **Step 4:** `_MARKS = ("unpacked", "link")`; `_integrity(data: bytes) -> dict` with the keys `algorithm`, `hash`, `blockSize`, `blocks` in that order; `_new_head` sets it when `"integrity" in node`.
- [x] **Step 5:** Run `pytest tests/engines/tyranoscript`. Expected: all pass, `test_a_rewrite_keeps_what_the_table_says` untouched.
- [x] **Step 6:** Commit `fix: install a TyranoScript game whose archive carries file hashes`.

### Task 2: The switch in the exe

**Files:** Create `backend/app/engines/tyranoscript/electron.py`, `backend/tests/engines/tyranoscript/test_electron.py`. Modify `adapter.py` (`_import`), `install.py` (`install`). Test also `test_adapter.py`, `test_install.py`.

**Interfaces:**
- Consumes `read_resource(exe: bytes, type_name: str, name: str | None) -> bytes | None` from `app/engines/pe.py`.
- Produces `checks_archive(folder: Path) -> bool` and `CHECKED: str` (the refusal) in `electron.py`.

- [x] **Step 1: Failing tests** in `test_electron.py`, with exes from `make_pe({("INTEGRITY", "ELECTRONASAR"): b"[]"})` plus the text, `\x01`, the length and the switches: on (`10111001`) is True; off (`10110001`), removed (`1011r001`), a list of 4, version 2, no resource, no text, cut off after the text, and a folder with no exe are False; an uninstaller without the text beside a switched-on `GAME.EXE` is True.
- [x] **Step 2: Failing tests** for the callers: `test_adapter.py`, an import of a switched-on game raises `ImportFailed` with `reason == CHECKED` and leaves no `source.new`; `test_install.py`, `Game.refused(CHECKED)` after the exe is replaced by a switched-on one.
- [x] **Step 3:** Run them. Expected: import error for `electron`.
- [x] **Step 4:** Implement. The import asks as the first thing inside its `try`, before `source.new` is made; `install` asks before `_own_archive`, which may rename a file.
- [x] **Step 5:** Run `pytest tests/engines tests/api -n auto`. Expected: only the known Siglus failures.
- [x] **Step 6:** Commit `fix: refuse a TyranoScript game whose exe checks its archive`.

### Task 3: The real thing, and docs

- [x] **Step 1:** The probe app of `.superpowers/tyrano-probe/integrity/`, dressed as a TyranoScript game, on Windows from a temporary folder: with the switch off, import, Build, Install, run (our text), Uninstall (the old hash back); with it on, the import is refused. 魔蟲ノ檻 with `TYRANOSCRIPT_REAL_GAME` as before. Remove the temporary folder and the app's folder in `%APPDATA%`.
- [x] **Step 2:** The full backend suite. Expected: only the known failures.
- [x] **Step 3:** One docs commit: this plan, the spec, the limit in `docs/known-limits.md` (with the older-Electron case), the engine spec's Install section and tests, `AGENTS.md`, the master plan.
