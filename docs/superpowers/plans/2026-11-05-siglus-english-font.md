# Siglus English font Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Siglus project can name a message font; the build then ships the game's `Gameexe.dat` with that font, and install and uninstall handle it the way they handle `Scene.pck`.

**Architecture:** A module `app/engines/siglus/gameexe.py` owns the file: reading the font line, rewriting it, and the `siglus-ssu --gei` round trip with its read-back. The extraction stages the game's original `Gameexe.dat` and its font name; the import carries it into `source/`; the export records the chosen font; `build.py` writes `build/Gameexe.dat`; the adapter's install and uninstall gain a second file; Settings > Text box gains one field.

**Tech Stack:** Python 3.12, `siglus-ssu` 0.5.8 through `app/engines/siglus/tool.py`, pytest with `tests/fake_siglus_ssu.py`; React, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-05-siglus-english-font-design.md`

## Global Constraints

- Every `siglus-ssu` call goes through `tool.command(...)` and the caller's `run`; tool output reaches a message only through `tool.scrub` (`_refused` in `build.py`, `_failed` in `extract.py`). The `-a`/`-x` output can also print an `angou=` line holding the key: `tool.scrub` must drop it too (add that to `scrub` with a test if it does not).
- `source/` and the game folder are written only where the spec says (install, uninstall); everything else lives in a work folder the caller removes.
- Without `siglus_font` the build writes no `Gameexe.dat` and install touches only `Scene.pck`: today's behaviour, byte for byte.
- Names: `parser_config["siglus_font"]` (the owner's choice), `parser_config["siglus_game_font"]` (what the game names), staged file `Gameexe.original.dat`, built file `build/Gameexe.dat`, backup `Gameexe.dat.tsumugi-orig`, manifest keys `font`, `gameexe_sha256`, `gameexe_original_sha256`.
- Tests first (RED, GREEN); each rule a passing and a failing test. Commit messages `<type>: <description>`. Subagents run on sonnet (owner rule).

## Review Focus

- An `.ini` with a BOM, CRLF line endings or Japanese text elsewhere must come back byte-identical except the font value (Task 1 test).
- A font name the owner types with `"`, a line break or only spaces is refused at save time, not at build time (Task 2 test).
- Install with both files where the `Gameexe.dat` check fails must leave `Scene.pck` untouched too (Task 4 test).
- Turning the font off after an install with it: the next install puts the game's own `Gameexe.dat` back and forgets it in the record (Task 4 test).
- A re-extraction while our `Gameexe.dat` is installed reads the backup, not ours (Task 2 test).

---

### Task 1: The `Gameexe` module and the fake's `--gei`

**Files:**
- Create: `backend/app/engines/siglus/gameexe.py`
- Modify: `backend/tests/fake_siglus_ssu.py`; `backend/app/engines/siglus/tool.py` only if `scrub` misses `angou=` lines
- Test: `backend/tests/engines/siglus/test_gameexe.py`

**Interfaces:**
- Produces:
  - `GAMEEXE = "Gameexe.dat"`, `GAMEEXE_ORIGINAL = "Gameexe.original.dat"`
  - `font_name(ini: str) -> str | None` — the value of the one `#CONFIG.FONT.NAME = "…"` line, `None` when there is not exactly one.
  - `with_font(ini: str, name: str) -> str` — the same text with only that value replaced; `ValueError` when there is not exactly one line, or the name is empty, blank, or holds `"`, `\r` or `\n`.
  - `restore_ini(dat: Path, key_source: Path, out: Path, run: Run) -> str` — `-x --gei <dat> <out> --angou <key_source>`, returns the restored `Gameexe.ini` text; `RuntimeError` (scrubbed tail) on a non-zero exit or no `.ini` written.
  - `build_gameexe(original: Path, key_source: Path, key_table: Path, font: str, work: Path, run: Run) -> Path` — restore, `with_font`, write the `.ini` and a copy of `key_table` (`暗号.dat`) into `work / "gei"`, run `-c --gei <dir> <dir>`, then read back: restoring the result with `--angou` must equal the edited text, and restoring it without `--angou` must exit non-zero; returns `work / "gei" / "Gameexe.dat"`. Any failure is a `RuntimeError`.
  - `Run` is `app.engines.siglus.extract.Run`, the type `build.py` imports; never import `build.py` from `gameexe.py` (`build.py` imports this module).

- [ ] **Step 1: Teach the fake.** A `Gameexe.dat` is JSON `{"ini": <text>, "encrypted": <bool>}`. `-x --gei DAT OUT [--angou PCK]`: encrypted and no `--angou` exits 1 printing `Gameexe.dat is encrypted with exe angou; missing 暗号.dat/key.txt to derive key`; otherwise writes `OUT/Gameexe.ini` (the text, UTF-8, bytes as stored) and prints `Wrote: <path>`. `-c --gei DIR DIR`: reads `DIR/Gameexe.ini`, writes `DIR/Gameexe.dat` with `encrypted` true exactly when `DIR/暗号.dat` exists. Plan key `fail: "gei"` makes both exit 1. Both print a `key source …` line and an `angou=…` line, as the real tool does.

- [ ] **Step 2: Write the failing tests** in `test_gameexe.py`:
  - `test_font_name_reads_the_one_line`: `'#CONFIG.FONT.TYPE = 3\r\n#CONFIG.FONT.NAME = "Noto Sans CJK JP DemiLight"\r\n'` gives `"Noto Sans CJK JP DemiLight"`; text with two such lines or none gives `None`.
  - `test_with_font_changes_only_the_value`: for an `.ini` starting with `"﻿"`, using CRLF and holding `#CAPTION = "あねもい"`, `with_font(ini, "ＭＳ ゴシック")` equals `ini.replace("Noto Sans CJK JP DemiLight", "ＭＳ ゴシック")`.
  - `test_with_font_refuses_a_bad_name_or_line_count`: `""`, `"  "`, `'a"b'`, `"a\nb"` and an `.ini` with no font line raise `ValueError`.
  - `test_build_gameexe_round_trips_and_is_encrypted` (with the fake): the result restores (with the key) to the edited text, and the fake's file has `"encrypted": true`.
  - `test_build_gameexe_refuses_an_unencrypted_result`: plan the fake so `-c --gei` ignores `暗号.dat` (plan key `gei_plain: true`): `RuntimeError` mentioning `encrypted`.
  - `test_a_failed_restore_names_the_step_without_the_key`: plan `fail="gei"`: `RuntimeError` whose text has no `key source` and no `angou=`.

- [ ] **Step 3: Run** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_gameexe.py -v`. Expected: FAIL (module not found).

- [ ] **Step 4: Implement `gameexe.py`.** Read and write the `.ini` as UTF-8 bytes decoded without newline translation (a BOM stays as `﻿` in the text); the font line regex is anchored at line start, `^#CONFIG\.FONT\.NAME\s*=\s*"([^"\r\n]*)"`, multiline. Module docstring: the spec's Problem paragraph in three sentences.

- [ ] **Step 5: Run** the same command, then `cd backend && .venv/bin/python -m pytest tests/engines/siglus -q` (2 known macOS failures in `test_install.py` about a `\` separator). Expected: PASS.

- [ ] **Step 6: Commit** `git add backend/app/engines/siglus/gameexe.py backend/tests/fake_siglus_ssu.py backend/tests/engines/siglus/test_gameexe.py [tool.py and its test if changed] && git commit -m "feat: read and rewrite a Siglus Gameexe font"`

### Task 2: Config keys, extraction and import

**Files:**
- Modify: `backend/app/engines/kirikiri/ks_parser.py` (`_CHECKS`, `ParserConfig` fields, `to_dict`), `backend/app/siglus_extract.py`, `backend/app/engines/siglus/adapter.py` (`_stage_build_inputs`, plus `original_gameexe`)
- Test: `backend/tests/test_ks_parser_config.py` or the existing parser-config test file (find it with `grep -rln siglus_const_profile backend/tests`), `backend/tests/engines/siglus/test_extract_job.py`, `backend/tests/engines/siglus/test_import.py`

**Interfaces:**
- Consumes: Task 1's `GAMEEXE`, `GAMEEXE_ORIGINAL`, `restore_ini`, `font_name`.
- Produces: `ParserConfig.siglus_font: str | None`, `ParserConfig.siglus_game_font: str | None` (both written by `to_dict` only when set); `original_gameexe(game_path: Path, installed_files: dict[str, str] | None) -> Path | None` in `adapter.py` — the `Gameexe.dat` (name case-folded) in the folder of the `Scene.pck` that `siglus_files` finds, or its `.tsumugi-orig` backup when `installed_files` records our hash for it and the file in place has that hash; `None` when the game has none.

- [ ] **Step 1: Write the failing tests.**
  - Parser config: `{"siglus_font": "ＭＳ ゴシック"}` and `{"siglus_game_font": "Noto Sans CJK JP DemiLight"}` round-trip through `from_dict`/`to_dict`; `""`, `"  "`, `'a"b'`, `"a\nb"`, `3` are refused for `siglus_font`; a `PATCH /api/projects/{slug}` with a bad `siglus_font` answers 422 (one API test).
  - Extraction (`test_extract_job.py`, with the fake; the game fixture gets a `Gameexe.dat` JSON with a font line): after the job, `dump/Gameexe.original.dat` is byte-identical to the game's and `parser_config["siglus_game_font"]` is its font; a game with no `Gameexe.dat` extracts as today with no key stored; with `installed_files` recording our `Gameexe.dat` hash and that file in place, the job stages the backup's bytes.
  - Import (`test_import.py`): `source/Gameexe.original.dat` is staged from `dump/`.

- [ ] **Step 2: Run** the three test files. Expected: FAIL.

- [ ] **Step 3: Implement.** Checks: `siglus_font` a non-blank string without `"`, `\r`, `\n`; `siglus_game_font` the same or `None`. In `_extract`, after `_copy_original`, stage the result of `original_gameexe` into the tree as `Gameexe.original.dat` the way `_copy_original` does (same `.part` then replace), read its font with `restore_ini` (key source: the archive the job read) in the job's work folder, and store `siglus_game_font` beside the profile in `_store_profile` (one write). A font that cannot be read stores nothing and logs one info line; it never fails the job. `_stage_build_inputs` copies `GAMEEXE_ORIGINAL` like `ORIGINAL_PCK`.

- [ ] **Step 4: Run** the three files, then `tests/engines/siglus` and `tests/api` quickly (`-q`). Expected: PASS.

- [ ] **Step 5: Commit** `git commit -m "feat: stage a Siglus game's Gameexe and its font"` with explicit paths.

### Task 3: Export and build write `build/Gameexe.dat`

**Files:**
- Modify: `backend/app/engines/siglus/adapter.py` (`export_scripts`), `backend/app/engines/siglus/build.py` (`_export`, `_build`, `_write_manifest`)
- Test: `backend/tests/engines/siglus/test_export.py`, `backend/tests/engines/siglus/test_build.py` (the `make_scripts` fixture in `conftest.py` gains a `font=None` argument written into `siglus-export.json`)

**Interfaces:**
- Consumes: Task 1's `build_gameexe`, `GAMEEXE`, `GAMEEXE_ORIGINAL`; Task 2's config key.
- Produces: `siglus-export.json` gains `"font": <str | null>`; `_export(scripts) -> tuple[int, list[str], str | None]`; `siglus-build.json` gains `font`, `gameexe_sha256`, `gameexe_original_sha256` (all three present exactly when a font was set).

- [ ] **Step 1: Write the failing tests.**
  - Export: with `config["siglus_font"] = "ＭＳ ゴシック"` the export record has `"font": "ＭＳ ゴシック"`; without it, `"font": None`.
  - `test_a_font_writes_gameexe`: `source/` holds `Gameexe.original.dat` (fake JSON, encrypted, with a font line); the build writes `build/Gameexe.dat` whose restored text names `ＭＳ ゴシック`, and the manifest holds `font`, `gameexe_sha256` (the built file's hash) and `gameexe_original_sha256` (the staged original's hash).
  - `test_no_font_writes_no_gameexe_and_removes_a_stale_one`: a `build/Gameexe.dat` left from an earlier build is gone, and the manifest has none of the three keys.
  - `test_a_font_without_a_staged_gameexe_refuses`: `RuntimeError` containing `Extract with bundled tools and import again` (the existing `NO_INPUTS` text).
  - `test_a_failed_gameexe_build_leaves_no_archive_and_no_record`: plan `fail="gei"`: no `Scene.pck`, no `Gameexe.dat`, no `siglus-build.json` in `build/`.

- [ ] **Step 2: Run** both files. Expected: FAIL.

- [ ] **Step 3: Implement.** `export_scripts` writes `config.get("siglus_font")`. In `_build`, after the existing checks pass and before `_write_manifest`, call `build_gameexe(source / GAMEEXE_ORIGINAL, source / ORIGINAL_PCK, source / KEY_TABLE, font, work, run)` and copy the result to `out_dir / GAMEEXE`; a missing staged original raises `_missing(GAMEEXE_ORIGINAL)` before any tool runs. The failure path that deletes `Scene.pck` and the manifest also deletes `out_dir / GAMEEXE`; a build without a font deletes it at the start.

- [ ] **Step 4: Run** both files and `tests/engines/siglus -q`. Expected: PASS.

- [ ] **Step 5: Commit** `git commit -m "feat: build a Siglus Gameexe with the chosen font"` with explicit paths.

### Task 4: Install and uninstall the second file

**Files:**
- Modify: `backend/app/engines/siglus/adapter.py` (`install_patch`, `uninstall_patch`, `_built_from`)
- Test: `backend/tests/engines/siglus/test_install.py`

**Interfaces:**
- Consumes: Task 3's manifest keys and `build/Gameexe.dat`; Task 2's `original_gameexe` location rule (the `Gameexe.dat` in the `Scene.pck`'s folder).
- Produces: `InstallResult.files` gains `{<rel of Gameexe.dat>: <our hash>, <rel>.tsumugi-orig: <original hash>}` when a `Gameexe.dat` was installed; the Scene.pck keys are unchanged.

- [ ] **Step 1: Write the failing tests** (game fixture with a `Gameexe.dat` beside `Scene.pck`):
  - `test_install_with_a_font_replaces_both_and_backs_up_both`: both `.tsumugi-orig` files equal the game's originals; both files in place are the build's; the result's `files` holds four keys.
  - `test_a_foreign_gameexe_refuses_and_changes_neither_file`: a hand-replaced `Gameexe.dat` makes install raise `InstallConflict`; `Scene.pck` is still the game's and no backup was made.
  - `test_a_build_without_the_font_puts_the_original_gameexe_back`: install with font, then install a build without: `Gameexe.dat` is the original, its backup is gone, `files` has only the `Scene.pck` keys.
  - `test_uninstall_restores_both`: after an install with font, uninstall leaves both originals and no `.tsumugi-orig`.
  - `test_uninstall_refuses_when_gameexe_is_foreign_and_changes_nothing`: `Scene.pck` stays ours, `Gameexe.dat` stays the foreign file.
  - `test_a_gameexe_whose_hash_is_not_the_manifests_refuses`: a built `Gameexe.dat` changed after the build: `ValueError` with the existing stale-patch message.

- [ ] **Step 2: Run** `tests/engines/siglus/test_install.py -v`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement.** Split each of install and uninstall into a check phase over every file it will touch, then a write phase, so a refusal changes nothing. The `Gameexe.dat` rules are the `Scene.pck` rules with `gameexe_original_sha256` in place of `original_sha256` and its own keys in `installed_files`. Keep the existing messages for `Scene.pck`; the `Gameexe.dat` ones name `Gameexe.dat`.

- [ ] **Step 4: Run** `tests/engines/siglus -q` and `tests/test_patching.py -q`. Expected: PASS except the 2 known macOS failures.

- [ ] **Step 5: Commit** `git commit -m "feat: install and uninstall a Siglus Gameexe"` with explicit paths.

### Task 5: The "Message font" field

**Files:**
- Modify: `frontend/src/pages/settings/TextBoxPage.tsx`
- Test: `frontend/src/pages/settings/TextBoxPage.test.tsx`

**Interfaces:**
- Consumes: Task 2's `parser_config.siglus_font` and `parser_config.siglus_game_font`; `updateProject(id, { parser_config })` (the whole object is sent).

- [ ] **Step 1: Write the failing tests.**
  - For a Siglus project (render with `engine: 'siglus'` and `parser_config: { siglus_const_profile: 0, siglus_game_font: 'Noto Sans CJK JP DemiLight' }`): a text input labelled `Message font` shows the placeholder `Noto Sans CJK JP DemiLight` and the hint `Pick a monospaced font such as ＭＳ ゴシック if English letters overlap in game`; typing `ＭＳ ゴシック` and saving sends `parser_config` with every existing key plus `siglus_font: 'ＭＳ ゴシック'`; clearing it and saving sends the object without `siglus_font`.
  - For a Kirikiri project the field is absent.
  - A 422 from the server shows its detail under the field.

- [ ] **Step 2: Run** `cd frontend && npx vitest run src/pages/settings/TextBoxPage.test.tsx`. Expected: FAIL.

- [ ] **Step 3: Implement** a `MessageFontSection` in `TextBoxPage.tsx`, following `TextBoxSection`'s save pattern and the page's existing card and control styles (no new colours; IBM Plex Sans; no all-caps). It renders only when `engine === 'siglus'`.

- [ ] **Step 4: Run** the vitest file, `npm test`, `npm run build`, `npm run lint`. Expected: PASS; lint shows only the three existing `set-state-in-effect` warnings.

- [ ] **Step 5: Commit** `git commit -m "feat: choose a Siglus message font"` with explicit paths.

### Task 6: Docs

**Files:**
- Modify: `docs/known-limits.md`, `docs/handoff-detail.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`, `AGENTS.md`

- [ ] **Step 1:** `known-limits.md`: replace the last sentence of the "English overlaps in a proportional font" bullet with how to set the font, and add the spec's two "Known limits this part leaves".
- [ ] **Step 2:** `handoff-detail.md` and the master plan: one paragraph each on what the part does, the spike measurements and the outstanding field check.
- [ ] **Step 3:** `AGENTS.md`: a field-check bullet for the part with the spec path and the spec's five checks; add `gameexe.py` to the `engines/siglus/` sentence of the architecture section; refresh the test counts from a full `cd backend && .venv/bin/python -m pytest -n auto -q` and `cd frontend && npm test`.
- [ ] **Step 4: Commit** `git add docs AGENTS.md && git commit -m "docs: record the Siglus English font"`.
