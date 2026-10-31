# X4: Extract with bundled tools Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bundle a GARbro console, and turn the Extract with Cxdec_Tools button into Extract with bundled tools. It tries GARbro, then Cxdec_Tools `recover`, then `dump`, then the other archives that hide their names. It stops at the first attempt whose output passes a script check. The agent instructions are taught the same tools.

**Architecture:** The job stays the X2 job in `cxdec_extract.py` (same route, `method` `cxdec`, work folder `cxdec-work`, Job Object). Its single tool run becomes a list of attempts. Each attempt writes into its own folder under `cxdec-work`. A new `script_check.py` decides pass or fail before anything reaches `dump\`. A new `garbro.py` holds the GARbro listing parse, the name guard and the command batching. Tool following is generalised so GARbro, Cxdec_Tools, VNTextPatch and KirikiriDescrambler all run under the same Stop, timeout and deadline handling.

**Tech Stack:** Python 3.12 (FastAPI, SQLAlchemy, pytest), React/TypeScript (Vitest), GARbro (C#/.NET Framework 4.8, built from source).

**Spec:** `docs/superpowers/specs/2026-10-31-bundled-extract-chain-design.md`. **Branch:** `x4-bundled-extract`, stacked on `x3-api-agent-extract` (X3 changed the agent instructions this plan edits).

## Global Constraints

- **Code ids unchanged:** route `POST /extract/cxdec`, `options.method` `cxdec`, `startCxdecExtract`, work folder `cxdec-work`, the `cxdec-in`/`cxdec-out` entries in `extract_checks`. Route-table tests (`tests/core/test_security.py`, `tests/assistant/test_rights.py`) are not edited.
- **Subprocesses:** every one gets an argument list, never a shell. Every tool call in the job (GARbro, Cxdec_Tools, VNTextPatch, KirikiriDescrambler) runs through `cxdec_process.launched`, so Stop, the per-call timeout and the job deadline kill it with its children.
- **Time:** per-call timeout `CXDEC_TIMEOUT_S = 600` (unchanged). Job deadline `JOB_TIMEOUT_S = 1800`. At the deadline the job ends `failed` with "Extract with bundled tools timed out after 30 minutes", the work folder is removed, and nothing is imported.
- **Writes:** the game folder is never written. GARbro reads `data*.xp3` in place. Nothing reaches `dump\` until the check passes.
- **Copy, verbatim:**
  - Button "Extract with bundled tools".
  - Intro "Tries GARbro, then Cxdec_Tools, without running the game."
  - Final failure "No bundled tool could extract the scripts. Try Let an agent extract or Dump by playing."
  - Panic mapping "Cxdec_Tools does not know this game's encryption (not Hxv4)".
- **GARbro facts:** an archive it cannot open prints `<path>: unknown format` on stderr and exits 0. Its listing lines are `<size> [<offset>] <name>`. Its output is UTF-8.
- **Rules (AGENTS.md):** every subagent runs on sonnet; tests first; `<type>: <description>` commits; no push. `tools/VNTextPatch/names.xml` changes are never committed.

## Review Focus

1. **A wrong scheme that writes plausible files.** GARbro or `dump` exits 0 and writes `.scn` that are not `PSB`/`mdf`, or `.ks` that do not decode. Expected: the attempt fails, nothing reaches `dump\`, and the next attempt runs. Pinned in Task 4 and Task 5.
2. **Stop while VNTextPatch runs inside the check.** Expected: VNTextPatch is killed, the job ends `cancelled`, the work folder is removed and nothing is imported. Pinned in Task 5.
3. **An archive entry named `../x.ks`, `C:\x.ks` or `\\host\x.ks`.** Expected: refused before GARbro extracts anything, and the attempt fails naming it. Pinned in Task 2 and Task 5.
4. **A game GARbro handles, on a nearly full disk.** Expected: GARbro passes and imports. No disk check runs for the Cxdec copies. Pinned in Task 5.
5. **A `dump\` already holding scripts from an earlier run when every attempt fails.** Expected: the old files stay, nothing new is added, and the job ends `done_with_errors` with the final failure line. Pinned in Task 5.

---

### Task 1: Bundle the GARbro console

**Done by the plan author in `eae1b7a`** (16 files, 4.4 MB; the trimmed set was checked on the box: 1,952 entries listed, a `PSB` scene extracted). Start at Task 2. Note the README lists NAudio 1.10.0 as Ms-PL, not MIT.

**Files:**
- Create: `tools/GARbro/` holding the build output (below), `tools/GARbro/LICENSE-GARbro.txt`.
- Modify: `tools/README.md` (GARbro section), `backend/tests/test_bundled_tools.py`.

**Interfaces:**
- Produces: `tools/GARbro/GARbro.Console.exe`, found by `tool_path(settings, "GARbro/GARbro.Console.exe")`.

**Source of the binaries.** The plan author built them on the owner's Windows box, which is reachable as `ssh 192.168.1.2` (cmd.exe; PowerShell 5.1 via `powershell -NoProfile -File`). The build is at `%TEMP%\garbro-spike\bin\Release`, from GARbro commit `b09ee4570ccb1daf6ac56710ee8934dc0b8baeb0`. If that folder is gone, rebuild:
1. `git clone https://github.com/morkt/GARbro.git` and check out that commit.
2. Run `MSBuild GARbro.sln -t:restore -p:RestorePackagesConfig=true`.
3. Create `.nuget\NuGet.targets` holding `<Project xmlns="http://schemas.microsoft.com/developer/msbuild/2003"></Project>`.
4. Build `Console\GARbro.Console.csproj` and `ArcFormats\ArcFormats.csproj`, each with `-p:Configuration=Release -p:TargetFrameworkVersion=v4.8 -p:SolutionDir=<clone>\`. MSBuild is `C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\MSBuild.exe`.

If the machine running this plan has no SSH to that box, stop and ask the owner to copy the folder.

- [x] **Step 1: Write the failing test** in `backend/tests/test_bundled_tools.py`. Use one `GARBRO_SHA` constant per shipped file, as Cxdec does.

```python
def test_garbro_console_is_bundled_with_its_license_and_provenance():
    tool_dir = Path(__file__).resolve().parents[2] / "tools"
    for name in ("GARbro.Console.exe", "GameRes.dll", "ArcFormats.dll", "GameData/Formats.dat"):
        assert (tool_dir / "GARbro" / name).is_file()
    assert "MIT License" in (tool_dir / "GARbro" / "LICENSE-GARbro.txt").read_text(encoding="utf-8")
    readme = (tool_dir / "README.md").read_text(encoding="utf-8")
    assert "b09ee4570ccb1daf6ac56710ee8934dc0b8baeb0" in readme and "TargetFrameworkVersion=v4.8" in readme
    for sha in GARBRO_SHAS.values():
        assert sha in readme.lower()
```

- [x] **Step 2: Run, expect FAIL:** `cd backend && .venv/bin/python -m pytest tests/test_bundled_tools.py -q`
- [x] **Step 3: Copy the build.** Use `scp -r` from the box. Ship `bin\Release` minus `*.pdb`, `*.xml` and the `ja-JP`, `ko-KR`, `ru-RU` and `zh-Hans` folders. Before committing, verify on the box that the trimmed set still runs: copy it to a temp folder there and run `GARbro.Console.exe "E:\OFFICELOVE\[v18187] JK Trouble Main\jktrouble\data.xp3"`. It must list 1,952 lines. If it fails, keep the localisation folders. Take `LICENSE` from the GARbro repo at that commit.
- [x] **Step 4: Write the README section.** Follow the Cxdec_Tools section's form: source and commit, "our build, not a release asset (the release ships no console)", the four build steps above, the toolchain (Visual Studio 2022 MSBuild, .NET Framework 4.8), and `shasum -a 256` of every shipped file. Fill `GARBRO_SHAS` with the same hashes.
- [x] **Step 5: Run, expect PASS**, same command.
- [x] **Step 6: Commit** `chore: bundle the GARbro console`

### Task 2: GARbro listing, name guard and commands

**Files:**
- Create: `backend/app/garbro.py`, `backend/tests/fake_garbro.py`, `backend/tests/test_garbro.py`

**Interfaces:**
- Produces, in `app/garbro.py`:
  - `GARBRO = "GARbro/GARbro.Console.exe"`
  - `COMMAND_LIMIT = 30_000`
  - `UNKNOWN_FORMAT = "unknown format"`
  - `def parse_listing(lines: Iterable[str]) -> list[str]`: entry names from `<size> [<offset>] <name>` lines. Other lines are ignored.
  - `def unsafe_names(names: Iterable[str]) -> list[str]`: names that are absolute, carry a drive (`C:`), are UNC, or have a `..` part. Both `/` and `\` count as separators. Reuse `app.engines.kirikiri.adapter._safe_relative` if it fits; otherwise write the same rule.
  - `def pick_scripts(names: list[str]) -> list[str]`: the names ending in `.scn` (case-insensitive) if any, else those ending in `.ks`.
  - `def list_command(settings: Settings, archive: Path) -> list[str]`
  - `def extract_commands(settings: Settings, archive: Path, names: list[str]) -> list[list[str]]`: `[exe, archive, name, ...]` batches. Each joined command (`subprocess.list2cmdline`) is at most `COMMAND_LIMIT` characters. Names keep their order.
- Produces `tests/fake_garbro.py`, a script driven by `FAKE_GARBRO_PLAN` (a JSON path) like `fake_cxdec.py`. The plan maps an archive file name to either `"unknown"` (print `<path>: unknown format` to stderr, exit 0) or `{"entries": {name: str | list[int]}}`. With only an archive argument, the fake prints one listing line per entry. With entries, it writes each requested entry under the current directory at its path (creating folders) and prints `Extracting <name> ...`. An optional `"sleep"` makes it sleep before exiting.

- [ ] **Step 1: Write the failing tests:**
  - `test_parse_listing_reads_names_with_spaces_and_japanese`: `["   248880 [1DA43BB1] scn/01_pro01.txt.scn", "      414 [000003B6] AppConfig.tjs", "  12 [0000AAAA] scn/恋 1.ks", "Extracting x ..."]` gives `["scn/01_pro01.txt.scn", "AppConfig.tjs", "scn/恋 1.ks"]`.
  - `test_unsafe_names`: `["scn/a.scn", "../a.ks", "scn/../../a.ks", "C:/a.ks", "\\\\host\\s\\a.ks", "/a.ks", "scn\\..\\..\\a.ks"]` gives every name except the first.
  - `test_pick_scripts_prefers_scn`: `["a.ks", "B.SCN", "c.tjs"]` gives `["B.SCN"]`. Then `["a.ks", "c.tjs"]` gives `["a.ks"]`. Then `["c.tjs"]` gives `[]`.
  - `test_extract_commands_split_under_the_limit`: 3,000 names of 40 characters give more than one batch. Each `len(subprocess.list2cmdline(cmd)) <= COMMAND_LIMIT`. Joined in order, the batches give back exactly the names.
  - `test_fake_garbro_lists_extracts_and_says_unknown`: run the fake with `subprocess.run` on each of its three paths (list, extract, unknown) and assert the output and the files.
- [ ] **Step 2: Run, expect FAIL:** `cd backend && .venv/bin/python -m pytest tests/test_garbro.py -q`
- [ ] **Step 3: Implement** the interfaces above.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: GARbro listing, name guard and command batches`

### Task 3: One way to run any tool in the job

**Files:**
- Modify: `backend/app/cxdec_extract.py` (`_run_tool`, `_follow_tool`)
- Test: `backend/tests/test_cxdec_extract.py`

**Interfaces:**
- Produces, in `cxdec_extract.py`:
  - `@dataclass(frozen=True) class ToolRun: outcome: str | None; tail: list[str]; summary: dict | None; lines: list[str]`. `outcome` is one of `None` (finished), `"cancelled"`, `"timed_out"`, `"deadline"` or `"failed"`. `lines` holds every output line, capped at `OUTPUT_LINES_KEPT = 20_000`; the GARbro listing is read from it.
  - `def _run_tool(ctx, job_id, command: list[str], *, label: str, cwd: Path | None = None, deadline: float, fails: Callable[[int, list[str], dict | None], bool] = nonzero_exit) -> ToolRun`. `label` replaces the hard-coded "Cxdec_Tools" in its messages. The call stops at `min(now + CXDEC_TIMEOUT_S, deadline)`, giving `"timed_out"` or `"deadline"` as the case may be. `fails(returncode, tail, summary)` decides `"failed"`. The `restored_files=` summary parse stays and is used only by the Cxdec rule.
  - Failure rules:
    - `cxdec_fails`: today's rule, nonzero exit or `restored == 0`.
    - `garbro_fails`: any tail line containing `UNKNOWN_FORMAT`, whatever the exit code.
    - `nonzero_exit`.
  - `def cxdec_failure_message(tail: list[str]) -> str`: "Cxdec_Tools does not know this game's encryption (not Hxv4)" when any line has `salt pointer pattern not found`. Otherwise "Cxdec_Tools could not extract the archive."
  - `_ToolStillRunning` and the kill/reader logic stay as they are.

- [ ] **Step 1: Write the failing tests** (use the fakes through a monkeypatched command, as the existing `worker` fixture does):
  - `test_run_tool_labels_its_messages`: a timed-out call logs "GARbro timed out after 10 minutes" when `label="GARbro"` (`CXDEC_TIMEOUT_S` patched small).
  - `test_run_tool_stops_at_the_job_deadline`: a deadline of now + 0.2 s on a fake that sleeps 5 s gives `outcome == "deadline"` and kills the process.
  - `test_garbro_unknown_format_fails_with_exit_0`: `fake_garbro` with `"unknown"` and `fails=garbro_fails` gives `"failed"`.
  - `test_run_tool_runs_in_cwd`: `fake_garbro` extracting one entry with `cwd=tmp/x` writes `tmp/x/scn/a.scn`.
  - `test_salt_pointer_panic_reads_as_unknown_encryption`: `cxdec_failure_message(["thread 'main' panicked ... salt pointer pattern not found"])` gives the mapped text. Any other tail gives the old text.
  - Existing tests in `test_cxdec_extract.py` keep passing (update only call signatures).
- [ ] **Step 2: Run, expect FAIL:** `cd backend && .venv/bin/python -m pytest tests/test_cxdec_extract.py -q`
- [ ] **Step 3: Implement.** `cxdec_process.launched(command, cwd=cwd)` already takes `cwd`.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `refactor: one tool runner for every extract tool`

### Task 4: The script check

**Files:**
- Create: `backend/app/script_check.py`, `backend/tests/fake_vntextpatch.py`, `backend/tests/test_script_check.py`

**Interfaces:**
- Consumes: Task 3's `_run_tool` and `ToolRun`. The check takes a `run` callable so tests can drive it: `run(command: list[str], label: str, cwd: Path | None) -> ToolRun`.
- Produces, in `app/script_check.py`:
  - `PSB_MAGICS = (b"PSB\0", b"mdf\0")`
  - `@dataclass(frozen=True) class Check: passed: bool; reason: str; stopped: str | None = None`. `stopped` carries a `ToolRun.outcome` of `cancelled`, `timed_out` or `deadline` when a tool call ended the check early.
  - `def vntextpatch_command(settings: Settings, scn_dir: Path, json_dir: Path) -> list[str]` and `def descrambler_command(settings: Settings, file: Path) -> list[str]`. Tests patch both.
  - `def check_scripts(settings: Settings, files: list[Path], work: Path, run: Callable[..., ToolRun]) -> Check`.

  It returns failed when:
  - `files` is empty: reason "no scripts with a real name".
  - Any name has no extension: same reason.
  - Any `.scn` does not start with one of `PSB_MAGICS`: reason "`N .scn, M start with PSB (wrong scheme?)`".
  - VNTextPatch (on a copy of the `.scn` set in `work/check/scn`, JSON into `work/check/json`) writes no JSON file: reason "VNTextPatch read none of the N .scn".
  - Any `.ks` that, after KirikiriDescrambler when it starts with `b"\xfe\xfe"` (descramble a copy in `work/check/ks`), raises `NotText` from `ks_parser.decode_script`: reason "`<name> is not text`".

  A `.scn` with no JSON is fine as long as one has JSON. The input files are never modified. The `work/check` folder is removed before the function returns.
- Produces `tests/fake_vntextpatch.py`, a script honouring the same `extractlocal` contract as `fakes.fake_vntextpatch` (`FAKE_SCN_MAGIC` then JSON; no JSON for an empty list; exit 1 on a non-PSB file). An optional `FAKE_VNTEXTPATCH_SLEEP` env makes it sleep first.

- [ ] **Step 1: Write the failing tests:**
  - `test_passes_readable_scn_and_ignores_data_only_scn`: two `fake_scn([...])` with entries plus one `fake_scn([])` (like `scenelist.scn`) pass.
  - `test_fails_scn_without_psb_magic`: reason contains "0 start with PSB".
  - `test_fails_when_vntextpatch_reads_none`: all `fake_scn([])` fail.
  - `test_fails_a_name_without_extension`.
  - `test_ks_shift_jis_passes_and_garbage_fails`: `"＊start\n「あ」\n".encode("cp932")` passes. `bytes(range(0, 40))` fails with "is not text".
  - `test_scrambled_ks_is_descrambled_on_a_copy`: a fake descrambler that writes `"＊s\n".encode("cp932")` into its argument passes, and the original file's bytes are unchanged.
  - `test_a_stopped_tool_call_ends_the_check`: when `run` returns `ToolRun(outcome="cancelled", ...)`, the result is `passed is False` with `stopped == "cancelled"`.
  - `test_check_folder_is_removed`.
- [ ] **Step 2: Run, expect FAIL:** `cd backend && .venv/bin/python -m pytest tests/test_script_check.py -q`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: check extracted scripts before they reach dump`

### Task 5: The attempt chain

**Files:**
- Modify: `backend/app/cxdec_extract.py` (`start_cxdec`, `run_cxdec`, `_take_scripts`; new attempt functions). If the file passes about 450 lines, move the attempts to `backend/app/extract_attempts.py`.
- Test: `backend/tests/test_cxdec_extract.py` (new `chain` tests; X2's worker tests updated for the new order)

**Interfaces:**
- Consumes: Tasks 2, 3 and 4.
- Produces:
  - `JOB_TIMEOUT_S = 1800`
  - `SKIP_PREFIXES = ("bgimage", "fgimage", "voice", "bgm", "sound", "se", "image", "evimage", "unencrypted", "patch")`
  - `def other_hidden_archives(settings, game_path) -> list[Path]`: archives whose names are hidden per `adapter._hides_names` (through `describe_archives`' reading or the same index read), not `data*`, and whose lower-case stem does not start with a skip prefix. Smallest first.
  - Each attempt is `def attempt_*(...) -> Attempt`, where `@dataclass(frozen=True) class Attempt: label: str; files: list[Path]; ended: str | None`. `ended` carries `cancelled`, `deadline` or `failed` with its logged reason.
  - The order in `run_cxdec`, which stops at the first attempt that passes `check_scripts`:
    1. `attempt_garbro`: every `data*.xp3` in load order. List it (`garbro_fails`). If `unsafe_names(pick_scripts(names))` is non-empty, fail naming the first. Otherwise extract the picked names in batches with `cwd=cxdec-work/garbro/<archive name>`. Then fail if any link or junction is found under that folder (`extract_checks._is_link`). Files are the combined set, with `.scn` over `.ks` across archives.
    2. **Disk check.** It is the same computation as `start_cxdec`'s, moved here. Too little space logs the X2 message as `failed` and ends the chain.
    3. `attempt_cxdec("recover", data_archives)`: today's copy and run, `fails=cxdec_fails`, files from `_take_scripts`' selection logic without the copy.
    4. `attempt_cxdec("dump", ...)`: same input, only if recover failed. A `dump` that ran logs "Cxdec_Tools dump: the key works; N possible scenes without names" (`scan_unnamed`) or "Cxdec_Tools dump found nothing". It never passes, because its files have no names.
    5. For each archive in `other_hidden_archives`: recover, then dump, as in 3 and 4, with only that archive copied.
  - Log lines:
    - At the start of each attempt: `info` "Trying GARbro on data.xp3, data2.xp3", "Trying Cxdec_Tools recover on data.xp3" and so on.
    - At the end: `info` "GARbro passed: 146 .scn", or `failed` "GARbro: <check reason>".
  - The attempt's folder under `cxdec-work` is removed after a failed attempt and before the next one.
  - **Taking:** after a pass, copy the passing files flat into `dump\` (`.scn` over `.ks`, later archive wins), then import as X2 does. A pass ends the chain whatever the import reports.
  - **All attempts failed:** log `failed` with the verbatim final line and end `done_with_errors`. `dump\` is untouched.
  - **Deadline:** `JOB_TIMEOUT_S` from the job's start, passed as `deadline` to every `_run_tool`. On `"deadline"`, log the verbatim timeout line, remove the work folder, import nothing, and end `failed`.
  - **`start_cxdec`:** drop the disk check. Add `tool_path(settings, GARBRO)` beside the Cxdec one (the existing 424 path).

- [ ] **Step 1: Write the failing tests** (fakes for all three tools, `POLL_S` small):
  - `test_garbro_passes_first_and_cxdec_never_runs`: the fake GARbro has `scn/a.scn` and `scn/b.scn`. Assert 2 `.scn` in `dump\`, the import ran, no `cxdec-work/in` was made, and the log holds "Trying GARbro on data.xp3" then "GARbro passed: 2 .scn".
  - `test_garbro_unknown_then_cxdec_recover_passes`: the X2 path still works after GARbro says unknown, with X2's existing counts and messages.
  - `test_garbro_garbage_fails_the_check_and_nothing_reaches_dump`: GARbro writes non-PSB `.scn` and Cxdec recover passes. `dump\` holds only the Cxdec files.
  - `test_unsafe_entry_fails_garbro_before_extracting`: the listing holds `../evil.ks`. No file is written outside the work folder, the log names `../evil.ks`, and the chain goes on.
  - `test_recover_fails_then_dump_runs_and_reports`: recover exits 1 and dump writes 3 unnamed PSB files. The log holds "3 possible scenes"; the job ends `done_with_errors` with the final line.
  - `test_other_hidden_archives_tried_smallest_first_and_skips_media`: `data.xp3` gives nothing; `scr.xp3` (small, hidden), `big.xp3` (hidden), `voice.xp3` (hidden) and `patch.xp3` exist. The order is `scr`, `big`, and `voice`/`patch` never appear.
  - `test_every_attempt_failing_keeps_old_dump`: `dump\` holds `old.scn` before the run. After an all-fail run it still holds exactly that, and the job ends `done_with_errors`.
  - `test_no_disk_check_when_garbro_passes`: `shutil.disk_usage` reports 1 MB free; GARbro passes and the job imports.
  - `test_disk_check_before_cxdec`: same 1 MB, GARbro unknown. The job logs the space message and no copy is made.
  - `test_stop_during_the_vntextpatch_check`: Stop while `fake_vntextpatch` sleeps. The job ends `cancelled`, `cxdec-work` is gone and nothing is imported.
  - `test_job_deadline_fails_without_import`: `JOB_TIMEOUT_S` 0.3 and a fake GARbro that sleeps. The job ends `failed` with the verbatim line and the work folder is gone.
  - `test_start_needs_garbro`: without `tools/GARbro/GARbro.Console.exe` the start gets the same status the missing Cxdec gets.
- [ ] **Step 2: Run, expect FAIL:** `cd backend && .venv/bin/python -m pytest tests/test_cxdec_extract.py -q`
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the backend suite, expect PASS:** `cd backend && .venv/bin/python -m pytest -q`
- [ ] **Step 5: Commit** `feat: Extract with bundled tools tries each tool in turn`

### Task 6: Panel text

**Files:**
- Modify: `frontend/src/components/projects/GetScriptsPanel.tsx` (the `method="cxdec"` `ExtractJob` props and the three `Could not ... Cxdec_Tools` texts)
- Test: `frontend/src/components/projects/GetScriptsPanel.test.tsx`

- [ ] **Step 1: Update the failing tests.** The button reads "Extract with bundled tools" and the intro reads "Tries GARbro, then Cxdec_Tools, without running the game." The working text is "The bundled tools are working. Stop ends it without importing anything." The failure text is "No bundled tool could extract the raw scripts." The error fallbacks read "Could not start the bundled tools.", "Could not follow the bundled tools." and "Could not stop the bundled tools."
- [ ] **Step 2: Run, expect FAIL:** `cd frontend && npx vitest run src/components/projects/GetScriptsPanel.test.tsx`
- [ ] **Step 3: Implement** (text only; ids and `startCxdecExtract` unchanged).
- [ ] **Step 4: Run** `cd frontend && npm test && npm run build && npm run lint && npm run e2e`. Expect all to pass, with lint showing only its three existing warnings.
- [ ] **Step 5: Commit** `feat: Extract with bundled tools on the panel`

### Task 7: Agent instructions

**Files:**
- Modify: `backend/app/extracting.py` (`KNOWN_TOOLS`, `_INSTRUCTIONS`, `API_TOOLS`, `write_instructions`)
- Test: `backend/tests/test_extracting.py`

**Interfaces:**
- `write_instructions` fills a new `{garbro}` placeholder with `settings.tool_dir / "GARbro" / "GARbro.Console.exe"`, in both the agy and the API text.

The text, as the spec's "Agent instructions" section states it:
- **`KNOWN_TOOLS`:** the GARbro row is replaced by "GARbro console (bundled) | Static unpack for the many schemes GARbro knows by game, picked from the exe in the game folder; reads the archive in place | MIT. Tested on JK Trouble (old CxEncryption). Cannot recover `Hxv4` names." It sits second, after Cxdec_Tools.
- **"Start here" opens with:**
  1. For an archive whose names are visible, try GARbro first. Make a folder under the working folder, and run `"{garbro}" "<archive>"` to list it. Then, from that folder, run `"{garbro}" "<archive>" <entry> ...` with the script entries. GARbro writes into the current folder, so never run it from the game folder. `<archive>: unknown format` means GARbro does not know this game.
  2. For an archive marked "names hidden", run Cxdec_Tools (the existing steps follow, unchanged).
  3. Whichever tool extracted the files, check them before copying to {dump}: a `.scn` starts with `PSB` or `mdf` and `VNTextPatch.exe extractlocal` reads it; a `.ks` reads as text, after KirikiriDescrambler on a copy if it starts with `FE FE`. If the check fails, record it in {notes} and try the next tool.
- Plus the line: "The owner may have tried Extract with bundled tools already; if GARbro and Cxdec_Tools fail here too, go to the known-tools table and the web."
- **"Bundled tools: how to use"** gains the GARbro usage: list, extract entries, `-x` extracts everything (avoid it: it writes every image), output in the current folder.
- **`API_TOOLS`** gains "run(program={garbro}, args=[archive, entry, ...], cwd=<a folder under the working folder>) to run GARbro."

- [ ] **Step 1: Write the failing tests:**
  - `test_instructions_name_the_bundled_garbro_in_both_texts`: for `api=False` and `api=True`, the text holds the `GARbro.Console.exe` path under the tools folder, "unknown format", and "Extract with bundled tools".
  - `test_instructions_order_garbro_before_cxdec_and_check_before_dump`: in the text, the index of "try GARbro first" is below the index of `recover xp3hnp`, and the check paragraph holds `PSB` and `FE FE`.
  - `test_known_tools_lists_garbro_as_bundled`: "GARbro console (bundled)" is in the text, and "Probably can't recover" is not.
- [ ] **Step 2: Run, expect FAIL:** `cd backend && .venv/bin/python -m pytest tests/test_extracting.py -q`
- [ ] **Step 3: Implement.** Keep the lines under the existing width style. The agy command line is unaffected (the prompt is a file).
- [ ] **Step 4: Run, expect PASS.** Also run `tests/extract_agent` (the API agent's `run` of a bundled tool must need no approval for `GARbro.Console.exe`; add `test_bundled_garbro_runs_without_a_card` there if no existing test covers a tool in a subfolder of the tools dir).
- [ ] **Step 5: Commit** `feat: teach the extract agents the bundled GARbro`

### Task 8: Hand-off docs

**Files:**
- Modify: `AGENTS.md` (X4 entry: built, field check outstanding; the button's new name; the bundled tools list in "What this is"), `docs/superpowers/plans/2026-10-23-master-plan.md` (X4 row).

- [ ] **Step 1: Update both.** Cover:
  - the chain order and the check;
  - the GARbro facts (exit 0 on unknown format; scheme from the archive's folder);
  - the unchanged code ids;
  - the field check still to do (spec "Field check");
  - the final test counts.
- [ ] **Step 2: Commit** `docs: X4 in the hand-off`
