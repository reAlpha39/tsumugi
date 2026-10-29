# X1: Let an agent extract, static first (Cxdec_Tools) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Status:** All four implementation tasks complete; merged locally as `05a92e1` on 2026-10-29. Terra implementers and Sol reviewers, per the owner's session override. Backend 2,042 passed (2 skipped); frontend 1,343 passed. Final whole-branch review clean. Owner field check pending; nothing pushed.

**Goal:** The extract agent unpacks a protected Kirikiri Z game statically with the bundled Cxdec_Tools, guided by exact instructions, and the app counts and cleans up what it left.

**Architecture:** The binary ships in `tools/Cxdec_Tools/`. `write_instructions` gains a Start here section, a Cxdec_Tools row in `KNOWN_TOOLS` and a per-tool usage section. A new pure module `app/extract_checks.py` turns the agent folder and `dump/` into events (script count, possible unnamed scenes, removal of `cxdec-in`/`cxdec-out`); `_run` records them after every run.

**Tech Stack:** Python 3.12 stdlib (`pathlib`, `shutil`, `os`), pytest.

**Spec:** `docs/superpowers/specs/2026-10-29-static-cxdec-extract-design.md`

## Global Constraints

- Binary: `tools/Cxdec_Tools/cxdec-tools.exe`, SHA-256 `EA13857B70B74175DC6CBC6AC03C2C70FC49EF26F0AC58FC5D9D977D014ACF86`, 1,841,152 bytes; built from `https://github.com/1F1E33-float32/Cxdec_Tools` commit `c25804340610` with `rustc 1.97.1 (8bab26f4f 2026-07-14)`, stable MSVC x86_64, `cargo build --release`. License file `tools/Cxdec_Tools/LICENSE-Cxdec_Tools.txt` (MIT).
- Command the agent runs: `"<tool_dir>\Cxdec_Tools\cxdec-tools.exe" recover xp3hnp "<agent_dir>\cxdec-in" "<agent_dir>\cxdec-out"`.
- Leftover folders: exactly `cxdec-in` and `cxdec-out` inside `ctx.dir / "agent-extract"`; never a name from the agent.
- Possible scene: a file with no suffix whose first four bytes are `b"PSB\0"` or `b"mdf\0"`; scan only `cxdec-out`; stop after 50,000 files.
- Do not commit the unrelated `.gitignore` change in the working tree.
- Tests first; every subagent on sonnet (AGENTS.md).

## Review Focus

- A `cxdec-in` that is a symlink (or junction) to the game folder: removal must unlink it and leave the target's files intact (Task 2 test `test_a_linked_leftover_is_unlinked_not_followed`).
- A file in `cxdec-out` that cannot be opened: skipped, the count goes on (Task 2 test `test_an_unreadable_file_is_skipped`).
- A stopped run: the checks still run and the count says the dump was not imported (Task 3 test `test_checks_run_on_a_stopped_run`).
- No `cxdec-out` at all (the agent never used the tool): no scan event, no removal event, only the script count (Task 2 test `test_nothing_left_means_only_the_count`).
- A literal brace in the new instructions text would break `str.format` at run time (Task 4 test renders the template, so a stray brace fails it).

---

### Task 1: Bundle Cxdec_Tools

**Files:**
- Create: `tools/Cxdec_Tools/cxdec-tools.exe`, `tools/Cxdec_Tools/LICENSE-Cxdec_Tools.txt` (copied from the owner's machine)
- Modify: `tools/README.md`
- Test: `backend/tests/test_bundled_tools.py`

**Interfaces:**
- Produces: the file `settings.tool_dir / "Cxdec_Tools" / "cxdec-tools.exe"` that Task 4's instructions name.

- [x] **Step 1: Write the failing test** in `backend/tests/test_bundled_tools.py`:

```python
from pathlib import Path

SHA = "ea13857b70b74175dc6cbc6ac03c2c70fc49ef26f0ac58fc5d9d977d014acf86"


def test_cxdec_tools_is_bundled_with_its_license_and_provenance():
    tool_dir = Path(__file__).resolve().parents[2] / "tools"  # the repo's tools/, not a test fixture's
    assert (tool_dir / "Cxdec_Tools" / "cxdec-tools.exe").is_file()
    assert "MIT License" in (tool_dir / "Cxdec_Tools" / "LICENSE-Cxdec_Tools.txt").read_text(encoding="utf-8")
    readme = (tool_dir / "README.md").read_text(encoding="utf-8")
    assert SHA in readme.lower() and "c25804340610" in readme and "rustc 1.97.1" in readme
```

- [x] **Step 2: Run it:** `cd backend && .venv/bin/python -m pytest tests/test_bundled_tools.py -v`. Expected: FAIL (file missing).

- [x] **Step 3: Copy the files from the owner's machine and check the hash**

```bash
scp 'realpha39@rec39:D:/Code/oss/game-translator/tools/Cxdec_Tools/cxdec-tools.exe' tools/Cxdec_Tools/
scp 'realpha39@rec39:D:/Code/oss/game-translator/tools/Cxdec_Tools/LICENSE-Cxdec_Tools.txt' tools/Cxdec_Tools/
shasum -a 256 tools/Cxdec_Tools/cxdec-tools.exe   # must print ea13857b...acf86
```

If `scp` is not available to the implementer, stop and report; do not build or download the binary another way.

- [x] **Step 4: Add a `## Cxdec_Tools` section to `tools/README.md`** in the style of the existing ones: source URL, commit `c25804340610`, MIT license file, "our build, not a release asset (the project publishes none)", the build command and `rustc 1.97.1 (8bab26f4f 2026-07-14)`, stable MSVC x86_64, and the SHA-256 line in the same `shasum -a 256` block format. One sentence: it unpacks Wamsoft Hxv4 archives statically, the key taken from the game exe; tested on D.C.5 FL.

- [x] **Step 5: Run the test.** Expected: PASS.

- [x] **Step 6: Commit** `tools/Cxdec_Tools/`, `tools/README.md`, the test: `chore: bundle Cxdec_Tools for static Hxv4 extraction`.

---

### Task 2: After-run checks module

**Files:**
- Create: `backend/app/extract_checks.py`
- Modify: `backend/app/dumping.py` (add `count_scripts`)
- Test: `backend/tests/test_extract_checks.py`

**Interfaces:**
- Produces:
  - `dumping.count_scripts(folder: Path) -> int`: `len(_scripts(folder))`, 0 for a missing folder.
  - `extract_checks.LEFTOVERS = ("cxdec-in", "cxdec-out")`, `extract_checks.SCAN_LIMIT = 50_000`
  - `extract_checks.after_run_events(agent_dir: Path, dump: Path, stopped: bool) -> list[tuple[str, str, dict]]`: `(kind, message, data)` in this order: the count, the scan, the removals.

Exact messages (`n`, `name`, `mb`, `path` filled in; `mb` is the folder's total size in MB, rounded):

| When | kind | message | data |
|---|---|---|---|
| always | `info` | `dump\ holds {n} script files` + (`; not imported: the run did not end on its own` if `stopped`) | `{"scripts": n}` |
| `cxdec-out` holds ≥1 possible scene | `guard` | `{n} possible scenes were left without a name in cxdec-out` + (` (stopped counting at {SCAN_LIMIT:,} files)` if capped) | `{"unnamed_scenes": n}` |
| a leftover folder removed | `info` | `The app removed {name} ({mb} MB)` | `{"removed": name}` |
| a leftover is a symlink or junction | `guard` | `{name} was a link; the app unlinked it and did not follow it` | `{"unlinked": name}` |
| a leftover still exists after removal | `guard` | `The app could not remove {name}; delete it by hand: {path}` | `{"left": str(path)}` |

- [x] **Step 1: Write the failing tests** (`tmp_path` with `agent_dir = tmp_path / "agent-extract"`, `dump = tmp_path / "dump"`):

```python
def test_counts_scripts_in_the_dump(tmp_path): ...
    # dump holds a.ks.scn, b.KS, readme.txt -> first event ("info", "dump\\ holds 2 script files", {"scripts": 2})

def test_stopped_run_says_not_imported(tmp_path): ...
    # stopped=True -> message ends "; not imported: the run did not end on its own"

def test_possible_scenes_are_counted_by_header(tmp_path): ...
    # cxdec-out/data.xp3/ has 3 suffix-less files starting PSB\0, mdf\0, OggS and one "x.scn" starting PSB\0
    # -> ("guard", "2 possible scenes were left without a name in cxdec-out", {"unnamed_scenes": 2})

def test_an_unreadable_file_is_skipped(tmp_path, monkeypatch): ...
    # one suffix-less file whose open raises OSError (monkeypatch Path.open or use a directory named like a file)
    # plus one PSB\0 file -> count 1, no exception

def test_scan_stops_at_the_limit(tmp_path, monkeypatch): ...
    # monkeypatch extract_checks.SCAN_LIMIT to 2, three PSB\0 files -> data {"unnamed_scenes": 2} and the message
    # ends " (stopped counting at 2 files)" (the suffix formats SCAN_LIMIT with a thousands separator: 50,000)

def test_leftovers_are_removed_and_nothing_else(tmp_path): ...
    # agent_dir holds cxdec-in/, cxdec-out/, downloads/x.zip, INSTRUCTIONS.md
    # -> cxdec-in and cxdec-out gone, downloads and INSTRUCTIONS.md kept, two "The app removed ..." info events

def test_a_linked_leftover_is_unlinked_not_followed(tmp_path): ...
    # game = tmp_path / "game" with game.exe; agent_dir / "cxdec-in" is a symlink to game
    # -> link gone, game/game.exe still there, a "was a link" guard event

def test_a_failed_removal_leaves_a_warning(tmp_path, monkeypatch): ...
    # monkeypatch shutil.rmtree in extract_checks to do nothing -> "could not remove cxdec-out" guard event

def test_nothing_left_means_only_the_count(tmp_path): ...
    # no cxdec-in/out -> exactly one event, the count
```

Turn each comment into real arrange/act/assert code with these exact values.

- [x] **Step 2: Run:** `cd backend && .venv/bin/python -m pytest tests/test_extract_checks.py -v`. Expected: FAIL (module missing).

- [x] **Step 3: Implement** `count_scripts` in `dumping.py` and `after_run_events` in `extract_checks.py`. The scan uses `Path.rglob("*")` on `agent_dir / "cxdec-out"`, counts files visited up to `SCAN_LIMIT`, reads 4 bytes from each suffix-less file inside `try/except OSError`. Removal: `p.is_symlink() or p.is_junction()` -> `os.rmdir(p)` for a directory link, `p.unlink()` otherwise, never `rmtree`; else `shutil.rmtree(p, ignore_errors=True)`; then `p.exists()` decides the warning. Measure the size before removing. Module docstring says what the module is for, in the style of `extracting.py`.

- [x] **Step 4: Run the tests.** Expected: PASS.

- [x] **Step 5: Commit:** `feat: count and clean up what the extract agent left`.

---

### Task 3: Record the checks after every run

**Files:**
- Modify: `backend/app/extracting.py` (`_run`)
- Test: `backend/tests/test_extracting.py`

**Interfaces:**
- Consumes: `extract_checks.after_run_events(agent_dir, dump, stopped)`, `dumping.dump_dir(ctx)`.

- [x] **Step 1: Write the failing tests** in `test_extracting.py`, using the existing `agy` / `start` fixtures and `act=work` to write files the way the agent would:

```python
def test_checks_run_after_a_run_and_remove_the_leftovers(ctx, settings, sample_game, agy, start, vntextpatch):
    # work(): write a.ks.scn into dump_dir(ctx); create agent-extract/cxdec-out/data.xp3/ with one PSB\0 suffix-less
    # file and agent-extract/cxdec-in/x
    # after run_extract: events include ("info", "dump\\ holds 1 script files"), a guard "1 possible scenes ...",
    # two "The app removed ..." info events; both folders gone; job status "done" (the warning does not change it)

def test_checks_run_on_a_stopped_run(ctx, settings, agy, start, kills, monkeypatch):
    # follow the existing stop test's pattern (test_run_extract_timeout_and_stop); work() leaves cxdec-out
    # -> the count message ends "; not imported: the run did not end on its own", cxdec-out removed
```

- [x] **Step 2: Run:** `cd backend && .venv/bin/python -m pytest tests/test_extracting.py -v -k checks`. Expected: FAIL.

- [x] **Step 3: Implement** in `_run`, right after `_report(...)`: record each `(kind, message, data)` from `after_run_events(ctx.dir / AGENT_DIR, dump_dir(ctx), stopped=outcome is not None)` with `record(db, job_id, STAGE, kind, message, data=data)` in one session and commit. A failure here must not hide the run's outcome: wrap the call so an unexpected exception is logged with `logger.exception` and one `failed` event, then the run continues to the import as before.

- [x] **Step 4: Run the whole extract suite:** `cd backend && .venv/bin/python -m pytest tests/test_extracting.py tests/test_extract_checks.py -v`. Expected: PASS (existing tests unchanged except where they now see the extra `info` count event; update an exact event-list assertion only if one breaks, and say which).

- [x] **Step 5: Commit:** `feat: log the extract checks after every agent run`.

---

### Task 4: Instructions: Start here, the Cxdec_Tools row, how to use each tool

**Files:**
- Modify: `backend/app/extracting.py` (`KNOWN_TOOLS`, `_INSTRUCTIONS`, `write_instructions`)
- Test: `backend/tests/test_extracting.py` (`test_instructions_content`)

**Interfaces:**
- Consumes: Task 1's binary path, `settings.tool_dir / "Cxdec_Tools" / "cxdec-tools.exe"`.

- [x] **Step 1: Extend `test_instructions_content`** with these assertions on the rendered text (paths built the same way the code builds them):

```python
cxdec = settings.tool_dir / "Cxdec_Tools" / "cxdec-tools.exe"
agent_dir = ctx.dir / "agent-extract"
assert "## Start here" in text and text.index("## Start here") < text.index("## Known tools")
assert f'"{cxdec}" recover xp3hnp "{agent_dir / "cxdec-in"}" "{agent_dir / "cxdec-out"}"' in text
assert "restored_files=" in text and "PSB" in text and "mdf" in text
assert "Leave `cxdec-in` and `cxdec-out` in place" in text
assert "dump <input_dir> <output_dir>" in text  # the fallback before any web search
assert "## Bundled tools: how to use" in text
assert "VNTextPatch.exe extractlocal" in text and "KirikiriDescrambler.exe" in text and "Xp3Pack.exe" in text
assert KNOWN_TOOLS.splitlines()[2].startswith("| Cxdec_Tools")  # first data row
```

Keep the existing `runtime_dumps` assertion and the `f"{KNOWN_TOOLS}\n\n{runtime_dumps}\n"` adjacency.

- [x] **Step 2: Run:** `cd backend && .venv/bin/python -m pytest tests/test_extracting.py::test_instructions_content -v`. Expected: FAIL.

- [x] **Step 3: Implement.** Content comes from the spec's "What the agent is told" section (steps 1 to 6, the `recover` failure fallback, the usage entries for `cxdec-tools.exe`, `VNTextPatch\VNTextPatch.exe extractlocal <scn_dir> <json_dir>`, `KirikiriDescrambler.exe <file>`, `Xp3Pack.exe <folder>` (not needed by the agent), `version.dll` (not for the agent)). New `str.format` fields: `{cxdec}`, `{cxdec_in}`, `{cxdec_out}`; double any literal brace. The Cxdec_Tools row in `KNOWN_TOOLS`: `| Cxdec_Tools (bundled) | Static unpack of Wamsoft Hxv4 archives, key from the game exe, real names where it can recover them | MIT. No game run. Tested on D.C.5 FL. Start here. |`. Change the KrkrExtractForCxdecV2 row's note to add "Needs the game running and clicks in its dialogs, so it is out of scope here." Update the comment above `KNOWN_TOOLS` to say the table extends spec 2.6.

- [x] **Step 4: Run the extract tests.** Expected: PASS.

- [x] **Step 5: Commit:** `feat: tell the extract agent to start with the bundled Cxdec_Tools`.

---

### After the tasks

- Full suites: `cd backend && .venv/bin/python -m pytest -q` (expect 2,018 + the new tests, 2 skipped) and, untouched, `cd frontend && npm test`.
- Final whole-branch review (sonnet).
- **Pending:** Field check (owner's machine, on dc5fl): see the spec's "Done when".
