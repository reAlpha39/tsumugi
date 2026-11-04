# SiglusEngine part 1: detect, extract, import Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Siglus game is detected, its scenes are extracted by an Extract with bundled tools job (a live log and Stop), and the import turns each scene into `Line` rows, so a Siglus project can be translated. Export, Build, Install and Uninstall are part 2.

**Architecture:** A new `app/engines/siglus/` package holds the adapter, a pure `.ss` parser, a pure CSV matcher and the three `siglus-ssu` calls (behind a `run(command, cwd)` callback, the shape of `engines/yuris/extract.py`). `app/siglus_extract.py` is the job (the shape of `app/yuris_extract.py`, reusing `bgi_extract.job_runner` and `Stopped`). `POST /extract/cxdec` picks it by engine. The import reads `.ss` + `.dat.csv` pairs from `extracted_dir` and runs no subprocess. The line set comes from the `.ss`; the CSV only says which rows hold each message (part 2 writes translations there).

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; `siglus-ssu==0.5.8` as a CLI (already pinned in `backend/requirements.txt`, commit 9ddce31; the dev venv does not have it, so tests use a fake); React/TypeScript, Vitest for Task 7.

**Spec:** `docs/superpowers/specs/2026-11-03-siglus-engine-design.md` (commit 6a71637). Read it with this plan. Read `docs/superpowers/plans/2026-11-03-x7-yuris-extract-job.md` too: this part copies its shape.

## Global Constraints

- Part 1 only: Detection, Extract, Import, plumbing. `export_scripts`, `build_patch`, `install_patch`, `uninstall_patch` refuse clearly (Task 1); nothing writes to the game folder.
- Every `siglus-ssu` call is `[sys.executable, "-X", "utf8", "-m", "siglus_ssu", ...]` as an argument list, never a shell, run through `bgi_extract.job_runner` so the job's process owner tracks it and Stop kills it (`app/core/proc.py`).
- Test seam (decided): module constant `PREFIX` in `app/engines/siglus/tool.py`, default `[sys.executable, "-X", "utf8", "-m", "siglus_ssu"]` (`-X utf8` makes the tool write UTF-8 to the pipe, so paths like `anemoi 体験版` survive; our side decodes its output as UTF-8, which `bgi.extract._decode` already tries first, and the Siglus job adds no cp932 path); tests `monkeypatch.setattr(tool, "PREFIX", [sys.executable, str(FAKE)])`. No settings field. Nothing in the tests needs `siglus_ssu` installed.
- `siglus-ssu` flags exactly as measured: `test --report-json <file> <Scene.pck>` (no `--const-profile`: `test` tries every profile); `--const-profile N -x <Scene.pck> <base_dir>`; `--const-profile N -m <folder> --angou <Scene.pck>` (`--angou` last). `N` is passed as `str(N)` even when it is `0`.
- Const profile stored as `Project.parser_config["siglus_const_profile"]` (int), written immutably (`{**project.parser_config, ...}`). No new DB column, no CSV indices stored: the row mapping is recomputed from the staged `.ss` + `.dat.csv`.
- `SiglusAdapter`: `engine_name()` `"siglus"`, `writes_cp932()` True, `is_sidecar(rel)` True for `.ss`, `patch_filename()` `"Scene.pck"`, registered in `ADAPTERS` after `YurisAdapter` (a folder holding a `.xp3`, `.arc` or `.ypf` keeps its earlier engine).
- `.ss` is cp932 text. Message line shapes, measured: macro `KOE(000100020,001)@T("【サナ】「さむっ…」")R` (a `@T_GF` call takes four more arguments, `@T_GF("…","CG_SN01_GF",1699,413,0)R`), native `KOE(000400009,005)【六花】「おはようございます、兄さん」R` (a `KOE` line may omit the `R`), an inline tag `【麦】@大声「うわあああああああ」@声リセットR`, a macro body or row carrying a leading `#Z`, and a `;>>…` or `//` comment on its own line or trailing a statement. A leading `【name】` is `speaker_raw`; `NLI` in text is stored as a newline. Ordinals, not content, identify a message.
- `.dat.csv`: columns `index,kind,original,replacement`, UTF-8 (`utf-8-sig`), field escapes `\\`, `\n`, `\r`, `\t`, `\uD800`-`\uDFFF`; `kind` 1 dialogue, 2 speaker name, 3 other.
- Owner's rules: tests first (RED, GREEN), each new rule or branch gets a passing and a failing test; immutable updates; small files; commit messages `<type>: <description>`; `git add` explicit paths, never `git add .` or `git commit -a`; never commit `tools/VNTextPatch/names.xml`.
- Kirikiri, BGI and Yu-ris behaviour must not change. Do not edit `run_bgi_extract` / `run_yuris_extract`.
- UI copy (Task 7): no all-caps labels, no emoji.

## Review Focus

1. **Native rule misreads.** A code, label or comment line of full-width characters read as a message, or a text line holding an ASCII character (half-width `!`, a digit) not read, which drops a message with nothing saying so. Also `ONLINE` (contains `NLI`) turned into a line break. Expected: ASCII-bearing lines are not messages, and the scene then fails loudly: its unclaimed kind 1/2 rows put it in `unreadable` (a partial scene would ship Japanese lines with nothing saying so); `NLI` converts only when not flanked by ASCII letters. (Tasks 2, 3, 4)
2. **Repeated and out-of-order CSV rows.** Sana-chan merges repeats into one row and lists rows out of source order; anemoi has one row per occurrence with identical texts. Expected: a repeat matches its earlier row, identical anemoi texts take successive rows, neither makes a scene unreadable. (Task 3)
3. **Stop mid-call and between calls.** Expected: the `siglus-ssu` process dies, no further call starts, job `cancelled`, `dump/`, `extracted_dir` and the profile unchanged, work folder removed. (Task 6)
4. **Output folder and paths.** `-x` leaving zero or two subfolders, no `.ss`, a game path with a space and Japanese (`ゲーム フォルダ`, `anemoi 体験版`). Expected: a failed job naming the cause, or the path passed intact. (Tasks 5, 6)
5. **One bad scene.** A `.ss` that is not cp932 or will not parse, a missing or malformed `.dat.csv`, an unmatched message, and a re-extraction of a project with translations. Expected: that scene in `unreadable`, the rest import, every scene bad fails the import, translations survive. (Tasks 4, 6)

---

## File Structure

| File | Responsibility |
|---|---|
| `backend/app/engines/siglus/__init__.py` | empty |
| `backend/app/engines/siglus/tool.py` | `PREFIX`, `command(*args)`, `ensure_installed()` |
| `backend/app/engines/siglus/ss_parser.py` | pure: `.ss` text to `SsMessage` list |
| `backend/app/engines/siglus/textmap.py` | pure: `.dat.csv` rows, and message-to-row matching (reused by part 2) |
| `backend/app/engines/siglus/adapter.py` | `SiglusAdapter`, detection, import, part-2 refusals |
| `backend/app/engines/siglus/extract.py` | the three tool calls behind a `run` callback |
| `backend/app/siglus_extract.py` | the extraction job |
| `backend/tests/fake_siglus_ssu.py` | fake `siglus-ssu` CLI |

---

### Task 1: Engine plumbing: detection, registry, refusal, profile key, part-2 refusals

The part-2 refusals below are temporary: `docs/superpowers/plans/2026-11-03-siglus-part2-build-install.md` (run after this plan, same branch) replaces them (its Tasks 3, 4 and 5) and deletes the tests that pin them.

**Files:**
- Create: `backend/app/engines/siglus/__init__.py`, `backend/app/engines/siglus/tool.py`, `backend/app/engines/siglus/adapter.py` (detection, stubs; `import_scripts` raises `NotImplementedError` until Task 4)
- Modify: `backend/app/engines/__init__.py` (ADAPTERS, `extraction_refusal`), `backend/app/engines/kirikiri/ks_parser.py` (`ParserConfig`, `_CHECKS`, `to_dict`)
- Test: `backend/tests/engines/siglus/__init__.py`, `backend/tests/engines/siglus/helpers.py`, `backend/tests/engines/siglus/test_plumbing.py` (all new), `backend/tests/test_patching.py` (the `writes_cp932` test near line 172), `backend/tests/api/test_bgi_extract_refused.py`, `backend/tests/api/test_patch_api.py`

**Interfaces (produced):**
- `tool.DEFAULT_PREFIX: tuple[str, ...] = (sys.executable, "-X", "utf8", "-m", "siglus_ssu")`; `tool.PREFIX: list[str]` (monkeypatchable); `tool.command(*args: str) -> list[str]` returns `[*PREFIX, *args]`; `tool.ensure_installed() -> None` raises `ToolMissing("siglus-ssu is not installed; run pip install -r backend/requirements.txt")` when `PREFIX == list(DEFAULT_PREFIX)` and `importlib.util.find_spec("siglus_ssu") is None`; does nothing for any other prefix. `tool.scrub(lines: Iterable[str]) -> list[str]` drops every line whose stripped, lower-cased text starts with `key source` (the tool prints `key source try: ...` / `key source accepted: ...` lines holding the key bytes on every call); no output of `siglus-ssu` reaches a log or an error message without passing through it.
- `adapter.NOTHING_TO_EXTRACT = "Dump by playing and Let an agent extract are Kirikiri's; a Siglus game's scripts come from Extract with bundled tools"`.
- `adapter.siglus_files(game_path: Path) -> tuple[Path, Path] | None`: `(exe, scene_pck)`. Names compare case-insensitively: exe is `siglusengine.exe` or `siglusengine.exe.org`, pck is `scene.pck`, found at the root or any subfolder (`rglob`). When several `Scene.pck` exist, the one in the exe's own folder wins, else the first by sorted path. None when either is missing.
- `SiglusAdapter(settings)`: `identify` is `siglus_files(...) is not None`. `engine_name`, `writes_cp932`, `is_sidecar` (suffix `.ss`, case-insensitive), `patch_filename` as in Global Constraints.
- Part-2 refusals: `PART_TWO = "Siglus builds arrive in part 2 of the Siglus engine; this version imports and translates a Siglus game but cannot build a patch yet"`. `export_scripts` and `build_patch` raise `RuntimeError(PART_TWO)`: the build route (`api/patch.py`) answers a `RuntimeError` with 424 and `str(e)`, whereas a `ValueError` there is "nothing_to_export". `install_patch` and `uninstall_patch` raise `ValueError(PART_TWO)`: `_host_action` answers 422 with the message, whereas a `RuntimeError` there would be a 500. Same parameter lists as the base class.
- `ParserConfig.siglus_const_profile: int | None = None`. `from_dict` accepts `None` or an int (not bool) from 0 to 10 and still rejects unknown keys; `to_dict()` includes the key only when it is not None. Why: `parser_config(project)` calls `from_dict`, which raises on an unknown key, so storing the profile without this breaks QC, lines and every route that reads the config.
- `extraction_refusal("siglus")` returns `siglus.adapter.NOTHING_TO_EXTRACT`; the Yu-ris and BGI answers are unchanged (today any engine that is not Kirikiri or BGI gets Yu-ris's text, so write it as an explicit lookup).
- Test helper `helpers.siglus_game(folder: Path, *, exe="SiglusEngine.exe", sub="") -> Path` writes a dummy exe and a `Scene.pck` (`b"PCK"`) under `folder/sub` and returns `folder`.

- [ ] **Step 1: Write the failing tests** in `test_plumbing.py`:
  - `test_identify` parametrized: exe + pck at root True; both under `StartData/GameData` True; `SiglusEngine.exe.org` + pck True; `siglusengine.EXE` + `SCENE.PCK` True; exe only False; pck only False; empty folder False.
  - `test_scene_pck_beside_the_exe_wins`: `Scene.pck` at root and in `GameData/` beside the exe, `siglus_files` returns the `GameData` one; `siglus_files(empty)` is None.
  - `test_adapter_facts`: `engine_name() == "siglus"`, `writes_cp932() is True`, `patch_filename() == "Scene.pck"`, `is_sidecar("a.ss")` and `is_sidecar("A.SS")` True, `is_sidecar("a.dat.csv")` and `is_sidecar("a.inc")` False.
  - `test_registered_after_yuris`: `ADAPTERS[-1] is SiglusAdapter` and `ADAPTERS[-2] is YurisAdapter`; `BY_ENGINE["siglus"] is SiglusAdapter`; `detect()` on a folder with `data.xp3` (built as `conftest._kirikiri_game`) plus the Siglus exe and pck is Kirikiri; on a Siglus-only folder is `SiglusAdapter`.
  - `test_refusal`: `extraction_refusal("siglus") == NOTHING_TO_EXTRACT`, it contains `"Siglus"` and `"Extract with bundled tools"`, and `extraction_refusal("yuris")` / `("bgi")` / `("kirikiri")` are unchanged.
  - `test_part_two_methods_refuse`: `export_scripts(tmp, {}, {}, tmp/"o")` and `build_patch(tmp, tmp, tmp)` raise `RuntimeError` matching `"part 2"`; `install_patch(...)` and `uninstall_patch(...)` raise `ValueError` matching `"part 2"`.
  - `test_command_and_ensure_installed`: `tool.command("x") == [sys.executable, "-X", "utf8", "-m", "siglus_ssu", "x"]`; with `find_spec` monkeypatched to None, `ensure_installed()` raises `ToolMissing`; with `find_spec` returning an object it returns; after `monkeypatch.setattr(tool, "PREFIX", ["fake"])` it does not raise even with `find_spec` None; `scrub(["a", "key source try: 00ff", "  Key Source accepted: 00ff", "b"]) == ["a", "b"]`.
  - `test_parser_config_profile`: `ParserConfig.from_dict({"siglus_const_profile": 2}).siglus_const_profile == 2`; `0` accepted; `ParserConfig().to_dict()` has no `siglus_const_profile`; `from_dict({"siglus_const_profile": 2}).to_dict()["siglus_const_profile"] == 2`; `True`, `"2"`, `-1`, `11` raise `ValueError`; `{"nope": 1}` still raises.
  Also: in `tests/test_patching.py` add `assert SiglusAdapter.writes_cp932() is True` beside the Yu-ris line (the loop already pins that every adapter declares it); in `test_bgi_extract_refused.py` add a Siglus variant of the dump/extract refusal test (engine set to `"siglus"`, `409` with `extraction_refusal("siglus")`, no job, no DLL) and a Siglus line in `test_only_kirikiri_is_offered_kirikiri_extraction`; in `test_patch_api.py` add `test_build_on_a_siglus_project_says_part_two` (create the project through `POST /api/projects` on `siglus_game(...)` with `game_exe` `SiglusEngine.exe`, then `POST /patch/build`: status 424, `detail` contains `"part 2"`, and is not `"nothing_to_export"`).
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/siglus tests/test_patching.py tests/api/test_bgi_extract_refused.py tests/api/test_patch_api.py tests/engines/test_adapter_signatures.py -q`
- [ ] **Step 3: Implement** the interfaces above. `siglus_files` is one `rglob("*")` pass collecting by lowercase name. The adapter module docstring says which methods are part 2.
- [ ] **Step 4: Run the same command, then `cd backend && .venv/bin/python -m pytest -n auto -q`; expect PASS** (rerun the two known-flaky tests from `docs/known-limits.md` if they flake). `test_adapter_signatures.py` now covers the new adapter by itself.
- [ ] **Step 5: Commit** `feat: register the Siglus engine with detection and part-2 refusals` (explicit paths).

---

### Task 2: The `.ss` parser

**Files:**
- Create: `backend/app/engines/siglus/ss_parser.py`
- Test: `backend/tests/engines/siglus/test_ss_parser.py`

**Interfaces (produced):**
- `class SsParseError(ValueError)`, message `f"line {n}: {reason}"`.
- `decode_ss(data: bytes) -> str`: `data.decode("cp932")`, strict (a `UnicodeDecodeError` is a `ValueError`).
- `nli_to_newline(s: str) -> str`: replaces `NLI` with `"\n"` unless ASCII letters sit on **both** sides of it, so `ONLINE` stays a word while `NLINLI`, `NLI`, `abcNLI` and `NLIabc` all convert. Public: `textmap` uses it too.
- `@dataclass(frozen=True) class SsMessage: ordinal: int; shape: Literal["macro", "native"]; speaker: str | None; text: str; text_raw: str`. `speaker` has no brackets; `text` is the display form (`nli_to_newline(text_raw)`); `text_raw` keeps `NLI`. `ordinal` counts messages in source order from 0.
- `parse_ss(text: str) -> list[SsMessage]`. Lines split on `\n` with a trailing `\r` removed, each `.strip(" \t\u3000")` (a full-width space indents a line too).

Rules (the tests pin them; this is what they decide):
- Line handling, in this order, on a line with a trailing `\r` removed and stripped of `" \t"` and U+3000: inside a `/* … */` block, skip (a block may open and close on one line, and the text after `*/` is still read); a line starting `//` or `;` is skipped entirely; otherwise the first `//` or `;` outside a string literal ends the line. **An unclosed `/*` at end of file raises `SsParseError` naming the line the block opened on**: a stray opener would otherwise swallow the rest of the scene and import it as zero lines, silently.
- A line, after an optional `KOE\(\d+,\d+\)`, that starts with `@T(` or `@T_GF(` is a macro message. Read the string literal character by character from the opening `"`: `\\` gives `\`, `\"` gives `"`, `\n` gives a newline, any other backslash sequence or a missing closing quote raises `SsParseError`. Never search for the next `"` or `)`. A `@T` call then ends with exactly `)R`; a `@T_GF` call ends with `)R` after any comma-separated arguments (measured: `,"CG_SN01_GF",1699,413,0`). Anything else raises `SsParseError`. Any other line still holding a `@T(`/`@T_GF(` call after the comment handling — `@T ("a")R`, `@T_GFX(`, a `KOE` with three arguments — also raises `SsParseError` naming the line: an unknown `@T` shape must fail the scene, not vanish. A bare `@T` prefix is not a call: `@TIME_FADE(`, `@TIME(` and `@TRIAL(` (123 lines) are skipped. A leading `#Z` is stripped from the literal before the split, from both `text` and `text_raw`, because it is a marker. The literal's value then splits on a leading `^【([^【】]+)】` into speaker and `text_raw`.
- Otherwise, after the optional `KOE(...)` and optional leading `【name】` (same regex), the body's trailing spaces are dropped and every inline tag is removed: `@` plus a name running up to whitespace, `@`, a bracket or a quote (`@大声`, `@声リセット`, `@nyef_dispchat(1)`). **A tag's name can be fused to real dialogue**, and only the name may go: `@大声なんかいた！` keeps `なんかいた！` (`010_プロローグ0705.ss:257`, whose CSV row holds `なんかいた！`), and `「ほんじゃま、@大声かー！！！」` keeps `「ほんじゃま、かー！！！」` (`010_プロローグ0703.ss:1805`). The rule is a vocabulary taken from the scene itself: a token the scene also writes before a space, a bracket or an opening quote is a tag name (`@大声「…」` is what says `大声` is one — 59 such lines in anemoi, 0 in Sana-chan), so a fused token keeps the text after its longest known prefix; a token the scene never writes on its own is stripped whole, and the row it leaves unclaimed then refuses the scene loudly. Nothing is put in a tag's place, because the CSV rows join with no separator (`「ほんじゃま、` and `かー！！！」` are two rows). Then the rest is a native message when it ends with an ASCII `R`, the part before that `R` is non-empty, and every character of `nli_to_newline(part)` other than `"\n"` is non-ASCII (code point above 0x7F) — **or** when the line began with `KOE(...)` and what remains is non-empty and all non-ASCII, since a `KOE` line is a voice cue (`KOE(099900005,001)【紗波】「フリル」` has no `R`). Anything else is not a message and is skipped. Narrow on purpose: bare text lexes as a string only for two-byte characters, so a code, label (`#`) or comment (`//`) line always holds an ASCII character. A bare all-non-ASCII line with **no** trailing `R` is not a message even when its text is a `kind 1` row: that is the narrow rule, and the scene is refused rather than guessed at (four anemoi scenes, see the field check).

- [ ] **Step 1: Write the failing tests** (real lines from the test games as fixtures):
  - `test_macro_with_speaker`: `'KOE(000100020,001)@T("【サナ】「さむっ…」")R'` gives one `SsMessage(0, "macro", "サナ", "「さむっ…」", "「さむっ…」")`.
  - `test_macro_without_koe_or_speaker_is_narration` (`'@T("見るとテーブルには焼きたてと思われるパンが並べられている。")R'`, speaker None) and `test_t_gf_macro` (`'@T_GF("【麦】「うん」")R'`).
  - `test_native_shapes`: `'KOE(000400009,005)【六花】「おはようございます、兄さん」R'` gives speaker `六花`, text `「おはようございます、兄さん」`, shape native; `'【麦】「ふぁぁ」R'` speaker `麦`; `'見るとテーブルには焼きたてと思われるパンが並べられている。R'` speaker None.
  - `test_nli_is_a_newline_in_text_and_kept_in_raw`: `'駅前でしゃがみ込んで、NLIブルッと震える。R'` gives `text == "駅前でしゃがみ込んで、\nブルッと震える。"` and `text_raw` with `NLI`; the same inside an `@T` literal.
  - `test_a_tag_fused_to_its_text_loses_only_the_tag_name`: `【麦】@大声「ぎゃー」@声リセットR` then `@大声なんかいた！@声リセットR` in one scene gives `「ぎゃー」` then `なんかいた！` — the first line's delimited tag is what says `大声` is a name. `test_a_tag_fused_to_its_text_in_the_middle_of_a_line`: `「ほんじゃま、@大声かー！！！」@delay(1428)@声リセットR` gives `「ほんじゃま、かー！！！」`. `test_a_fused_tag_whose_name_the_scene_never_writes_alone_is_stripped_whole`: a tag name the scene never writes on its own goes whole, so the message is not a message and its row goes unclaimed.
  - `test_an_unclosed_block_comment_raises_naming_the_line_it_opened_on`: a `/*` on line 2 with no `*/` raises `SsParseError` matching `line 2`.
  - `test_a_t_gf_tail_with_text_after_the_terminator_raises`: `@T_GF("a",1)X)R` and `@T_GF("a",1))R` both raise.
  - `test_nli_inside_an_ascii_word_is_left_alone`: `'@T("【A】ONLINEゲーム")R'` gives `text == "ONLINEゲーム"`; `nli_to_newline("NLI")` is `"\n"`.
  - `test_literal_is_consumed_properly` (one test per string): `'@T("【A】「(笑)」")R'` gives text `「(笑)」`; `'@T("【A】「\\"引用\\"」")R'` (source holds `\"`) gives `「"引用"」`; `'@T("【A】「\\")R」")R'` gives text `「")R」`; a source `\\` gives one backslash; a source `\n` escape gives a real newline in `text` and `text_raw`.
  - `test_ordinals_follow_source_order_and_other_lines_are_skipped`: three messages between lines `//ここは説明`, `#ラベル`, `set_flag(1)`, `R`, `KOE(000100020,001)R`, `【麦】R`, an empty line and `KOE(000100020,001)`: ordinals 0, 1, 2 and nothing else.
  - `test_native_text_with_ascii_is_not_a_message`: `'「3回」R'`, `'「ok!」R'`, `'abc R'` each parse to `[]` (documents the narrowness; Task 3's `unclaimed` and Task 4's import rule are what surface such a row).
  - `test_crlf_gives_the_same_messages`.
  - Failing: `test_unterminated_literal_names_the_line` (`'@T("abc)R'` after two other lines raises `SsParseError` matching `"line 3"`); `test_unknown_escape_raises` (`'@T("a\\q")R'`); `test_text_after_the_call_raises` (`'@T("a")X'`); `test_second_argument_raises` (`'@T("a", 1)R'`); `test_decode_ss_is_strict_cp932` (a cp932 round trip of a `【サナ】` line equals the original; `decode_ss(b"\x81")` raises `UnicodeDecodeError`).
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_ss_parser.py -q`
- [ ] **Step 3: Implement** as specified. The literal reader is a small loop over the string; the rest are two compiled regexes.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: parse a Siglus .ss scene into messages`.

---

### Task 3: The CSV reader and message matcher

**Files:**
- Create: `backend/app/engines/siglus/textmap.py`
- Test: `backend/tests/engines/siglus/test_textmap.py`

**Interfaces (consumes):** `ss_parser.SsMessage`, `ss_parser.nli_to_newline`.

**Interfaces (produced; part 2 reuses `read_rows` and `match_messages` at export time):**
- `class CsvError(ValueError)`, `class UnmatchedMessage(ValueError)` with attributes `ordinal: int` and `text: str`.
- `@dataclass(frozen=True) class CsvRow: index: int; kind: int; original: str; replacement: str`.
- `read_rows(text: str) -> list[CsvRow]`: `csv.reader` over the text (the caller decodes with `utf-8-sig`), first row must be exactly `index,kind,original,replacement`, then one `CsvRow` per row with `int` `index` and `kind` and the two text fields passed through `unescape`. Wrong header, short row or non-int `index`/`kind` raises `CsvError` naming the row. File order is kept.
- `unescape(s: str) -> str`: `\\` to `\`, `\n` LF, `\r` CR, `\t` tab, `\uD800` to `\uDFFF` (four hex digits, either case) to that lone surrogate; any other backslash sequence stays as written.
- `@dataclass(frozen=True) class MatchResult: rows: list[tuple[int, ...]]; unclaimed: list[int]`: `rows[i]` holds the CSV `index` values message `i` uses — macro: the one kind 3 row; native: the speaker's kind 2 row when it was claimed, then every kind 1 row of its run in order (kind 3 ruby rows claimed inside the run are in `rows`' possession but not listed). `unclaimed` holds the `index` of every kind 1 and kind 2 row no message used (kind 3 rows are asset names and are never counted; a row whose text is whitespace only belongs to no message and is not counted either).
- `match_messages(messages: Sequence[SsMessage], rows: Sequence[CsvRow]) -> MatchResult`; raises `UnmatchedMessage` for the first message with no row.

Matching rules, measured: rows are read in **CSV `index` order** (sort by `index`; file order is not index order for anemoi). Compare through `nli_to_newline` on both sides (the CSV may keep `NLI` or a newline). Macro: the single kind 3 row whose `original` equals `【speaker】text_raw` (or `text_raw` with no speaker), with a leading `#Z` normalised away on both sides — measured, 470 of 471 Sana-chan rows *keep* the `#Z` the source body carries, one drops it, so the marker never decides a match. Native: a **run** of consecutive kind 1 rows whose texts join to the message's text (kind 3 rows may sit inside the run and are claimed with it), also trying the text with its `（…）` ruby annotations removed; plus, when the message has a speaker, the nearest kind 2 row **above** the run whose `original` is the speaker or one of its `/` or `／`-separated parts, **with a trailing `＿N`/`＿回想` voice-variant suffix dropped on both sides** (measured on anemoi: 31 messages in 5 names carry one — `【六花＿２】`, `【燃料職人＿２】`, `【小詠＿回想】` — and no kind 2 row in either game holds the suffixed form; `【スピカ／少女】` has a kind 2 row holding `少女`, a row holding `【六花】` does not match). The run at or after the cursor is taken first; a miss takes the nearest **unused** run before it, sharing an already-claimed one only when every earlier one is claimed (a row left unused while an unused one exists is the bug this rule forbids). **The cursor never moves backwards**: it becomes `max(cursor, end + 1)`, so a run or macro row taken behind it leaves it where it was and a later message can never re-claim a row this one already used (`A,A,B,A,A,A` over `A@0..A@4` and `B@9` claims every row once, leaving none unused). Sketch:

```
ordered = rows sorted by index                                   # matching walks this order
assets[nli(original).removeprefix("#Z")] = positions            # built once, per kind 3 row
macro: first position >= cursor, else nearest unused below it, else share the last one below it
        cursor = max(cursor, position + 1)
native: runs = every start whose kind 1 texts join to the message text (kind 3 rows skipped inside)
        take the run at or after the cursor first, else the nearest unused run before it
        speaker: walk up from the run for the nearest kind 2 row holding a name or one of its / parts,
                 a trailing ＿N/＿回想 suffix dropped on both sides
if nothing: raise UnmatchedMessage
else: cursor = max(cursor, run end + 1)        # never backwards: a used row is never claimed twice
```

- [ ] **Step 1: Write the failing tests** (synthetic CSV text and rows):
  - `read_rows`: BOM-free header plus three rows; an escaped field `a\\nb\\\\c\\td` reads as `"a\nb\\c\td"`; `\\ud800` gives `"\ud800"`; `\\x41` stays `\x41`; a quoted field holding a comma and a doubled quote; failing: a wrong header, a short row, `index` `"x"` each raise `CsvError`.
  - `test_macro_matches_the_kind_3_row_and_ignores_asset_names`: rows `(0,3,"_00ef_ny")`, `(1,3,"【サナ】「さむっ…」")` and one macro message give `rows == [(1,)]`, `unclaimed == []`.
  - `test_nli_equivalence`: row original `駅前でNLI震える` and a message whose `text_raw` has `NLI`, and a row holding a real newline, both match.
  - `test_native_name_and_text`: kind 2 `六花` (index 4), kind 1 text (index 5) gives `(4, 5)`; a name row holding `【六花】` does not match (`UnmatchedMessage`); narration gives `(text_index,)`.
  - `test_identical_native_texts_take_successive_rows`: kind 1 rows at indices 5 and 9 with the same text and two identical messages give `[(5,), (9,)]`.
  - `test_a_repeat_shares_one_row`: one kind 3 row and two identical macro messages give `[(i,), (i,)]`; three repeats over one row give `[(i,), (i,), (i,)]`.
  - `test_two_identical_macro_messages_over_two_rows_take_both`: rows `[A at index 0, A at index 1, B at index 2]` and messages `[B, A, A]` give `[(2,), (1,), (0,)]`, `unclaimed == []` — a repeat after a forward jump takes the row it skipped, not the one already used.
  - `test_a_repeat_after_a_forward_jump_takes_the_row_it_skipped`: rows `[ふ at 0, ふ at 1, は at 2]` and messages `[はい, ふぁぁ, ふぁぁ]` give `[(2,), (1,), (0,)]`, `unclaimed == []`.
  - `test_a_shared_name_row_is_reused_and_the_text_row_after_it_still_taken`: two `【麦】` messages over one kind 2 row and two kind 1 rows below it give `[(5, 6), (5, 7)]` — a repeat may share its earlier row, and a different key still claims a row below it.
  - `test_rows_out_of_source_order`: rows `[B at index 0, A at index 1]` and messages `[A, B]` give `[(1,), (0,)]`.
  - `test_earlier_row_choice_is_the_nearest_below_the_cursor`: two earlier rows with the same text, the message takes the later one.
  - `test_unmatched_message_raises_with_its_ordinal`: the second of two messages has no row, `UnmatchedMessage` has `ordinal == 1`; a speaker whose kind 2 row is missing raises too.
  - `test_unclaimed_lists_text_rows_no_message_used`: an extra kind 1 row and an extra kind 2 row are in `unclaimed`, an extra kind 3 row is not; a kind 1 row holding only `" "` is not either.
  - Measured shapes: `test_a_ruby_split_message_claims_all_four_rows_and_its_speaker` (rows `「` k1, `ふさばあいの` k3, `総羽愛乃` k1, `です」` k1 with kind 2 `愛乃` above give `[(0, 1, 3, 4)]`); `test_a_split_speaker_name_matches_one_of_its_parts` (`【スピカ／少女】` matches a kind 2 row holding `少女` or `スピカ`); `test_a_speaker_tag_with_a_voice_variant_suffix_matches_the_plain_name_row` (`【六花＿２】` and `【小詠＿回想】` match a kind 2 row holding `六花` / `小詠`, and a suffixed row matches an unsuffixed tag, but a suffix inside a name is not removed); `test_the_speaker_row_is_the_nearest_one_above_its_run`; `test_a_hash_z_marker_on_either_side_still_matches` (a row keeping `#Z` and a row without it both match, a row with other text does not); `test_rows_are_matched_in_index_order_not_file_order`; `test_the_cursor_never_moves_backwards` (`A,A,B,A,A,A` over rows `A@0..A@4`, `B@9` gives `[(0,), (1,), (9,), (4,), (3,), (2,)]` and no row twice).
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_textmap.py -q`
- [ ] **Step 3: Implement** as specified.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: read a Siglus .dat.csv and match messages to its rows`.

---

### Task 4: The import

**Files:**
- Modify: `backend/app/engines/siglus/adapter.py` (`import_scripts`)
- Test: `backend/tests/engines/siglus/test_import.py`

**Interfaces (consumes):** `ss_parser.decode_ss`, `parse_ss`; `textmap.read_rows`, `match_messages`; `yuris.adapter._hash` and `_folder_files` (reused, not copied); `base.ExtractedFile`, `ExtractedMessage`, `ImportResult`, `NeedsExtraction`, `ImportFailed`.

**Interfaces (produced):** `SiglusAdapter.import_scripts(game_path, extracted_dir, workdir, config, exclude_archives, encrypted, first_import=False) -> ImportResult`, signature as in the base class. Behaviour:
- Scenes are the `.ss` files under `extracted_dir` (recursive, case-insensitive suffix); `relative_path` keeps the folder with `/` (the job writes them flat). `Gameexe.ini` is ignored. `extracted_dir` None, missing, or without a `.ss` raises `NeedsExtraction`.
- Per scene: read `<rel minus .ss>.dat.csv` beside it (found by lower-cased path, since the tool does not always use the scene's case: 10 of Sana-chan's 86 scenes are `_00_GION.ss` with `_00_gion.dat`), `decode_ss`, `parse_ss`, `read_rows(csv.read_text("utf-8-sig"))`, `match_messages`. A scene where `MatchResult.unclaimed` holds any kind 1 or kind 2 row is unreadable too: some dialogue or speaker row is claimed by no message (text outside the measured shapes, or a line the narrow native rule skipped), and importing the rest would ship Japanese lines with nothing saying so. An unclaimed kind 3 row is an asset name and is ignored. Catch `ValueError` around exactly those calls (it covers `SsParseError`, `CsvError`, `UnmatchedMessage`, `UnicodeDecodeError`) and a missing csv (`OSError`): the scene goes in `unreadable` (its `.ss` name), never fatal, nothing of it is staged.
- A scene with no messages is skipped: not in `files`, not in `unreadable`.
- `ExtractedMessage(ordinal, "dialogue" if speaker else "narration", speaker, text, _hash(speaker, text))` (the Yu-ris hash, so a line's identity does not depend on the engine's own formula). `ExtractedFile(rel, sha256 of the .ss bytes, messages)`. The staged copy is `workdir/"source.new"/<rel>` and `<rel minus .ss>.dat.csv`, and every staged `.dat` is written under its scene's case (`_00_gion.dat` becomes `_00_GION.dat`) so part 2's `<stem>.dat` + `<stem>.dat.csv` pairing is exact; The build inputs part 2 needs are staged beside them, byte-for-byte and under the same relative path, so `source/` is self-contained and a later re-extraction cannot disagree with it: every `.dat` and `.inc` file and `暗号.dat` found under `extracted_dir`, and `Scene.original.pck` when `extracted_dir` holds one at its root (the job writes it; Task 6). A missing `暗号.dat` or `Scene.original.pck` is not an import error (part 2's build says so). `source.new` is removed on any exception and `workdir/source` is never touched. `ImportResult(files sorted by path, False, None, sorted(unreadable))`.
- Every scene unreadable raises `ImportFailed(first, 0, "no scene could be read: <first> is unreadable (…); run Extract with bundled tools again")`. No scene with any message raises `ImportFailed("", 0, "no scene holds any message")`. No subprocess runs.

- [ ] **Step 1: Write the failing tests.** A helper `scenes(tmp_path, {stem: (ss_text, csv_rows_or_text_or_None)})` writes `<stem>.ss` in cp932 and `<stem>.dat.csv` in UTF-8 plus `x.dat`, `x.inc`, `Gameexe.ini`, `暗号.dat` and a `Scene.original.pck`.
  - `test_sana_scene`: lines `KOE(000100020,001)@T("【サナ】「さむっ…」")R`, an `@T("地の文")R` narration and an asset row among kind 3 rows give two messages: ordinals 0 and 1, line types `dialogue` / `narration`, speaker `サナ`, `source_raw` `「さむっ…」`; `source_sha256` is the sha256 of the `.ss` bytes; the stage holds `<stem>.ss` and `<stem>.dat.csv` byte-for-byte, and `x.dat`, `x.inc`, `暗号.dat`, `Scene.original.pck` byte-for-byte too, but no `Gameexe.ini`; `res.unreadable == []`. `test_build_inputs_are_optional`: the same folder without `Scene.original.pck` or `暗号.dat` imports and stages without them.
  - `test_anemoi_scene`: native lines with kind 2 / kind 1 rows import; a repeated line shares or takes its own row without failing.
  - `test_source_hash_is_the_yuris_formula`: equals `hashlib.sha1(json.dumps([speaker, text], ensure_ascii=False).encode()).hexdigest()`.
  - `test_nli_is_a_newline_in_source_raw`.
  - `test_an_unclaimed_dialogue_row_makes_the_scene_unreadable`: a scene whose csv holds one extra kind 1 row is in `unreadable` and imports no lines, with the good scene still importing; `test_an_unclaimed_asset_row_is_ignored`: the same scene with an extra kind 3 row imports normally.
  - `test_a_scene_with_no_messages_is_skipped` (only `//c` lines): absent from `files` and from `unreadable`.
  - `test_needs_extraction` parametrized: `None`, a missing folder, an empty folder, a folder with only `.dat` / `Gameexe.ini` / `.inc`.
  - `test_a_bad_scene_is_unreadable_and_the_rest_import` parametrized over: a `.ss` with bytes invalid in cp932; `@T("abc)R`; csv missing; csv with a wrong header; a message no row matches; an extra kind 1 row no message uses (the same test with an extra kind 2 row). Each: `unreadable == ["bad.ss"]`, `["good.ss"]` imported, nothing of `bad` under `source.new`.
  - `test_every_scene_unreadable_fails_naming_the_first`, `test_no_messages_anywhere_fails`, and `test_source_new_is_removed_on_failure` (an `ImportFailed` leaves no `source.new`).
  - `test_nested_folder_keeps_the_relative_path` (`sub/a.ss` gives `relative_path == "sub/a.ss"`).
  - `test_the_import_runs_no_subprocess`: `subprocess.run` and `subprocess.Popen` monkeypatched to raise.
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_import.py -q`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run, then `cd backend && .venv/bin/python -m pytest -n auto -q`; expect PASS.**
- [ ] **Step 5: Commit** `feat: a Siglus import reads .ss scenes and their .dat.csv`.

---

### Task 5: The tool calls and a fake `siglus-ssu`

**Files:**
- Create: `backend/app/engines/siglus/extract.py`, `backend/tests/fake_siglus_ssu.py`, `backend/tests/engines/siglus/conftest.py`
- Test: `backend/tests/engines/siglus/test_extract.py`

**Interfaces (consumes):** `tool.command`, `bgi.extract.subprocess_run` (the default `run`), `base.ImportFailed`.

**Interfaces (produced):**
- `extract.Run = Callable[[list[str], Path], tuple[int, list[str]]]`, `Log = Callable[[str], None]`.
- `@dataclass(frozen=True) class Unpacked: folder: Path; profile: int; scenes: int` (`folder` is the one `output_*` subfolder, `scenes` the number of `.ss` in it).
- `extract_scenes(pck: Path, work: Path, log: Log, run: Run = subprocess_run) -> Unpacked`. Creates `work`; every call runs with `cwd=work`. Steps, each failure an `ImportFailed("", 0, reason)` (the job logs it as `failed`):
  1. `run(command("test", "--report-json", str(work/"report.json"), str(pck)))`; read the report whether or not the exit was 0; if it is missing or not JSON, fail with the tool's last three output lines. `results[0]` must have `status` in `("EXACT", "PAYLOAD_SAME")` (a byte-identical repack reports `EXACT`) and `profile` an `int` (not bool) from 0 to 10; else fail with `f"siglus-ssu could not verify {pck.name}: status {status}, {detail}. A Scene.pck with no embedded original sources is skipped by that check and cannot be extracted yet"` (`status` and `detail` from the report, `"no result"` when absent). Logs `Const profile {profile}`.
  2. `base = work/"unpacked"` created; `run(command("--const-profile", str(profile), "-x", str(pck), str(base)))`; non-zero fails with the tail. `base` must then hold exactly one subfolder, else fail `f"siglus-ssu -x left {n} output folders, expected exactly one"`. That folder must hold at least one `.ss`, else fail `"siglus-ssu -x wrote no .ss source"`.
  3. `run(command("--const-profile", str(profile), "-m", str(folder), "--angou", str(pck)))`; non-zero fails with the tail. Logs `Extracted {n} scenes`.
- The tail is the last three non-empty output lines (after `tool.scrub`, so key bytes never reach a message) joined with `"; "`, prefixed `f"siglus-ssu {step} failed (exit {rc}): "`.
- Fake: `python tests/fake_siglus_ssu.py <args>` reads `FAKE_SIGLUS_PLAN` (a JSON file) and appends each call's argv as one JSON line to `FAKE_SIGLUS_LOG`. Plan keys: `profile` (int, optional), `status` (default `"PAYLOAD_SAME"`), `detail`, `scenes` (`{stem: {"ss": text, "csv": [[index, kind, original, replacement], ...]}}`), `folders` (number of `output_*` folders `-x` creates, default 1), `sleep` (seconds, before acting), `hang` (seconds a `-x`/`-m` call sleeps after printing its key lines, to outlive a shortened timeout), `fail` (`"x"` or `"m"` makes that step exit 2 with a message that names the `Scene.pck` path it was given, written as UTF-8); every `-x` and `-m` call also prints `key source try: 00112233` and `key source accepted: 00112233`. `test --report-json F P` writes `{"decompile": false, "results": [{"path": P, "status": ..., "detail": ..., "elapsed": 0.1, "timings": [], "profile": <profile>}]}` (no `profile` key when the plan has none). `--const-profile N -x P B` exits 2 unless `N` equals the plan's profile (a wrong profile must fail loudly in tests), then creates `B/output_20261103_120000_00000000<k>/` with `<stem>.ss` (cp932), `<stem>.dat`, `暗号.dat`, `Gameexe.ini` and `x.inc`. `--const-profile N -m F --angou P` writes `<stem>.dat.csv` (UTF-8, header, `csv.writer`) beside every `<stem>.dat` in `F` that the plan names. The `conftest.py` fixture `siglus_fake(tmp_path, monkeypatch)` sets `tool.PREFIX`, both env vars, and returns an object with `plan(**keys)`, `calls() -> list[list[str]]` (the argv after the prefix) and `run` (a `Run` that `subprocess.run`s `tool`-prefixed commands with stderr merged, as `subprocess_run` does).

- [ ] **Step 1: Write the failing tests** (`test_extract.py`, fixtures from `conftest.py`):
  - `test_happy_path`: plan profile 2 with two scenes; `extract_scenes(pck, work, log, fake.run)` returns `Unpacked(folder, 2, 2)` with `folder.parent == work/"unpacked"` and `folder.name.startswith("output_")`; both `.dat.csv` exist beside the `.ss`; `fake.calls()` equals exactly `[["test", "--report-json", str(work/"report.json"), str(pck)], ["--const-profile", "2", "-x", str(pck), str(work/"unpacked")], ["--const-profile", "2", "-m", str(folder), "--angou", str(pck)]]`.
  - `test_profile_zero_is_passed` (anemoi's profile): the `-x` and `-m` argv hold `"0"`.
  - `test_a_non_identical_status_fails_with_status_detail_and_the_embedded_sources_hint` (status `PAYLOAD_DIFF`, a detail string): the `ImportFailed` reason contains the status, the detail and `"embedded"`, and only the `test` call ran.
  - `test_report_problems_fail`: no report (the fake `fail` for the test step is not needed; plan with `status` and a deleted report is simpler: a `run` stub returning `(1, ["boom"])` without writing a file), an empty `results`, a missing `profile`, `profile` `True`, `profile` `11` each raise `ImportFailed`; the missing-report case includes `"boom"`.
  - `test_wrong_output_folders_fail`: `folders` 0 and 2 raise with `"exactly one"`; a plan with no scenes raises `"no .ss"`.
  - `test_a_failing_step_names_the_step_and_the_tool_output`: `fail: "x"` and `fail: "m"`.
  - `test_the_path_reaches_the_tool_intact`: `pck` under a folder named `ゲーム フォルダ` appears verbatim in the logged argv.
  - `test_key_lines_never_reach_a_message`: with `fail: "m"` the `ImportFailed` reason does not contain `00112233` or `key source`.
  - `test_tool_output_is_decoded_as_utf8`: the fake (it writes UTF-8 to stdout and stderr) fails step `x` with a message naming `anemoi 体験版`; the `ImportFailed` reason contains `体験版` intact.
  - `test_default_run_is_subprocess_run`: `inspect.signature(extract_scenes).parameters["run"].default is subprocess_run`.
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/siglus/test_extract.py -q`
- [ ] **Step 3: Implement** `extract.py`, then the fake and the fixture.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: the siglus-ssu extraction steps, with a fake tool for tests`.

---

### Task 6: The extraction job, its route and the dump plumbing

**Files:**
- Create: `backend/app/siglus_extract.py`
- Modify: `backend/app/api/extract.py` (`start_cxdec`), `backend/app/dumping.py` (`SCRIPT_SUFFIXES`, `seed_dump_from`)
- Test: `backend/tests/engines/siglus/test_extract_job.py`, `backend/tests/api/test_siglus_extract_job_api.py` (shaped like the Yu-ris ones), `backend/tests/test_dumping.py`

**Interfaces (consumes):** `extract.extract_scenes`, `tool.ensure_installed`, `adapter.siglus_files`, `bgi_extract.job_runner` and `Stopped`, `yuris_extract._copy_tree` (stage-to-dump copy that keeps subfolders and replaces a link target; import it, do not copy it), `extracting._import_dump` and `_log`, `cx._status`, `cx._cleanup`, `cx._ToolStillRunning`, `projects.check_inputs`.

**Interfaces (produced):**
- `WORK = "siglus-work"`.
- `start_siglus_extract(ctx, settings) -> int`: under `_project_lock`; 409 `"a run is already active"` as the Yu-ris job; `check_inputs(game_path, None, None)`; 409 `"no SiglusEngine.exe and Scene.pck in the game folder"` when `SiglusAdapter(settings).identify` fails; `tool.ensure_installed()` (a `ToolMissing` becomes 424 through `_host_action`); a `Job(stage="extract", runner={"name": "cxdec"}, scope={}, options={"extract": True, "method": "cxdec"}, log=[])`; a daemon thread running `run_siglus_extract`.
- `run_siglus_extract(ctx, settings, job_id)`: the skeleton of `run_yuris_extract` (third copy of it; unifying the three is a separate refactor, not here). Its `_extract(ctx, job_id, game_path, work) -> str` resolves `scene_pck`, calls `extract_scenes` with `log` wired to `_log(..., "info", ...)` and `job_runner(ctx, job_id)`, then after a last Stop check (`cancelled` returns `"cancelled"`) copies `Unpacked.folder` into `dump_dir(ctx)` with `_copy_tree`, copies the `Scene.pck` it read to `dump/Scene.original.pck` (to `Scene.original.pck.part`, then `os.replace`; a link target is replaced, never written through), stores the profile (`project.parser_config = {**project.parser_config, "siglus_const_profile": profile}`, one commit), and returns `"import"`. An `ImportFailed` is logged `failed` (`e.reason`) and ends `done_with_errors`; an `OSError` logs `The bundled tools could not run: {e}` and ends `done_with_errors`; `Stopped` ends `cancelled`; the work folder is always removed unless `_ToolStillRunning`. On `"import"` the job ends in `_import_dump(ctx, settings, job_id)`.
- `api/extract.py`: `start_cxdec` gains `if engine == 'siglus': return {'job_id': _host_action(siglus_extract.start_siglus_extract, ctx, request)}` beside the `bgi` and `yuris` branches, so no host-action gate (nothing runs the game and the game folder is not written).
- `dumping.SCRIPT_SUFFIXES` gains `".ss"` (so `count_scripts` and `_import_dump` see a Siglus folder); `seed_dump_from` treats `<name>.dat.csv` as the sidecar of `<name>.ss`, as it does `.json` for `.bgi` and `.ybn`.

- [ ] **Step 1: Write the failing tests.** Job tests use `siglus_fake` (Task 5) and a Siglus project made with `create_project(settings, ..., game_path=siglus_game(...), game_exe="SiglusEngine.exe")` and `queue_job` / `run_job` helpers copied from `test_yuris_extract_job.py` (`start_siglus_extract` with `threading.Thread` patched out, then `run_siglus_extract` run inline). Plan: profile 2, scenes `a` (a Sana macro line with its row) and `b` (narration).
  - `test_a_run_writes_the_tree_sets_extracted_dir_stores_the_profile_and_imports`: job `done`; `dump/` holds `a.ss`, `a.dat`, `a.dat.csv`, `b.ss`, `b.dat`, `b.dat.csv`, `暗号.dat`, `Gameexe.ini`, `x.inc` and `Scene.original.pck` (byte-for-byte the game's `Scene.pck`); the imported `source/` holds the `.ss`, `.dat.csv`, `.dat`, `.inc`, `暗号.dat` and `Scene.original.pck` but not `Gameexe.ini`; `extracted_dir` is `dump/`; `ParserConfig.from_dict(project.parser_config).siglus_const_profile == 2` and `parser_config(project)` does not raise; `ScriptFile` rows `a.ss`, `b.ss`; line counts; the `kept`/`new` info event; the work folder is gone.
  - `test_profile_zero_is_stored` (plan profile 0): stored value is `0`, not None.
  - `test_not_payload_same_ends_done_with_errors_without_importing`: a `failed` event naming the status; `dump/` absent, `extracted_dir` None, `parser_config` has no profile.
  - `test_a_bad_scene_is_in_the_summary_and_the_rest_import`: scene `c` with an unmatched message; job `done`, summary `unreadable == ["c.ss"]`.
  - `test_stop_kills_the_tool_and_leaves_everything_as_it_was`: plan `sleep` 30, job in a thread, `set_status(cancelled)` once the fake has logged its first call; the tool process is dead (spy on `cxdec_process.kill` as the Yu-ris test does), job `cancelled`, no `Internal error` event, `dump/` absent, `extracted_dir` None, no profile stored, work folder gone.
  - `test_a_cancelled_job_spawns_no_further_tool`: status `cancelled` before the first call, `fake.calls() == []`.
  - `test_the_game_folder_is_unchanged`: sha256 and mtime of every file under the game folder identical before and after.
  - `test_a_path_with_a_space_and_japanese_reaches_the_tool` (game folder `ゲーム フォルダ`): the logged `test` argv ends with the real `Scene.pck` path.
  - `test_re_extraction_keeps_a_translation`: run the job, set `Line.translation` and `status="accepted"` on `a.ss` ordinal 0 through the DB, run the job again (second job): the line is unchanged (`summary` `kept` 2, `orphaned` 0).
  - API (`test_siglus_extract_job_api.py`): a LAN client with host actions off gets 201 and the thread target is `run_siglus_extract`; `GET /extract` reports method `cxdec`; a second start is 409 `"a run is already active"`; deleting `Scene.pck` gives 409 `"no SiglusEngine.exe and Scene.pck in the game folder"`; with the default prefix (the dev venv has no `siglus_ssu`; patch `find_spec` to None to be sure) it is 424; `POST /extract` and `POST /dump/start` refuse a Siglus project with `extraction_refusal("siglus")`.
  - Dumping: `test_a_siglus_scene_counts_as_a_script_but_its_csv_does_not` (`a.ss`, `a.dat.csv`, `a.dat`, `Gameexe.ini` count 1); `test_seed_dump_copies_a_siglus_scene_with_its_csv` (`a.ss` + `a.dat.csv` copied, `b.ss` alone copied with no csv invented).
- [ ] **Step 2: Run, expect FAIL.** `cd backend && .venv/bin/python -m pytest tests/engines/siglus tests/api/test_siglus_extract_job_api.py tests/test_dumping.py -q`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `cd backend && .venv/bin/python -m pytest -n auto -q`; expect PASS** (the assistant rights test `tests/assistant/test_rights.py` pins the route set; no route was added, so it needs no change; confirm it still passes).
- [ ] **Step 5: Commit** `feat: Extract with bundled tools for a Siglus game, as a job`.

---

### Task 7: The UI treats Siglus like BGI and Yu-ris

The spec does not mention the frontend, but without this a Siglus project has no button to start the job (field check 1 needs it).

**Files:**
- Modify: `frontend/src/context.ts` (`extractsByJob` true for `siglus`; update the `EngineContext` and `extractsByJob` comments), `frontend/src/components/projects/GetScriptsPanel.tsx` (`SIGLUS_INTRO`, a `siglus` branch beside `yuris`, the doc comments naming BGI and Yu-ris)
- Test: `frontend/src/components/projects/GetScriptsPanel.test.tsx`, and the `ImportPanel`, `NewProjectFlow` and `GamePage` tests that already hold a Yu-ris case (copy each Yu-ris case for `siglus`)
- Leave alone: `PatchPage.tsx` and `TextBoxPage.tsx` branches on `'bgi'` (build and install are part 2).

**Interfaces:** `SIGLUS_INTRO = "Reads Scene.pck with siglus-ssu and saves each scene's source and text table for import, without running the game. The game folder is not changed."`

- [ ] **Step 1: Write the failing tests:** for engine `siglus`, Get the raw scripts shows only Extract with bundled tools with `SIGLUS_INTRO`, enabled without host actions; a new Siglus project auto-starts it; `needs_extraction` from `ImportPanel` shows the panel without host actions; `GamePage` shows the same card and help text as Yu-ris. `extractsByJob('siglus')` is true and `extractsByJob('kirikiri')` false. BGI, Yu-ris and Kirikiri tests unchanged and passing.
- [ ] **Step 2: Run, expect FAIL.** `cd frontend && npx vitest run src/components/projects src/pages/settings`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `cd frontend && npm test && npm run build && npm run lint`; expect PASS** (lint: only the three existing `set-state-in-effect` warnings).
- [ ] **Step 5: Commit** `feat: show Extract with bundled tools for a Siglus project`.

---

### Task 8: Docs (controller)

- [ ] Update `AGENTS.md` (engine layer: a fourth adapter, `engines/siglus/` and `siglus_extract.py`; status list: Siglus part 1 built, field check outstanding; `Project.engine` is `kirikiri`, `bgi`, `yuris` or `siglus`; test counts), `docs/known-limits.md` (Siglus: the native rule reads only lines of non-ASCII text, the pipeline masks `source_raw` with the Kirikiri parser, so a Siglus message holding `[` has the BGI limit), `docs/handoff-detail.md` and the master plan's part list. Commit `docs: record Siglus part 1`.

---

## Field check (owner's box, part 1)

From the spec's steps 1, 2 and the extraction half of 6, plus what this plan could not measure:

1. **Sana-chan** (`E:\vmware\ttt\Kami-machi Sana-chan\setupdata\gamedata`): detection names Siglus; Extract with bundled tools runs and `parser_config.siglus_const_profile` is 2 (Settings, Text box JSON); the scenes import with text; speakers resolve from `【name】`; nothing is reported unreadable; the line count is close to the 14,665 distinct strings / 14,755 `@T` calls (repeats are separate lines on purpose).
2. **anemoi 体験版** (`E:\OFFICELOVE\anemoi 体験版\StartData\GameData`): profile 0; native text imports; list `unreadable` (the spec's 11 scenes where a plain `str.find` could not place rows): for each, read its `.ss` and record which shape defeats the parser or matcher. Also record how anemoi breaks a line inside a message. **Measured on the extracted copy (2026-11-03): 100 of 104 scenes clean, 4 unreadable, 4,972 messages.** The four are the bare non-`R` text lines below; every other anemoi failure the earlier reading reported is fixed (a fused inline tag, the `＿N`/`＿回想` speaker suffix, a space before the terminating `R`).
3. **Coverage.** Read the import's `unreadable` list: a scene is there when a kind 1 or 2 row is claimed by no message, which is text outside the measured shapes (an ASCII-bearing line, a choice label, a title). For each, open its `.ss` and `.dat.csv`, find the unclaimed row and decide whether its shape joins the line set.
4. **Non-ASCII path (confirmation):** extraction succeeds with the game under `anemoi 体験版`; `-X utf8` is what makes the tool's output survive the pipe, and the log shows the path readable.
5. **Stop** during the extraction (spec 6, extraction half): the `python -m siglus_ssu` process is gone, the job reads Stopped, `siglus-work` is removed, `dump/` and the stored profile are as before.
6. **Re-extract** after translating one line: the translation is kept. The game folder is byte-identical before and after (hash it).
7. A Siglus project's Build answers with the "part 2" message, not "nothing to export".

**Known unreadable scenes, by design (recorded 2026-11-03; do not try to fix them in part 1).** Four anemoi scenes are
refused by the narrow native rule, and the plan keeps it that way: a bare line of all-non-ASCII text with **no** trailing
`R` is not a message unless the line began with `KOE(...)`, so its `kind 1` row is left unclaimed and the scene is
refused rather than guessed at. Reading such a line by matching its text against the rows would reintroduce silent
guessing, so it is not done:

- `010_プロローグ0709.ss` — rows 137 `もしかしたら。` (`:117`) and 365 `スピカの後に続いて、真っ暗な廊下を進んだ。` (`:475`).
- `010_プロローグ0711.ss` — row 31 `六花が学校へ行く為の服を着るのは初めてのこと。` (`:64`).
- `010_日常0712.ss` — row 423 `懐かしい。東北での出来事だ。` (`:425`).
- `040_淡雪0001.ss` — row 1095 `ぽんっ、ぽん……` (`:827`, which carries a trailing `;>>効果音` comment).

Sana-chan's one unreadable scene, `_000_btn_test.ss`, is a button-layout test routine whose CSV holds `kind 1` rows for
text the scene never shows (one message splits on an `NLI` while the CSV gives it two rows). That one is correct residue.

## Self-review

- **Spec coverage:** Detection, Extract (3 calls, profile storage, one output folder, no-embedded-sources message), Import (`.ss` line set, CSV matching, `unreadable`, NeedsExtraction, skip empty), engine plumbing, `extraction_refusal` and the part-2 refusals are Tasks 1 to 6. Export, Build, Install, Uninstall and the cp932 validation path are part 2 (the cp932 flag is declared now). The spec's "left to the builder" items that belong to part 1 (anemoi's 11 scenes, line breaks, text outside the shapes, sources not embedded) are the field-check items 2 and 3 and the import's unreadable list (unclaimed text rows make a scene unreadable).
- **Spec gaps found, resolved here:** (1) `ParserConfig.from_dict` rejects unknown keys, so `siglus_const_profile` needed a declared field (Task 1). (2) The spec has no frontend, but the job cannot be started from the UI without Task 7. (3) Part 2's build needs the `.dat` and `.inc` files, `暗号.dat` and the original `Scene.pck` (the `--angou` key source and the payload baseline), so the job copies the whole output folder and `Scene.original.pck` into `dump/` and the import stages them into `source/` (Gameexe.ini is not staged). (4) `extraction_refusal` returned Yu-ris's text for any other engine; it is now an explicit lookup.
- **Open, not decided here:** the native rule (all non-ASCII) is this plan's reading of "keep it narrow"; when the exe and `Scene.pck` sit in different subfolders the game is still detected, with the pck beside the exe preferred.
- **Types:** `SsMessage` fields (`ordinal`, `shape`, `speaker`, `text`, `text_raw`), `CsvRow`, `MatchResult`, `Unpacked`, `Run`, `PREFIX` and `command` are used with the same names in Tasks 2 to 6.
