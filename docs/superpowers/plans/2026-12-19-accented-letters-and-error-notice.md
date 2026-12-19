# Accented Letters and Error Notice Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Accented Latin letters stop failing QC on cp932 engines (they export as the plain letter), and the Patch page names the lines that ship as Japanese, with a note after Build and Install.

**Architecture:** One per-character swap in `app/engines/bgi/encoding.py`, used by the export (`with_lookalikes`) and QC (`unstorable`). `patching.readiness()` adds `error_lines`; the Build records `errors_left_out` in the build record and the Install route returns it. The Patch page lists the lines and adds the notes.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React, TypeScript, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-19-accented-letters-and-error-notice-design.md`

## Global Constraints

- Work on branch `fix/accented-letters-notice` in a worktree (other sessions commit in the main checkout).
- Swap rule: a character with `_stores(ch)` false, Unicode category starting `L`, whose NFKD form with combining marks removed (`unicodedata.combining`) is exactly one ASCII letter, becomes that letter. One character in, one out.
- `LOOKALIKES` keeps `—`→`―` and gains U+00A0→space and `–` U+2013→`-`.
- The stored translation is never changed by the swap. No QC warning for a swap.
- `ERROR_LINES_SHOWN = 20`. `error_lines` items are `{id, file, label}`; `errors` stays the full count.
- Copy, exact: `N lines have QC errors and ship as the original Japanese.` (`1 line has` for one). Row tail: `and N more`.
- `progress()` in `app/queries.py` is not changed (it feeds the project list and the run sidebar).
- Never call `open_db` on a live project. Do not commit `tools/VNTextPatch/names.xml`.
- UI rules: no explainer lines, no new icons beyond Lucide, IBM Plex, existing tokens (`text-indigo underline` for links, `text-muted` for secondary).

## Review Focus

- A speaker name with an accent (Renée) must export as `Renee` and no longer refuse the Build: Task 1 test.
- Build and QC must agree for every body character in U+00A0–U+024F plus `ˢ ℓ ℝ`: Task 1 property test.
- An owner-edited (`reviewed`) or `approved` line with a QC error is invisible in Triage; it must appear in `error_lines`: Task 2 test.
- A build record written before this change has no `errors_left_out`: Install must still work and show no note, and `build_policy_matches` must still match an old record: Task 3 tests.
- The Install note must follow the Install reply, not the page's readiness, after a Re-check changed the counts: Task 4 test.

---

### Task 1: The swap in export and QC

**Files:**
- Modify: `backend/app/engines/bgi/encoding.py` (module docstring, `LOOKALIKES` and its comment, `with_lookalikes`, `unstorable`)
- Test: `backend/tests/engines/bgi/test_encoding.py`, `backend/tests/test_qc.py`, `backend/tests/test_patching.py`

**Interfaces:**
- Produces: `exportable(text: str) -> str` in `encoding.py`: the text with `LOOKALIKES` applied and each swappable letter replaced. `with_lookalikes` and `unstorable` both call it. `unencodable` is unchanged (it stays the raw check; the existing tests that pass `Café` and `–` straight to `unencodable` or to the adapter's `export` keep passing).

- [ ] **Step 1: Write the failing tests** in `test_encoding.py`:
  - `test_accented_letters_become_plain_in_body_and_speaker`: `with_lookalikes({"a.bgi": [ExportMessage(1, "h", "Renée", "Café, 1ˢᵗ, Ñ")]})` gives speaker `"Renee"`, body `"Cafe, 1st, N"`.
  - `test_no_break_space_and_en_dash_are_swapped`: body `"a\u00a0b – c"` becomes `"a b - c"`.
  - `test_letters_with_no_plain_form_still_fail` (parametrize `æ ß ø ½ 👋`): `unstorable(ch) == [ch]`.
  - `test_unstorable_skips_swapped_letters`: `unstorable("Café ℓ") == []`.
  - `test_japanese_text_is_unchanged`: `exportable("が「ぱ」―") == "が「ぱ」―"`.
  - `test_qc_and_build_agree_on_every_character` (parametrize over `range(0xA0, 0x250)` plus `ˢ ℓ ℝ`): with `text = f"a{ch}b"`, `not unstorable(text) == not unencodable(with_lookalikes({"a.bgi": [ExportMessage(1, "h", None, text)]}))`.
  - In `test_qc.py`, `test_cp932_accepted_accent_has_no_encoding_issue`: a `QcEnv(cp932=True)` run on `Café time` has no `ENCODING` issue; `Bjørn` has one.
  - In `test_patching.py`, `test_bgi_build_exports_plain_letters`: follow the existing BGI build test pattern there; translation `café`, character with `speaker_en` `Renée`; the exported message holds `cafe` and speaker `Renee`, and the build does not raise.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/engines/bgi/test_encoding.py tests/test_qc.py tests/test_patching.py -q`. Expected: the new tests FAIL (`exportable` missing, `Café` still in `unstorable`).
- [ ] **Step 3: Implement `exportable`** in `encoding.py` per the Global Constraints rule; cache per character (`functools.lru_cache` on a one-character helper). Point `with_lookalikes` and `unstorable` at it. Rewrite the module docstring line that says `é` raises (it still cannot be stored; the export now writes `e`), and the `LOOKALIKES` comment.
- [ ] **Step 4: Run** the same command. Expected: all PASS, including the older tests in those files.
- [ ] **Step 5: Commit** `fix: accented letters export as their plain letter on cp932 engines`.

### Task 2: `error_lines` in readiness

**Files:**
- Modify: `backend/app/patching.py` (`readiness`, new constant `ERROR_LINES_SHOWN`)
- Test: `backend/tests/test_patching.py`, `backend/tests/api/test_patch_api.py`

**Interfaces:**
- Consumes: `progress(db)` from `app/queries.py`, `qc_label(issue: dict) -> str` from `app/qc/rules.py`.
- Produces: `readiness(db) -> dict`, the `progress` keys plus `error_lines: list[{"id": int, "file": str, "label": str}]`.

- [ ] **Step 1: Write the failing tests** in `test_patching.py`:
  - `test_readiness_lists_error_lines_in_script_order`: lines with `qc_status="error"` and an `ENCODING` issue in files `b.ks` ordinal 1 and `a.ks` ordinals 5 and 2, statuses `drafted`, `reviewed`, `approved`; result `error_lines` ids in order a:2, a:5, b:1, each `label == "Encoding"`, `file` the relative path.
  - `test_readiness_leaves_out_orphaned_error_lines`: an `orphaned` error line is absent and not counted in `errors`.
  - `test_readiness_shows_at_most_twenty`: 25 error lines give 20 in `error_lines` and `errors == 25`.
  - `test_progress_has_no_error_lines`: `"error_lines" not in progress(db)`.
  - In `test_patch_api.py`, `test_readiness_route_returns_error_lines`: `GET /patch/readiness` carries `error_lines`.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_patching.py tests/api/test_patch_api.py -q`. Expected: new tests FAIL.
- [ ] **Step 3: Implement** in `readiness`: one query joining `ScriptFile`, `where(Line.status != ORPHANED, Line.qc_status == "error")`, `order_by(ScriptFile.relative_path, Line.ordinal)`, `limit(ERROR_LINES_SHOWN)`; `label` from the first issue whose `severity == "error"` in `line.qc_issues`.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat: readiness names the lines that ship as Japanese`.

### Task 3: `errors_left_out` in the build record and the Install reply

**Files:**
- Modify: `backend/app/build_policy.py`, `backend/app/patching.py` (`_build`), `backend/app/api/patch.py` (install route)
- Test: `backend/tests/test_build_policy.py`, `backend/tests/api/test_patch_api.py`

**Interfaces:**
- Produces: `write_build_policy(..., built_at: datetime, errors_left_out: int) -> None`; `read_errors_left_out(build_dir: Path) -> int | None` (None when the record is missing, unreadable or has no key); `build_policy_matches` ignores `errors_left_out`. `POST /patch/install` returns `{"name": str, "errors_left_out"?: int}` (key left out when None).

- [ ] **Step 1: Write the failing tests:**
  - `test_build_policy.py`: `test_the_record_keeps_errors_left_out_and_still_matches` (write with 3, `read_errors_left_out == 3`, `build_policy_matches` True); `test_an_old_record_has_no_errors_left_out` (write a record without the key by hand, `read_errors_left_out is None`, `build_policy_matches` still True).
  - `test_patch_api.py`: `test_install_returns_the_count_the_build_left_out` (a project with one error line: build, then install; reply `errors_left_out == 1`; then clear that line's error in the DB and install again: still 1); `test_install_with_an_old_record_has_no_count`. Follow the file's existing install fixtures.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_build_policy.py tests/api/test_patch_api.py -q`. Expected: new tests FAIL.
- [ ] **Step 3: Implement:** `_record` unchanged; `write_build_policy` writes `_record(...) | {"errors_left_out": errors_left_out}`; `build_policy_matches` drops `errors_left_out` from the read record before comparing. In `_build`, count the error lines in the first session (same condition as `progress`'s `errors`) and pass it. The install route reads `read_errors_left_out(ctx.dir / "build")` after a successful install.
- [ ] **Step 4: Run** the same command plus `tests/assistant/test_rights.py`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: the build records how many lines it left out, and install reports it`.

### Task 4: Patch page

**Files:**
- Modify: `frontend/src/types.ts` (`Readiness`), `frontend/src/services/api.ts` (`installPatch` type), `frontend/src/pages/PatchPage.tsx`
- Test: `frontend/src/pages/PatchPage.test.tsx`

**Interfaces:**
- Consumes: Task 2's `error_lines`, Task 3's `errors_left_out`.
- Produces: `type ErrorLine = { id: number; file: string; label: string }`; `type Readiness = Progress & { error_lines: ErrorLine[] }`; `installPatch` returns `{ name: string; errors_left_out?: number }`.

- [ ] **Step 1: Write the failing tests** (update existing fixtures to carry `error_lines: []`):
  - `lists the lines that ship as Japanese`: readiness `errors: 2`, two `error_lines`; the What ships card shows links `#41` and `#57` with `href` `/p/<slug>/lines?line=41` and `?line=57`, each with its file and `Encoding`.
  - `says how many more there are`: `errors: 25` with 20 lines shows `and 5 more`.
  - `the build outcome notes lines left out`: build reply readiness `errors: 3` shows `3 lines have QC errors and ship as the original Japanese.`; with `errors: 0` the note is absent; `errors: 1` reads `1 line has QC errors ...`.
  - `the install note follows the install reply`: page readiness `errors: 0`, install reply `errors_left_out: 2` shows the 2-line note; page readiness `errors: 4` and a reply without `errors_left_out` shows no note.
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/pages/PatchPage.test.tsx`. Expected: new tests FAIL.
- [ ] **Step 3: Implement:** under the errors row in `WhatShips`, a list of `error_lines` (React Router `Link`, `#<id>` then file and label in `text-muted`), then `and N more` when `errors > error_lines.length`; one helper `leftOutNote(count: number)` returning the copy or null, used by the build and install outcomes.
- [ ] **Step 4: Run** the same test, then `npm test`, `npm run build`, `npm run lint`. Expected: PASS, build clean, lint only the three existing warnings.
- [ ] **Step 5: Commit** `feat: the Patch page lists lines that ship as Japanese`.

### Task 5: Docs and full run

**Files:**
- Modify: `docs/known-limits.md` (the Encoding section: accented letters export plain; still errors for `æ ß ø`, decomposed accents, speakers with them refuse the Build; the `Encoding` label has no Triage group), `AGENTS.md` (a "Where the plan stands" entry in the existing style: what changed, tests, field check from the spec)

- [ ] **Step 1:** Write both entries.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest -n auto -q`. Expected: only the known failures (nine Siglus, `test_xp3_brute_is_bundled_with_its_license_and_provenance`, the known flakes passing alone).
- [ ] **Step 3: Run** `cd frontend && npm run build && npx playwright test e2e/layout.spec.ts -g patch`. Expected: PASS.
- [ ] **Step 4: Commit** `docs: record accented-letter swaps and the Patch page error list`.
