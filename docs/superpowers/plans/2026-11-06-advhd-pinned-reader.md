# AdvHD: one pinned script reader per game

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An AdvHD game's scripts are all read, and all written, by one VNTextPatch reader: the one the game's unambiguous scripts agree on. `torikoifshirabe` builds again (`scene_A15` is read back by the reader that read its original), and the import no longer takes a first reader that reads fewer messages than a later one.

**Architecture:** The VNTextPatch fork gains an `AdvHdReader` setting and, unpinned, prints one line per script naming every reader that reached the end of it. The extraction job runs its one `extractlocal` per script unpinned, collects those lines, picks the game's reader from the scripts exactly one reader accepts, reads again with that reader pinned every script whose first reader differs, and stores the reader in `Project.parser_config["advhd_reader"]`. The export pins the same reader in the copy of the tool folder it already makes, so `insertlocal` and the read-back `extractlocal` both use it. A project without the setting has its Build refused with "extract again".

**Tech Stack:** C# in the VNTranslationTools fork (Task 1, Windows); Python 3.12, FastAPI, SQLAlchemy, pytest (a fake VNTextPatch in tests).

**Spec:** `docs/superpowers/specs/2026-11-06-advhd-pinned-reader-design.md`. The AdvHD engine's own spec and plans (`2026-11-04-advhd-engine-design.md`, `plans/2026-11-04-advhd-engine-part1.md`, `plans/2026-11-05-advhd-engine-part2.md`) say what already exists. Read them.

## Start condition

- Branch `feat/advhd-pinned-reader` from `main` (tip `d0f8534` or later: AdvHD parts 1 and 2 and the two-opcodes DLL are in it). Other sessions share this checkout, so work in a git worktree.
- **Task 0 (the measurement) runs first and gates everything after it.** It answers whether the messages only a later reader finds are real story text, and whether each game's unambiguous scripts agree on one reader. If either answer is no, stop and report; this plan then needs revising.
- **Review stops.** After Task 1 (it changes the bundled DLL every AdvHD read goes through) and after Task 4 (the extraction, where a wrong reader would orphan lines), stop and report (commits, test counts, deviations) and wait for the go-ahead.
- Tasks 0 and 1 run on the owner's Windows box over ssh (`realpha39@192.168.1.2`; the login shell is cmd, so a Japanese path needs a UTF-8-with-BOM `.ps1` copied by `scp` and run with `powershell -NoProfile -ExecutionPolicy Bypass -File`). The box cannot `git fetch`: bring the files it needs (`backend/app/engines/advhd/arc.py` and the fork sources are the only ones) over with `scp`, and bring the built DLL back to the Mac checkout the same way. Tasks 2 to 6 run on the Mac.

## Global Constraints

- **Unpinned behaviour does not change.** With `AdvHdReader` empty (what the bundled config ships), the reader used is the first that reaches the end of the file, in the order cp932 V1, V2, V3, UTF-16LE V1, V2, V3, exactly as today. Kirikiri, BGI, Yu-ris, Artemis and Siglus must not change; the only shared Python code this plan edits is `ParserConfig` (one optional key) and nothing in those engines.
- **Reader names** are `cp932-1`, `cp932-2`, `cp932-3`, `utf16-1`, `utf16-2`, `utf16-3`, in that order.
- **The fork's line**, printed to standard output once per script a `Load` succeeds on, with the file name as the tool prints it:

  `AdvHdReaders: <file> used=<reader> accepted=<reader>,<reader>`

  `accepted` lists every reader that reached the end of the file, in the order above; `used` is the first of them (or the pinned reader, which is then the only one tried and so the only one listed). No line is printed for a script no reader read. Tsumugi parses it with `reader.parse_readers` and `_tool_message` (in `extract.py` and its copy in `export.py`) must drop it, or it would be reported as the tool's own error.
- **The game's reader** is the one every script accepted by exactly one reader, and having at least one message, agrees on. Scripts with no message do not vote (a script with no text is accepted by many readers, so a lone acceptance there is not evidence). Two different readers among the voters fails the job naming the scripts and readers. With no voter, the game's reader is the first reader in VNTextPatch's order (`cp932-1` to `utf16-3`) that accepts every script with text (the reader the tool picks today), and the job log says it is a fallback, not measured; if no reader accepts them all, or no script has text, the job fails naming the scripts and readers. Nothing is guessed and a failure writes nothing to `dump/` or the project.
- **A script the game's reader cannot read keeps its pass-1 read** when pass 1 read it with text; only a script no reader read is `unreadable`, as now. Owner's rule: re-extracting must never lose translations, and dropping such a script from the result would orphan every line of it. The job log names each such script and the reader it was read with. Its export is still pinned to the game's reader, so a Build that includes a translated line in it refuses naming the script (loud, nothing lost); see Review Focus 2.
- **The export's read-back check is unchanged**: same entry count, same `message` and `name` per translated entry. Only the reader is pinned.
- **Pinning is a copy.** The bundled `tools/VNTextPatch/VNTextPatch.exe.config` is never edited at run time; the extraction and the export each edit a copy (the export edits the copy `yuris.adapter._nowrap_settings` already makes, and `_nowrap_settings` itself is not changed). A copy made by the extraction lives under the job's work folder and is deleted in a `finally`.
- **A project without `advhd_reader`** has its Build refused with a `RuntimeError` saying `extract again` (the build route answers 424 with the message, as for a missing `archives.json`), before any tool call. A build with nothing translated is still `ValueError("nothing to export")` (409), checked first.
- Every subprocess gets an argument list. Owner's rules: tests first (RED, GREEN), immutable updates, small files, `<type>: <description>` commits, `git add` explicit paths, never `tools/VNTextPatch/names.xml`. Fixtures are invented text.
- Every subagent runs on sonnet. Put the risks in the brief, not a bigger model.

## Review Focus

1. **Unpinned reads are byte for byte what they were.** On all four games, per-script message counts and the reader used equal the `efb36e4` build's. (Task 1)
2. **No orphaned lines.** A script an old extraction read with a non-game reader that the game's reader cannot read stays in the result with its pass-1 read. Expected: the import keeps every line of it (`0 orphaned` on all three projects), the job log names it, and a Build that includes a translated line in it refuses naming it. (Tasks 3, 4)
3. **The write path uses the reader the read path chose.** `insertlocal` loads the original and writes with the same disassembler and string width; a pinned UTF-16LE script must not come back cp932. (Task 1)
4. **The line parser.** A file name with spaces or Japanese, CRLF output, the stop-aware runner's own line handling (`listing=True`, `_decode`), a missing line (an old DLL), two lines. Expected: a missing or contradictory line is an `ImportFailed` naming the DLL, never a silent first-reader fallback. (Tasks 2, 3)
5. **The pinned tool copy.** Left behind after a Stop or a failure, the bundled config edited, a copy of the whole `tools/` folder for each pass. Expected: only `VNTextPatch/` is copied, under the work folder, deleted in a `finally`. (Tasks 3, 5)
6. **A project from before this part.** No `advhd_reader`: Build refuses with "extract again" and builds nothing; a re-extraction stores the reader and keeps every translation. (Tasks 4, 5)
7. **`parser_config` replacement.** A `PATCH` that sends a `parser_config` replaces it whole, so a client that sends the config without `advhd_reader` silently un-pins the project. Expected: `ParserConfig.to_dict` returns the key, so a client that round-trips the config keeps it; the next Build then refuses if it is gone. (Task 2)

---

## File Structure

- Fork `D:\Code\oss\VNTranslationTools`, branch `tsumugi/advhd-pinned-reader`: `VNTextPatch.Shared/Scripts/AdvHd/AdvHdScript.cs` (and the settings class beside it, found in Task 1).
- `tools/VNTextPatch/VNTextPatch.Shared.dll`, `tools/VNTextPatch/VNTextPatch.exe.config` (the empty `AdvHdReader` key), `tools/README.md` — Task 1.
- `backend/app/engines/advhd/reader.py` — new: `READERS`, `Readers`, `parse_readers`, `is_readers_line`, `set_reader`, `pinned_settings`.
- `backend/app/engines/kirikiri/ks_parser.py` — `ParserConfig.advhd_reader`.
- `backend/app/engines/advhd/extract.py` — collects the readers, picks the game's, reads again pinned; `Extracted.reader`.
- `backend/app/advhd_extract.py` — stores the reader after the publish.
- `backend/app/engines/advhd/export.py`, `adapter.py` — pin in the export; refuse a project without a reader.
- `backend/tests/engines/advhd/fake_tool.py`, `backend/tests/fake_advhd_vntextpatch.py`, `conftest.py`, `tests/fixtures/advhd/` (new `scene_c`, `scene_d`, `scene_g` fixtures), `test_reader.py` (new), `test_extract.py`, `test_extract_job.py`, `test_export.py`, `tests/api/test_patch_api.py`, `tests/engines/siglus/test_plumbing.py` (beside the existing `ParserConfig` test, or a new `tests/test_parser_config_advhd.py`).
- Docs: `AGENTS.md`, `docs/handoff-detail.md`, `docs/known-limits.md`, the master plan, the spec.

---

### Task 0: Measure — are the extra messages real, and does each game have one reader? (Windows, no repo changes)

Everything here is a throwaway script in `%TEMP%\advhd-reader`. It reads the game folders and writes nothing under `E:\`. Use `app.engines.advhd.arc.read_arc` (copy `arc.py` over if the box's checkout lacks it, and check its imports) to unpack, and a Python port of the three opcode tables, read from the fork's `AdvHdDisassemblerV1.cs`, `V2.cs` and `V3.cs` (the branch `tsumugi/advhd-two-opcodes`, `efb36e4`, so V3 holds `0xAF` and `0xB0`).

The port's rules: operand letters `b` = 1 byte, `h` = 2, `i`/`f` = 4, `a` = a 4-byte address that must satisfy `0 <= addr < len`, `s` = a zero-terminated string (cp932, or UTF-16LE with a two-byte terminator), `x*` = a byte count and then `x` repeated that many times; opcode `0x0F` reads a `b` choice count and then per choice `hsbh` plus one jump instruction; opcode `0x14` is a message, `issb`, with the text in operand 2; the loop runs while `pos < len - 8`; a reader accepts a script when its walk reaches the end without raising. Six readers: cp932 and UTF-16LE, each with V1, V2, V3.

Games (all on the box):

- eromanga: `E:\OFFICELOVE\[v53124] Ero Manga Onee-chan!! ~Damedame na Ane to no Amaama Cosplay Ecchi na Hibi~\eromanga`.
- Toriko no Shirabe: `E:\OFFICELOVE\[v52860] Toriko no Shirabe -refrain- if Aina no Shou`.
- 虜ノ桜: `E:\OFFICELOVE\虜ノ桜 美しく咲き、淫らに散らされる処女たち ifエロパッチ対応版`.
- Ore no Ue de Agaku: the archives in a subfolder of `E:\Sharing\[v24084] Ore no Ue de Agaku Rokunin no Togime`.

- [ ] **Step 1: Check the port against the real tool.** Run the port over `Scn.arc` of 虜ノ桜 and compare the first-reader message counts of `T26_s1_03`, `T26_s1_15` and `T26_s4_05` with one real `extractlocal` call each on the current DLL (the spec records 189, 114 and 223 for the last two and the first). A port that does not reproduce them is wrong; fix it before going on.
- [ ] **Step 2: The three scripts.** For Ore no Ue `PRio0.arc` `p0001.ws2` and `p0004_02_1.ws2` and 虜ノ桜 `Scn.arc` `T26_s1_03.ws2`, print every message the later reader finds that the first reader does not (the spec's counts: 40 against 41, 52 against 53, 189 against 191), with the two neighbouring messages each side and their ordinal, in the order the script holds them.
- [ ] **Step 3: Per game, per script with at least one message,** the set of accepting readers and each one's message count. Report, per game, the number of scripts accepted by exactly one reader, the reader each of those names, whether they all agree, and the scripts that are accepted by several readers with different counts. The spec's port predicts cp932 V3 (`cp932-3`) for Toriko no Shirabe and UTF-16LE V3 (`utf16-3`) for 虜ノ桜; eromanga and Ore no Ue are unmeasured. Also report whether any script with no message is accepted by exactly one reader that differs from its game's answer.
- [ ] **Step 4: HARD STOP.** Report the three scripts' extra messages and the per-game table to the owner and wait. Do nothing else until the owner answers.
  - The extra messages are not real story text (mojibake, control characters, repeated short ids, text out of order): stop. The game's-reader rule would add junk lines, and the spec needs revising.
  - A game's unambiguous scripts name two readers, or none: stop and report. The job would refuse that game.
  - Otherwise carry on with Task 1, and put the per-game answers in the field check's expected results and the docs task.

No commit: nothing in the repo changed.

---

### Task 1: The fork — `AdvHdReader` and the readers line (Windows)

**Files:**
- The fork `D:\Code\oss\VNTranslationTools`, new branch `tsumugi/advhd-pinned-reader` from `tsumugi/advhd-two-opcodes` (`efb36e4`): `VNTextPatch.Shared/Scripts/AdvHd/AdvHdScript.cs` and the settings class beside the other settings.
- Modify: `tools/VNTextPatch/VNTextPatch.Shared.dll`, `tools/VNTextPatch/VNTextPatch.exe.config`, `tools/README.md`

**What `AdvHdScript` does today** (measured 2026-11-06): `Load` reads the file, then `TryLoad(false)` (cp932) and `TryLoad(true)` (UTF-16LE); each `TryLoad` tries `AdvHdDisassemblerV1`, `V2`, `V3` on the same stream and returns on the first whose `Disassemble()` does not throw; `_wideStrings` is set when the UTF-16LE pass succeeds; otherwise it throws `InvalidDataException("Failed to read file")`. `insertlocal` loads the original first, so reading and writing both go through it.

- [ ] **Step 1: Baseline, before any change.** With the current `tools/VNTextPatch` DLL, run `extractlocal` one script at a time over every script of the four games' script archives (use `extract_scripts` from the backend with the plain `subprocess_run`, or a script doing the same) and save per-script message counts to `%TEMP%\advhd-before.json`. This is the unpinned reference.
- [ ] **Step 2: Find how the fork reads its settings.** `MonospaceCharactersPerLine` and `ProportionalLineWidth` come from `VNTextPatch.exe.config`; find the class that reads them (a `Settings` class or `ConfigurationManager.AppSettings`) and follow it exactly for the new key. Do not invent a second mechanism.
- [ ] **Step 3: Add the setting.** `AdvHdReader`, a string. Empty or absent means "unpinned". A value other than the six names fails the run with an `InvalidDataException` naming the value and the six valid ones (a typo must not read as unpinned).
- [ ] **Step 4: Change `Load`.**
  - Pinned: try only that reader (cp932 or UTF-16LE strings, V1, V2 or V3); not reaching the end of the file is `InvalidDataException("Failed to read file")`, as now.
  - Unpinned: try all six in the order cp932 V1, V2, V3, UTF-16LE V1, V2, V3, record every one that reaches the end, and keep the first as the one used (its disassembler and its `_wideStrings`), which is exactly today's choice.
  - After a successful `Load`, write the line from the Global Constraints once to standard output (`Console.Out.WriteLine`), with `Path.GetFileName` of the script.
  - The write path (`insertlocal`) must use the same disassembler and string width `Load` kept; check that nothing re-derives them.
- [ ] **Step 5: Build** (the fork's build commands):

```
dotnet restore VNTextPatch/VNTextPatch.csproj -p:RuntimeIdentifiers=win
"C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\MSBuild.exe" VNTextPatch/VNTextPatch.csproj -p:LangVersion=9 -p:AllowUnsafeBlocks=true -p:Platform=AnyCPU -p:Configuration=Release -p:OutputPath=..\Build\VNTextPatch\
```

  Only `VNTextPatch.Shared.dll` is copied out of `Build\VNTextPatch\`. Test in a scratch copy of `tools\VNTextPatch\` (the new DLL beside the repo's exe and an `exe.config` with the new empty key), not in the repo's folder, until Step 7.
- [ ] **Step 6: Prove it.** Each is a number or an output line to put in the commit message and the README.
  - Unpinned, per script of the four games: message count and reader used equal `%TEMP%\advhd-before.json`'s, and the whole of every game's totals equal the `efb36e4` build's (eromanga 4,636; Toriko no Shirabe 3,577; Ore no Ue de Agaku 19,539; 虜ノ桜 `Scn.arc` 151 of 151 scripts read).
  - The readers line appears exactly once per script, `accepted` equals Task 0's port for every script, `used` is its first entry; no line for a script nothing reads.
  - Pinned to each game's reader, its unambiguous scripts read the same messages as before. `T26_s1_03` pinned to `utf16-3` reads 191, and unpinned still 189. A script pinned to a reader that cannot read it prints `Failed to read file` and no line. An invalid value fails with the message.
  - **The case that failed:** `torikoifshirabe` `RIO1/scene_A15.ws2` pinned to `cp932-3`: translate every message to an invented marker, `insertlocal`, then `extractlocal` of the written script pinned to `cp932-3`: 106 entries, every marker in place. Also `insertlocal` and the read-back on a pinned UTF-16LE script (`T26_s1_03`, `utf16-3`): every message round-trips and the written file still reads as UTF-16LE.
- [ ] **Step 7: Put it in the repo.** On the Mac checkout: copy the DLL over (`scp`), add `<add key="AdvHdReader" value="" />` to `tools/VNTextPatch/VNTextPatch.exe.config` inside `appSettings`, and add a fourth "Our change" subsection to `tools/README.md` (branch, commit, the setting, the line format, the measurements above); the AdvHD two-opcodes section's SHA-256 line becomes "superseded by the build below", and the new section carries the new hash.
- [ ] **Step 8: Commit** (on the box, in the fork: `git commit -m "feat: pin the AdvHD script reader and report which readers accept a script"` with the measurements in the body; no push). On the Mac:

```bash
git add tools/VNTextPatch/VNTextPatch.Shared.dll tools/VNTextPatch/VNTextPatch.exe.config tools/README.md
git commit -m "chore: bundle the VNTextPatch build that can pin the AdvHD reader"
```

- [ ] **Step 9: REVIEW STOP.** Report both commits, the per-game totals against the baseline, the pinned `scene_A15` result, and any deviation. Wait.

---

### Task 2: The reader module, the config key, and the fakes

**Files:**
- Create: `backend/app/engines/advhd/reader.py`, `backend/tests/engines/advhd/test_reader.py`, `backend/tests/fixtures/advhd/scene_c.ws2`, `scene_c.json`, `scene_c.cp932-1.json`, `scene_c.readers`, `scene_d.ws2`, `scene_d.json`, `scene_d.readers`, `scene_g.ws2`, `scene_g.json`, `scene_g.readers`
- Modify: `backend/app/engines/kirikiri/ks_parser.py`, `backend/app/engines/advhd/extract.py` and `export.py` (`_tool_message`), `backend/tests/fake_advhd_vntextpatch.py`, `backend/tests/engines/advhd/fake_tool.py`, `backend/tests/engines/advhd/conftest.py`, `backend/tests/engines/advhd/test_extract_job.py` (its `tools` and `faked_tools` fixtures), `backend/tests/fixtures/advhd/README.md`, the `ParserConfig` test beside `siglus_const_profile`'s (`tests/engines/siglus/test_plumbing.py` line 122 area, or a new file)

**Interfaces:**
- Produces, in `app/engines/advhd/reader.py` (stdlib and `app.core.config` only, so `ks_parser` may import it):
  - `READERS: tuple[str, ...]`, the six names in order. `CONFIG_KEY = "AdvHdReader"`. `READERS_PREFIX = "AdvHdReaders:"`.
  - `Readers(used: str, accepted: tuple[str, ...])`, frozen.
  - `is_readers_line(line: str) -> bool`: the line starts with the prefix after stripping.
  - `parse_readers(output: str) -> Readers | None`: the one readers line of `output`, parsed with an anchored pattern (`^AdvHdReaders: .+ used=(\S+) accepted=(\S+)$`, so a file name with spaces is fine). None when there is no such line, more than one line, an unknown reader name, `accepted` out of the canonical order or with a repeat, or `used` not the first accepted.
  - `set_reader(config: Path, reader: str) -> None`: rewrites the value of `AdvHdReader` in that `exe.config` (read as `utf-8-sig`, written as utf-8, a regex on the one `<add key="AdvHdReader" value="…" />` element, as `_nowrap_settings` does for its key). `ValueError` for a name not in `READERS`; `RuntimeError` naming the file when the key is missing (an old bundled config).
  - `pinned_settings(settings: Settings, reader: str, parent: Path) -> tuple[Settings, Path]`: copies only `settings.tool_dir / "VNTextPatch"` to `tempfile.mkdtemp(dir=parent)/tools/VNTextPatch`, calls `set_reader` on the copy's config, and returns settings with `tool_dir` pointing at the copy and the folder to delete. A copy that fails is removed before the error propagates.
- `ParserConfig.advhd_reader: str | None = None`; accepted only when it is in `READERS`; `to_dict` writes it only when set.
- The subprocess fake (`fake_advhd_vntextpatch.py`) and the in-process fake (`fake_tool.py`) both print the readers line and honour a pinned reader:
  - A fixture `<name>.ws2` may have a `<name>.readers` file holding the accepted readers, space separated, in canonical order. With none, a script is accepted by `cp932-3` only (so `scene_a` and `scene_b` are unambiguous under `cp932-3`). The `EMPTY` script is accepted by `cp932-3` and prints `Total lines: 0`.
  - The entries a reader returns are `<name>.<reader>.json` when it exists, else `<name>.json`.
  - Unpinned: print `AdvHdReaders: <file> used=<first accepted> accepted=<all>` and the first accepted reader's entries. Pinned: if the reader is accepted, print the line with only that reader and its entries; otherwise print `Failed to read file`, write nothing, and exit 0 as the real tool does. A script the fake does not know still fails with `Failed to read file` and no line.
  - The pin is read from `<tool dir>/VNTextPatch/VNTextPatch.exe.config` (the value of `AdvHdReader`). `fake_tool.run_tool` receives `settings` and reads it from `settings.tool_dir`. The subprocess fake has no settings, so the two harnesses that launch it (`conftest.py`'s `tools.run` and `test_extract_job.py`'s `faked_tools` wrapper) pass the config path in the environment variable `FAKE_VNTEXTPATCH_CONFIG`, taken from `command[0]`'s folder (the fake still ignores `command[0]` itself).
  - The `tools` fixtures in `conftest.py` and `test_extract_job.py` write a `VNTextPatch.exe.config` beside their empty `VNTextPatch.exe`, holding `<add key="AdvHdReader" value="" />`, so `pinned_settings` has a key to set.
- The fixtures: `scene_c` is accepted by `cp932-1 cp932-3`, with `scene_c.cp932-1.json` holding two entries and `scene_c.json` (the `cp932-3` read) three; `scene_d` is accepted by `utf16-2` only; `scene_g` by `cp932-1 utf16-1`. All text invented. Update the fixtures README with what the three are for.

- [ ] **Step 1: Write the failing tests** in `test_reader.py` and the `ParserConfig` test:
  - `test_parse_readers_reads_the_one_line` (a name with a space and Japanese in it; `used` and `accepted`), `test_a_missing_line_is_none`, `test_two_lines_are_none`, `test_an_unknown_reader_is_none`, `test_used_must_be_the_first_accepted`, `test_accepted_out_of_order_is_none`.
  - `test_is_readers_line_is_the_prefix_only`.
  - `test_set_reader_rewrites_the_one_value_and_nothing_else`, `test_set_reader_with_no_key_names_the_file`, `test_set_reader_refuses_an_unknown_name`.
  - `test_pinned_settings_copies_only_the_vntextpatch_folder`: the copy holds `VNTextPatch/` and no sibling tool folder, its config carries the value, the original config is byte-identical, and the returned folder is under `parent`.
  - `test_the_bundled_config_ships_the_reader_key_empty`: `tools/VNTextPatch/VNTextPatch.exe.config` holds `<add key="AdvHdReader" value="" />` (Task 1 added it, so this one passes at once; it guards the key every later task relies on).
  - `test_the_fakes_agree_with_the_real_line`: both fakes print a line `parse_readers` accepts, unpinned and pinned, and fail a pinned reader the script lacks.
  - `test_tool_message_drops_the_readers_line`: `extract._tool_message` and `export._tool_message` both return the tool's real error line, not the readers line, for an output holding both.
  - `ParserConfig`: `test_advhd_reader_round_trips_and_is_omitted_when_unset`, `test_advhd_reader_rejects_an_unknown_name` (matching `invalid value for parser_config key: advhd_reader`), `test_to_dict_keeps_advhd_reader_so_a_client_that_round_trips_the_config_keeps_it`.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_reader.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.engines.advhd.reader'`.

- [ ] **Step 3: Implement** `reader.py`, the `ParserConfig` field with its `_CHECKS` entry and `to_dict` line (import `READERS` at module level, and if that makes `app.engines.advhd.reader` import something that imports `ks_parser`, move the import inside the check function as `_check_font` does for Siglus), the `_tool_message` filter in both copies, the two fakes, the fixtures and the fixture changes.

- [ ] **Step 4: Run the whole AdvHD suite and the ParserConfig tests**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd tests/engines/siglus/test_plumbing.py -v`
Expected: PASS. Every test that passed before still passes: the fakes' unpinned output only gains a line.

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/advhd/reader.py backend/app/engines/kirikiri/ks_parser.py backend/app/engines/advhd/extract.py backend/app/engines/advhd/export.py backend/tests/fake_advhd_vntextpatch.py backend/tests/engines/advhd/fake_tool.py backend/tests/engines/advhd/conftest.py backend/tests/engines/advhd/test_extract_job.py backend/tests/engines/advhd/test_reader.py backend/tests/fixtures/advhd backend/tests/engines/siglus/test_plumbing.py
git commit -m "feat: parse the AdvHD readers line and pin a reader in a copy of the tool folder"
```

---

### Task 3: Extraction picks the game's reader and reads again pinned

**Files:**
- Modify: `backend/app/engines/advhd/extract.py`
- Test: `backend/tests/engines/advhd/test_extract.py`

**Interfaces:**
- Consumes: `reader.parse_readers`, `reader.pinned_settings`, `READERS` (Task 2).
- Produces:
  - `Extracted.reader: str` (a new last field, so existing positional constructions still work; tests that build an `Extracted` by hand pass it).
  - `extract_scripts(...)` unchanged in signature. `_read_one` returns a frozen `Read(entries, readers, message)`: `readers` is `parse_readers(output)` of the call's own output, and a call whose tool printed `Total lines:` but no usable readers line is a failure of the extraction (see below), not a silent first-reader read.
  - A module function `choose_reader(voters: dict[str, Readers]) -> str` raising `ImportFailed` naming the scripts and readers on a disagreement or an empty vote. `voters` holds only scripts with at least one message and exactly one accepted reader.
- The flow inside `extract_scripts`: pass 1 reads every script with the bundled tool as now and keeps each script's `Readers`; after the last archive, `choose_reader` over the voters; then, for each script whose `readers.used` is not the game's reader, `_read_one(pinned, …)` with the tool copy from `pinned_settings(settings, reader, work)` (made once, deleted in a `finally`, and only when at least one script needs it). The pinned result replaces the script's entries; a pinned failure keeps the script's pass-1 read (never `unreadable`, never removed from `scripts`, `entries` or `originals`): dropping it would orphan its lines on import, and re-extraction must never lose translations. Logs: one info line `The game's script reader is <reader>: <n> scripts decide it`, and one line naming the scripts read again; one line, through `log`, naming each script the game's reader cannot read, kept with the reader that read it (its translated lines will refuse a Build; Review Focus 2).
- A script that read with no text (`entries == []`) keeps whatever the pass-1 reader gave and is still read again pinned when its used reader differs, so the entries and the pin agree.
- A script read in pass 1 with a successful `Total lines:` and no parseable readers line raises `ImportFailed` once, naming the file and saying the bundled `VNTextPatch.Shared.dll` does not report its reader (an old build), not a per-script unreadable.

- [ ] **Step 1: Write the failing tests** in `test_extract.py` (the `tools` fixture's `calls` shows each command; the pinned pass's `command[0]` sits under the work folder):
  - `test_the_game_reader_is_the_one_the_unambiguous_scripts_agree_on`: `scene_a` and `scene_b` give `got.reader == "cp932-3"`.
  - `test_a_script_whose_first_reader_differs_is_read_again_pinned`: `scene_a` (unambiguous `cp932-3`) with `scene_c` (accepted `cp932-1 cp932-3`): `got.entries` for `scene_c` is the three-entry `cp932-3` read; exactly one pinned call, for `scene_c`, whose config says `cp932-3`; the log names `cp932-3` and `scene_c`.
  - `test_a_script_the_games_reader_cannot_read_keeps_its_first_read_and_is_named`: `scene_a` with `scene_g` (accepted `cp932-1 utf16-1`): `scene_g` stays in `scripts` with its pass-1 entries, is not in `unreadable`, and the log names it with the reader that read it.
  - `test_scripts_that_name_two_readers_fail_naming_both`: `scene_a` and `scene_d`: `ImportFailed` matching `cp932-3`, `utf16-2` and both script names.
  - `test_no_unambiguous_script_fails`: `scene_c` alone: `ImportFailed` matching the script and `cp932-1`, `cp932-3`.
  - `test_a_script_with_no_text_does_not_vote`: `scene_a` with an `EMPTY` script whose fake readers are `utf16-1` only (use a `.readers` override for it): the game's reader is still `cp932-3`.
  - `test_a_missing_readers_line_fails_naming_the_dll`: a `run` callback that returns `Total lines: 3` with no line: `ImportFailed` matching `VNTextPatch.Shared.dll`.
  - `test_the_pinned_copy_is_deleted_and_the_bundled_folder_is_untouched`: after a run with a pinned pass, nothing is left under `work`, and the bundled `VNTextPatch.exe.config` is byte-identical; also after an `ImportFailed` raised after the copy was made (make the pinned call raise).
  - `test_no_pinned_copy_is_made_when_every_script_already_used_the_games_reader`: `tools.calls` holds one call per script and no config copy exists at any point (check with a `run` that records its `command[0]` folders).
  - Part 1's and part 2's extract tests still pass.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_extract.py -v`
Expected: the new tests FAIL (`Extracted` has no `reader`).

- [ ] **Step 3: Implement.** Keep `extract_scripts` readable: pass 1 stays as it is with `_read_one` returning `Read`, then two small functions (`choose_reader`, `_read_again`). Do not add a second tool-calling path: both passes use the `run` callback.

- [ ] **Step 4: Run all AdvHD tests**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/advhd/extract.py backend/tests/engines/advhd/test_extract.py
git commit -m "feat: pick an AdvHD game's script reader from its unambiguous scripts and read the rest with it"
```

---

### Task 4: The job stores the reader

**Files:**
- Modify: `backend/app/advhd_extract.py`
- Test: `backend/tests/engines/advhd/test_extract_job.py`

**Interfaces:**
- Consumes: `Extracted.reader` (Task 3), `parser_config` (a JSON column on `Project`).
- Produces: after `_publish` returns True (and so after `dump/` holds the new tree, as Siglus's `_store_profile` does), `_store_reader(ctx, reader)` merges `{"advhd_reader": reader}` into `project.parser_config` without touching other keys. A failure or a Stop before the publish stores nothing. The import that follows runs `_import_dump` as now; it merges `blank_line_ends_message` into the same dict, so the key survives it.

- [ ] **Step 1: Write the failing tests** in `test_extract_job.py` (the `faked_tools` wrapper runs the subprocess fake through the real `_run_tool`, so these also cover the line reaching the parser through `job_runner`):
  - `test_a_run_stores_the_games_reader`: `parser_config["advhd_reader"] == "cp932-3"` after a `STORY`-style game.
  - `test_the_job_log_names_the_reader_and_the_scripts_read_again`: a game with `scene_a` and `scene_c`: an info event names `cp932-3`, another names `scene_c`.
  - `test_a_game_whose_scripts_disagree_ends_done_with_errors_and_stores_nothing`: `scene_a` and `scene_d`: `done_with_errors`, the failed event names both readers, `dump/` is as it was, no `advhd_reader` in the config.
  - `test_a_re_extraction_replaces_the_reader_and_keeps_other_config_keys`: set `parser_config` with another key and an `advhd_reader` of `utf16-2`, rerun: the other key stays, the reader is `cp932-3`.
  - `test_a_stop_before_the_publish_stores_no_reader` (follow the existing Stop test's pattern).
  - `test_a_re_extraction_keeps_translations_and_adds_the_lines_a_better_reader_finds`: import `scene_c`'s two-entry read first (a dump holding `scene_c.cp932-1.json`'s entries), translate one line, then run the job on a game holding `scene_c` and `scene_a`: the translated line keeps its translation, and `scene_c` has three lines, the third new (check the `Imported: …` event's counts and the line rows).

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_extract_job.py -v`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement** `_store_reader` and call it in `_extract` right after the `_publish` check, before returning `"import"`.

- [ ] **Step 4: Run the AdvHD tests, then the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd -v && .venv/bin/python -m pytest -n auto -q`
Expected: PASS, apart from the failures `main` already has (the four `...differently_spelled_record` cases and the Siglus extract-job tests that need `siglus-ssu`; record the baseline from `main` first).

- [ ] **Step 5: Commit**

```bash
git add backend/app/advhd_extract.py backend/tests/engines/advhd/test_extract_job.py
git commit -m "feat: store an AdvHD game's reader in the project when the extraction publishes"
```

- [ ] **Step 6: REVIEW STOP.** Report the commits since the last stop, test counts against `main`'s baseline, and deviations. Wait.

---

### Task 5: The export pins the reader, and Build refuses a project without one

**Files:**
- Modify: `backend/app/engines/advhd/export.py`, `backend/app/engines/advhd/adapter.py` (`export_scripts`)
- Test: `backend/tests/engines/advhd/test_export.py`, `backend/tests/api/test_patch_api.py`

**Interfaces:**
- Consumes: `reader.set_reader`, `READERS` (Task 2); `config` (the project's `parser_config` dict, which `AdvhdAdapter.export_scripts` receives and until now ignored).
- Produces: `export.export_scripts(settings, workdir, messages, out_dir, reader: str | None)`. After `_nowrap_settings`, `set_reader(nowrap.tool_dir / VNTEXTPATCH-folder config, reader)` edits that copy, so the `insertlocal` and the read-back `extractlocal` of every script run pinned. The order inside it: the scripts with messages are listed; none is `ValueError("nothing to export")`; a missing or unknown `reader` is `RuntimeError("no AdvHD script reader is pinned for this project; extract again: run Extract with bundled tools, then import")`, raised before the tool copy is made; then the export proceeds as it does today. The adapter passes `config.get("advhd_reader")`.

- [ ] **Step 1: Write the failing tests.** In `test_export.py` (its `export` helper takes the reader, defaulting to `"cp932-3"`, so the existing tests keep their meaning):
  - `test_the_tool_copy_is_pinned_for_the_write_and_the_read_back`: a spy around `fake.run_tool` records the `AdvHdReader` value in `settings.tool_dir`'s config for each call; both the `insertlocal` and the `extractlocal` saw `utf16-2` when the export was given `utf16-2` (and `scene_d`, accepted by `utf16-2`, wrote and read back).
  - `test_a_script_the_pinned_reader_cannot_read_fails_naming_the_script`: the reader `cp932-1` on `scene_a` (accepted by `cp932-3` only): `RuntimeError` matching `01_00.ws2`, and no archive file written.
  - `test_the_read_back_uses_the_pinned_reader`: the fake's `SECOND_READER_SHORT` flag makes a written script also accepted by `cp932-2`, which reads one entry fewer (the `scene_A15` case, reproduced). With `reader="cp932-3"` the export succeeds; the flag is reset by the autouse fixture.
  - `test_without_a_reader_the_export_says_extract_again_and_runs_no_tool`: `reader=None` and an unknown name both: `RuntimeError` matching `extract again`, and the fake saw no call.
  - `test_nothing_translated_without_a_reader_is_still_nothing_to_export` (`ValueError`).
  - `test_the_bundled_tool_folder_is_untouched` (existing) extended: the bundled config is byte-identical after a pinned export, and the stage folder is gone.
  - In `test_patch_api.py`: `test_advhd_build_without_a_pinned_reader_says_extract_again` (a translated line, no `advhd_reader` in `parser_config`: 424 and the message contains `extract again`, and `build/scripts/arc` does not exist); update `test_advhd_build_install_and_uninstall_round_trip` to give the project `parser_config={"advhd_reader": "cp932-3"}`; `test_build_on_an_advhd_project_with_nothing_translated_is_nothing_to_export` stays as it is and must keep passing with no reader.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_export.py tests/api/test_patch_api.py -k "advhd or pinned or reader" -v`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement.** Extend `fake_tool.py` with the `SECOND_READER_SHORT` flag and add it to the autouse reset in `test_export.py`, and the API test's reset. In `export.py`, pin once per export, inside the existing `try` that deletes the stage. Do not change `_nowrap_settings`, `_check_written`, or the comparison.

- [ ] **Step 4: Run the AdvHD tests and the patch API tests, then the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd tests/api/test_patch_api.py -v && .venv/bin/python -m pytest -n auto -q`
Expected: PASS, apart from the failures `main` already has.

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/advhd/export.py backend/app/engines/advhd/adapter.py backend/tests/engines/advhd/fake_tool.py backend/tests/engines/advhd/test_export.py backend/tests/api/test_patch_api.py
git commit -m "feat: write and read back AdvHD scripts with the game's pinned reader"
```

---

### Task 6: The docs

**Files:**
- Modify: `AGENTS.md`, `docs/handoff-detail.md`, `docs/known-limits.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`, `docs/superpowers/specs/2026-11-06-advhd-pinned-reader-design.md`

- [ ] **Step 1: Update the docs** (no test: prose).
  - **Spec:** Status to built; pin the line format (`AdvHdReaders: <file> used=<reader> accepted=<reader>,<reader>`); record that scripts with no message do not vote, that a missing `advhd_reader` is refused in the export (before any tool call, after the nothing-to-export check) and not in `build.py`, and Task 0's per-game answers.
  - **known-limits:** the AdvHD section: a script the game's reader cannot read keeps the read of the reader that could (named in the job log), and a Build that includes a translated line in it refuses naming it; extraction without a script that exactly one reader accepts falls back to the first reader that accepts every script with text (logged as not measured), and fails when none does; a project extracted before this part must be extracted again before its next Build; the bundled DLL must be this build or the extraction fails naming it.
  - **handoff-detail:** the extraction's two passes, the readers line, `parser_config["advhd_reader"]`, the pinned copy, and the export's pin.
  - **AGENTS.md:** the AdvHD paragraph (extraction, export), the data-model bullet beside the Siglus profile one (`Project.parser_config["advhd_reader"]`, one of the six names, written by the extraction job, declared on `ParserConfig`), the status summary (built, field check outstanding, with its list entry), and the test counts. Move nothing to "Done" until the field check has run.
  - **Master plan:** mark the part built, with the field check below.
- [ ] **Step 2: Commit**

```bash
git add AGENTS.md docs/handoff-detail.md docs/known-limits.md docs/superpowers/plans/2026-10-23-master-plan.md docs/superpowers/specs/2026-11-06-advhd-pinned-reader-design.md
git commit -m "docs: AdvHD pinned reader built, field check outstanding"
```

---

## Field check (after Task 6, on the owner's box, real server from `start.bat`)

The box's checkout needs the branch (the owner pulls) and a server restart.

1. `torikoifshirabe`: extract again. The log names `cp932-3` and the scripts read again; translations are kept (`Imported: … kept …`, `0 orphaned`). Build succeeds with `RIO1/scene_A15.ws2` included (it stopped before with "VNTextPatch wrote 101 of 106 entries").
2. `toriko` (虜ノ桜): extract again. The log names `utf16-3`; `T26_s1_03` gains its 2 lines; translations kept; no script is named as one only another reader accepts, or each one named is looked at before going on.
3. `eromanga`: extract again. The line count stays 4,636; Build, Install and Uninstall as before (`Rio1.arc` back to `D77ADB15…`).
4. A project from before this part (any of the three before step 1): Build says "extract again" and builds nothing.
5. Ore no Ue de Agaku needs no project; Task 0's measurement covers it.
6. Backend suite on the Windows box: the known failures only.

If any step orphans a line, stop: the plan rules that a script the game's reader cannot read keeps its pass-1 read, so an orphan is a bug.
