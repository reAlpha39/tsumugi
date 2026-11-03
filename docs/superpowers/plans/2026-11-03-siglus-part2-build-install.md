# SiglusEngine part 2: export, build, install, uninstall Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A translated Siglus project builds a patched `Scene.pck`, installs it over the game's own (original kept beside it as `Scene.pck.tsumugi-orig`), and uninstalls back to the original byte-for-byte.

**Architecture:** Translations go into the compiled string tables, never the `.ss`. `export_scripts` recomputes which `.dat.csv` row holds each message (part 1's parser and matcher on the staged files) and writes filled CSVs. `build_patch` stages the `.dat`, `.inc` and `暗号.dat` files, runs `siglus-ssu` `-m --apply` then `-c --dat-repack`, and fails unless three checks of its own output pass (counts, payload comparison, read-back). Install and uninstall swap `Scene.pck` guarded by hashes. Every `siglus-ssu` output is parsed, never trusted by exit code.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; `siglus-ssu==0.5.8` as a CLI (not installed in the dev venv; tests use part 1's fake, extended here); React/TypeScript, Vitest (Task 7).

**Spec:** `docs/superpowers/specs/2026-11-03-siglus-engine-design.md` (Build section updated with the 2026-11-03 measurements). **Runs after** `docs/superpowers/plans/2026-11-03-siglus-part1-extract-import.md` on the same branch; read it first, this plan uses its names exactly. Part 1 was edited alongside this plan so that it stages the build inputs (see "From part 1" below).

## From part 1 (consumed exactly)

- `app/engines/siglus/tool.py`: `PREFIX` (default `[sys.executable, "-X", "utf8", "-m", "siglus_ssu"]`, monkeypatched in tests), `command(*args) -> list[str]`, `scrub(lines) -> list[str]` (drops `key source ...` lines), `ensure_installed()`.
- `ss_parser.py`: `decode_ss`, `parse_ss(text) -> list[SsMessage]` (`ordinal, shape, speaker, text, text_raw`), `nli_to_newline`, `SsParseError`.
- `textmap.py`: `CsvRow(index, kind, original, replacement)`, `read_rows`, `unescape`, `match_messages(messages, rows) -> MatchResult(rows, unclaimed)`, `CsvError`, `UnmatchedMessage`.
- `adapter.py`: `SiglusAdapter`, `siglus_files(game_path) -> (exe, scene_pck) | None`, `PART_TWO` and four refusing methods (replaced here), `NOTHING_TO_EXTRACT`; `yuris.adapter._hash`, `_sha256`, `_is_ours`, `_copy_in_place` (reused here, not copied).
- `extract.Run = Callable[[list[str], Path], tuple[int, list[str]]]`, `bgi_extract.job_runner`, the fake `tests/fake_siglus_ssu.py`, `conftest.siglus_fake(tmp_path, monkeypatch)` (`plan(**keys)`, `calls()`, `run`), `helpers.siglus_game(folder, *, exe, sub)`.
- `ParserConfig.siglus_const_profile`; `Project.parser_config["siglus_const_profile"]`.
- Layout after an extraction and import: `dump/` (= `extracted_dir`) holds every file of the tool's output folder plus `Scene.original.pck` (byte-for-byte the game's `Scene.pck` that was read). The project's `source/` holds, under the same relative paths, each scene's `<name>.ss` and `<name>.dat.csv` plus every `.dat`, every `.inc`, `暗号.dat` and `Scene.original.pck` (no `Gameexe.ini`). `source/` is the only input of part 2's export and build.

## Global Constraints

- Part 2 only: Export, Build, Install, Uninstall. No wrapping (a Siglus export is not wrapped and never contains `[r]`), no overlay, no exe patch, no `Gameexe.dat`.
- Every `siglus-ssu` call is `tool.command(...)`, an argument list, with `--const-profile N` (`N` from `siglus_const_profile`, passed as `str(N)` even for `0`). Outputs go through `tool.scrub`; the key bytes the tool prints never reach a log, an error message or a test fixture of real keys.
- Translations are written only into the string tables through the `.dat.csv` `replacement` column (`-m --apply`); the `.ss` is never edited. Untouched rows keep `replacement == original` exactly as read (raw, not re-escaped).
- Exit code alone proves nothing: counts, payload comparison and read-back are parsed from the output (spec Build).
- The shared cp932 check stays (`writes_cp932()` True): `patching.build` runs `with_lookalikes` and `validate_encoding` before `export_scripts`. `collect_exports` for Siglus undoes `[[` like BGI and does not wrap.
- Install replaces the game's `Scene.pck` (the one `siglus_files` finds beside the exe), backup `Scene.pck.tsumugi-orig` in the same folder, made once and never overwritten. `Project.installed_patch_name` = the `Scene.pck` path relative to the game folder (`/` separators), `installed_patch_sha256` = the patch's sha256, `installed_files` = `{<rel>: <patch sha256>, <rel>.tsumugi-orig: <original sha256>}`.
- Exceptions (decided in part 1): build-route errors are `RuntimeError` (424 with the message), "nothing translated" is `ValueError("nothing to export")` (409 `nothing_to_export`), a stale source is `StaleExport`, install/uninstall refusals are `InstallConflict` (409) or `ValueError` (422).
- Owner's rules: tests first (RED, GREEN), each new rule or branch gets a passing and a failing test; immutable updates; small files; commits `<type>: <description>`, `git add` explicit paths, never `git add .` or `git commit -a`; never commit `tools/VNTextPatch/names.xml`; every subagent runs on sonnet. Kirikiri, BGI, Yu-ris unchanged.

## Review Focus

1. **A build that passes with a broken archive.** The `.inc` tables dropped (`inc_prop 356 -> 0`), a payload row not parsed (a NAME with spaces or Japanese, a `-` or `INCOMPLETE` scene row, no `==== Compare ====` block), `--apply` exit 0 but fewer changes applied, a wrong key reading back garbage. Expected: the build fails naming the cause. (Tasks 2, 4)
2. **Install or uninstall losing the original.** First install over a `Scene.pck` that is not the one the patch was built from, a leftover or changed backup, the backup overwritten, uninstall after a game update replaced the file, a failure between backup and replace. Expected: `InstallConflict` or an untouched game folder, never a missing original. (Task 5)
3. **The right text in the right row.** Merged Sana-chan rows (first translation wins, both lines named), speaker rows, `NLI` and real newlines, a backslash or `\x41` in an untouched `original` (re-escaping it makes `--apply` refuse the whole file). (Tasks 1, 3)
4. **Stale or incomplete project state.** Staged `.ss` no longer matching a line's hash, a project imported before part 2 (no `Scene.original.pck`, no `暗号.dat`, no const profile). Expected: `StaleExport` or a `RuntimeError` saying to run Extract with bundled tools again. (Tasks 3, 4)
5. **Extracting while our patch is installed.** The game's `Scene.pck` is then ours; reading it would extract English or fail. Expected: the job reads the backup, or fails saying it is missing. (Task 6)

---

## File Structure

| File | Responsibility |
|---|---|
| `backend/app/engines/siglus/textmap.py` (modify) | add `escape`, `fill_csv` |
| `backend/app/engines/siglus/report.py` (new) | pure parsers of `siglus-ssu` output |
| `backend/app/engines/siglus/tool.py` (modify) | add `run_sync` (tracked, scrubbed, timed) |
| `backend/app/engines/siglus/build.py` (new) | stage, apply, repack, three checks |
| `backend/app/engines/siglus/adapter.py` (modify) | export, build, install, uninstall, `original_scene_pck` |
| `backend/app/patching.py` (modify) | `collect_exports` Siglus branch |
| `backend/app/siglus_extract.py` (modify) | read the original when installed |

---

### Task 1: Writing a `.dat.csv`

**Files:**
- Modify: `backend/app/engines/siglus/textmap.py`
- Test: `backend/tests/engines/siglus/test_textmap_write.py`

**Interfaces (produced):**
- `escape(s: str) -> str`: inverse of `unescape`: `\` to `\\`, LF `\n`, CR `\r`, TAB `\t`, a lone surrogate U+D800 to U+DFFF to `\uXXXX` (uppercase hex); backslash first.
- `fill_csv(csv_text: str, replacements: Mapping[int, str]) -> str`: parses with `csv.reader`, checks the header like `read_rows` (`CsvError` otherwise), and for each record whose `index` is in `replacements` sets the fourth field to `escape(value)`. Every other field of every record, including `original`, is written back exactly as read (never unescaped and re-escaped). Returns text for the caller to encode with `utf-8-sig`, written by `csv.writer` (default dialect). An index in `replacements` that is not in the file raises `ValueError(f"row {index} is not in the csv")`.

- [ ] **Step 1: Write the failing tests** (fixture: the measured CSV shape, header `index,kind,original,replacement`):
  - `test_escape_inverts_unescape`: `unescape(escape(s)) == s` for `"a\nb"`, `"back\\slash"`, the two characters backslash and `n`, `"\t\r"`, `"\ud800x"`; `escape("a\nb\\c\td\r") == "a\\nb\\\\c\\td\\r"`; `escape("\ud800") == "\\uD800"`.
  - `test_fill_csv_replaces_only_named_rows`: rows `(0,3,"_00ef_ny")`, `(1,3,"【サナ】「さむっ…」")`; `fill_csv(text, {1: '【Sana】"So cold..."'})` read with `read_rows` gives row 1 `replacement == '【Sana】"So cold..."'`, row 0 `replacement == original`.
  - `test_fill_csv_writes_untouched_fields_verbatim`: a row whose raw `original` field is `abc\x41\\n` (an unknown escape, a literal backslash-n pair) comes back with the identical raw fields in `csv.reader` terms, while `unescape`/`escape` would have changed it.
  - `test_a_newline_in_a_replacement_is_escaped`: `fill_csv(text, {5: "a\nb"})` contains the two characters `\n` in the raw text, no real newline inside that field.
  - Failing: an index not in the file raises `ValueError`; a wrong header raises `CsvError`.
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_textmap_write.py -q`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: write translations into a Siglus .dat.csv`.

---

### Task 2: Parsing `siglus-ssu` output, and a synchronous tracked run

**Files:**
- Create: `backend/app/engines/siglus/report.py`
- Modify: `backend/app/engines/siglus/tool.py`
- Test: `backend/tests/engines/siglus/test_report.py`, `backend/tests/engines/siglus/test_tool_run.py`

**Interfaces (produced):**
- `class ReportError(ValueError)`.
- `COUNT_KEYS = ("inc_prop", "inc_cmd", "scn_name", "scn_data_index", "scn_data_cnt")`; `parse_counts(lines: Sequence[str]) -> dict[str, int]`: finds a line `counts:` and reads `key=value` pairs from the following indented lines until a line that is not indented; every key of `COUNT_KEYS` must be present, else `ReportError` naming the missing key.
- `parse_applied(lines) -> int`: the sum of `textmap: applied N changes` over the lines (`N` an int); no such line raises `ReportError`.
- `@dataclass(frozen=True) class PayloadRow: name: str; payload: str`; `parse_payload(lines) -> list[PayloadRow]`: requires a line `==== Compare ====` (else `ReportError("no comparison in the output")`); table rows are the lines after the one starting `START1`, each `START1 LAST1 SIZE1 START2 LAST2 SIZE2 ID PAYLOAD NAME` (hex or `-` for the starts and lasts, ints for sizes, `ID` and `PAYLOAD` one token each, `NAME` the rest of the line, which may hold spaces and Japanese); a table line that does not fit raises `ReportError` quoting it; no table at all is an empty list.
- `bad_scenes(rows: Sequence[PayloadRow]) -> list[PayloadRow]`: rows whose `name` does not end with `.ss` or `.inc` (case-insensitive) and whose `payload` is not `same` or `text_only`.
- `tool.run_sync(command: list[str], cwd: Path, timeout: float = TOOL_TIMEOUT_S) -> tuple[int, list[str]]`: an `extract.Run`-compatible call for the build, which is a synchronous route with no job. `subprocess.Popen(command, cwd=cwd, stdout=PIPE, stderr=STDOUT, **procs.NEW_GROUP)` under `procs.tracked(proc)`, `communicate(timeout)`, output decoded UTF-8 with `errors="replace"`, split into lines and passed through `scrub`. A timeout kills the tree (`procs.kill_tree`) and returns `(-1, ["timed out after {timeout} s"])`.

- [ ] **Step 1: Write the failing tests.** Fixtures in `tests/engines/siglus/real_output.py` hold the measured text verbatim (Sana-chan, 0.5.8): `APPLY_OUTPUT` (`textmap: applied 1 changes`, `textmap: a02.dat: no changes to apply`), `COUNTS_OUTPUT` (header lines then `counts:`, `  inc_prop=356  inc_cmd=158`, `  scn_name=86  scn_data_index=86  scn_data_cnt=86`), and `PAYLOAD_OUTPUT`:
```
==== Compare ====
file1: C:\tmp\orig.pck
file2: C:\tmp\Scene.pck
type1: pck  size1=5719204 (0x005744A4)
type2: pck  size2=4843705 (0x004A4339)

Header differences:
  original_source_header_size: 614 -> 358

Section differences:
START1      LAST1       SIZE1       START2      LAST2       SIZE2       ID         PAYLOAD     NAME
0x00094417  0x00095488        4210  0x00094417  0x00095495        4223  -          text_only   a01シーン０
0x004A3D0E  0x004A4379        2862  -           -                    0  -          -           _000_btn_test.ss
```
  - `parse_counts(COUNTS_OUTPUT)` equals `{"inc_prop": 356, "inc_cmd": 158, "scn_name": 86, "scn_data_index": 86, "scn_data_cnt": 86}`; failing: no `counts:` line, a missing key (names it) each raise `ReportError`.
  - `parse_applied(APPLY_OUTPUT) == 1`; two lines sum; none raises.
  - `parse_payload(PAYLOAD_OUTPUT)` gives `[PayloadRow("a01シーン０", "text_only"), PayloadRow("_000_btn_test.ss", "-")]` and `bad_scenes(...) == []` (the `.ss` row is ignored); a NAME with a space (`a 02`) is kept whole; rows with `real_diff`, `-` (name `a03`) and `INCOMPLETE` each appear in `bad_scenes`; a `.inc` row with `real_diff` is ignored; output with no `==== Compare ====` raises; a malformed table line raises; no table gives `[]`.
  - `test_run_sync`: with `tool.PREFIX` set to the fake (part 1's fixture) and a plan that prints key lines, the returned lines hold no `key source`; the exit code is returned; `procs.tracked` was entered (spy); with the fake's `sleep` 5 and `timeout=0.3` it returns `(-1, [...])` and the process is gone.
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_report.py tests/engines/siglus/test_tool_run.py -q`
- [ ] **Step 3: Implement** (one regex for a table row, `re.fullmatch`).
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: parse siglus-ssu output and run it tracked`.

---

### Task 3: Export

Replaces the part-1 refusal of `export_scripts`: delete `export_scripts` from `test_part_two_methods_refuse` in `tests/engines/siglus/test_plumbing.py` (the other three stay until Tasks 4 and 5).

**Files:**
- Modify: `backend/app/engines/siglus/adapter.py` (`export_scripts`), `backend/app/patching.py` (`collect_exports`)
- Test: `backend/tests/engines/siglus/test_export.py`, `backend/tests/test_patching.py`

**Interfaces (consumes):** `parse_ss`, `decode_ss`, `read_rows`, `match_messages`, `fill_csv`, `_hash`, `base.ExportMessage`, `base.StaleExport`.

**Interfaces (produced):**
- `collect_exports`: for engine `siglus` the body is `line.translation.replace("[[", "[")`, unwrapped (no `wrap_for_export`, no `wrap_bgi`, no `[r]`). BGI and Kirikiri paths unchanged.
- `SiglusAdapter.export_scripts(workdir, config, messages, out_dir) -> list[Path]`:
  - `config["siglus_const_profile"]` must be an int, else `RuntimeError("this project has no Siglus const profile; run Extract with bundled tools and import again")`. `out_dir` is removed and recreated. Scenes with no messages are skipped; none at all raises `ValueError("nothing to export")`.
  - Per scene `rel` (`<name>.ss`), read `workdir/"source"/rel` and `source/<name>.dat.csv`; recompute `parse_ss`, `read_rows`, `match_messages`. A missing file, a `ValueError` from those, an ordinal outside the parsed messages, or `_hash(parsed.speaker, parsed.text) != m.source_hash` raises `StaleExport(rel)`.
  - Replacement per message (parsed `msg`, matched rows `r`): macro: `name = m.speaker if (msg.speaker is not None and m.speaker) else msg.speaker`; text `("【"+name+"】" if name else "") + body` with `\r\n` and `\n` turned into `NLI`; written to the one row. Native: a kind 2 row exists only when `msg.speaker is not None`; it gets `m.speaker` when given (the bare name), else is left alone; the kind 1 row gets `body` with `\r\n` turned into a real `\n` (the CSV writer escapes it). A speaker on a narration line is ignored.
  - Merged rows: replacements are collected per row index in iteration order (`rel`, then ordinal); the first wins, and a later different text for the same row logs a `logging` warning naming both lines (`a.ss:0` and `a.ss:1`) and keeps going. Equal texts log nothing.
  - Writes `out_dir/<name>.dat.csv` as `fill_csv(...).encode("utf-8-sig")` (flat; two scenes with the same basename raise `RuntimeError` naming them) and `out_dir/siglus-export.json` = `{"const_profile": N}`. Returns the CSV paths only.

- [ ] **Step 1: Write the failing tests.** Helper `staged(tmp_path, {stem: (ss_text, rows)})` writes `workdir/source/<stem>.ss` (cp932) and `<stem>.dat.csv` (`utf-8-sig`); messages are built with `ExportMessage(ordinal, _hash(speaker, text), speaker, body)`.
  - `test_macro_row_gets_the_speaker_and_body`: source `KOE(000100020,001)@T("【サナ】「さむっ…」")R`, rows `(0,3,"_00ef_ny")`, `(1,3,"【サナ】「さむっ…」")`; message speaker `Sana`, body `"So cold..."` gives row 1 `replacement == '【Sana】"So cold..."'`, row 0 untouched; the file's bytes start with the UTF-8 BOM; the return is `[out/"a.dat.csv"]`; `siglus-export.json` reads `{"const_profile": 2}` for `config={"siglus_const_profile": 2}` (and `0` is accepted).
  - `test_macro_without_an_english_name_keeps_the_japanese_one` (speaker None gives `【サナ】` kept) and `test_macro_narration_has_no_prefix`.
  - `test_a_newline_becomes_nli_in_a_macro_row`: body `"a\nb"` gives replacement `…aNLIb`.
  - `test_native_rows`: kind 2 `六花` (index 4) and kind 1 (index 5); speaker `Rikka`, body `"Good morning,\nbrother"` gives row 4 `Rikka`, row 5 reading back with an LF, and the raw file text holds `\n` as two characters; speaker None leaves row 4 `replacement == original`; a speaker on a native narration message is ignored.
  - `test_merged_rows_first_translation_wins`: two identical macro lines sharing one row, bodies `A` and `B`: row gets `A`, `caplog` has one warning containing `a.ss:0` and `a.ss:1`; equal bodies log nothing.
  - `test_untouched_rows_and_scenes`: a scene whose messages list is empty writes no CSV; an asset row with raw `original` `abc\x41` comes back byte-identical.
  - Failing: `test_stale_hash_raises` (`StaleExport("a.ss")`), `test_ordinal_out_of_range_raises`, `test_missing_csv_raises_stale`, `test_a_csv_that_no_longer_matches_raises_stale`; `test_no_profile_raises_runtime_error` (`{}` and `{"siglus_const_profile": None}`, message contains `Extract with bundled tools`); `test_nothing_translated_is_a_value_error` (`{}` messages, message `nothing to export`); `test_duplicate_basenames_raise`; `test_out_dir_is_recreated` (a stale file in `out_dir` is gone).
  - In `tests/test_patching.py`: `test_collect_exports_does_not_wrap_siglus`: a project DB with `a.ss` holding an accepted line `He said [[x]]` and a 200-character English line (`chars_per_line` 40): `collect_exports(db, project, SiglusAdapter(settings))` bodies are `He said [x]` and the long text unchanged, with no `\r\n` and no `[r]`; the same lines through `BgiAdapter` are still wrapped.
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_export.py tests/test_patching.py -q`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run, then `cd backend && .venv/bin/python -m pytest -n auto -q`; expect PASS.**
- [ ] **Step 5: Commit** `feat: export Siglus translations into .dat.csv files`.

---

### Task 4: Build

Replaces the part-1 refusal of `build_patch`: delete it from `test_part_two_methods_refuse`.

**Files:**
- Create: `backend/app/engines/siglus/build.py`
- Modify: `backend/app/engines/siglus/adapter.py` (`build_patch`), `backend/tests/fake_siglus_ssu.py`, `backend/tests/engines/siglus/conftest.py`
- Test: `backend/tests/engines/siglus/test_build.py`

**Interfaces (consumes):** `tool.command`, `tool.run_sync`, `report.*`, `textmap.read_rows`, `extract.Run`.

**Interfaces (produced):**
- `build.build_scene_pck(source: Path, scripts: Path, out_dir: Path, work: Path, run: Run = tool.run_sync) -> Path`; `SiglusAdapter.build_patch(scripts_dir, out_dir, workdir)` returns `build_scene_pck(workdir/"source", scripts_dir, out_dir, workdir/"siglus-build-work")`. The work folder is removed on success and failure. Failures are `RuntimeError` (the route answers 424 with the message; `patching.build` re-raises it because export wrote files).
- Inputs: `profile` from `scripts/siglus-export.json`; `source/Scene.original.pck`; `source/暗号.dat`; at least one `.dat`; each `scripts/*.dat.csv` has its `.dat` in `source/`. Any missing input raises `RuntimeError` ending `run Extract with bundled tools and import again`.
- Steps (argv shown after `tool.PREFIX`; `P` = `str(profile)`, `ORIG` = `source/Scene.original.pck`, `STAGE` = `work/"stage"`, `BUILT` = `out_dir/"Scene.pck"`):
  1. Stage, flat by basename: every `.dat`, every `.inc` and `暗号.dat` from `source/` (two with one basename raise `RuntimeError` naming them), plus the filled CSVs from `scripts/`. `expected` = total rows whose `replacement != original` over those CSVs (0 raises `RuntimeError("the translations equal the source; nothing to apply")`).
  2. `["--const-profile", P, "-a", ORIG, "--angou", ORIG]` gives the baseline counts.
  3. `["--const-profile", P, "-m", "--apply", STAGE, "--angou", ORIG]`: non-zero exit raises `RuntimeError("siglus-ssu refused the translation: <scrubbed last 3 lines>")`; `parse_applied(lines)` must equal `expected`, else `RuntimeError(f"siglus-ssu applied {n} changes, expected {expected}")`.
  4. Delete `*.dat.csv` from `STAGE`.
  5. Delete an old `BUILT`; `["--const-profile", P, "-c", "--dat-repack", STAGE, BUILT]`; non-zero exit or a missing or empty `BUILT` raises.
  6. Counts: `["--const-profile", P, "-a", BUILT, "--angou", ORIG]`; each of `COUNT_KEYS` must equal the baseline, else `RuntimeError(f"the built archive's {key} is {built}, the original's is {orig}")` (with the hint that the `.inc` files must be staged when `inc_*`).
  7. Payload: `["--const-profile", P, "-a", "--payload", ORIG, BUILT, "--angou", ORIG]`; `bad_scenes(parse_payload(lines))` non-empty raises naming each `name: payload`.
  8. Read-back: pick the first changed row (scenes sorted by name, rows by index); `["--const-profile", P, "-x", BUILT, work/"readback"]` leaves exactly one `output_*` folder; `["--const-profile", P, "-m", <that folder>/<scene>.dat, "--angou", ORIG]` writes `<scene>.dat.csv` beside it; that row's `original` must equal the applied replacement, else `RuntimeError(f"the built archive does not read back {scene} row {index}; its key or string table is wrong")`.
  9. Write `out_dir/siglus-build.json` = `{"original_sha256": sha256(ORIG), "const_profile": profile}` and return `BUILT`.
- Unmeasured and to confirm against the real tool (field check, one place to change: the argv helpers in `build.py`): whether the two `-a <archive>` calls want `--const-profile` and `--angou` (the spec lists `--angou` for `-a`), and that `applied N changes` counts rows, not strings.
- Fake extension (state is JSON in the files): a `.dat` is `{"rows": [[index, kind, text], ...]}` (part 1's fake wrote placeholder bytes; nothing in part 1 reads it). `-m --apply STAGE`: for each `.dat.csv` beside a `.dat` whose `original`s do not match the `.dat` rows, exit 1 naming the scene (`textmap: <scene>.dat.csv: original does not match`); else write the replacements into the `.dat`, print `textmap: applied K changes` (K = changed rows; plan key `applied` overrides) and `textmap: <scene>.dat: no changes to apply` for the others. `-c --dat-repack STAGE OUT`: prints `IA: x.inc`, `[PARALLEL] LZSS compressing N scenes...`, `OS: 暗号.dat`; writes `OUT` as JSON `{"counts": {inc_prop: 356, inc_cmd: 158 (0 and 0 when no `.inc` is staged), scn_name/scn_data_index/scn_data_cnt: N}, "scenes": {stem: rows}}`; nothing else is written. `-a PCK`: header lines then the `counts:` block from the JSON (a non-JSON file uses plan key `counts`). `-a --payload A B`: the measured `==== Compare ====` text with one `text_only` row per scene whose rows differ plus the `_000_btn_test.ss` row of `-`; plan keys `payload_overrides` (`{scene: "real_diff" | "-"}`) and `payload_incomplete`; plan key `payload_no_compare` prints nothing. `-x BUILT DIR`: an `output_*` folder with one `.dat` JSON per scene; `-m FILE.dat`: writes `<stem>.dat.csv` beside it, `original` = the current text (plan key `readback` replaces the first row's text). All of them also print `key source try: 00112233` and `key source accepted: 00112233`, and log argv plus, for `--apply` and `-c`, the stage's file names. A fixture `make_source(tmp_path, scenes, *, inc=True)` writes a `source/` (`.dat` JSON, `.inc`, `暗号.dat`, `Scene.original.pck` as the counts JSON) and `make_scripts(...)` writes the filled CSVs and `siglus-export.json`.

- [ ] **Step 1: Write the failing tests** (`test_build.py`, `run=fake.run`):
  - `test_happy_path`: two scenes, one translated row: `fake.calls()` equals the seven argvs of steps 2, 3, 5, 6, 7, 8 (read-back `-x` then `-m`) in that order with the exact values above; the stage listed at `--apply` holds the `.dat`, `.inc`, `暗号.dat` and the CSV, at `-c` no CSV; `BUILT` exists, `out_dir` holds only `Scene.pck` and `siglus-build.json` (no `Gameexe.dat`); the manifest's `original_sha256` equals the sha256 of `Scene.original.pck`; the work folder is gone.
  - `test_profile_zero_is_passed`.
  - Failing, each a `RuntimeError` with the stated words: `test_missing_inc_tables_fail_the_counts` (source built with `inc=False`: message holds `inc_prop`, `356` and `0`); `test_a_payload_real_diff_names_the_scene`, `test_a_payload_dash_row_fails` (scene row with `-`), `test_the_embedded_source_rows_are_ignored` (default output passes), `test_no_comparison_in_the_output_fails` (exit 0, empty output); `test_apply_refusal_names_the_scene` (exit 1) and `test_a_short_applied_count_fails` (`applied` 0 against 1); `test_a_wrong_read_back_fails`; `test_missing_inputs_fail` parametrized over no `暗号.dat`, no `Scene.original.pck`, no `.dat`, a CSV with no `.dat`, no `siglus-export.json`, each with `Extract with bundled tools`; `test_zero_changes_fail`; `test_duplicate_basenames_fail`; `test_key_bytes_never_reach_a_message` (every failing case's message lacks `00112233` and `key source`); `test_the_work_folder_is_removed_on_failure`; `test_a_failed_repack_removes_an_old_built_archive`.
  - Adapter: `SiglusAdapter.build_patch(...)` returns the same path (plan via `siglus_fake`).
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_build.py -q`
- [ ] **Step 3: Implement** `build.py` (one small function per step, each taking `run` and `profile`), the adapter method, then the fake and fixtures.
- [ ] **Step 4: Run, then `cd backend && .venv/bin/python -m pytest -n auto -q`; expect PASS.**
- [ ] **Step 5: Commit** `feat: build a Siglus Scene.pck with three checks of its own output`.

---

### Task 5: Install and uninstall

Replaces the part-1 refusals of `install_patch` and `uninstall_patch`: delete `test_part_two_methods_refuse` and `PART_TWO` (nothing refuses any more).

**Files:**
- Modify: `backend/app/engines/siglus/adapter.py`
- Test: `backend/tests/engines/siglus/test_install.py`

**Interfaces (consumes):** `siglus_files`, `_sha256`, `_is_ours`, `_copy_in_place` (yuris, reused), `base.InstallResult`, `base.InstallConflict`.

**Interfaces (produced):** `install_patch(patch, game_path, needs_dll, installed_name, installed_sha, installed_files=None) -> InstallResult` and `uninstall_patch(game_path, installed_name, installed_sha, installed_dll, installed_files=None) -> None`, same parameter lists as the base class.
- Install reads `patch.with_name("siglus-build.json")` (missing or unreadable raises `ValueError("build the patch again: the build record is missing")`); `original = manifest["original_sha256"]`. `target` = the `Scene.pck` from `siglus_files(game_path)` (`ValueError` when the game folder no longer has one), `rel` = its path relative to the game folder with `/`, `backup` = `target` plus `.tsumugi-orig`, `recorded_original = (installed_files or {}).get(rel + ".tsumugi-orig")`. `current` = sha256 of `target`.
  - `current == installed_sha` (ours, a reinstall): the backup must exist and hash to `recorded_original`, and `original` must equal `recorded_original`, else `InstallConflict`; swap only the patch.
  - `current == original` (first install, or the original put back by hand): a backup already present must hash to `original`, else `InstallConflict` (never overwritten); a missing one is made with `_copy_in_place(target, backup)` and verified by hash; then swap.
  - anything else: `InstallConflict` ("the Scene.pck in the game folder is neither the one this patch was built from nor our last patch; the game may have been updated: extract and build again"), nothing touched.
  - The swap is `_copy_in_place(patch, target)` (a `.part` file then `os.replace`); a failure leaves `target` as it was and no temporary file. Returns `InstallResult(rel, sha256(patch), False, {rel: sha256(patch), rel + ".tsumugi-orig": original})`.
- Uninstall: nothing recorded (`installed_name` or `installed_sha` None) is a no-op. `installed_name` is joined under `game_path` and must resolve inside it and end in `Scene.pck` (case-insensitive), else a no-op (never act outside the game folder). With `current == installed_sha`: the backup must exist and hash to the recorded original, else `InstallConflict`; then `os.replace(backup, target)` (restore and delete in one step). `current == recorded original` (restored by hand): delete the backup when it hashes to the original and return (the one case the spec leaves open; without it the project could never clear its install record). Anything else raises `InstallConflict("the Scene.pck in the game folder is not the patch we installed; nothing was changed")` and touches nothing.

- [ ] **Step 1: Write the failing tests** (`ORIG`, `PATCH` byte strings; helper `built(tmp, patch_bytes, original_bytes)` writes `build/Scene.pck` and `siglus-build.json`; game from `siglus_game(..., sub="StartData/GameData")` with `Scene.pck == ORIG`):
  - `test_first_install`: in place is `PATCH`, `Scene.pck.tsumugi-orig` is `ORIG`, result `name == "StartData/GameData/Scene.pck"`, `sha256 == sha(PATCH)`, `files == {rel: sha(PATCH), rel + ".tsumugi-orig": sha(ORIG)}`, `dll_installed is False`, no `.part` or other new file in the folder, the exe untouched.
  - `test_reinstall_swaps_only_the_patch`: a second patch over the first: backup bytes and mtime unchanged, in place is the new patch.
  - Failing installs, each `InstallConflict` with the folder byte-identical afterwards: an unknown `Scene.pck` (and no backup is created); a leftover backup with other bytes; a reinstall with the backup missing; a reinstall with the backup changed; a reinstall whose manifest original differs from the recorded one. `test_a_leftover_matching_backup_is_not_rewritten` passes (mtime unchanged). `test_missing_manifest_is_a_value_error`. `test_a_failed_swap_leaves_the_game_untouched`: `os.replace` monkeypatched to raise `OSError` for the final swap leaves `Scene.pck` as `ORIG`, no temporary file left.
  - Uninstall: `test_uninstall_restores_and_removes_the_backup` (in place `ORIG`, no backup); `test_uninstall_after_a_hand_replacement_refuses` (in place other bytes: `InstallConflict`, bytes unchanged, backup still there); `test_uninstall_with_the_backup_missing_or_changed_refuses`; `test_uninstall_when_the_original_was_put_back_deletes_the_backup`; `test_nothing_recorded_is_a_noop`; `test_a_recorded_name_outside_the_game_folder_is_ignored` (`../elsewhere/Scene.pck`, a file there survives); `test_a_recorded_name_that_is_not_scene_pck_is_ignored`.
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_install.py -q`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run, then `cd backend && .venv/bin/python -m pytest -n auto -q`; expect PASS** (`tests/engines/test_adapter_signatures.py` still pins the parameter lists).
- [ ] **Step 5: Commit** `feat: install and uninstall a Siglus Scene.pck with a backup`.

---

### Task 6: Extraction reads the original; the whole flow through the routes

**Files:**
- Modify: `backend/app/engines/siglus/adapter.py` (`original_scene_pck`), `backend/app/siglus_extract.py`
- Delete from part 1: `test_build_on_a_siglus_project_says_part_two` in `tests/api/test_patch_api.py` (replaced by the flow test below)
- Test: `backend/tests/engines/siglus/test_extract_job.py` (additions), `backend/tests/api/test_siglus_build_install_api.py` (new)

**Interfaces (produced):** `adapter.original_scene_pck(game_path: Path, installed_name: str | None, installed_sha256: str | None) -> Path`: the `Scene.pck` `siglus_files` finds, unless it hashes to `installed_sha256` (our patch is in place), in which case its `Scene.pck.tsumugi-orig` neighbour, raising `ImportFailed("", 0, "the game's Scene.pck is our patch and its backup is missing; uninstall or restore the original first")` when that is absent. `siglus_extract._extract` resolves the file to read with it (reading `installed_patch_sha256` from the project) instead of `siglus_files` directly; the `Scene.original.pck` copy and every `--angou` stay the original.

- [ ] **Step 1: Write the failing tests.**
  - Job: `test_an_installed_patch_is_not_read`: the game's `Scene.pck` is our patch (recorded as installed), `Scene.pck.tsumugi-orig` beside it: the fake's `test` argv ends with the backup path and `dump/Scene.original.pck` equals the backup bytes; `test_an_installed_patch_without_its_backup_fails`: a `failed` event with the message above, `dump/` absent; a project with nothing installed still reads `Scene.pck`.
  - Flow (`test_siglus_build_install_api.py`, `siglus_fake`, a Siglus project created through `POST /api/projects`, the extraction job run inline as in `test_extract_job.py`, a Sana-shaped plan with scenes `a` and `b`, profile 2, the game's `Scene.pck` being the counts JSON the fake reads): after import, set one line's `translation` and `status="accepted"` through the DB; `POST /patch/build` returns 200 and a `patch` path ending `Scene.pck`; `POST /patch/install` (host) returns `name == "Scene.pck"` or its subfolder path, the game's `Scene.pck` now equals the built bytes and `Scene.pck.tsumugi-orig` equals the original bytes; the project row holds `installed_patch_name`, `installed_patch_sha256` and `installed_files` as in Global Constraints; `POST /patch/uninstall` returns 204, the original bytes are back, the backup is gone, the row's installed fields are cleared. Failing cases: `POST /patch/build` with no translated line is 409 `nothing_to_export`; with `é` in a translation it is 422 naming the line (the shared cp932 check); with a staged `.ss` edited after import it is 409 `stale`; installing before building is 422 `build the patch first`; uninstall after the game's `Scene.pck` is replaced by other bytes is 409 and the file is unchanged.
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_extract_job.py tests/api/test_siglus_build_install_api.py tests/api/test_patch_api.py -q`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `cd backend && .venv/bin/python -m pytest -n auto -q`; expect PASS** (`tests/assistant/test_rights.py` pins the route set: no route was added).
- [ ] **Step 5: Commit** `feat: Siglus build, install and uninstall through the patch routes`.

---

### Task 7: UI note and docs

**Files:**
- Modify: `frontend/src/pages/PatchPage.tsx` (the install message), `frontend/src/pages/PatchPage.test.tsx`
- Modify (controller): `AGENTS.md`, `docs/known-limits.md`, `docs/handoff-detail.md`, the master plan

- [ ] **Step 1: Write the failing test** beside `a bgi install says the loose scripts must be checked in the game`: for engine `siglus` the success message after install reads `Installed as <name>` followed by `The game's Scene.pck was replaced. The original is kept beside it as Scene.pck.tsumugi-orig; Uninstall puts it back.`; for `kirikiri` and `bgi` nothing changes. Run `cd frontend && npx vitest run src/pages/PatchPage.test.tsx`; expect FAIL.
- [ ] **Step 2: Implement**, then `cd frontend && npm test && npm run build && npm run lint`; expect PASS (lint: only the three existing `set-state-in-effect` warnings).
- [ ] **Step 3: Docs.** `AGENTS.md`: the Siglus engine in the engine layer (build: stage, `-m --apply`, `-c --dat-repack`, three checks; install replaces `Scene.pck` with `Scene.pck.tsumugi-orig`), status (Siglus part 2 built, field check outstanding), test counts. `docs/known-limits.md`: no Stop for a build (it is a synchronous route; its `siglus-ssu` processes are tracked and die with the server, each call ends at 600 s); no wrapping in the first version; a merged Sana-chan row takes the first translation; uninstall after a game update refuses; a project imported before part 2 needs Extract with bundled tools and an import again.
- [ ] **Step 4: Commit** `feat: say a Siglus install replaces Scene.pck` and `docs: record Siglus part 2`.

---

## Field check (owner's box, part 2)

Spec steps 3, 4, 5, 6 (build half), 7 and 8, with what this plan could not measure. Use Sana-chan first, then anemoi.

1. **Build and read in game (spec 3).** Translate one scene, Build (the three checks pass), Install, launch: the English shows; untranslated scenes still play in Japanese. Note how English lines wrap in the message window; if they break mid-word, wrapping becomes a follow-up. Check a multi-line Sana-chan message (`NLI`) and an anemoi message with a newline.
2. **Hashes (spec 4).** `Scene.pck.tsumugi-orig` hashes to the original `Scene.pck` (also equal to the project's `Scene.original.pck`); Uninstall restores it, removes the backup, leaves no other file behind, and the game plays in Japanese again.
3. **Hand replacement (spec 5).** Replace `Scene.pck` with a different file, then Uninstall: it refuses and changes nothing. Also Install over it: refuses.
4. **Build half of spec 6.** The app has no Stop for a build (a synchronous route). Confirm instead that a `siglus-ssu` build process ends when the server is stopped mid-build (Task Manager), and that nothing is left in the game folder.
5. **cp932 (spec 7).** A build holding `é` or `–` fails with its lines named; one holding `—` builds and shows `―` in game.
6. **Game folder (spec 8).** No `Gameexe.dat`, `.part`, `.tsumugi-new` or other file appears besides `Scene.pck` and its backup.
7. **Unmeasured calls.** Run a build and read its log or the tool's output once: the two `-a <archive>` calls are accepted with `--const-profile` and `--angou` as built; `textmap: applied N changes` counts changed rows (a scene with several changed rows, one of them a merged Sana-chan row, gives the expected N); both checks pass on a real multi-scene build. If any differs, change the argv helpers or the count rule in `build.py` only.
8. **Merged rows.** Two Sana-chan lines with the same Japanese and different translations: the build succeeds, the first wins in game, and the server log names both lines.
9. **Extraction after install.** With the patch installed, Extract with bundled tools again: it reads the backup (the job log shows the original's profile), and the project's lines are unchanged.

## Self-review

- **Spec coverage:** Export (Task 3, with `fill_csv` in Task 1), Build with its three checks (Tasks 2, 4), Install and Uninstall (Task 5), the `collect_exports` branch (Task 3), the routes and the build-route exception mapping (Task 6), the key-source decision and the part-1 edits it needed, field-check steps 3 to 8. Part 1's refusals are removed by Tasks 3, 4 and 5 (`export_scripts`, `build_patch`, then `install_patch` and `uninstall_patch` with `PART_TWO`); the API test that pinned the build refusal is replaced in Task 6.
- **Decision on the key source:** the extraction job copies the original `Scene.pck` into `dump/Scene.original.pck` and the import stages it into `source/`, so the build never reads the game's `Scene.pck` (ours after an install). Part 1 was edited to do this (and to stage the `.dat`, `.inc` and `暗号.dat` files and to scrub key lines); Task 6 makes the extraction job read the backup when our patch is installed. Install binds to it too: the build records `original_sha256` and install refuses a `Scene.pck` that is not that file, so a game update between extract and install cannot be overwritten by a patch built from the old archive.
- **Type consistency:** `fill_csv`, `escape`, `PayloadRow`, `parse_counts`, `parse_applied`, `parse_payload`, `bad_scenes`, `run_sync`, `build_scene_pck`, `original_scene_pck`, `siglus-export.json` (`const_profile`) and `siglus-build.json` (`original_sha256`, `const_profile`) are used under the same names in every task.
- **Gaps and open points (reported to the owner):** no Stop exists for a build in the app, so the spec's "Stop during a build" can only be a tracked process that dies with the server; the `-a <archive>` flags and the `applied N changes` meaning are unmeasured; an uninstall when the original was put back by hand deletes the backup instead of refusing (the spec says to refuse on any changed file; refusing would leave the project's install record uncleanable); native-shape newlines are written as real newlines per the spec (not measured in game); and no wrapping means long English lines may overflow the message window.
