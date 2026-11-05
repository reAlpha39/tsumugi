# Siglus font A Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** With a Siglus font set, the export also renames the game's font A (`$$set_config_prefont_name(0, "…")`) in that scene's string table, so the game's own A and Reset pick the chosen font.

**Architecture:** A pure finder in `app/engines/siglus/prefont.py` locates the one call across the staged `.ss` scenes, reading comments the way `ss_parser` does. `SiglusAdapter.export_scripts` then fills that scene's text map rows whose `original` is the old name, merged with any translated rows, and records `font_scene` (or a warning) in `siglus-export.json`. The build needs no change: `-m --apply` writes the rows like any translation.

**Tech Stack:** Python 3.12, pytest with `tests/fake_siglus_ssu.py`.

**Spec:** `docs/superpowers/specs/2026-11-05-siglus-font-a-design.md`

## Global Constraints

- The export changes; the build only gains one log line (`Siglus build: renamed font A in <scene>` when the export record has a `font_scene`); install and uninstall stay as they are.
- The call matched is exactly `$$set_config_prefont_name(0, "<name>")` with a plain string literal, outside `//`, `;` and `/* … */` comments; exactly one across all staged scenes, else no rename.
- Without `siglus_font`: no extra text map is written and `font_scene` is `null` in `siglus-export.json`.
- Warning text, exact: `no $$set_config_prefont_name(0, …) found; the game's own font setting may still pick its old font`.
- Tests first (RED, GREEN); each rule a passing and a failing test. Commit messages `<type>: <description>`. Subagents run on sonnet (owner rule).

## Review Focus

- The scene holding the call also has translated lines: its text map carries both the translations and the font row (Task 2 test).
- The old name appears in more than one row of that scene, or in another scene's text map (anemoi: `FOT-キアロ Std B` is in `app_macro.dat.csv` too): only rows in the call's own scene change (Task 2 test).
- The call is spelled with extra spaces, or sits in a comment, or uses index `1`: matched, not matched, not matched (Task 1 tests).
- A `.ss` that is not cp932 text is skipped, not a crash (Task 1 test).
- The font row becomes the build's read-back probe when it is the first changed row; the build still passes (Task 2 build test).

---

### Task 1: Find font A

**Files:**
- Create: `backend/app/engines/siglus/prefont.py`
- Modify: `backend/app/engines/siglus/ss_parser.py` (expose the comment scanner)
- Test: `backend/tests/engines/siglus/test_prefont.py`

**Interfaces:**
- Produces:
  - `ss_parser.code_lines(text: str) -> list[str]` — each line of a scene with its comments removed (string literals kept), using the same one-pass scanner `parse_ss` uses; a `/*` left open is closed at the end of the text rather than raised. `parse_ss` keeps its behaviour.
  - `prefont.find_font_a(source: Path, rels: Iterable[str]) -> tuple[str, str] | None` — `(rel, name)` when exactly one of the given `.ss` files (cp932, relative to `source`) holds the call; `None` otherwise. A file that does not decode is skipped.

- [ ] **Step 1: Write the failing tests** in `test_prefont.py`:
  - `test_the_one_call_is_found`: a scene with `\t$$set_config_prefont_name(0, "Noto Sans CJK JP DemiLight")\r\n` and one with `$$set_config_prefont_name(1, "FOT-キアロ Std B")` give `("_config_text.ss", "Noto Sans CJK JP DemiLight")`.
  - `test_spacing_inside_the_call_is_allowed`: `$$set_config_prefont_name( 0 ,"X" )` is found.
  - `test_a_commented_call_is_not_found`: the call after `//`, after `;`, and inside `/* … */` gives `None`.
  - `test_two_calls_or_none_give_nothing`: two scenes each with an index-0 call give `None`; no call anywhere gives `None`.
  - `test_an_undecodable_scene_is_skipped`: a file of bytes `b"\x81\x00"` beside the real scene still gives the real scene.
  - `test_code_lines_strips_comments_and_keeps_strings`: `'a // b\n@T("x // y")R\n/* c'` gives `['a ', '@T("x // y")R', '']`.

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_prefont.py -v`. Expected: FAIL (module not found).

- [ ] **Step 3: Implement.** `code_lines` reuses the scanner behind `parse_ss` (the function that already removes comments one line at a time) without duplicating it; `find_font_a` matches `\$\$set_config_prefont_name\(\s*0\s*,\s*"([^"\r\n]*)"\s*\)` on each code line.

- [ ] **Step 4: Run** the file, then `cd backend && .venv/bin/python -m pytest tests/engines/siglus -q` (2 known macOS `...differently_spelled_record` failures, each in two layouts). Expected: PASS.

- [ ] **Step 5: Commit** `git commit -m "feat: find a Siglus game's font A"` with explicit paths.

### Task 2: The export renames font A

**Files:**
- Modify: `backend/app/engines/siglus/adapter.py` (`export_scripts`), `backend/app/engines/siglus/build.py` (`_export` reads `font_scene`; `_build` logs it)
- Test: `backend/tests/engines/siglus/test_export.py`, `backend/tests/engines/siglus/test_build.py`

**Interfaces:**
- Consumes: Task 1's `find_font_a`.
- Produces: `siglus-export.json` gains `"font_scene": <rel | null>`; with the font set and no call found, its `warnings` gains the exact warning from the Global Constraints.

- [ ] **Step 1: Write the failing tests** (`staged(...)` helpers in `test_export.py`; a `_config_text` scene with the call in its `.ss` and rows `(0, 3, "Noto Sans CJK JP DemiLight")`, `(1, 3, "FOT-キアロ Std B")`):
  - `test_a_font_renames_font_a`: with `config["siglus_font"] = "ＭＳ ゴシック"` and no translated line in that scene, `_config_text.dat.csv` is written with row 0's replacement `ＭＳ ゴシック`, row 1 untouched, and the record has `"font_scene": "_config_text.ss"` and no warning.
  - `test_font_a_merges_with_translated_rows`: the same scene also has a translated message: both its translated row and row 0 are filled.
  - `test_only_the_calls_scene_changes`: another scene's text map also holds `Noto Sans CJK JP DemiLight`: it is not written (or written untouched if it has translations).
  - `test_no_font_renames_nothing`: without the font, no `_config_text.dat.csv` is written and `font_scene` is `None`.
  - `test_a_font_without_the_call_warns`: no scene holds the call: the record's warnings hold the exact text and `font_scene` is `None`.
  - In `test_build.py`, `test_a_font_a_row_is_applied_and_reads_back`: with only the font row changed (no translations), the build succeeds, the fake's applied count is 1, the built archive's `_config_text` row 0 is `ＭＳ ゴシック`, and the log holds `Siglus build: renamed font A in _config_text.ss`.

- [ ] **Step 2: Run** both files. Expected: FAIL.

- [ ] **Step 3: Implement.** In `export_scripts`, when `config.get("siglus_font")` is set, call `find_font_a` over the staged `.ss` files, then for that scene compute `{row.index: font for row in rows if row.kind == 3 and row.original == name}`, merge it under any translated values for the same scene (a translated value for the same row wins), and write the scene's text map through the same `fill_csv` / `_export_basename` path as the others. Record `font_scene` and, when not found, the warning. The "nothing to export" refusal still applies when neither translations nor a font row were written.

- [ ] **Step 4: Run** both files and `tests/engines/siglus tests/test_patching.py -q`. Expected: PASS.

- [ ] **Step 5: Commit** `git commit -m "feat: rename a Siglus game's font A with the chosen font"` with explicit paths.

### Task 3: Docs

**Files:**
- Modify: `docs/known-limits.md`, `docs/handoff-detail.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`, `AGENTS.md`

- [ ] **Step 1:** `known-limits.md`: in the English-font limits, say that anemoi's own settings screen picks the font (A, B, Reset) and that the export now renames font A; add the spec's two known limits.
- [ ] **Step 2:** `handoff-detail.md` and the master plan: one paragraph each on the finding, the spike (23 rows applied, two scenes `text_only`, A and Reset give `ＭＳ ゴシック` in game) and the outstanding field check. Also record that the English-font field check passed its steps 1-4 on anemoi on 2026-11-05 (re-extract stored the game font, the build wrote `Gameexe.dat` with `ＭＳ ゴシック`, install made both backups, clearing the font restored the original `Gameexe.dat`, uninstall restored both originals) and that the game's own settings overrode it.
- [ ] **Step 3:** `AGENTS.md`: replace the English-font field-check bullet with one covering both parts (English-font steps 1-4 passed 2026-11-05; outstanding: this part's three checks); refresh the test counts from `cd backend && .venv/bin/python -m pytest -n auto -q`.
- [ ] **Step 4: Commit** `git add docs AGENTS.md && git commit -m "docs: record the Siglus font A"`.
