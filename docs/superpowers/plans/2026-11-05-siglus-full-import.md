# Siglus full-game import Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every story scene of the full anemoi imports, choices included, without breaking Sana-chan or the anemoi trial; an exe-key `Gameexe.dat` no longer breaks the font build.

**Architecture:** The native-statement rule in `ss_parser.py` reads markup (`nl`/`NLI`, ruby, `"…"` literals, inline commands, half-width spaces, an optional `R`) instead of refusing any ASCII; a `selbtn(` call yields `choice` messages. The matcher in `textmap.py` lets a speaker without a name row match on its text, shares a merged earlier row, and claims kind 3 rows for choices. A measurement command, `app/engines/siglus/measure.py`, is the acceptance gate. `gameexe.py` and the extraction fall back to the exe for reading, and the build skips `Gameexe.dat` when the `Scene.pck` key cannot read it.

**Tech Stack:** Python 3.12, pytest, the fake `tests/fake_siglus_ssu.py`.

**Spec:** `docs/superpowers/specs/2026-11-05-siglus-full-import-design.md`

## Global Constraints

- Macro calls (`@T`, `@T_GF`) keep their current rules; only native statements and the new `selbtn(` choices change.
- Every example line in the spec's Problem table is a test fixture, copied verbatim (cp932 text, CRLF).
- A message the matcher cannot place still fails its scene (the scene stays unreadable); no rule may guess a row.
- Warning texts, exact: `Gameexe.dat uses the engine's own key, which siglus-ssu cannot write back; only font A is renamed`; for speaker-less lines, `<rel>: <n> line(s) name a speaker this scene's text map has no row for; their name box stays as the game draws it`.
- `choice` is the existing `Line.line_type` value for choices.
- Tests first (RED, GREEN); each rule a passing and a failing test. Commit messages `<type>: <description>`. Subagents run on sonnet (owner rule).

## Review Focus

- A Sana-chan `@T` line or a trial line that imports today must import exactly as before (same text, speaker, rows) — every existing parser and matcher test stays green unchanged (Tasks 2-4).
- A code line that is not text (`@選択肢終了`, `$$x = 1`, a label, `if(…)`) must never become a message under the relaxed rule (Task 2 test).
- `nl` inside a quoted literal is text, not a break; `"nl"` in a literal stays `nl` (Task 2 test).
- A choice whose text also appears as a dialogue line elsewhere claims the kind 3 row, not the kind 1 row (Task 4 test).
- Re-importing an existing project after these changes keeps every translation (the importer matches by text; more messages shift ordinals) (Task 5 test).

---

### Task 1: Gameexe key fallback

**Files:** Modify `backend/app/engines/siglus/gameexe.py`, `backend/app/siglus_extract.py` (`_stage_gameexe`), `backend/app/engines/siglus/build.py` (the `Gameexe` step), `backend/tests/fake_siglus_ssu.py`. Test: `test_gameexe.py`, `test_extract_job.py`, `test_build.py`.

**Interfaces:** Produces `restore_ini(dat, key_source, out, run)` unchanged; a new `readable_with(dat: Path, key_source: Path, work: Path, run: Run) -> bool`.

- [ ] **Step 1:** Fake: plan key `gei_exe_key: true` makes `-x --gei … --angou <path>` fail with `Failed to decode Gameexe.dat payload` unless `<path>` ends in `.exe`.
- [ ] **Step 2: Failing tests.** Extraction with `gei_exe_key`: `siglus_game_font` is read using the game's `SiglusEngine.exe`. Build with a font and `gei_exe_key`: succeeds, no `build/Gameexe.dat`, manifest has none of `font`/`gameexe_sha256`/`gameexe_original_sha256`, the export/build log holds the exact warning, font A is still renamed. Without `gei_exe_key`: today's behaviour (existing tests green).
- [ ] **Step 3: Implement.** Extraction: on a failed read with the archive key, retry with the exe `siglus_files(game_path)` found. Build: call `readable_with` on the staged original with `ORIGINAL_PCK` before `build_gameexe`; when false, skip the `Gameexe` step and warn.
- [ ] **Step 4:** Run `tests/engines/siglus -q` (4 known macOS failures). Commit `fix: skip a Siglus Gameexe the archive key cannot read`.

### Task 2: Native markup

**Files:** Modify `backend/app/engines/siglus/ss_parser.py`. Test: `test_ss_parser.py`.

**Interfaces:** `parse_ss` returns the same `SsMessage`; native messages now also come from statements with markup.

- [ ] **Step 1: Failing tests**, one per spec rule 3/4 with the spec's lines: `nl` → `text` has `\n` at that point, `text_raw` keeps `nl`; `NLI` likewise in native text; ruby → `「六花──」` (reading dropped), with the spaced form `ruby ("ネイチャー") 大自然 ruby`; `"by "スピカ` → `by スピカ`; `！？ 私` keeps the space; `」@bc(4555, sp13_14)R` → the command removed; `もしかしたら。` alone → a message; `"nl"` inside a literal stays text. Negative: `@選択肢終了`, `$$x = 1`, `l[0] = selbtn(背景, …)` on one line in the sample style, `if(a)`, a label line, and an ASCII word outside quotes (`abc「あ」R`) are not messages.
- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3: Implement** a native-statement reader that walks the statement once: literals, ruby, line-break tokens, inline commands, spaces; refuses any other unquoted ASCII. Keep the macro branch and `_strip_tags` behaviour for names.
- [ ] **Step 4:** Run `test_ss_parser.py` and `tests/engines/siglus -q`. Commit `feat: read Siglus native line breaks, ruby and literals`.

### Task 3: Choices

**Files:** Modify `ss_parser.py` (`SsMessage.shape` gains `"choice"`), `backend/app/engines/siglus/adapter.py` (line type). Test: `test_ss_parser.py`, `test_import.py`.

- [ ] **Step 1: Failing tests.** The spec's four-option `selbtn(` block (assigned, multi-line, `)@選択肢終了`) yields four `choice` messages, no speaker, in order; a one-line `selbtn(a, b)` yields two; an argument holding ruby or a literal is read by Task 2's markup; the import stores them with `line_type == "choice"`.
- [ ] **Step 2:** Run; FAIL. **Step 3: Implement.** **Step 4:** Run the files and the suite. Commit `feat: read Siglus selbtn choices`.

### Task 4: Matcher

**Files:** Modify `backend/app/engines/siglus/textmap.py` (`match_messages` and helpers), `adapter.py` (`_replacement` for `choice` and for speaker-less native lines; the export warning). Test: `test_textmap.py`, `test_export.py`.

- [ ] **Step 1: Failing tests** with the spec's row layouts: a speaker with no kind 2 row matches its text row (rows 111); a merged `……` claims the earlier row and is shared; the `nl` run 969-973 (with ruby 971/972) is claimed whole; the `NLI` run 347-348; four choices claim kind 3 rows 246-249 and a choice whose text also exists as a kind 1 row claims the kind 3 one; the export writes a choice's English into its kind 3 row, writes no speaker for a speaker-less line and adds the exact warning once per scene.
- [ ] **Step 2:** Run; FAIL. **Step 3: Implement**, keeping every existing matcher test green unchanged. **Step 4:** Run `tests/engines/siglus -q`. Commit `feat: match Siglus choices, merged rows and nameless speakers`.

### Task 5: Measurement command and re-import safety

**Files:** Create `backend/app/engines/siglus/measure.py`. Test: `backend/tests/engines/siglus/test_measure.py`, `test_import.py`.

**Interfaces:** `python -m app.engines.siglus.measure <dump>` prints one line per unreadable story scene (`<name>: <cause>`) and a summary `<readable>/<total> story scenes readable`; exit code 0 always. `measure(dump: Path) -> MeasureResult` with `readable: list[str]`, `unreadable: dict[str, str]`.

- [ ] **Step 1: Failing tests:** a dump fixture with one good scene, one with an unmatched message and `999_x.ss`: the summary is `1/2 story scenes readable` and the bad scene names its cause. Re-import: an existing project whose lines were imported before Task 2 (fixture), re-imported with the new parser, keeps every translation (`0 orphaned`).
- [ ] **Step 2:** Run; FAIL. **Step 3: Implement** reusing the import's own read path (no second parser). **Step 4:** Run the suite. Commit `feat: measure which Siglus scenes import`.

### Task 6: Docs and the gate

**Files:** Modify `docs/known-limits.md`, `docs/handoff-detail.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`, `AGENTS.md`.

- [ ] **Step 1:** Record the part (built on its branch, not merged), the measurement (spec Problem), the two `Not in this part` limits and the exe-key `Gameexe` limit; mark the anemoi residue limit (bare lines without `R`) as answered.
- [ ] **Step 2:** `AGENTS.md`: a field-check bullet with the spec's acceptance (rule 11) and four field-check steps; test counts from a full `-n auto` run.
- [ ] **Step 3:** Commit `docs: record the Siglus full-game import`.

The controller runs the gate on the owner's box before merge: `python -m app.engines.siglus.measure` on the full anemoi's, Sana-chan's and the trial's `dump/` folders, and a re-extraction of Sana-chan and the trial.
