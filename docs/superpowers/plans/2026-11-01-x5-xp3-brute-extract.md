# X5: xp3-brute and blank-line messages Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extract with bundled tools and the extract agent get rearo's scripts out with xp3-brute, and its blank-line `.ks` scenes import one line per message.

**Architecture:** A new `app/xp3brute.py` holds the command and summary helpers; `extract_attempts.py` gains one attempt after the Cxdec_Tools loop that copies the exe, the game's modules and `data*.xp3` into `cxdec-work\in` and runs `unpack` per archive. `ks_parser.ParserConfig` gains `blank_line_ends_message`; the Kirikiri adapter decides it on a project's first import and the import answer carries a `parser_note`.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React/TypeScript, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-01-xp3-brute-extract-design.md`.

## Global Constraints

- Every subprocess gets an argument list, never a shell.
- Nothing is ever written to the game folder; xp3-brute reads only copies in `cxdec-work\in`.
- A project that already has lines parses exactly as before (no `blank_line_ends_message` saved, `False` used).
- Every subagent runs on sonnet.
- Do not commit `tools/VNTextPatch/names.xml`. Never `git add .` or `git commit -a`.
- Tests first (RED, GREEN); each new branch gets a passing and a failing test.

## Review Focus

1. **An existing `.ks` project re-imported after this part.** Expected: no key saved, lines unchanged. Pinned in Task 3 (`a project with lines is parsed as before and saves nothing`).
2. **A blank line that is only spaces or a full-width space (`\u3000`).** Expected: still a boundary. Pinned in Task 2.
3. **A `plugin\` entry that is a link, or a nested folder under `plugin\`.** Expected: skipped, never followed. Pinned in Task 4.
4. **Stop while xp3-brute runs, and a job deadline reached mid-call.** Expected: the process tree is killed, `cancelled` / `failed`, `cxdec-work` removed. Pinned in Task 4.
5. **An Hxv4 game that reaches xp3-brute.** Expected: `--no-hx-name-bootstrap` is passed and nameless output fails the check instead of waiting. Pinned in Task 4 (`the command passes --no-hx-name-bootstrap`, `nameless output fails the check`).

---

### Task 1: Bundle xp3-brute (controller, done by hand)

**Files:**
- Create: `tools/xp3-brute/xp3brute.exe` (from `D:\Code\oss\xp3-brute\target\release\xp3brute.exe` on the owner's box), `tools/xp3-brute/LICENSE-xp3-brute.txt` (MIT, holder from `Cargo.toml`), `tools/xp3-brute/THIRD_PARTY_NOTICES.md` (the repo's own file).
- Modify: `tools/README.md` (xp3-brute section: commit `c82cb14302138125640478556723705aa720007b`, build steps, the unicorn GPL-2.0 note, SHA-256 of each shipped file).
- Test: `backend/tests/test_bundled_tools.py`: `test_xp3_brute_is_bundled_with_its_license_and_provenance` hashes each shipped file against the README, as the GARbro test does.

- [ ] Steps: write the test (FAIL), copy the files, write the README section, run `pytest tests/test_bundled_tools.py` (PASS), commit `chore: bundle xp3-brute`.

### Task 2: Blank-line messages in the parser

**Files:**
- Modify: `backend/app/engines/kirikiri/ks_parser.py` (`ParserConfig.blank_line_ends_message: bool = False`, its `_CHECKS` entry (a bool), `to_dict`, and `_parse`).
- Test: `backend/tests/engines/kirikiri/test_ks_parser.py` (or the file that already tests `parse`; keep with its neighbours).

**Interfaces:**
- Produces: `ParserConfig(blank_line_ends_message=True)`; `to_dict()` always includes the key.

`_parse`: when the flag is on, a `newline` token whose previous non-whitespace-text token is also a `newline` closes the segment, as a boundary tag does (no region for the blank line itself; `seg` restarts after it). Text tokens that are only whitespace (spaces, tabs, `\u3000`) between the two newlines do not count as text.

- [ ] **Step 1: Write the failing tests**
  - `test_blank_line_ends_a_message_when_on`: `"【忍】\r\n「えっと」\r\n\r\n移動教室の最中。\r\n\r\n"` gives 2 regions: speaker `忍` body `「えっと」`, then narration `移動教室の最中。`.
  - `test_blank_line_is_ignored_when_off`: the same text with the default config gives 1 region (today's behaviour).
  - `test_two_text_lines_without_a_blank_stay_one_message`: `"一瞬驚いた。\r\n天咲はそのまま。\r\n\r\n"` gives 1 region whose body holds both lines and the `\r\n` between them.
  - `test_whitespace_only_line_counts_as_blank`: a line of `"\u3000 "` between two messages still splits them.
  - `test_boundary_tags_still_split_with_blank_lines_on`: `"あ[p]い\r\n\r\n"` gives 2 regions.
  - `test_commands_and_comments_between_messages`: `"@彩愛 voice=a_1\r\n【彩愛】\r\n「えへへ」\r\n\r\n;comment\r\n\r\n"` gives 1 region, speaker `彩愛`.
  - `test_from_dict_refuses_a_non_bool_blank_line_flag`: `{"blank_line_ends_message": "yes"}` raises `ValueError`.
  - `test_render_script_round_trips_with_blank_lines_on`: rendering with no edits gives the original bytes; an edit of region 1 replaces only its body.
- [ ] **Step 2: Run, expect FAIL**: `cd backend && .venv/bin/python -m pytest tests -k blank_line -q`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the parser tests and the whole backend suite, expect PASS.**
- [ ] **Step 5: Commit** `feat: a blank line can end a .ks message`

### Task 3: Decide it on the first import, and say so

**Files:**
- Modify: `backend/app/engines/base.py` (`ImportResult.blank_lines: bool | None = None`: the decision made by this import, None when none was made).
- Modify: `backend/app/engines/kirikiri/adapter.py` (`import_scripts` / `_import`: decide before parsing `.ks`).
- Modify: `backend/app/api/projects.py` (`_import`: pass whether the project has lines; save the decision into `project.parser_config` in the same transaction; add `parser_note` to the answer when the decision is `True`).
- Modify: `backend/app/extracting.py` (after `run_import` in a job, log `parser_note` as an `info` event when present).
- Modify: `frontend/src/pages/settings/TextBoxPage.tsx` (`REGION_SETTINGS` gains `['blank_line_ends_message', 'blank-line messages']`).
- Test: `backend/tests/engines/kirikiri/test_adapter.py` (or the adapter import tests), `backend/tests/api/test_import.py` (or where `run_import` is tested), `frontend/src/pages/settings/TextBoxPage.test.tsx` (or `SettingsPage.test.tsx` where the region note is tested).

**Interfaces:**
- Consumes: Task 2's `ParserConfig.blank_line_ends_message`.
- Produces: `import_scripts(..., config, exclude_archives, encrypted, first_import: bool = False)`; `PARSER_NOTE = "Most scripts have no [p], [cm] or [er]: a blank line ends a message (Settings › Text box)"` in `adapter.py`; the import answer's optional `parser_note`.

Decision rule (spec): only when `first_import` and the config dict has no `blank_line_ends_message` key and the scripts are `.ks`. Count the `.ks` files whose decoded text (after descrambling, as `_stage_and_parse` does) has at least one non-blank line that is not a comment (`;`), a command (`@`), a tag-only line or a label (`*`). If that count is at least 10 and fewer than 1 in 10 of them contain a boundary tag from `config.boundary_tags` (`[p]`, `[cm]`, `[er]`, case-insensitive, with or without attributes), the decision is `True`; otherwise `False`. Parse with the decided value. *Ruling for the implementer:* decode once and reuse the text for parsing; do not read files twice.

- [ ] **Step 1: Write the failing tests**
  - `first import of 10 tagless .ks turns blank lines on and notes it`: the answer has `parser_note == PARSER_NOTE`, the project's `parser_config["blank_line_ends_message"] is True`, and a 3-message file imports as 3 lines.
  - `first import of .ks that use [p] saves false and no note`.
  - `fewer than 10 text .ks decide false`.
  - `a project with lines is parsed as before and saves nothing`: a second import of the tagless set into a project that already has lines leaves `parser_config` without the key and the line count unchanged.
  - `an owner's saved value is kept`: `parser_config = {"blank_line_ends_message": False}` on a first import of tagless files stays `False`, no note.
  - `.scn imports never get the key`.
  - in `test_extracting.py` (or the X4 chain tests): `a job import logs the parser note`.
  - frontend: `changing blank_line_ends_message shows the re-import note naming blank-line messages`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run backend suite and `cd frontend && npm test`, expect PASS.**
- [ ] **Step 5: Commit** `feat: the first .ks import decides blank-line messages`

### Task 4: xp3-brute in Extract with bundled tools

**Files:**
- Create: `backend/app/xp3brute.py`.
- Modify: `backend/app/cxdec_extract.py` (`_run_tool` and `_follow_tool` gain `timeout_s: float | None = None`; None keeps `CXDEC_TIMEOUT_S`).
- Modify: `backend/app/extract_attempts.py` (`Run.tool` passes `timeout_s`; new `copy_modules`, `attempt_xp3brute`; `run_chain` tries it after the Cxdec loop, before `FINAL_FAILURE`; the module docstring names it).
- Modify: `frontend/src/components/projects/GetScriptsPanel.tsx` (intro: "Tries GARbro, then Cxdec_Tools, then xp3-brute, without running the game.") and its test.
- Create: `backend/tests/fake_xp3brute.py` (like `fake_garbro.py`: `FAKE_XP3BRUTE_PLAN` maps an archive name to `{"entries": {name: str}, "exit": int, "sleep": s, "solved": n}`; writes entries under `<out-dir>`, prints `summary total=N solved=S unresolved=U ...`, records its argv to a file named in the plan so tests can assert flags).
- Test: `backend/tests/test_xp3brute.py`, chain tests in `backend/tests/test_cxdec_extract.py`.

**Interfaces:**
- Produces in `app/xp3brute.py`: `XP3BRUTE = "xp3-brute/xp3brute.exe"`; `unpack_command(settings, archive: Path, out: Path, exe: Path, modules: Path) -> list[str]` returning `[tool, "unpack", archive, out, "--exe", exe, "--filter-exe", modules, "--no-hx-name-bootstrap", "--no-progress"]`; `parse_summary(lines: Iterable[str]) -> tuple[int, int, int] | None` (total, solved, unresolved from the last `summary total=` line); `fails(returncode, tail, summary) -> bool` (non-zero exit, or a summary with `solved=0`, or no summary line).
- Produces in `extract_attempts.py`: `copy_modules(r: Run, game_path: Path, into: Path) -> bool` (copies top-level `*.dll`/`*.tpm` and `plugin\*.dll`/`*.tpm` as real files, skipping links and anything deeper; False when cancelled), `attempt_xp3brute(r: Run, game_exe: Path, archives: list[Path]) -> Attempt`.

`attempt_xp3brute`: label `xp3-brute`; log `Trying xp3-brute on <names>`; remove `in` and `out` (via `_remove`) then `cx._copy_inputs` (exe and archives) and `copy_modules` into `in`; for each archive run `unpack_command(..., out=r.work / "out" / archive.name, ...)` with `cwd=r.work`, `fails=xp3brute.fails`, `timeout_s=max(1, r.deadline - time.monotonic())`; log `xp3-brute solved S of T entries in <archive>`, and `xp3-brute left U of T entries unresolved in <archive>` when U > 0; a failed call fails the attempt with its tail; then `cx._select_scripts(r.work / "out", archives)` as the Cxdec attempt does. The disk check before it uses `_space_problem` on the archives (modules are small; *ruling:* not counted).

- [ ] **Step 1: Write the failing tests**
  - `test_xp3brute.py`: `unpack_command` exact list (with `--no-hx-name-bootstrap`); `parse_summary` reads `summary total=2686 solved=2686 unresolved=0 ignored=0 reconstruct_failed=0` and returns None with no summary; `fails` true for exit 1, for `solved=0`, for no summary, false for exit 0 with `solved>0`.
  - chain: `xp3-brute runs after GARbro and both Cxdec modes fail, and its .ks pass and are taken` (log order: GARbro failed, Cxdec recover failed, dump, `Trying xp3-brute`, `solved 3 of 3`, `passed`, `.ks taken`).
  - chain: `xp3-brute never runs when Cxdec recover passes`.
  - chain: `copy_modules takes top-level and plugin dll/tpm only` (a `plugin\sub\x.dll` and a `readme.txt` are not copied; a link in `plugin\` is skipped, POSIX-only symlink test like the existing ones).
  - chain: `the game folder is unchanged after an xp3-brute attempt` (snapshot before/after).
  - chain: `xp3-brute with solved=0 fails and the chain ends with the final failure`.
  - chain: `unresolved entries are logged and the check decides`.
  - chain: `nameless output fails the check` (entries without extensions).
  - chain: `Stop during xp3-brute ends cancelled and removes cxdec-work` (fake sleeps).
  - chain: `the xp3-brute call is bounded by the job deadline, not 600 s` (assert the `timeout_s` passed through a spy on `cx._run_tool`).
  - frontend: the panel intro names xp3-brute.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the backend suite, `npm test`, `npm run build`, `npm run lint`, expect PASS.**
- [ ] **Step 5: Commit** `feat: Extract with bundled tools tries xp3-brute last`

### Task 5: Agent instructions

**Files:**
- Modify: `backend/app/extracting.py` (`KNOWN_TOOLS` bundled row; `_INSTRUCTIONS`: Start here step for xp3-brute after Cxdec_Tools with the copy rule; "When to stop early" gains xp3-brute; "Bundled tools: how to use" line; `API_TOOLS` names `run(program={xp3brute}, ...)`; `write_instructions` formats `{xp3brute}`).
- Test: `backend/tests/test_extracting.py`.

The Start here step text (verbatim):

> 4. If GARbro and Cxdec_Tools both fail, run xp3-brute on a copy. Make `{xp3brute_in}` and copy into it the game exe, every `*.dll` and `*.tpm` at the top of the game folder, the `plugin` folder's `*.dll` and `*.tpm` (keep the `plugin` folder), and one archive (`data.xp3` first). Run `"{xp3brute}" unpack "<copied archive>" "{xp3brute_out}\<archive name>" --exe "<copied exe>" --filter-exe "{xp3brute_in}" --no-hx-name-bootstrap --no-progress`. It emulates the game's own decryption module; the last line reads `summary total=N solved=S unresolved=U`. Then check the files as in step 3.

(`{xp3brute_in}` = `<agent_dir>\xp3brute-in`, `{xp3brute_out}` = `<agent_dir>\xp3brute-out`; the app's cleanup removes both like `cxdec-in`/`cxdec-out`: add them to the folders the extract cleanup removes.)

- [ ] **Step 1: Write the failing tests**
  - `both texts name the bundled xp3-brute and its unpack call`.
  - `the xp3-brute step comes after the Cxdec_Tools steps and before Known tools`.
  - `the stop-early list names xp3-brute`.
  - `API text names run(program=<xp3brute>)`.
  - `known tools lists xp3-brute as bundled`.
  - `the extract cleanup removes xp3brute-in and xp3brute-out`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the backend suite, expect PASS.**
- [ ] **Step 5: Commit** `feat: the extract agent knows xp3-brute`

### Task 6: Hand-off docs (controller)

- Modify: `AGENTS.md` (X5 "built; Windows field check outstanding", bundled tools list, the known limit that `--no-hx-name-bootstrap` leaves Hxv4 names hashed), `docs/superpowers/plans/2026-10-23-master-plan.md` (X5 row; xp3-brute no longer a candidate).
- [ ] Commit `docs: X5 in the hand-off`.
