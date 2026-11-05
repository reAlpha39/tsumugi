# Siglus text-routine fix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Siglus build that finds Sana-chan's `_00_fkds.ss` text routine patches its two `N` checks, recompiles that one scene and ships it, so English `n` shows in game.

**Architecture:** A pure module `app/engines/siglus/routine_fix.py` knows the routine (its two sites, the rewrite, the `nli` warning). `build.py` gains one step between `-m --apply` and `-c --dat-repack` that compiles the patched sources with `siglus-ssu -c`, unpacks the result with `-x` and swaps the one `.dat` into the stage; the payload check then allows exactly that scene to be a `real_diff`. The export warns on English `nli` when the routine is present.

**Tech Stack:** Python 3.12, `siglus-ssu` 0.5.8 (subprocess through `app/engines/siglus/tool.py`), pytest with the fake CLI `tests/fake_siglus_ssu.py`.

**Spec:** `docs/superpowers/specs/2026-11-05-siglus-text-routine-fix-design.md`

## Global Constraints

- Every `siglus-ssu` call goes through `tool.command(...)` as an argument list and runs through the build's `run`; never a shell.
- `source/` and the game folder are never written; all new files live under the build's `work` folder, which the build already removes.
- Every message that can carry tool output goes through `tool.scrub` (the key-source lines must never reach a message); reuse `_refused`.
- The two sites and their rewrites are exact text (spec, decision 1), matched on the cp932-decoded file; each must occur exactly once.
- Tests first (RED, GREEN); each new rule gets a passing and a failing test. Commit messages `<type>: <description>`.
- Subagents run on sonnet (owner rule).

## Review Focus

- A real `_00_fkds.ss` has CRLF line endings: the rewrite must leave every `\r\n` as it was (Task 1 test).
- The scene may be spelled `_00_FKDS.ss`, and `-x` may write `_00_FKDS.dat` while the stage holds `_00_fkds.dat`: the swap replaces the staged file, never adds a second (Tasks 1 and 2 tests).
- A `_00_fkds.ss` that is not cp932 text is an unknown routine (warning, build unpatched), not a crash (Task 2 test).
- A failed `-c` fails the build with the tool's line, no key in the message, no archive and no record left (Task 2 test).
- The `nli` warning is for macro lines only: a native line never passes through `@T` (Task 4 test).

---

### Task 1: The routine module

**Files:**
- Create: `backend/app/engines/siglus/routine_fix.py`
- Test: `backend/tests/engines/siglus/test_routine_fix.py`

**Interfaces:**
- Produces: `ROUTINE_SCENE = "_00_fkds"`; `find_routine(source: Path) -> Path | None` (the `.ss` under `source` whose name, case-folded, is `_00_fkds.ss`); `patch_routine(text: str) -> str | None` (both sites rewritten, or `None` when either site is missing or occurs more than once); `nli_warning(rel: str, ordinal: int, body: str) -> str | None`.

- [ ] **Step 1: Write the failing tests** in `test_routine_fix.py`, with a fixture string `ROUTINE` holding both sites on CRLF lines with the real surrounding shape:

```python
SITE_BUBBLE = 'IF($stmp[00]=="N"){'
SITE_WINDOW = 'case("N")\tIF($msg_org.mid($tmp[00],3) == "NLI"){$tmp[00] += 2}'
ROUTINE = ("\t//head\r\n\t\t" + SITE_BUBBLE + "\t//##NLI\r\n"
           "\t\t\t" + SITE_WINDOW + "\t//tail\r\n")
```

  - `test_both_sites_are_rewritten`: `patch_routine(ROUTINE)` contains `'IF(($stmp[00]=="N")&&($msg_fk.mid($count[00],3)=="NLI")){'` and `SITE_WINDOW + 'else{$msg_bl += $msg_org.mid($tmp[00],1)}'`, and no longer contains `SITE_BUBBLE`.
  - `test_line_endings_are_kept`: the result's `count("\r\n")` equals the input's, and it holds no `"\n"` that is not preceded by `"\r"`.
  - `test_a_missing_or_doubled_site_is_not_the_known_routine`: `patch_routine` returns `None` for `ROUTINE.replace(SITE_WINDOW, "")` and for `ROUTINE + SITE_BUBBLE`.
  - `test_find_routine_ignores_case_and_returns_none_without_it`: in `tmp_path`, `_00_FKDS.ss` is found; a folder holding only `a.ss` gives `None`.
  - `test_nli_warning`: `nli_warning("a.ss", 3, "In the moonlight")` is `'a.ss:3 holds "nli", which this game\'s text routine reads as a line break'`; `"ONLINE"` warns too; `"Night falls"` gives `None`.

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_routine_fix.py -v`. Expected: FAIL, module not found.

- [ ] **Step 3: Implement `routine_fix.py`.** The sites and rewrites as module constants (spec, decision 1); `patch_routine` checks each site's `str.count == 1` before replacing; `nli_warning` matches `nli` case-insensitively. Module docstring: why the routine drops `N` (spec, Problem) in three or four sentences.

- [ ] **Step 4: Run** the same command. Expected: PASS.

- [ ] **Step 5: Commit** `git add backend/app/engines/siglus/routine_fix.py backend/tests/engines/siglus/test_routine_fix.py && git commit -m "feat: recognise and rewrite the Sana-chan text routine"`

### Task 2: Compile the patched scene and swap it into the stage

**Files:**
- Modify: `backend/app/engines/siglus/build.py` (`_build`, `_write_manifest`; new `_compile_args`, `_fix_routine`)
- Modify: `backend/tests/fake_siglus_ssu.py` (`main`'s `-c` branch; new `_compile`)
- Test: `backend/tests/engines/siglus/test_build.py`

**Interfaces:**
- Consumes: Task 1's `ROUTINE_SCENE`, `find_routine`, `patch_routine`.
- Produces: `_fix_routine(profile: int, source: Path, scripts: Path, stage: Path, run: Run, work: Path) -> str | None` returning the staged `.dat`'s stem when it swapped one in; `_write_manifest(out_dir, original, built, profile, fixed: str | None)` writing `"routine_fixed": fixed`.

- [ ] **Step 1: Teach the fake `-c` without `--dat-repack`.** `_compile(src: str, out: str, plan: dict) -> int`: `plan.get("fail") == "compile"` fails through `_fail`; otherwise it writes a JSON archive `{"counts": {...as _repack computes from the folder...}, "scenes": {stem: [[0, 0, sha256 of the .ss bytes]]}}` for every `.ss` in `src`, so the test can see which source was compiled. `main` sends `-c` to `_repack` only when `--dat-repack` is in argv, else to `_compile(argv[-2], argv[-1], plan)`. Docstring line in the module header naming the new call.

- [ ] **Step 2: Write the failing tests** in `test_build.py`. A helper writes `source/<name>.ss` as cp932 with Task 1's `ROUTINE` shape (copy the two site constants); the `project` fixture gets scenes `{**SCENES, "_00_fkds": [[0, 3, "NLI"]]}` for these tests.
  These tests leave the fake's payload for `_00_fkds` at its default `text_only`, so they pass before Task 3; Task 3 adds the `real_diff` override to them.
  - `test_a_known_routine_is_compiled_and_swapped`: the build succeeds; exactly one call has `-c` without `--dat-repack`, with `--const-profile 2`; the built archive's `_00_fkds` scene rows are `[[0, 0, sha256(patch_routine(ROUTINE).encode("cp932"))]]`; `siglus-build.json` has `"routine_fixed": "_00_fkds"`; the log has a line naming `_00_fkds`.
  - `test_a_differently_cased_routine_replaces_the_staged_scene`: source `.ss` named `_00_FKDS.ss`, staged `.dat` `_00_fkds.dat`: the archive holds one routine scene, `_00_fkds`, with the compiled rows.
  - `test_no_routine_compiles_nothing`: without the `.ss`, no `-c` call lacks `--dat-repack`, and `"routine_fixed"` is `None`.
  - `test_an_unknown_routine_is_logged_and_left_alone`: a `_00_fkds.ss` missing one site, and one holding bytes cp932 cannot decode (`b"\x81\x00"`), both build unpatched with a warning naming the file.
  - `test_a_translated_line_in_the_routine_scene_refuses`: `make_scripts({"_00_fkds": {0: "x"}})` raises `RuntimeError` naming `_00_fkds`.
  - `test_a_failed_compile_fails_the_build`: plan `fail="compile"` raises `RuntimeError` naming `-c`; no `Scene.pck` and no `siglus-build.json` in `build/`. Add `"compile": {"fail": "compile"}` to the cases of `test_key_bytes_never_reach_a_message` and `test_the_work_folder_is_removed_on_failure` (those tests need the routine `.ss` in source for this case).

- [ ] **Step 3: Run** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_build.py -v`. Expected: the new tests FAIL (no compile call, no `routine_fixed`).

- [ ] **Step 4: Implement.** `_compile_args(profile, folder, pck)` is `["--const-profile", str(profile), "-c", str(folder), str(pck)]`. `_fix_routine`: `find_routine(source)`; none: return `None`. Decode cp932 (a `UnicodeDecodeError` is an unknown routine) and `patch_routine`; `None`: `logger.warning` naming the file, return `None`. A filled text map in `scripts` for the routine's `.dat` (`<stem>.dat.csv`, case-folded): raise `RuntimeError`. Otherwise copy every `.ss`, `.inc` and `KEY_TABLE` from `source` flat into `work / "routine-src"` with `_copy`, overwrite the routine `.ss` there with the patched text (cp932), run the compile to `work / "routine.pck"` (non-zero exit: `_refused("-c", ...)`; missing or empty archive: `RuntimeError`), unpack it to `work / "routine-x"` the way `_unpack` does (one output folder), find the routine `.dat` there case-insensitively, and copy it over the staged `.dat` whose name case-folds to `<ROUTINE_SCENE>.dat`. Log `Siglus build: patched the text routine in <stem> so an English N shows`. In `_build`, call it after `_apply` and before the `try`; pass its result to `_write_manifest`. Generalise `_unpack` with a `base` argument rather than copying it.

- [ ] **Step 5: Run** the same command, then `cd backend && .venv/bin/python -m pytest tests/engines/siglus -q`. Expected: PASS.

- [ ] **Step 6: Commit** `git add backend/app/engines/siglus/build.py backend/tests/fake_siglus_ssu.py backend/tests/engines/siglus/test_build.py && git commit -m "feat: compile the patched text routine into a Siglus build"`

### Task 3: The payload check allows exactly the patched scene

**Files:**
- Modify: `backend/app/engines/siglus/build.py` (`_check_payload`, its call in `_build`)
- Test: `backend/tests/engines/siglus/test_build.py`

**Interfaces:**
- Consumes: Task 2's `_fix_routine` result.
- Produces: `_check_payload(profile: int, built: Path, original: Path, run: Run, work: Path, fixed: str | None) -> None`.

- [ ] **Step 1: Write the failing tests.**
  - `test_the_patched_scene_may_really_differ`: Task 2's two routine tests get plan `payload_overrides={"_00_fkds": "real_diff"}`, as the real tool reports it, and still pass.
  - `test_the_patched_scene_must_really_differ`: routine present, no payload override (the fake reports `_00_fkds` as `text_only`): `RuntimeError` containing `did not reach _00_fkds`.
  - `test_another_real_diff_still_fails_with_the_fix`: overrides `{"_00_fkds": "real_diff", "a": "real_diff"}`: `RuntimeError` naming `a: real_diff` and not `_00_fkds`.
  - `test_without_the_fix_a_routine_real_diff_fails`: no routine `.ss`, override `{"a": "real_diff"}` keeps today's message (existing test stays green).

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_build.py -k "patched_scene or real_diff" -v`. Expected: FAIL.

- [ ] **Step 3: Implement.** With `fixed` set: the row whose name case-folds to `fixed` must have payload `real_diff`, else `RuntimeError(f"the text routine fix did not reach {fixed}; ...")`; that row is left out of `report.bad_scenes`; the summary's `real_diff` must equal 1 (0 without the fix); `unavailable` and `INCOMPLETE` still refuse; `same + text_only == len(report.scene_rows(rows))` stays as it is.

- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/engines/siglus -q`. Expected: PASS.

- [ ] **Step 5: Commit** `git add backend/app/engines/siglus/build.py backend/tests/engines/siglus/test_build.py && git commit -m "feat: let the payload check accept the patched text routine"`

### Task 4: Warn on English `nli`

**Files:**
- Modify: `backend/app/engines/siglus/adapter.py` (`export_scripts`)
- Test: `backend/tests/engines/siglus/test_export.py`

**Interfaces:**
- Consumes: Task 1's `find_routine`, `patch_routine`, `nli_warning`.

- [ ] **Step 1: Write the failing tests.** Using `staged(...)` plus a cp932 `source/_00_fkds.ss` holding the known routine:
  - `test_english_nli_in_a_macro_line_is_warned_when_the_routine_is_present`: `SANA` with body `"In the moonlight"`: `siglus-export.json` `warnings` contains `'a.ss:0 holds "nli", which this game\'s text routine reads as a line break'`.
  - `test_no_routine_no_nli_warning`: the same without `_00_fkds.ss`: `warnings == []`.
  - `test_a_native_line_gets_no_nli_warning`: `ANEMOI` with body `"In the moonlight"` and the routine present: no `nli` warning.

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_export.py -k nli -v`. Expected: FAIL.

- [ ] **Step 3: Implement.** In `export_scripts`, decide once whether the known routine is present (`find_routine(source)` plus a successful cp932 decode and `patch_routine`), and for each exported message whose parsed shape is `macro`, append `nli_warning(rel, m.ordinal, m.body)` when it is not `None`.

- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/engines/siglus -q`. Expected: PASS.

- [ ] **Step 5: Commit** `git add backend/app/engines/siglus/adapter.py backend/tests/engines/siglus/test_export.py && git commit -m "feat: warn when a Sana-chan line holds nli"`

### Task 5: Docs

**Files:**
- Modify: `docs/known-limits.md` (Siglus build/install list), `docs/handoff-detail.md` (Siglus part status), `docs/superpowers/plans/2026-10-23-master-plan.md` (Siglus section status), `AGENTS.md` (field-check list entry and test counts)

- [ ] **Step 1:** `known-limits.md`: a bullet saying the known routine is patched at build, `#` and English `nli` are still read by the routine (the export warns on `nli`), and another game's routine is not recognised. Remove nothing else.
- [ ] **Step 2:** `handoff-detail.md` and the master plan: one paragraph each: what the fix does, the spike's measurements (spec, Problem), and that the field check in the spec is outstanding.
- [ ] **Step 3:** `AGENTS.md`: add the part to the field-check list with the spec path and the spec's four checks; refresh the test counts from a full `-n auto` run.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -n auto -q` and record the counts.
- [ ] **Step 5: Commit** `git add docs AGENTS.md && git commit -m "docs: record the Siglus text-routine fix"`
