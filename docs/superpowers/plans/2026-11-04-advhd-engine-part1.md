# AdvHD engine, part 1: container, detection, extraction and import

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An AdvHD game detects as its own engine, its `*.arc` archives are read by an Extract with bundled tools job that leaves `<name>.ws2` + `<name>.ws2.json` pairs in `dump/`, and the import turns those pairs into `Line` rows — so a 1.9.x or 2.1.x game becomes a project with lines, ready to translate.

**Architecture:** A new `app/engines/advhd/` package holds a pure container reader/writer (`arc.py`, which also unpacks the scripts: no GARbro call is made), the extraction (`extract.py`, one VNTextPatch call per script behind a `run(command, cwd)` callback) and the adapter (`adapter.py`, detection and import; export/build/install are part 2). `app/advhd_extract.py` is the job, the shape of `app/yuris_extract.py`. The bundled VNTextPatch is rebuilt from the `tsumugi/advhd-wide-strings` branch so 2.1.x scripts read at all.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; the bundled VNTextPatch (tests use a fake; GARbro appears only in Task 1's manual checks on Windows); React/TypeScript, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-04-advhd-engine-design.md`. Read it with this plan: it holds every measurement these decisions rest on. Part 2 (export, build, install, the two odd scripts, the patch screen) is a separate plan.

## Global Constraints

- `AdvhdAdapter`: `engine_name()` `"advhd"`, `writes_cp932()` True, `plain_text()` True (a `.ws2` break is a real CR LF, as in BGI and Artemis), `nothing_to_extract()` `NOTHING_TO_EXTRACT`, `is_sidecar(rel)` True for `.ws2` (case-insensitive), `patch_filename()` `""`. `plain_text` and `nothing_to_extract` must be declared on the class itself (`tests/test_patching.py::test_every_adapter_declares_plain_text_and_nothing_to_extract`). Registered in `ADAPTERS` **last, after `SiglusAdapter`** (a folder holding a `.xp3`, a BURIKO archive, a `.ypf`, an Artemis `.pfs` or a `SiglusEngine.exe` + `Scene.pck` keeps its earlier engine; AdvHD's `.exe` + `.arc` check is the loosest, so it goes last). `wraps_text()` is inherited (True): the export wraps at the project's `chars_per_line`, as the spec says.
- **Part-2 refusals use the exception each route reads.** The build route answers a `ValueError` with `409 nothing_to_export` (`api/patch.py`), which would hide the real cause, so `export_scripts` and `build_patch` raise `RuntimeError(PART_TWO)` (424 with the message). The install and uninstall routes answer a `ValueError` with 422 and would turn a `RuntimeError` into a 500, so `install_patch` and `uninstall_patch` raise `ValueError(PART_TWO)`. This is what Siglus part 1 settled (`siglus/adapter.py` at `d9e139f`).
- Detection: an `.exe` in the folder root **and** an `*.arc` at the root or one level down whose header parses as this container: a non-zero count, an index of at least 12 bytes per entry that ends within the file, and a first entry name that ends in `NUL NUL` inside the index. `is_arc` reads at most 536 bytes, so a 500 MB media archive is never read whole. Finding the *script* archives reads only each archive's index (`list_names`), never its payloads.
- **Appending, not retyping.** `ADAPTERS`, `SCRIPT_SUFFIXES` and the sidecar tuple in `dumping.py`, `extractsByJob`, and the adapter list in `test_patching.py` all already hold Artemis and Siglus on `main` (`SCRIPT_SUFFIXES` ends in `.ss`; the line-148 sidecar tuple has no `.ss`). Every edit to them appends `advhd` / `.ws2` to what is there; never copy the old list out of this plan.
- The container is `[uint32 count][uint32 index_size]`, then per entry `[uint32 size][uint32 offset][UTF-16LE name][NUL NUL]`, payloads from `8 + index_size`. `.ws2` and `.json` payloads are byte-rotated (`b >> 2 | b << 6` to read, `b << 2 | b >> 6` to write); everything else is stored raw. **A rebuild of an unmodified archive is byte-identical** (measured on `Scn.arc` 151 entries and `Rio.arc` 97).
- `extractlocal` is called **once per script, never batched**: a batch is all-or-nothing (measured: 151 scripts batched gave 81 files and 1,236 messages; per script gave 149 files and 15,770).
- Only `.ws2` entries are read. `.json`, `.lua`, `.dat` and media entries are never extracted. The game's `.arc` files are never written in this part.
- **dump/ layout.** Each script lands at `dump/<archive stem>/<entry name>` with its JSON beside it (`dump/Rio1/01_00.ws2`, `dump/Rio1/01_00.ws2.json`), plus `dump/archives.json`. So a script's `relative_path` names its archive (part 2 repacks per archive), and the same entry name in two archives never collides: both copies are kept and the second is logged. Whether a later archive overrides an earlier one in game is a field-check question, not something this part guesses. Two script archives with the same stem (`Rio.arc` and `data/Rio.arc`) would share a folder, so they fail the run naming both.
- **Speaker macros.** An entry whose `name` starts with `<@` (`<@FIRNAME>`, the game's own "the player's name" substitution) imports as a `dialogue` line with `speaker_raw` None, so the pipeline's auto speaker naming (`speakers.name_speakers`) never invents a character for it. The sidecar keeps the macro and `source_hash` is over the raw entry, so part 2's export writes it back untouched.
- Every subprocess is an argument list, never a shell; the job's calls go through `bgi_extract.job_runner` so Stop kills them.
- Owner's rules: tests first (RED, GREEN), each new rule or branch gets a passing and a failing test; immutable updates; small files; commit messages `<type>: <description>`; `git add` explicit paths, never `git add .` or `git commit -a`; never commit `tools/VNTextPatch/names.xml`.
- Kirikiri, BGI, Yu-ris, Artemis and Siglus behaviour must not change: their existing tests pass unchanged after every task. The deliberate edits to shared tests are Task 5's: the adapter pin list in `test_patching.py` gains `AdvhdAdapter`, and `tests/engines/siglus/test_plumbing.py::test_registered_last` stops asserting that Siglus is last (it now asserts that Siglus comes right after Artemis). Task 7 also edits `projectList.test.ts`.
- **dump/ is published by swapping, not merging.** The job builds the tree in `dump.new` and swaps it in (`siglus_extract._publish`), so a re-extraction leaves no folder of an archive that is gone and no pair of a script that is now unreadable. Merging with `yuris_extract._copy_tree` would leave both behind, and the import reads every `.ws2` under `dump/`.
- Test fixtures are invented text, never lines copied from a real game.

## Review Focus

1. **The container read against a hostile archive.** A count or index size that overruns the file, an entry whose `offset + size` passes the end, a truncated UTF-16 name, a name with no terminator, a duplicate name, an empty archive. Expected: `ArcFormatError` naming the reason, never an `IndexError`, a huge allocation or a silent empty read. (Task 2)
2. **Detection that must not misfire.** A folder with `.xp3` + `AdvHD.exe`, a folder with a `.ypf` + an `.arc`, an `.arc` that is a media archive only, an `AdvHD.exe` with no archive, an archive whose header is 8 bytes of a 4-byte file, a header whose first name never ends. Expected: the earlier engine wins, or no engine at all; `advhd` only when both facts hold. Finding the script archives never reads a payload. (Tasks 2, 3, 5)
3. **Extraction that loses or invents scripts.** A script VNTextPatch cannot read (2.1.x before the rebuild, the odd preamble), a script that parses with no text, two archives holding the same script name, two archives with the same stem, an entry name with a backslash or `..`, an archive whose index does not parse. Expected: unreadable names reported and never written; a silent script yields a `[]` sidecar; the same name in two archives is kept twice, under each archive's folder, with a log line; the same stem fails the run; unsafe names refused; a failed archive logged, not fatal. (Tasks 3, 4)
4. **Stop and failure in the job.** Stop mid-VNTextPatch (there is no GARbro call: our reader unpacks the archive in-process); a failure after some pairs are staged. Expected: the tool dies, `dump/` and `extracted_dir` are unchanged, and no partial tree is published. (Tasks 4, 6)
5. **Import against a broken folder.** A pair whose JSON is missing, not JSON, not a list, or an entry with no `message`; every pair broken; a `.ws2` with no JSON beside it; a `.ws2` at the dump root, outside any archive folder. Expected: the bad ones named in `unreadable`; all of them failing is an import failure, not an empty success. (Task 5)
6. **A macro speaker.** `<@FIRNAME>` as an entry's `name`: a dialogue line with no speaker, its `source_hash` still over the macro, the sidecar unchanged. (Task 5)

---

## File Structure

- `backend/app/engines/advhd/__init__.py` — empty, marks the package.
- `backend/app/engines/advhd/arc.py` — the container: `is_arc`, `list_names`, `read_arc`, `write_arc`, `ArcFormatError`, `encrypt`, `decrypt`, `is_script_file`.
- `backend/app/engines/advhd/adapter.py` — `AdvhdAdapter` (detection, import; export/build/install raise `PART_TWO`), `advhd_archives`, `NOTHING_TO_EXTRACT`, the `.ws2`/JSON helpers.
- `backend/app/engines/advhd/markup.py` — `to_plain`, `from_plain`, `UnknownMarkup`: ruby and `%` codes (Task 4b).
- `backend/app/engines/advhd/extract.py` — `extract_scripts(settings, game_path, work, log, run) -> Extracted`: our reader unpacks each script archive, then one `extractlocal` per script.
- `backend/app/advhd_extract.py` — `start_advhd_extract`, `run_advhd_extract`: the job, the shape of `yuris_extract.py`.
- `backend/tests/engines/advhd/` — `conftest.py`, `helpers.py`, `test_arc.py`, `test_detect.py`, `test_extract.py`, `test_import.py`, `test_extract_job.py`.
- `backend/tests/fixtures/advhd/` — invented `.ws2` fixtures and their `.json`, built by a helper rather than copied from a game.
- `tools/VNTextPatch/VNTextPatch.Shared.dll` — rebuilt from the fork branch (Task 1).
- `backend/tests/test_patching.py` — the adapter pin list gains `AdvhdAdapter` (Task 5).
- `backend/tests/engines/siglus/test_plumbing.py` — `test_registered_last` no longer pins Siglus as the last adapter (Task 5).
- `backend/tests/api/test_patch_api.py` — the build route says part 2 for an AdvHD project (Task 5).

---

### Task 1: Rebuild the bundled VNTextPatch from the fork

The tool change is already committed (`7718cb4`, branch `tsumugi/advhd-wide-strings` in `D:\Code\oss\VNTranslationTools`). This task gets that build into the repo and records it, so every later task runs against a tool that can read 2.1.x.

**Files:**
- Modify: `tools/VNTextPatch/VNTextPatch.Shared.dll` (replaced by a build)
- Modify: `tools/README.md` (the "Our change" section gains a second entry; the recorded hash moves to it)

No test pins this DLL's hash (`test_bundled_tools.py` pins GARbro and xp3-brute only); the README is the record.

**Interfaces:**
- Produces: a bundled `VNTextPatch.Shared.dll` whose `Scripts/AdvHd/` reads and writes both cp932 (1.9.x) and UTF-16LE (2.1.x) script strings. Every later task uses it through `scn.VNTEXTPATCH`; none of them knows about the encoding.

- [ ] **Step 1: Build the tool from the fork**

```bash
cd /d/Code/oss/VNTranslationTools
git checkout tsumugi/advhd-wide-strings
# MSBuild mangles its own switches under bash, so drive it from cmd
cat > build_bundled.bat <<'EOF'
@echo off
cd /d D:\Code\oss\VNTranslationTools
"C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\MSBuild.exe" VNTextPatch\VNTextPatch.csproj /p:Configuration=Release /p:Platform=AnyCPU /p:OutputPath=..\Build\bundled\ /v:minimal /nologo
EOF
cmd //c build_bundled.bat
ls Build/bundled/VNTextPatch.Shared.dll
```

Expected: the build succeeds and prints `VNTextPatch.Shared -> …\Build\bundled\VNTextPatch.Shared.dll`.

- [ ] **Step 2: Copy it into the repo and clean the fork**

```bash
cp /d/Code/oss/VNTranslationTools/Build/bundled/VNTextPatch.Shared.dll /d/Code/oss/game-translator/tools/VNTextPatch/VNTextPatch.Shared.dll
cd /d/Code/oss/VNTranslationTools && rm -f build_bundled.bat && rm -rf Build VNTextPatch/obj VNTextPatch.Shared/obj && git status --short
```

Expected: `git status` in the fork shows a clean tree.

- [ ] **Step 3: Prove both generations read with the bundled copy**

Uses only the bundled tools, so it runs on any Windows checkout. GARbro unpacks the archive, then the rebuilt
VNTextPatch reads two scripts — one from each engine generation.

```bash
cd /d/Code/oss/game-translator
cat > check_tool.bat <<'EOF'
@echo off
set G1=E:\OFFICELOVE\[v53124] Ero Manga Onee-chan!! ~Damedame na Ane to no Amaama Cosplay Ecchi na Hibi~\eromanga
set G2=E:\OFFICELOVE\虜ノ桜 美しく咲き、淫らに散らされる処女たち ifエロパッチ対応版
set T=%TEMP%\advhd-check
if exist "%T%" rmdir /S /Q "%T%"
mkdir "%T%\a" "%T%\b" "%T%\ja" "%T%\jb"
pushd "%T%\a" && "D:\Code\oss\game-translator\tools\GARbro\GARbro.Console.exe" -x "%G1%\Rio1.arc" 01_00.ws2 >nul & popd
pushd "%T%\b" && "D:\Code\oss\game-translator\tools\GARbro\GARbro.Console.exe" -x "%G2%\Scn.arc" T26_m01.ws2 >nul & popd
"D:\Code\oss\game-translator\tools\VNTextPatch\VNTextPatch.exe" extractlocal "%T%\a" "%T%\ja"
"D:\Code\oss\game-translator\tools\VNTextPatch\VNTextPatch.exe" extractlocal "%T%\b" "%T%\jb"
EOF
cmd //c check_tool.bat && rm -f check_tool.bat
```

Expected: two `Total lines:` lines, `74` for the 1.9.x script and `142` for the 2.1.x one. A `Failed to read file`
on the second means the old DLL is still in place — rebuild and copy again.

- [ ] **Step 4: Measure what the messages hold (gates Task 5)**

Task 5 imports a message's text as it is, and the pipeline masks every source with the Kirikiri parser. So a `[` would
be read as a tag, and a `<…>` or `%…` control code would reach the model as text. Nobody has looked; this step does,
on every script of one game of each generation. It goes through Python with argument lists, because a Japanese path
breaks through cmd.

```bash
cd /d/Code/oss/game-translator && backend/.venv/Scripts/python.exe - <<'EOF'
import json, subprocess, tempfile
from collections import Counter
from pathlib import Path
TOOLS = Path(r"D:\Code\oss\game-translator\tools")
GAMES = {
    "eromanga": Path(r"E:\OFFICELOVE\[v53124] Ero Manga Onee-chan!! ~Damedame na Ane to no Amaama Cosplay Ecchi na Hibi~\eromanga\Rio1.arc"),
    "sakura": Path(r"E:\OFFICELOVE\虜ノ桜 美しく咲き、淫らに散らされる処女たち ifエロパッチ対応版\Scn.arc"),
}
for label, arc in GAMES.items():
    with tempfile.TemporaryDirectory() as tmp:
        scripts, out = Path(tmp, "s"), Path(tmp, "j")
        scripts.mkdir(); out.mkdir()
        subprocess.run([str(TOOLS / "GARbro/GARbro.Console.exe"), "-x", str(arc)], cwd=scripts, capture_output=True, check=True)
        for p in sorted(scripts.glob("*.ws2")):  # one call per script: a batch is all-or-nothing
            one = Path(tmp, "one", p.stem); one.mkdir(parents=True); p.rename(one / p.name)
            subprocess.run([str(TOOLS / "VNTextPatch/VNTextPatch.exe"), "extractlocal", str(one), str(out)], capture_output=True)
        entries = [e for f in out.glob("*.json") for e in json.loads(f.read_text(encoding="utf-8-sig"))]
        messages = [e["message"] for e in entries]
        names = Counter(e["name"] for e in entries if e.get("name"))
        print(f"{label}: {len(list(out.glob('*.json')))} scripts, {len(messages)} messages")
        for mark in ("[", "<", "%", "\\", "{"):
            hits = [m for m in messages if mark in m]
            print(f"  message holds {mark!r}: {len(hits)}", [h[:40] for h in hits[:3]])
        print("  macro names:", {n: c for n, c in names.items() if n.startswith("<@")})
        print("  other names with < % or [:", [n for n in names if not n.startswith("<@") and any(c in n for c in "<%[")])
EOF
```

Expected: eromanga 26 scripts and 4,636 messages, sakura 149 and 15,770 (the spec's numbers). **If any message holds
`[`, `<` or `%`, or a name other than a `<@…>` macro holds markup, stop and report the counts and examples to the
controller before Task 5**: Task 5 then gains a masking step the way `bgi/markup.py` masks BGI's ruby and cue (a
`to_plain` on import, its tokens kept for part 2's export), and the plan is amended first. Zero hits means Task 5 runs as
written. Record the result in the commit message of Step 6.

- [ ] **Step 5: Record the new hash and the change**

Run: `shasum -a 256 tools/VNTextPatch/VNTextPatch.Shared.dll`

Add to `tools/README.md`, in the "Our change" section, a second subsection beside the BGI opcodes one:

```markdown
### Our change: AdvHD 2.x UTF-16LE strings (2026-11-04)

Fork branch `tsumugi/advhd-wide-strings`, commit `7718cb4`, on top of `tsumugi/bgi-opcodes`. The only difference is
`Scripts/AdvHd/`: AdvHD 2.1.x stores script strings as UTF-16LE where 1.9.x uses cp932, and the opcode table is
identical. The encoding is a flag on the disassembler, tried cp932 first and UTF-16LE only if no disassembler read
the script. The UTF-16 read, skip and write primitives already existed in `IoExtensions` / `BinaryPatcher`.

Measured on the owner's games: 虜ノ桜 `Scn.arc` reads 149 of 151 scripts (15,770 messages, was 0), every message
round-trips through `insertlocal`, and 1.9.x eromanga / toriko / oreno are unchanged (4,636 / 3,577 / 17,753).

SHA-256:

```
<hash>  tools/VNTextPatch/VNTextPatch.Shared.dll
```
```

The BGI section's own `SHA-256` block names the DLL this build replaces: change its line to
`superseded by the AdvHD build below (the BGI opcodes are in it: the branch sits on tsumugi/bgi-opcodes)`, so the
README records one current hash, not two.

Run: `cd backend && .venv/bin/python -m pytest tests/test_bundled_tools.py -v`
Expected: PASS (unchanged: it reads the README for GARbro and xp3-brute only).

- [ ] **Step 6: Commit**

```bash
git add tools/VNTextPatch/VNTextPatch.Shared.dll tools/README.md
git commit -m "chore: rebuild the bundled VNTextPatch for AdvHD 2.x UTF-16LE scripts" -m "<Step 4's counts: messages holding [ < % \\ {, and the macro names>"
```

---

### Task 2: The ARC container

**Files:**
- Create: `backend/app/engines/advhd/__init__.py` (empty)
- Create: `backend/app/engines/advhd/arc.py`
- Test: `backend/tests/engines/advhd/__init__.py` (empty), `backend/tests/engines/advhd/test_arc.py`

**Interfaces:**
- Produces:
  - `class ArcFormatError(Exception)` — the file is not a readable ARC archive.
  - `@dataclass(frozen=True) class ArcEntry: name: str; data: bytes` — `name` is the entry name as stored; `data` is the **decoded** payload (rotation undone for `.ws2`/`.json`).
  - `is_arc(path: Path) -> bool` — reads at most 536 bytes; True when the count is non-zero, the index holds at least 12 bytes per entry and ends within the file, and the first entry's name ends in `NUL NUL` inside the index.
  - `list_names(path: Path) -> list[str]` — entry names in archive order, reading only the header and the index; the same checks as `read_arc`.
  - `read_arc(path: Path) -> list[ArcEntry]` — every entry in archive order. A name that repeats (case-insensitive) is an `ArcFormatError`.
  - `write_arc(target: Path, entries: Sequence[ArcEntry]) -> None` — header, index, payloads; re-encrypts `.ws2`/`.json`.
  - `encrypt(data: bytes) -> bytes`, `decrypt(data: bytes) -> bytes` — the byte-rotate, through a 256-byte `bytes.translate` table.
  - `is_script_file(name: str) -> bool` — True for `.ws2` and `.json`.

- [ ] **Step 1: Write the failing tests**

`backend/tests/engines/advhd/test_arc.py`:

```python
"""The AdvHD ARC container: header, UTF-16LE index, byte-rotated script payloads."""

import struct
from pathlib import Path

import pytest

from app.engines.advhd.arc import (
    ArcEntry, ArcFormatError, decrypt, encrypt, is_arc, is_script_file, list_names, read_arc, write_arc,
)


def build(entries, count=None, index_size=None):
    """An archive from (name, raw bytes) pairs, encrypting scripts as the engine does."""
    idx, body, off = b"", b"", 0
    for name, data in entries:
        stored = encrypt(data) if is_script_file(name) else data
        idx += struct.pack("<II", len(stored), off) + name.encode("utf-16-le") + b"\x00\x00"
        body += stored
        off += len(stored)
    return struct.pack("<II", len(entries) if count is None else count,
                       len(idx) if index_size is None else index_size) + idx + body


def test_a_script_entry_is_decrypted_and_a_media_entry_is_not(tmp_path):
    script, media = b"\x00\x01script bytes", b"PNGDATA"
    path = tmp_path / "Rio.arc"
    path.write_bytes(build([("a.ws2", script), ("pic.png", media)]))
    assert is_arc(path) is True
    assert read_arc(path) == [ArcEntry("a.ws2", script), ArcEntry("pic.png", media)]


def test_an_unmodified_archive_rebuilds_byte_for_byte(tmp_path):
    """The build repacks an archive it only partly translated, so the untouched entries must survive exactly."""
    entries = [("a.ws2", b"\x16\x00\x00\x64"), ("b.ws2", b"x" * 300), ("c.png", b"\x89PNG")]
    original = build(entries)
    path = tmp_path / "Scn.arc"
    path.write_bytes(original)
    target = tmp_path / "out.arc"
    write_arc(target, read_arc(path))
    assert target.read_bytes() == original


def test_a_header_that_overruns_the_file_is_refused(tmp_path):
    path = tmp_path / "bad.arc"
    path.write_bytes(struct.pack("<II", 2, 10_000) + b"\x00" * 4)
    with pytest.raises(ArcFormatError, match="index size"):
        read_arc(path)


def test_an_entry_past_the_end_of_the_file_is_refused(tmp_path):
    idx = struct.pack("<II", 9_999, 0) + "a.ws2".encode("utf-16-le") + b"\x00\x00"
    path = tmp_path / "bad.arc"
    path.write_bytes(struct.pack("<II", 1, len(idx)) + idx + b"short")
    with pytest.raises(ArcFormatError, match="past the end"):
        read_arc(path)


def test_a_name_with_no_terminator_is_refused(tmp_path):
    idx = struct.pack("<II", 1, 0) + "a.ws2".encode("utf-16-le")  # no NUL NUL
    path = tmp_path / "bad.arc"
    path.write_bytes(struct.pack("<II", 1, len(idx)) + idx)
    with pytest.raises(ArcFormatError, match="name"):
        read_arc(path)


def test_a_file_too_small_for_a_header_is_refused(tmp_path):
    path = tmp_path / "tiny.arc"
    path.write_bytes(b"\x01\x02")
    assert is_arc(path) is False
    with pytest.raises(ArcFormatError):
        read_arc(path)


def test_an_empty_archive_reads_as_no_entries(tmp_path):
    path = tmp_path / "empty.arc"
    path.write_bytes(struct.pack("<II", 0, 0))
    assert read_arc(path) == []


def test_is_arc_is_false_for_a_png_and_for_a_missing_file(tmp_path):
    png = tmp_path / "x.arc"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16)
    assert is_arc(png) is False
    assert is_arc(tmp_path / "nope.arc") is False


def test_the_rotation_is_its_own_inverse():
    data = bytes(range(256))
    assert decrypt(encrypt(data)) == data
    assert encrypt(b"\x62") == b"\x89"  # 'b' -> 0x89, the rotate left by two


def test_a_header_whose_first_name_never_ends_is_not_an_arc(tmp_path):
    """A file that only happens to end in .arc: the header numbers fit, but no name ends inside the index."""
    path = tmp_path / "x.arc"
    path.write_bytes(struct.pack("<IIII", 1, 12, 0, 0) + b"A\x00A\x00" + b"\x00" * 16)
    assert is_arc(path) is False


def test_a_duplicate_name_is_refused(tmp_path):
    path = tmp_path / "dup.arc"
    path.write_bytes(build([("a.ws2", b"1"), ("A.WS2", b"2")]))
    with pytest.raises(ArcFormatError, match="twice"):
        read_arc(path)


def test_list_names_reads_only_the_index(tmp_path, monkeypatch):
    path = tmp_path / "Chip0.arc"
    path.write_bytes(build([("a.png", b"x" * 1000), ("b.ws2", b"s")]))
    assert list_names(path) == [e.name for e in read_arc(path)] == ["a.png", "b.ws2"]
    monkeypatch.setattr(Path, "read_bytes", lambda self: pytest.fail(f"list_names read all of {self.name}"))
    assert list_names(path) == ["a.png", "b.ws2"]


def test_list_names_refuses_what_read_arc_refuses(tmp_path):
    path = tmp_path / "bad.arc"
    path.write_bytes(struct.pack("<II", 2, 10_000) + b"\x00" * 4)
    with pytest.raises(ArcFormatError, match="index size"):
        list_names(path)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_arc.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.engines.advhd'`.

- [ ] **Step 3: Implement `backend/app/engines/advhd/arc.py`**

The two readers share `_index`, so `list_names` and `read_arc` refuse exactly the same archives.

```python
"""AdvHD (WillPlus) ARC archives: a flat container with a UTF-16LE index and byte-rotated script payloads.

Header: `[uint32 count][uint32 index_size]`. Then per entry `[uint32 size][uint32 offset][UTF-16LE name][NUL NUL]`,
with payloads starting at `8 + index_size`. `.ws2` and `.json` payloads are rotated (`b >> 2 | b << 6` to read,
`b << 2 | b >> 6` to write); everything else is stored raw. An unmodified archive rebuilt by `write_arc` is
byte-identical to the original (measured on a real game's `Scn.arc` and `Rio.arc`).

Archives come from the user's game folder, so every size and offset is checked against the data actually present
before it is used: a wrong guess here reads a gigabyte into memory or walks off the end.
"""

import struct
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

_HEADER = struct.Struct("<II")
_ENTRY = struct.Struct("<II")
_MIN_ENTRY = _ENTRY.size + 4  # size, offset, a one-character name and its NUL NUL
_NAME_PROBE = 2 * 260  # bytes of the first name `is_arc` looks at: a Windows path is at most 260 characters
_SCRIPTS = frozenset({".ws2", ".json"})
_READ = bytes(((b >> 2) | (b << 6)) & 0xFF for b in range(256))
_WRITE = bytes(((b << 2) | (b >> 6)) & 0xFF for b in range(256))


class ArcFormatError(Exception):
    """The file is not a readable ARC archive."""


@dataclass(frozen=True)
class ArcEntry:
    name: str
    data: bytes  # decoded: the rotation already undone for a script


def is_script_file(name: str) -> bool:
    return Path(name).suffix.lower() in _SCRIPTS


def decrypt(data: bytes) -> bytes:
    return data.translate(_READ)


def encrypt(data: bytes) -> bytes:
    return data.translate(_WRITE)


def is_arc(path: Path) -> bool:
    """True when the header parses and the first entry's name ends inside the index. At most 536 bytes are read, so a
    500 MB media archive is never read whole, and an unrelated file that only ends in `.arc` almost never passes."""
    try:
        size = path.stat().st_size
        with path.open("rb") as f:
            head = f.read(_HEADER.size + _ENTRY.size + _NAME_PROBE)
    except OSError:
        return False
    if len(head) < _HEADER.size + _MIN_ENTRY:
        return False
    count, index_size = _HEADER.unpack_from(head)
    if count == 0 or index_size < count * _MIN_ENTRY or _HEADER.size + index_size > size:
        return False
    name = head[_HEADER.size + _ENTRY.size:_HEADER.size + min(index_size, _ENTRY.size + _NAME_PROBE)]
    return any(name[i:i + 2] == b"\x00\x00" for i in range(2, len(name) - 1, 2))


def _index(head: bytes, file_size: int, label: str) -> tuple[int, list[tuple[str, int, int]]]:
    """The payload base and `(name, size, offset)` per entry. `head` holds the header and the whole index; every entry
    is checked against `file_size` before anyone reads it, and a name may not repeat (case-insensitive, as Windows)."""
    if len(head) < _HEADER.size:
        raise ArcFormatError(f"{label} is too small to be an ARC archive")
    count, index_size = _HEADER.unpack_from(head, 0)
    base = _HEADER.size + index_size
    if base > file_size or base > len(head):
        raise ArcFormatError(f"{label}: index size {index_size} runs past the end of the file")
    found: list[tuple[str, int, int]] = []
    seen: set[str] = set()
    pos = _HEADER.size
    for _ in range(count):
        if pos + _ENTRY.size > base:
            raise ArcFormatError(f"{label}: the index ends before its {count} entries")
        size, offset = _ENTRY.unpack_from(head, pos)
        pos += _ENTRY.size
        end = pos
        while end + 1 < base and head[end:end + 2] != b"\x00\x00":
            end += 2
        if end + 1 >= base:
            raise ArcFormatError(f"{label}: an entry name has no terminator")
        try:
            name = head[pos:end].decode("utf-16-le")
        except UnicodeDecodeError as e:
            raise ArcFormatError(f"{label}: an entry name is not UTF-16") from e
        pos = end + 2
        if base + offset + size > file_size:
            raise ArcFormatError(f"{label}: entry {name!r} runs past the end of the file")
        if name.lower() in seen:
            raise ArcFormatError(f"{label}: entry {name!r} appears twice")
        seen.add(name.lower())
        found.append((name, size, offset))
    if pos != base:
        raise ArcFormatError(f"{label}: the index size does not match its entries")
    return base, found


def list_names(path: Path) -> list[str]:
    """Entry names in archive order. Only the header and the index are read, never a payload, so asking a 500 MB media
    archive what it holds costs its index."""
    try:
        size = path.stat().st_size
        with path.open("rb") as f:
            head = f.read(_HEADER.size)
            if len(head) == _HEADER.size:
                head += f.read(min(_HEADER.unpack(head)[1], size))  # never more than the file holds
    except OSError as e:
        raise ArcFormatError(f"cannot read {path.name}: {e}") from e
    return [name for name, _, _ in _index(head, size, path.name)[1]]


def read_arc(path: Path) -> list[ArcEntry]:
    """Every entry in archive order, payloads decoded."""
    try:
        raw = path.read_bytes()
    except OSError as e:
        raise ArcFormatError(f"cannot read {path.name}: {e}") from e
    base, found = _index(raw, len(raw), path.name)
    entries = []
    for name, size, offset in found:
        data = raw[base + offset:base + offset + size]
        entries.append(ArcEntry(name, decrypt(data) if is_script_file(name) else data))
    return entries


def write_arc(target: Path, entries: Sequence[ArcEntry]) -> None:
    """The entries in the order given, scripts re-encrypted. An unmodified archive comes out byte-identical."""
    index, body, offset = bytearray(), bytearray(), 0
    for entry in entries:
        stored = encrypt(entry.data) if is_script_file(entry.name) else entry.data
        index += _ENTRY.pack(len(stored), offset)
        index += entry.name.encode("utf-16-le") + b"\x00\x00"
        body += stored
        offset += len(stored)
    target.write_bytes(_HEADER.pack(len(entries), len(index)) + bytes(index) + bytes(body))
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_arc.py -v`
Expected: PASS, 13 tests.

- [ ] **Step 5: Prove it against a real archive**

```bash
cd /d/Code/oss/game-translator && backend/.venv/Scripts/python.exe - <<'EOF'
import sys, os
from collections import defaultdict
sys.path.insert(0, "backend")
from pathlib import Path
from app.engines.advhd.arc import read_arc, write_arc, is_arc, list_names
GAMES = {
    r"E:\OFFICELOVE\虜ノ桜 美しく咲き、淫らに散らされる処女たち ifエロパッチ対応版": ("Scn.arc", "Rio.arc"),
    r"E:\OFFICELOVE\[v53124] Ero Manga Onee-chan!! ~Damedame na Ane to no Amaama Cosplay Ecchi na Hibi~\eromanga": ("Rio.arc", "Rio1.arc", "Script.arc"),
}
for folder, names in GAMES.items():
    base = Path(folder)
    for name in names:
        p = base / name
        assert is_arc(p), name
        original = p.read_bytes()
        out = Path(os.environ["TEMP"], "rt.arc")
        entries = read_arc(p)
        write_arc(out, entries)
        assert list_names(p) == [e.name for e in entries], name
        print(f"{name:10} {len(entries):4} entries  byte-identical={out.read_bytes() == original}")
    arcs = sorted([*base.glob("*.arc"), *base.glob("*/*.arc")])
    print(f"  {len(arcs)} .arc files, rejected by is_arc: {[p.name for p in arcs if not is_arc(p)]}")
    owners = defaultdict(list)
    for p in arcs:
        if is_arc(p):
            for n in list_names(p):
                if n.lower().endswith(".ws2"):
                    owners[n.lower()].append(p.name)
    shared = {n: a for n, a in owners.items() if len(a) > 1}
    print(f"  {len(owners)} script names, {len(shared)} in more than one archive: {sorted(shared.items())[:10]}")
EOF
```

Expected: every archive line prints `byte-identical=True`, and `rejected by is_arc` is `[]` on both games (the spec
measured every `*.arc` of all four games as this container, so the tightened check must reject none of them). Report
the "in more than one archive" count to the controller. It changes nothing in this plan, because both copies are kept
under their own archive folder, but a non-zero count is the field-check question of whether a later archive overrides
an earlier one in game.

- [ ] **Step 6: Commit**

```bash
git add backend/app/engines/advhd/__init__.py backend/app/engines/advhd/arc.py backend/tests/engines/advhd/__init__.py backend/tests/engines/advhd/test_arc.py
git commit -m "feat: read and write AdvHD ARC archives"
```

---

### Task 3: Finding the script archives

**Files:**
- Create: `backend/app/engines/advhd/adapter.py` (detection and archive discovery only; the adapter class lands in Task 5)
- Test: `backend/tests/engines/advhd/test_detect.py`, `backend/tests/engines/advhd/helpers.py`

**Interfaces:**
- Consumes: `is_arc`, `list_names`, `ArcFormatError` from Task 2.
- Produces:
  - `advhd_archives(game_path: Path) -> list[Path]` — every `*.arc` at the root or one level down whose header parses, sorted by path.
  - `script_archives(game_path: Path) -> list[Path]` — those whose index names at least one `.ws2`. Reads indexes only, so the job's start can call it inside the request.
  - `has_exe(game_path: Path) -> bool` — an `.exe` in the folder root.
  - `NOTHING_TO_EXTRACT: str` — the refusal message for Dump by playing / Let an agent extract.

- [ ] **Step 1: Write the fixture helper**

`backend/tests/engines/advhd/helpers.py`:

```python
"""Shared by the AdvHD tests: a container builder and a game folder the fakes can read."""

import struct
from pathlib import Path

from app.engines.advhd.arc import encrypt, is_script_file

FIXTURES = Path(__file__).parents[2] / "fixtures/advhd"


def build_arc(entries: dict[str, bytes]) -> bytes:
    """An archive from name -> raw bytes, encrypting scripts as the engine does."""
    idx, body, off = b"", b"", 0
    for name, data in entries.items():
        stored = encrypt(data) if is_script_file(name) else data
        idx += struct.pack("<II", len(stored), off) + name.encode("utf-16-le") + b"\x00\x00"
        body += stored
        off += len(stored)
    return struct.pack("<II", len(entries), len(idx)) + idx + body


def advhd_game(tmp_path: Path, archives: dict[str, dict[str, bytes]], *, exe: bool = True) -> Path:
    """A game folder holding one ARC archive per name."""
    game = tmp_path / "game"
    game.mkdir(exist_ok=True)
    if exe:
        (game / "AdvHD.exe").write_bytes(b"MZ")
    for name, entries in archives.items():
        (game / name).write_bytes(build_arc(entries))
    return game
```

- [ ] **Step 2: Write the failing tests**

`backend/tests/engines/advhd/test_detect.py`:

```python
"""Detection: an .exe at the root plus an ARC archive that parses, and the script archives among them."""

from pathlib import Path

import pytest

from app.engines.advhd.adapter import advhd_archives, has_exe, script_archives
from tests.engines.advhd.helpers import advhd_game, build_arc


def test_the_script_archive_is_the_one_holding_a_ws2(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": b"script"}, "Chip0.arc": {"a.png": b"png"}})
    assert [p.name for p in script_archives(game)] == ["Rio1.arc"]


def test_media_archives_are_listed_but_are_not_script_archives(tmp_path):
    game = advhd_game(tmp_path, {"Chip5.arc": {"a.png": b"png"}})
    assert [p.name for p in advhd_archives(game)] == ["Chip5.arc"]
    assert script_archives(game) == []


def test_an_archive_one_level_down_is_found(tmp_path):
    game = advhd_game(tmp_path, {})
    (game / "data").mkdir()
    (game / "data" / "Scn.arc").write_bytes(build_arc({"T01.ws2": b"script"}))
    assert [p.name for p in script_archives(game)] == ["Scn.arc"]


def test_a_file_named_arc_that_is_not_one_is_ignored(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"a.ws2": b"script"}})
    (game / "junk.arc").write_bytes(b"\x89PNG" + b"\x00" * 20)
    assert [p.name for p in advhd_archives(game)] == ["Rio1.arc"]


def test_has_exe_looks_only_at_the_root(tmp_path):
    game = advhd_game(tmp_path, {})
    assert has_exe(game) is True
    (game / "AdvHD.exe").unlink()
    assert has_exe(game) is False
    (game / "sub").mkdir()
    (game / "sub" / "AdvHD.exe").write_bytes(b"MZ")
    assert has_exe(game) is False


def test_archives_come_back_sorted(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"b.ws2": b"s"}, "Rio.arc": {"a.ws2": b"s"}})
    assert [p.name for p in script_archives(game)] == ["Rio.arc", "Rio1.arc"]


def test_finding_script_archives_never_reads_a_whole_archive(tmp_path, monkeypatch):
    """A real game's Voice.arc is hundreds of MB; asking what it holds must cost its index only."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": b"script"}, "Voice.arc": {"v.ogg": b"o" * 10_000}})
    monkeypatch.setattr(Path, "read_bytes", lambda self: pytest.fail(f"read all of {self.name}"))
    assert [p.name for p in script_archives(game)] == ["Rio1.arc"]
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_detect.py -v`
Expected: FAIL with `ImportError: cannot import name 'advhd_archives'`.

- [ ] **Step 4: Implement the discovery in `backend/app/engines/advhd/adapter.py`**

```python
"""AdvHD: the ARC container read with our own reader, and the scripts VNTextPatch reads out of it.

Detection and import live here. The export, build and install are part 2 of the engine: they raise `PART_TWO`
until it lands, so a project cannot quietly build a patch that does nothing.
"""

import logging
from pathlib import Path

from app.engines.advhd.arc import ArcFormatError, is_arc, list_names

# Kirikiri's dump and agent extraction refuse an AdvHD project with this.
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; an AdvHD game's scripts come from "
    "Extract with bundled tools"
)

PART_TWO = "AdvHD export, build and install are not built yet; this project can be translated but not patched"

logger = logging.getLogger(__name__)


def _arc_files(game_path: Path) -> list[Path]:
    """Every *.arc at the root or one level down, sorted. `*.arc.000` and the like are not matched."""
    found = [*game_path.glob("*.arc"), *game_path.glob("*/*.arc")]
    return sorted(p for p in found if p.is_file())


def advhd_archives(game_path: Path) -> list[Path]:
    """The archives whose header parses as this container. Only 8 bytes of each are read."""
    return [p for p in _arc_files(game_path) if is_arc(p)]


def script_archives(game_path: Path) -> list[Path]:
    """The archives holding at least one `.ws2`. Only each archive's index is read (`list_names`), never a payload, so
    this is cheap enough to run inside a request."""
    found = []
    for path in advhd_archives(game_path):
        try:
            if any(name.lower().endswith(".ws2") for name in list_names(path)):
                found.append(path)
        except ArcFormatError as e:  # a header that parses but an index that does not: not ours to guess at
            logger.warning("cannot read %s: %s", path.name, e)
    return found


def has_exe(game_path: Path) -> bool:
    """An `.exe` in the folder root. AdvHD games ship `AdvHD.exe`; a launcher-wrapped one still has some .exe."""
    try:
        return any(p.suffix.lower() == ".exe" for p in game_path.iterdir())
    except OSError:
        return False
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_detect.py -v`
Expected: PASS, 7 tests.

- [ ] **Step 6: Commit**

```bash
git add backend/app/engines/advhd/adapter.py backend/tests/engines/advhd/helpers.py backend/tests/engines/advhd/test_detect.py
git commit -m "feat: find an AdvHD game's script archives"
```

---

### Task 4: Extraction, one VNTextPatch call per script

**Files:**
- Create: `backend/app/engines/advhd/extract.py`
- Create: `backend/tests/fixtures/advhd/README.md`, `backend/tests/fixtures/advhd/scene_a.ws2`, `scene_a.json`, `scene_b.ws2`, `scene_b.json`
- Test: `backend/tests/engines/advhd/test_extract.py`, `backend/tests/fake_advhd_vntextpatch.py`

**Interfaces:**
- Consumes: `script_archives` from Task 3; `read_arc`, `ArcFormatError` from Task 2; `subprocess_run` from `app.engines.bgi.extract`; `garbro.unsafe_names` (a name check only: GARbro itself is never run).
- Produces:
  - `@dataclass(frozen=True) class Extracted: scripts: dict[str, bytes]; entries: dict[str, list[dict]]; archives: list[Path]; unreadable: list[str]` — keyed by `<archive stem>/<entry name>` (e.g. `Rio1/01_00.ws2`), which is also the script's path under `dump/`, so two archives holding the same name cannot collide.
  - `extract_scripts(settings: Settings, game_path: Path, work: Path, log: Log, run: Run = subprocess_run) -> Extracted`
  - `Run = Callable[[list[str], Path], tuple[int, list[str]]]`, `Log = Callable[[str], None]`

- [ ] **Step 1: Build the fixtures**

The fixtures are **invented** `.ws2` bytes with their `.json` exactly as the real tool writes it, so a test asserts the adapter's import against a real shape without copying a game's text.

`backend/tests/fixtures/advhd/README.md`:

```markdown
# AdvHD test fixtures

`scene_a.ws2` and `scene_b.ws2` are invented byte strings, not real game scripts. VNTextPatch's real AdvHD reader
parses bytecode, so a fake tool (`tests/fake_advhd_vntextpatch.py`) stands in for it and matches a script by its
bytes: each `*.ws2` here has its `*.json` beside it, written in exactly the shape the real tool produces
(`[{"name": ..., "message": ...}, ...]`, `name` absent for narration). The bytes are arbitrary and deliberately
not a valid script: what is under test is the adapter's handling of the pair, not the disassembler.
```

Create `scene_a.ws2` and `scene_b.ws2` as short distinct byte strings, and their `.json`:

```python
# run once from the repo root to write the four fixture files
import json, pathlib
d = pathlib.Path("backend/tests/fixtures/advhd"); d.mkdir(parents=True, exist_ok=True)
(d / "scene_a.ws2").write_bytes(b"\x16\x00\x00\x64" + b"A" * 40)
(d / "scene_b.ws2").write_bytes(b"\x16\x00\x00\x64" + b"B" * 60)
(d / "scene_a.json").write_text(json.dumps([
    {"name": "少女", "message": "「おはよう」"},
    {"message": "朝の光が窓から差し込んでいた。"},
    {"name": "少女", "message": "「今日は早いのね」"},
], ensure_ascii=False, indent=2), encoding="utf-8")
(d / "scene_b.json").write_text(json.dumps([
    {"message": "放課後の教室は静かだった。"},
    {"name": "少年", "message": "「待たせた？」"},
], ensure_ascii=False, indent=2), encoding="utf-8")
```

- [ ] **Step 2: Write the fake tool**

`backend/tests/fake_advhd_vntextpatch.py`:

```python
"""Fake VNTextPatch for AdvHD: `extractlocal <script_dir> <json_dir>`.

A `.ws2` whose bytes equal one of the `*.ws2` files in `FAKE_VNTEXTPATCH_KNOWN` gets that file's committed `.json`.
`MAGIC + b"EMPTY"` prints `Total lines: 0` and writes no JSON: read fine, no strings. Anything else prints the real
tool's failure line and writes no JSON, and the tool still exits 0 — VNTextPatch reports a failure that way, so a
caller cannot go by the exit code alone. FAKE_VNTEXTPATCH_SLEEP makes it sleep first, so the job's Stop test has a
live process to kill.
"""
import json
import os
import sys
import time
from pathlib import Path

EMPTY = b"\x16\x00\x00\x64EMPTY"
FAILED = "Failed to read file"


def main() -> int:
    time.sleep(float(os.environ.get("FAKE_VNTEXTPATCH_SLEEP", "0")))
    command, script_dir, json_dir = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    if command != "extractlocal":
        print(f"unknown command {command}", file=sys.stderr)
        return 1
    for folder in (script_dir, json_dir):
        if not folder.is_dir():
            print(f"{folder} does not exist", file=sys.stderr)
            return 1
    known = Path(os.environ.get("FAKE_VNTEXTPATCH_KNOWN", "."))
    for script in sorted(script_dir.glob("*.ws2")):
        data = script.read_bytes()
        match = next((p for p in sorted(known.glob("*.ws2")) if p.read_bytes() == data), None)
        if match is not None:
            entries = json.loads(match.with_suffix(".json").read_text(encoding="utf-8"))
            (json_dir / f"{script.stem}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
            print(f"Total lines: {len(entries)}", flush=True)
        else:
            print("Total lines: 0" if data == EMPTY else FAILED, flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
```

- [ ] **Step 3: Write the failing tests**

`backend/tests/engines/advhd/test_extract.py`:

```python
"""AdvHD extraction: our reader unpacks the script archives, then one VNTextPatch call per script."""

from pathlib import Path

import pytest

from app.engines.advhd.extract import extract_scripts
from tests.engines.advhd.helpers import advhd_game, build_arc

FIXTURES = Path(__file__).parents[2] / "fixtures/advhd"
SCENE_A = (FIXTURES / "scene_a.ws2").read_bytes()
SCENE_B = (FIXTURES / "scene_b.ws2").read_bytes()
EMPTY = b"\x16\x00\x00\x64EMPTY"
BROKEN = b"\x00\x01not a script"
ENTRIES_A = __import__("json").loads((FIXTURES / "scene_a.json").read_text(encoding="utf-8"))


def test_each_script_is_read_and_keyed_by_its_archive(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}, "Chip0.arc": {"a.png": b"png"}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert sorted(got.scripts) == ["Rio1/01_00.ws2"]
    assert got.entries == {"Rio1/01_00.ws2": ENTRIES_A}
    assert got.unreadable == []
    assert [p.name for p in got.archives] == ["Rio1.arc"]


def test_a_script_the_tool_cannot_read_is_reported_not_written(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": BROKEN}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert sorted(got.scripts) == ["Rio1/01_00.ws2"]
    assert got.unreadable == ["Rio1/02_00.ws2"]


def test_a_script_with_no_text_keeps_its_bytes_and_gets_no_entries(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"CG_PAGE.ws2": EMPTY}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert got.entries == {"Rio1/CG_PAGE.ws2": []}
    assert got.scripts["Rio1/CG_PAGE.ws2"] == EMPTY


def test_the_same_name_in_two_archives_is_kept_twice_and_logged(tools, tmp_path):
    """Whether the later archive overrides the earlier in game is unmeasured, so neither copy is dropped."""
    logged = []
    game = advhd_game(tmp_path, {"Rio.arc": {"CG_PAGE.ws2": SCENE_A}, "Rio1.arc": {"CG_PAGE.ws2": SCENE_B}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", logged.append, tools.run)
    assert sorted(got.scripts) == ["Rio/CG_PAGE.ws2", "Rio1/CG_PAGE.ws2"]
    assert [m for m in logged if "CG_PAGE.ws2" in m and "Rio.arc" in m and "Rio1.arc" in m]


def test_two_script_archives_with_one_stem_fail_the_run(tools, tmp_path):
    """Both would land in dump/Rio/, so one would silently overwrite the other."""
    from app.engines.base import ImportFailed
    game = advhd_game(tmp_path, {"Rio.arc": {"a.ws2": SCENE_A}})
    (game / "data").mkdir()
    (game / "data" / "Rio.arc").write_bytes(build_arc({"b.ws2": SCENE_B}))
    with pytest.raises(ImportFailed, match="two script archives named Rio"):
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)


def test_each_script_is_its_own_tool_call(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"a.ws2": SCENE_A, "b.ws2": SCENE_B}})
    extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert len([c for c in tools.calls if "extractlocal" in c]) == 2


def test_a_run_that_reads_nothing_is_an_import_failure(tools, tmp_path):
    from app.engines.base import ImportFailed
    game = advhd_game(tmp_path, {"Rio1.arc": {"a.ws2": BROKEN}})
    with pytest.raises(ImportFailed, match="could not read"):
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)


def test_an_entry_name_that_escapes_the_folder_is_refused(tools, tmp_path):
    from app.engines.base import ImportFailed
    game = advhd_game(tmp_path, {"Rio1.arc": {"..\\evil.ws2": SCENE_A}})
    with pytest.raises(ImportFailed, match="unsafe"):
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)


def test_an_archive_with_no_script_fails_the_run(tmp_path, tools):
    from app.engines.base import ImportFailed
    game = advhd_game(tmp_path, {"Chip0.arc": {"a.png": b"png"}})
    with pytest.raises(ImportFailed, match="no .ws2"):
        extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
```

`backend/tests/engines/advhd/conftest.py` (the `tools` fixture; there is no GARbro fake, because GARbro is never run):

```python
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from tests.engines.advhd.helpers import FIXTURES

FAKE_VNTEXTPATCH = Path(__file__).parents[2] / "fake_advhd_vntextpatch.py"


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """VNTextPatch replaced by its fake through the `run` callback; `calls` records each command."""
    monkeypatch.setenv("FAKE_VNTEXTPATCH_KNOWN", str(FIXTURES))
    calls = []

    def run(command, cwd):
        calls.append(command)
        done = subprocess.run(
            [sys.executable, str(FAKE_VNTEXTPATCH), *command[1:]], cwd=cwd, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
        )
        return done.returncode, done.stdout.splitlines()

    tool_dir = tmp_path / "tools"
    (tool_dir / "VNTextPatch").mkdir(parents=True)
    (tool_dir / "VNTextPatch" / "VNTextPatch.exe").write_bytes(b"")
    return SimpleNamespace(calls=calls, run=run, settings=Settings(tool_dir=tool_dir))
```

- [ ] **Step 4: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_extract.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.engines.advhd.extract'`.

- [ ] **Step 5: Implement `backend/app/engines/advhd/extract.py`**

The module follows `app/engines/yuris/extract.py`: our own reader unpacks the archive in-process, and VNTextPatch is called once per script. Write:

```python
"""AdvHD extraction: our own reader unpacks each script archive (`arc.read_arc`), VNTextPatch reads each script.

No GARbro call: the container is ours, so the script bytes come straight out of the archive.

One `extractlocal` call per script, never a batch: a batch is all-or-nothing, so one script the tool cannot read
costs every script in it (measured on a real game: 151 scripts batched gave 81 JSON files and 1,236 messages,
against 149 files and 15,770 messages one call each).

Every subprocess goes through the `run` callback, which the caller supplies: the job passes a stop-aware runner, and
`subprocess_run` is the plain default, where a hung tool ends at `TOOL_TIMEOUT_S`.
"""

import json
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app import garbro
from app.core.config import Settings
from app.core.tools import tool_path
from app.engines.advhd.adapter import script_archives
from app.engines.advhd.arc import ArcFormatError, read_arc
from app.engines.base import ImportFailed
from app.engines.bgi.extract import subprocess_run
from app.engines.kirikiri.adapter import _safe_relative
from app.engines.kirikiri.scn import VNTEXTPATCH

TOTAL_LINES = "Total lines:"  # the only sign the tool parsed a script; it exits 0 either way

Run = Callable[[list[str], Path], "tuple[int, list[str]]"]
Log = Callable[[str], None]


@dataclass(frozen=True)
class Extracted:
    """What an extraction read, keyed `<archive stem>/<entry name>`: the script's path under dump/, so two archives
    cannot collide. `entries` is `[]` for a script that parsed with no text; `unreadable` is sorted."""
    scripts: dict[str, bytes]
    entries: dict[str, list[dict]]
    archives: list[Path]
    unreadable: list[str]


def _key(archive: Path, name: str) -> str:
    return f"{archive.stem}/{name}"


def _check_unique_stems(archives: list[Path]) -> None:
    """A script's dump/ folder is its archive's stem, so two script archives of one stem would share a folder."""
    seen: dict[str, Path] = {}
    for path in archives:
        other = seen.setdefault(path.stem.lower(), path)
        if other != path:
            raise ImportFailed(path.name, 0, f"two script archives named {path.stem}: {other} and {path}")


def _read_one(settings: Settings, rel: str, data: bytes, work: Path, run: Run) -> tuple[list[dict] | None, str]:
    """`extractlocal` on exactly one script: its entries (`[]` when it parsed with no text), or None with the
    tool's own message."""
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        script_dir, json_dir = Path(tmp, "script"), Path(tmp, "json")
        script_dir.mkdir()
        json_dir.mkdir()  # VNTextPatch fails if its output folder is missing
        name = rel.rsplit("/", 1)[-1]
        target = (script_dir / name).resolve()
        if not target.is_relative_to(script_dir.resolve()):
            raise ImportFailed(rel, 0, "unsafe entry name")
        target.write_bytes(data)
        command = [str(tool_path(settings, VNTEXTPATCH)), "extractlocal", str(script_dir), str(json_dir)]
        returncode, lines = run(command, Path(tmp))
        output = "\n".join(lines)
        if returncode != 0 or TOTAL_LINES not in output:
            return None, _tool_message(output, {name})
        path = json_dir / f"{Path(name).stem}.json"
        if not path.is_file():
            return [], ""
        try:
            entries = json.loads(path.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError, OSError):
            return None, f"{name}: VNTextPatch wrote an unreadable JSON"
        if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
            return None, f"{name}: VNTextPatch wrote a JSON that is not a list of entries"
        return entries, ""


def _tool_message(output: str, filenames: set[str]) -> str:
    """The tool's own error line: its output lists the files it looked at before saying what went wrong."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    reason = [line for line in lines if not line.endswith((".ws2", ".scn")) and line not in filenames]
    return "; ".join(reason) or "VNTextPatch read no script"


def extract_scripts(settings: Settings, game_path: Path, work: Path, log: Log, run: Run = subprocess_run) -> Extracted:
    """Every readable `.ws2` of every script archive, one tool call each.

    An entry VNTextPatch cannot read is skipped and named in `unreadable` (logged with the tool's message), because
    one bad scene must not cost the run. A run that reads nothing at all is an `ImportFailed`, not an extraction of
    nothing: it means the archives hold no script or the tool cannot read this generation.
    """
    archives = script_archives(game_path)
    if not archives:
        raise ImportFailed("", 0, "no .ws2 scripts found in any .arc archive")
    _check_unique_stems(archives)
    work.mkdir(parents=True, exist_ok=True)
    scripts: dict[str, bytes] = {}
    entries: dict[str, list[dict]] = {}
    unreadable: list[str] = []
    first_seen: dict[str, str] = {}  # entry name -> the archive it was first read from
    for archive in archives:
        try:
            found = [e for e in read_arc(archive) if e.name.lower().endswith(".ws2")]
        except ArcFormatError as e:
            log(f"{archive.name} could not be read: {e}")
            unreadable.append(archive.name)
            continue
        if not found:
            continue
        unsafe = garbro.unsafe_names([e.name for e in found])
        if unsafe:
            raise ImportFailed(unsafe[0], 0, f"unsafe entry name in {archive.name}")
        log(f"{archive.name}: {len(found)} scripts")
        for entry in found:
            rel = _safe_relative(entry.name.replace("\\", "/"))
            key = _key(archive, rel)
            earlier = first_seen.setdefault(rel.lower(), archive.name)
            if earlier != archive.name:
                log(f"{rel} is in both {earlier} and {archive.name}; both are kept")
            got, message = _read_one(settings, rel, entry.data, work, run)
            if got is None:
                log(f"{rel} could not be read: {message}")
                unreadable.append(key)
                continue
            scripts[key] = entry.data
            entries[key] = got
    if not scripts:
        raise ImportFailed("", 0, f"could not read any story script: {', '.join(unreadable[:5]) or 'no .ws2 entries'}")
    return Extracted(scripts, entries, archives, sorted(unreadable))
```

- [ ] **Step 6: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_extract.py -v`
Expected: PASS, 9 tests.

- [ ] **Step 7: Commit**

```bash
git add backend/app/engines/advhd/extract.py backend/tests/engines/advhd/conftest.py backend/tests/engines/advhd/test_extract.py backend/tests/fake_advhd_vntextpatch.py backend/tests/fixtures/advhd/
git commit -m "feat: extract AdvHD scripts one VNTextPatch call at a time"
```

---

### Task 4b: Message markup (added after Task 1 Step 4's gate)

Task 1 Step 4 found markup on the owner's games (2026-11-05), so the import masks it before Task 5 runs:

| mark | eromanga (4,636 messages) | 虜ノ桜 (15,770) | what it is |
|---|---|---|---|
| `{base:reading}` | 11 | 0 | ruby: `{蠕動:ぜんどう}`, `{アレ:・・}` (emphasis dots), `{ＰＮ:ペンネーム}` |
| `%XS20` | 2 (both `02_00`, at the start of the body) | 0 | a control code before the text |
| `[`, `<`, `\` | 0 | 0 | |

Same approach as `bgi/markup.py` and `artemis/markup.py` (read both module notes first): ruby becomes
`base《reading》` with no token, so the prompt's existing "Text in 《》 is a ruby reading hint; never output it" line
applies and the export drops the hint; a `%` code becomes `[Tn]`, kept verbatim, which the Kirikiri parser masks into
a kept tag that QC checks; anything else in `{}` or `[]` raises `UnknownMarkup`, and the import names that script in
`unreadable` rather than translating around markup it does not know. A lone `%` not followed by a capital letter is
text (a percent sign), not a code.

**Files:**
- Create: `backend/app/engines/advhd/markup.py`
- Test: `backend/tests/engines/advhd/test_markup.py`

**Interfaces:**
- Produces: `to_plain(message: str) -> tuple[str, tuple[str, ...]]`, `from_plain(view: str, tokens: tuple[str, ...]) -> str`,
  `class UnknownMarkup(ValueError)`. Task 5's import uses `to_plain`; part 2's export uses `from_plain` with the tokens
  of the same entry, as Artemis's export does.

- [ ] **Step 1: Write the failing tests**

`backend/tests/engines/advhd/test_markup.py` (invented text, as every fixture):

```python
"""AdvHD message markup: `{base:reading}` ruby and `%` control codes, masked on import and restored on export."""

import pytest

from app.engines.advhd.markup import UnknownMarkup, from_plain, to_plain


def test_ruby_becomes_a_reading_hint_with_no_token():
    assert to_plain("空が{茜:あかね}色だ。") == ("空が茜《あかね》色だ。", ())


def test_a_name_ruby_is_a_hint_too():
    assert to_plain("その{ＰＮ:ペンネーム}は有名だ") == ("そのＰＮ《ペンネーム》は有名だ", ())


def test_a_blank_reading_leaves_the_base():
    assert to_plain("{雨:}が降る") == ("雨が降る", ())


def test_a_control_code_is_a_kept_token():
    assert to_plain("%XS20「待って！」") == ("[T0]「待って！」", ("%XS20",))


def test_two_codes_get_their_own_tokens():
    assert to_plain("%XS20大きい%XS0小さい") == ("[T0]大きい[T1]小さい", ("%XS20", "%XS0"))


def test_a_percent_sign_is_text():
    assert to_plain("成功率は50%だ") == ("成功率は50%だ", ())


def test_from_plain_restores_codes_and_drops_hints():
    view, tokens = to_plain("%XS20「{茜:あかね}だ」")
    assert from_plain("[T0]\"It's Akane《あかね》\"", tokens) == "%XS20\"It's Akane\""


def test_an_out_of_range_token_is_left_standing():
    assert from_plain("[T3]x", ("%XS20",)) == "[T3]x"


@pytest.mark.parametrize("message", ["{茜あかね", "閉じ}る", "[r]改行", "a]b", "{:よみ}"])
def test_unknown_markup_is_refused(message):
    with pytest.raises(UnknownMarkup):
        to_plain(message)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_markup.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.engines.advhd.markup'`.

- [ ] **Step 3: Implement `backend/app/engines/advhd/markup.py`**

```python
"""AdvHD inline markup: `{base:reading}` ruby and `%` control codes such as `%XS20`.

Measured on the owner's games (Task 1 Step 4, 2026-11-05): 11 ruby spans and 2 `%XS20` codes in one 1.9.x game, none
in the 2.1.x one, and no `[`, `<` or `\\` in any message.

- Ruby is handed over as `base《reading》`, the way Kirikiri, BGI and Artemis hand one over: the prompt says the 《》
  text is a hint never to output, and export drops it, because the engine would draw it as furigana over English. A
  reading can carry the joke or a name (`{ＰＮ:ペンネーム}`), which the model can tell from furigana and a regex cannot.
- A `%` code (`%` then capitals, then digits) is kept: the view carries `[Tn]` and export writes the code back
  verbatim. `[Tn]`, not `[[Tn]]`, for the reason in `bgi/markup.py`: the pipeline reads this source with the Kirikiri
  parser, which masks `[Tn]` into a kept tag QC checks. A `%` with no capital after it is a percent sign.
- Anything else in `{}` or `[]` raises `UnknownMarkup`: it would otherwise be translated around and written back over
  the game's own markup.
"""

import re

RUBY = re.compile(r"\{(?P<base>[^{}:\[\]]+):(?P<reading>[^{}\[\]]*)\}")
CODE = re.compile(r"%[A-Z]+\d*")
BRACKET = re.compile(r"[{}\[\]]")


class UnknownMarkup(ValueError):
    """Markup this engine does not know. Carries the offending text."""


def to_plain(message: str) -> tuple[str, tuple[str, ...]]:
    """The message as the pipeline should see it, and the tokens that must come back on export."""
    text = RUBY.sub(lambda m: f"{m['base']}《{m['reading'].strip()}》" if m["reading"].strip() else m["base"], message)
    if found := BRACKET.search(text):
        raise UnknownMarkup(f"unknown AdvHD markup at {text[max(0, found.start() - 5):found.end() + 5]!r}")
    tokens: list[str] = []

    def token(m: re.Match[str]) -> str:
        tokens.append(m.group(0))
        return f"[T{len(tokens) - 1}]"

    return CODE.sub(token, text), tuple(tokens)


def from_plain(view: str, tokens: tuple[str, ...]) -> str:
    """The reverse: `[Tn]` back to its code (an out-of-range `n` is left standing), and every `《reading》` dropped."""

    def placeholder(m: re.Match[str]) -> str:
        n = int(m.group(1))
        return tokens[n] if n < len(tokens) else m.group(0)

    return re.sub(r"《[^》]*》", "", re.sub(r"\[T(\d+)\]", placeholder, view))
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_markup.py -v`
Expected: PASS, 13 tests (the parametrised one counts 5).

- [ ] **Step 5: Commit**

```bash
git add backend/app/engines/advhd/markup.py backend/tests/engines/advhd/test_markup.py
git commit -m "feat: mask AdvHD ruby and control codes" -m "Task 1 Step 4 on eromanga: 11 {base:reading} ruby spans, 2 %XS20 codes; 虜ノ桜: none. No [ < or \\ in either game."
```

---

### Task 5: The adapter — detection and import

**Files:**
- Modify: `backend/app/engines/advhd/adapter.py` (add the class below the discovery functions)
- Modify: `backend/app/engines/__init__.py` (register it, add its refusal)
- Modify: `backend/app/dumping.py:17` (`SCRIPT_SUFFIXES`) and `:148` (the sidecar tuple)
- Modify: `backend/tests/test_patching.py` (`test_every_adapter_declares_plain_text_and_nothing_to_extract`: the list gains `AdvhdAdapter`)
- Modify: `backend/tests/engines/siglus/test_plumbing.py` (`test_registered_last`: Siglus is no longer last)
- Test: `backend/tests/engines/advhd/test_import.py`, `backend/tests/api/test_patch_api.py` (one new test)

**Gate (cleared 2026-11-05):** Task 1 Step 4 found `{…:…}` ruby and `%XS20` codes, so Task 4b's `markup.py` masks
them and this task's import uses it. Task 4b must be committed before this task starts.

**Interfaces:**
- Consumes: `advhd_archives`, `script_archives`, `has_exe`, `NOTHING_TO_EXTRACT`, `PART_TWO` from Task 3.
- Produces:
  - `class AdvhdAdapter(EngineAdapter)` with `engine_name() -> "advhd"`, `writes_cp932() -> True`, `plain_text() -> True`, `nothing_to_extract() -> NOTHING_TO_EXTRACT`, `is_sidecar(rel) -> rel.lower().endswith(".ws2")`, `patch_filename() -> ""`, `identify(game_path) -> bool`, `import_scripts(...)` implemented; `export_scripts` and `build_patch` raising `RuntimeError(PART_TWO)`, `install_patch` and `uninstall_patch` raising `ValueError(PART_TWO)` (see Global Constraints for why the two differ).
  - `extraction_refusal("advhd") == NOTHING_TO_EXTRACT`, through the adapter's own `nothing_to_extract()` (the function needs no change).
  - A file's `relative_path` is `<archive stem>/<entry name>` (`Rio1/01_00.ws2`).

- [ ] **Step 1: Write the failing tests**

`backend/tests/engines/advhd/test_import.py`:

```python
"""AdvHD import: the pairs an extraction job left in dump/, read without a tool call."""

import json
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.advhd.adapter import NOTHING_TO_EXTRACT, AdvhdAdapter
from app.engines.base import ImportFailed, NeedsExtraction
from app.engines.kirikiri import scn
from tests.engines.advhd.helpers import advhd_game

FIXTURES = Path(__file__).parents[2] / "fixtures/advhd"
SCENE_A = (FIXTURES / "scene_a.ws2").read_bytes()
ENTRIES_A = json.loads((FIXTURES / "scene_a.json").read_text(encoding="utf-8"))


def dump(tmp_path, pairs):
    """An extracted folder as the job writes it: `<archive stem>/<name>.ws2` and its `.json` beside it."""
    folder = tmp_path / "dump"
    folder.mkdir(exist_ok=True)
    for rel, (data, entries) in pairs.items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_bytes(data)
        if entries is not None:
            (folder / f"{rel}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    return folder


def run(game, folder, work):
    return AdvhdAdapter(load_settings()).import_scripts(game, folder, work, {}, frozenset(), None)


def test_a_pair_becomes_one_file_with_its_messages(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    got = run(game, dump(tmp_path, {"Rio1/01_00.ws2": (SCENE_A, ENTRIES_A)}), tmp_path / "w")
    (file,) = got.files
    assert file.relative_path == "Rio1/01_00.ws2"
    assert [(m.ordinal, m.line_type, m.speaker_raw, m.source_raw) for m in file.messages] == [
        (0, "dialogue", "少女", "「おはよう」"),
        (1, "narration", None, "朝の光が窓から差し込んでいた。"),
        (2, "dialogue", "少女", "「今日は早いのね」"),
    ]
    assert got.unreadable == []


def test_a_missing_json_is_named_and_skipped(tmp_path):
    """One bad pair costs only itself: the good one still imports, and the bad one is named."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    got = run(game, dump(tmp_path, {"Rio1/01_00.ws2": (SCENE_A, ENTRIES_A), "Rio1/02_00.ws2": (b"\x16\x00\x00\x64B", None)}),
              tmp_path / "w")
    assert [f.relative_path for f in got.files] == ["Rio1/01_00.ws2"]
    assert got.unreadable == ["Rio1/02_00.ws2"]


def test_a_json_that_is_not_a_list_of_entries_is_unreadable(tmp_path):
    folder = dump(tmp_path, {"Rio1/00_ok.ws2": (SCENE_A, ENTRIES_A), "Rio1/01_00.ws2": (SCENE_A, None)})
    (folder / "Rio1/01_00.ws2.json").write_text('{"not": "a list"}', encoding="utf-8")
    got = run(advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}}), folder, tmp_path / "w")
    assert got.unreadable == ["Rio1/01_00.ws2"]


def test_an_entry_with_no_message_is_unreadable(tmp_path):
    folder = dump(tmp_path, {"Rio1/00_ok.ws2": (SCENE_A, ENTRIES_A), "Rio1/01_00.ws2": (SCENE_A, None)})
    (folder / "Rio1/01_00.ws2.json").write_text('[{"name": "x"}]', encoding="utf-8")
    got = run(advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}}), folder, tmp_path / "w")
    assert got.unreadable == ["Rio1/01_00.ws2"]


def test_a_macro_name_is_dialogue_with_no_speaker(tmp_path):
    """`<@FIRNAME>` is the game's own player-name substitution: no character to name, so auto naming must not see it."""
    entries = [{"name": "<@FIRNAME>", "message": "「行こう」"}, {"name": "少女", "message": "「うん」"}]
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    (file,) = run(game, dump(tmp_path, {"Rio1/01_00.ws2": (SCENE_A, entries)}), tmp_path / "w").files
    assert [(m.line_type, m.speaker_raw) for m in file.messages] == [("dialogue", None), ("dialogue", "少女")]
    assert file.messages[0].source_hash == scn.entry_hash("<@FIRNAME>", "「行こう」")  # the export still sees the macro
    staged = json.loads((tmp_path / "w/source.new/Rio1/01_00.ws2.json").read_text(encoding="utf-8"))
    assert staged[0]["name"] == "<@FIRNAME>"


def test_markup_is_masked_and_the_hash_stays_over_the_raw_message(tmp_path):
    """The view is what the pipeline sees; the hash and the sidecar keep the raw entry for part 2's export."""
    entries = [{"name": "少女", "message": "%XS20「{茜:あかね}色！」"}]
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    (file,) = run(game, dump(tmp_path, {"Rio1/01_00.ws2": (SCENE_A, entries)}), tmp_path / "w").files
    assert file.messages[0].source_raw == "[T0]「茜《あかね》色！」"
    assert file.messages[0].source_hash == scn.entry_hash("少女", "%XS20「{茜:あかね}色！」")
    staged = json.loads((tmp_path / "w/source.new/Rio1/01_00.ws2.json").read_text(encoding="utf-8"))
    assert staged[0]["message"] == "%XS20「{茜:あかね}色！」"


def test_unknown_markup_names_the_script_and_the_rest_imports(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    got = run(game, dump(tmp_path, {
        "Rio1/01_00.ws2": (SCENE_A, ENTRIES_A),
        "Rio1/02_00.ws2": (SCENE_A, [{"message": "[r]知らない記法"}]),
    }), tmp_path / "w")
    assert [f.relative_path for f in got.files] == ["Rio1/01_00.ws2"]
    assert got.unreadable == ["Rio1/02_00.ws2"]


def test_the_same_name_in_two_archive_folders_imports_twice(tmp_path):
    game = advhd_game(tmp_path, {"Rio.arc": {"CG.ws2": SCENE_A}, "Rio1.arc": {"CG.ws2": SCENE_A}})
    got = run(game, dump(tmp_path, {"Rio/CG.ws2": (SCENE_A, ENTRIES_A), "Rio1/CG.ws2": (SCENE_A, ENTRIES_A)}),
              tmp_path / "w")
    assert [f.relative_path for f in got.files] == ["Rio/CG.ws2", "Rio1/CG.ws2"]


def test_a_script_outside_an_archive_folder_is_unreadable(tmp_path):
    """Part 2 repacks by archive, so a script whose archive is unknown cannot be patched."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    got = run(game, dump(tmp_path, {"Rio1/01_00.ws2": (SCENE_A, ENTRIES_A), "loose.ws2": (SCENE_A, ENTRIES_A)}),
              tmp_path / "w")
    assert [f.relative_path for f in got.files] == ["Rio1/01_00.ws2"]
    assert got.unreadable == ["loose.ws2"]


def test_a_folder_with_no_ws2_needs_extraction(tmp_path):
    empty = tmp_path / "dump"
    empty.mkdir()
    with pytest.raises(NeedsExtraction):
        run(advhd_game(tmp_path, {}), empty, tmp_path / "w")


def test_every_pair_failing_is_an_import_failure(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    with pytest.raises(ImportFailed, match="could not read"):
        run(game, dump(tmp_path, {"Rio1/01_00.ws2": (SCENE_A, None)}), tmp_path / "w")


def test_identify_needs_an_exe_and_an_arc(tmp_path):
    adapter = AdvhdAdapter(load_settings())
    assert adapter.identify(advhd_game(tmp_path / "a", {"Rio1.arc": {"x.ws2": b"s"}})) is True
    assert adapter.identify(advhd_game(tmp_path / "b", {"Rio1.arc": {"x.ws2": b"s"}}, exe=False)) is False
    assert adapter.identify(advhd_game(tmp_path / "c", {})) is False


def test_a_kirikiri_folder_is_not_advhd(tmp_path):
    game = tmp_path / "g"
    game.mkdir()
    (game / "game.exe").write_bytes(b"MZ")
    (game / "data.xp3").write_bytes(b"XP3\r\n \x20\x1a\x8b\x67\x01")
    assert AdvhdAdapter(load_settings()).identify(game) is False


def test_a_ws2_script_is_a_plain_text_sidecar_and_the_engine_writes_cp932():
    adapter = AdvhdAdapter(load_settings())
    assert adapter.is_sidecar("01_00.WS2") is True
    assert adapter.is_sidecar("01_00.ks") is False
    assert adapter.writes_cp932() is True
    assert adapter.plain_text() is True
    assert adapter.nothing_to_extract() == NOTHING_TO_EXTRACT
    assert adapter.patch_filename() == ""


def test_part_two_refusals_use_the_exception_each_route_reads(tmp_path):
    """The build route reads a ValueError as "nothing to export"; the install routes read a RuntimeError as a 500."""
    adapter = AdvhdAdapter(load_settings())
    with pytest.raises(RuntimeError, match="not built yet"):
        adapter.export_scripts(tmp_path, {}, {}, tmp_path / "out")
    with pytest.raises(RuntimeError, match="not built yet"):
        adapter.build_patch(tmp_path, tmp_path, tmp_path)
    with pytest.raises(ValueError, match="not built yet"):
        adapter.install_patch(tmp_path, tmp_path, False, None, None)
    with pytest.raises(ValueError, match="not built yet"):
        adapter.uninstall_patch(tmp_path, None, None, False)
```

Append to `backend/tests/api/test_patch_api.py`, beside `test_build_on_a_siglus_project_says_part_two` (import `advhd_game` from `tests.engines.advhd.helpers`):

```python
def test_build_on_an_advhd_project_says_part_two(client, tmp_path):
    """An AdvHD build arrives in part 2, so the route must say so, not answer "nothing_to_export"."""
    game = advhd_game(tmp_path / "advhd", {"Rio1.arc": {"01_00.ws2": b"script"}})
    slug = client.post("/api/projects", json={
        "title": "AdvHD", "game_path": str(game), "game_exe": "AdvHD.exe",
    }).json()["id"]
    r = client.post(f"/api/projects/{slug}/patch/build")
    assert r.status_code == 424
    assert "not built yet" in r.json()["detail"]
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_import.py -v`
Expected: FAIL with `ImportError: cannot import name 'AdvhdAdapter'`.

- [ ] **Step 3: Add the adapter class to `backend/app/engines/advhd/adapter.py`**

```python
class AdvhdAdapter(EngineAdapter):
    """Detection and import. The export, build and install are part 2: they raise `PART_TWO` until then, so a
    project cannot build a patch that silently does nothing."""

    def __init__(self, settings: Settings):
        self.settings = settings

    @classmethod
    def engine_name(cls) -> str:
        return "advhd"

    @classmethod
    def writes_cp932(cls) -> bool:
        return True  # a `.ws2` message is cp932 (1.9.x) or UTF-16LE (2.1.x); both are checked against cp932

    @classmethod
    def plain_text(cls) -> bool:
        return True  # a `.ws2` message is plain: a break is a real CR LF, as in BGI and Artemis

    @classmethod
    def nothing_to_extract(cls) -> str | None:
        return NOTHING_TO_EXTRACT

    def is_sidecar(self, rel: str) -> bool:
        return rel.lower().endswith(".ws2")  # no regions to parse: the export writes it whole

    def patch_filename(self) -> str:
        return ""  # the patch is build/scripts/, one folder per archive

    def identify(self, game_path: Path) -> bool:
        return has_exe(game_path) and bool(advhd_archives(game_path))

    def import_scripts(
        self,
        game_path: Path,
        extracted_dir: Path | None,
        workdir: Path,
        config: dict,
        exclude_archives: frozenset[str],
        encrypted: bool | None,
        first_import: bool = False,
    ) -> ImportResult:
        """Stage every readable pair of the extracted folder, `<archive stem>/<name>.ws2` + `.json`. The folder is what
        the extraction job filled; this only reads it, so no tool runs and no archive is opened. A pair whose JSON is
        missing or unusable is named in `unreadable`; every pair failing is an import failure, since importing nothing
        would orphan every line."""
        found = _scripts_in(extracted_dir)
        if not found:
            raise NeedsExtraction()
        stage = workdir / "source.new"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        unreadable: list[str] = []
        try:
            files = self._stage(stage, extracted_dir, found, unreadable)
            if not files:
                raise ImportFailed("", 0, _nothing_read(unreadable))
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
            raise
        if unreadable:
            logger.warning("Import could not read %d scripts: %s", len(unreadable), ", ".join(unreadable))
        return ImportResult(sorted(files, key=lambda f: f.relative_path), False, unreadable=unreadable)

    def _stage(self, stage: Path, folder: Path, scripts: list[str], unreadable: list[str]) -> list[ExtractedFile]:
        """Write each script and its sidecar at its own path. A script with no usable JSON, or one outside an archive
        folder (part 2 could not tell which archive to repack), is reported, not dropped."""
        files = []
        for rel in scripts:
            entries = _read_entries(folder / f"{rel}.json") if "/" in rel else None
            if entries is None:
                unreadable.append(rel)
                continue
            if not entries:  # read fine, no text: nothing to translate and nothing to patch
                continue
            try:
                messages = _messages(entries)
            except UnknownMarkup as e:  # markup we do not know: never translated around, named instead
                logger.warning("%s: %s", rel, e)
                unreadable.append(rel)
                continue
            data = (folder / rel).read_bytes()
            target = stage / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            (stage / f"{rel}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
            files.append(ExtractedFile(rel, hashlib.sha256(data).hexdigest(), messages))
        return files

    # The build route reads a ValueError as "nothing to export", so the build's refusals are RuntimeErrors (424, with
    # the message); the install routes turn a RuntimeError into a 500, so theirs stay ValueErrors (422).
    def export_scripts(self, workdir, config, messages, out_dir, names=None):
        raise RuntimeError(PART_TWO)

    def build_patch(self, scripts_dir, out_dir, workdir):
        raise RuntimeError(PART_TWO)

    def install_patch(self, patch, game_path, needs_dll, installed_name, installed_sha, installed_files=None):
        raise ValueError(PART_TWO)

    def uninstall_patch(self, game_path, installed_name, installed_sha, installed_dll, installed_files=None):
        raise ValueError(PART_TWO)


def _scripts_in(folder: Path | None) -> list[str]:
    """Every `.ws2` under the extracted folder, as `/`-separated paths relative to it, sorted."""
    if folder is None or not folder.is_dir():
        return []
    return sorted(
        (p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and p.suffix.lower() == ".ws2"),
        key=str.lower,
    )


def _read_entries(path: Path) -> list[dict] | None:
    """The sidecar's entries, or None when the file is missing, is not JSON, or is not a list of dicts that each
    carry a string `message` (the job's output is a file on disk, so it is checked, not trusted)."""
    try:
        entries = json.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError):
        return None
    if not isinstance(entries, list) or not all(isinstance(e, dict) and isinstance(e.get("message"), str) for e in entries):
        return None
    return entries


def _speaker(name: str | None) -> str | None:
    """The entry's name as a speaker tag, or None for a `<@…>` macro: the game substitutes the player's own name
    there, so it is no character, and auto speaker naming would otherwise invent one for it."""
    return None if not name or name.startswith("<@") else name


def _messages(entries: list[dict]) -> list[ExtractedMessage]:
    """One message per entry, `ordinal` being its index. `source_raw` is the masked view (`advhd.markup`): ruby becomes
    a `base《reading》` hint and a `%` code a `[Tn]` token. Markup it does not know raises `UnknownMarkup`. A macro
    speaker is still dialogue; `source_hash` is over the raw entry, macro and markup included, so part 2's stale check
    compares like with like and its export writes them back."""
    return [
        ExtractedMessage(
            i,
            "dialogue" if e.get("name") else "narration",
            _speaker(e.get("name")),
            to_plain(e["message"])[0],
            scn.entry_hash(e.get("name"), e["message"]),
        )
        for i, e in enumerate(entries)
    ]


def _nothing_read(unreadable: list[str]) -> str:
    if not unreadable:
        return "the extracted folder holds no script with any text in it"
    return f"could not read any story script: {', '.join(unreadable[:5])}"
```

Add the imports the class needs at the top of the file (`hashlib`, `json`, `shutil`, `Settings`, `EngineAdapter`, `ExtractedFile`, `ExtractedMessage`, `ImportFailed`, `ImportResult`, `NeedsExtraction`, `scn` from `app.engines.kirikiri`, and `UnknownMarkup`, `to_plain` from `app.engines.advhd.markup`).

- [ ] **Step 4: Register the adapter**

In `backend/app/engines/__init__.py`, import `AdvhdAdapter` and **append** it to the `ADAPTERS` list on `main`, after `SiglusAdapter`:

```python
from app.engines.advhd.adapter import AdvhdAdapter
...
ADAPTERS: list[type[EngineAdapter]] = [
    KirikiriAdapter, BgiAdapter, YurisAdapter, ArtemisAdapter, SiglusAdapter, AdvhdAdapter,
]
```

`extraction_refusal` needs no change: it calls the adapter's own `nothing_to_extract()`. Update the comment above
`ADAPTERS` so it says AdvHD is last because its `.arc` check is the loosest detection.

In `backend/tests/test_patching.py`, `test_every_adapter_declares_plain_text_and_nothing_to_extract` pins each adapter's
`plain_text`; append AdvHD (and import `AdvhdAdapter`). The `wraps_text` line below it already covers AdvHD (every
adapter but Siglus wraps), so it stays as it is:

```python
    assert [cls.plain_text() for cls in (
        KirikiriAdapter, BgiAdapter, YurisAdapter, ArtemisAdapter, SiglusAdapter, AdvhdAdapter,
    )] == [False, True, False, True, True, True]
```

In `backend/tests/engines/siglus/test_plumbing.py`, `test_registered_last` asserts `ADAPTERS[-1] is SiglusAdapter`.
Replace that one line; the rest of the test (a Kirikiri + Siglus folder stays Kirikiri) is unchanged:

```python
    # after Artemis, so no earlier engine's folder is claimed; only AdvHD, the loosest check, comes later
    assert ADAPTERS.index(SiglusAdapter) == ADAPTERS.index(ArtemisAdapter) + 1
```

Import `ArtemisAdapter` there if the file does not already. Add to `test_detect.py` or `test_import.py` the AdvHD side:
`assert ADAPTERS[-1] is AdvhdAdapter`, and a folder holding `SiglusEngine.exe` + `Scene.pck` + a parseable `.arc`
detects as Siglus.

- [ ] **Step 5: Let dump/ counting see a `.ws2`**

In `backend/app/dumping.py`, **append** `.ws2` to both tuples as they stand on `main` (both carry `.ast` and `.lua`
for Artemis, and `SCRIPT_SUFFIXES` also `.ss` for Siglus; do not drop them):

```python
SCRIPT_SUFFIXES = (".ks", ".scn", ".bgi", ".ybn", ".ast", ".lua", ".ss", ".ws2")  # line 17
...
            if path.suffix.lower() in (".bgi", ".ybn", ".ast", ".lua", ".ws2") and sidecar.is_file():  # line 148
```

- [ ] **Step 6: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/ tests/test_patching.py -v`
Expected: PASS, all of Tasks 2–5 and the adapter pins.

- [ ] **Step 7: Run the whole backend suite for regressions**

Run: `cd backend && .venv/bin/python -m pytest -n auto -q`
Expected: PASS. The only failures allowed are the two documented flakes in `docs/known-limits.md`; rerun those alone.

- [ ] **Step 8: Commit**

```bash
git add backend/app/engines/advhd/adapter.py backend/app/engines/__init__.py backend/app/dumping.py backend/tests/engines/advhd/test_import.py backend/tests/test_patching.py backend/tests/engines/siglus/test_plumbing.py backend/tests/api/test_patch_api.py
git commit -m "feat: import an AdvHD project's scripts"
```

---

### Task 6: The extraction job

**Files:**
- Create: `backend/app/advhd_extract.py`
- Modify: `backend/app/api/extract.py` (route an `advhd` project to the new job)
- Test: `backend/tests/engines/advhd/test_extract_job.py`

**Interfaces:**
- Consumes: `extract_scripts`, `Extracted` from Task 4; `script_archives` from Task 3; `bgi_extract.Stopped`, `bgi_extract.job_runner`; `bgi.adapter.named`; `siglus_extract._publish` (builds the tree in `dump.new` and swaps it in; returns False on a Stop); `extracting._import_dump`, `extracting._log`; `cxdec_extract._cleanup`, `_status`.
- Produces:
  - `start_advhd_extract(ctx: ProjectContext, settings: Settings) -> int` — the job id; 409 when a run is active, 409 when the folder has no script archive, 409 when VNTextPatch is missing.
  - `run_advhd_extract(ctx: ProjectContext, settings: Settings, job_id: int) -> None`
  - `WORK = "advhd-work"`

- [ ] **Step 1: Write the failing tests**

`backend/tests/engines/advhd/test_extract_job.py`. The fixtures `faked_tools`, `queue_job`, `run_job` and the helpers
`job_of`, `extracted_dir`, `set_status`, `files_under`, `snapshot` are copied **unchanged** from
`backend/tests/engines/yuris/test_yuris_extract_job.py` except for the job names (`start_advhd_extract`,
`run_advhd_extract`). The module's own `tools` fixture shadows the conftest one and must set `FAKE_VNTEXTPATCH_KNOWN`,
because this fake matches scripts by their bytes.

```python
"""The AdvHD extraction job: our own archive reader and VNTextPatch (a fake, run through the real `_run_tool`) feed a
staged tree that moves into dump/ after the last call, and the shared import follows."""

import hashlib
import json
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import advhd_extract, cxdec_extract as cx, cxdec_process
from app.advhd_extract import run_advhd_extract, start_advhd_extract
from app.bgi_extract import Stopped
from app.core.config import Settings
from app.core.tools import ToolMissing
from app.db.models import Job, JobEvent, Line, Project, ScriptFile
from app.dumping import dump_dir
from app.projects import create_project
from tests.engines.advhd.helpers import FIXTURES, advhd_game

FAKE_VNTEXTPATCH = Path(__file__).parents[2] / "fake_advhd_vntextpatch.py"
SCENE_A = (FIXTURES / "scene_a.ws2").read_bytes()
SCENE_B = (FIXTURES / "scene_b.ws2").read_bytes()
ENTRIES_A = json.loads((FIXTURES / "scene_a.json").read_text(encoding="utf-8"))
EMPTY = b"\x16\x00\x00\x64EMPTY"
BROKEN = b"\x00\x01not a script"
STORY = {"Rio1.arc": {"01_00.ws2": SCENE_A}, "Chip0.arc": {"a.png": b"png"}}


@pytest.fixture
def tools(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_VNTEXTPATCH_KNOWN", str(FIXTURES))
    tool_dir = tmp_path / "tools"
    (tool_dir / "VNTextPatch").mkdir(parents=True)
    (tool_dir / "VNTextPatch" / "VNTextPatch.exe").write_bytes(b"")
    return SimpleNamespace(settings=Settings(tool_dir=tool_dir))


# faked_tools, queue_job, run_job, job_of, extracted_dir, set_status, files_under, snapshot: copied from the Yu-ris file


@pytest.fixture
def make(tmp_path, tools, faked_tools):
    def make(archives):
        game = advhd_game(tmp_path, archives)
        ctx = create_project(tools.settings, title="advhd", game_path=game, extracted_dir=None, game_exe="AdvHD.exe")
        return ctx, game

    return make


def test_a_run_writes_the_tree_sets_extracted_dir_and_imports(make, run_job):
    ctx, game = make(STORY)
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert files_under(dump_dir(ctx)) == ["Rio1/01_00.ws2", "Rio1/01_00.ws2.json", "archives.json"]
    assert json.loads((dump_dir(ctx) / "archives.json").read_text()) == {
        "archives": [{"path": str((game / "Rio1.arc").resolve()), "folder": "Rio1"}]
    }
    assert extracted_dir(ctx) == str(dump_dir(ctx))
    with ctx.Session() as db:
        assert {f.relative_path for f in db.query(ScriptFile).all()} == {"Rio1/01_00.ws2"}
        assert db.query(Line).count() == len(ENTRIES_A)
    assert not (ctx.dir / advhd_extract.WORK).exists()


def test_the_same_name_in_two_archives_lands_in_both_folders(make, run_job):
    ctx, _ = make({"Rio.arc": {"CG.ws2": SCENE_A}, "Rio1.arc": {"CG.ws2": SCENE_B}})
    job, _ = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert (dump_dir(ctx) / "Rio/CG.ws2").read_bytes() == SCENE_A
    assert (dump_dir(ctx) / "Rio1/CG.ws2").read_bytes() == SCENE_B


def test_stop_kills_the_tool_and_leaves_dump_and_extracted_dir(make, queue_job, tools, faked_tools, monkeypatch):
    ctx, _ = make(STORY)
    monkeypatch.setenv("FAKE_VNTEXTPATCH_SLEEP", "30")
    killed, original = [], cxdec_process.kill

    def kill(proc, job):
        killed.append(proc)
        original(proc, job)

    monkeypatch.setattr(cxdec_process, "kill", kill)
    started = threading.Event()
    faked_tools.before = lambda command: started.set()
    job_id = queue_job(ctx)
    thread = threading.Thread(target=run_advhd_extract, args=(ctx, tools.settings, job_id))
    thread.start()
    assert started.wait(10)
    set_status(ctx, job_id, "cancelled")
    thread.join(10)
    assert not thread.is_alive() and killed and killed[0].poll() is not None
    job, events = job_of(ctx, job_id)
    assert job.status == "cancelled"
    assert not [e for e in events if "Internal error" in e.message]  # a Stop is not an error
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None
    assert not (ctx.dir / advhd_extract.WORK).exists()


def test_the_game_folder_is_unchanged(make, run_job):
    ctx, game = make({"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": BROKEN}, "Chip0.arc": {"a.png": b"png"}})
    before = snapshot(game)
    assert run_job(ctx)
    assert snapshot(game) == before


def test_a_re_extraction_replaces_dump_and_keeps_no_old_archive_folder(make, run_job):
    """The import reads every .ws2 under dump/, so a folder of an archive that is gone would import a stale script."""
    ctx, game = make({"Rio.arc": {"CG.ws2": SCENE_B}, "Rio1.arc": {"01_00.ws2": SCENE_A}})
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    (game / "Rio.arc").unlink()
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    assert files_under(dump_dir(ctx)) == ["Rio1/01_00.ws2", "Rio1/01_00.ws2.json", "archives.json"]


def test_start_needs_a_script_archive(make, queue_job):
    ctx, game = make(STORY)
    (game / "Rio1.arc").unlink()  # Chip0.arc is left: an AdvHD game whose archives are all media
    with pytest.raises(HTTPException) as refused:
        queue_job(ctx)
    assert (refused.value.status_code, refused.value.detail) == (409, "no .ws2 script in any .arc archive")
```

The remaining five are the Yu-ris file's tests of the same name, with `STORY` above:

- `test_a_script_with_no_text_keeps_an_empty_sidecar`: an `EMPTY` script gets `Rio1/<name>.ws2.json` holding `[]`.
- `test_an_unreadable_script_is_logged_and_reported_by_the_import_and_not_written`: a `BROKEN` script is named in a `guard` event and is not in `dump/`.
- `test_nothing_readable_ends_done_with_errors_without_importing`: only `BROKEN` scripts; `done_with_errors`, `extracted_dir` None.
- `test_a_cancelled_job_spawns_no_further_tool`: as in the Yu-ris file.
- `test_start_needs_the_bundled_vntextpatch`: `ToolMissing` when `VNTextPatch.exe` is gone.

Yu-ris's `_excluded` tests (`test_our_installed_slot_is_not_read` and its pair) have no counterpart: part 1 installs
nothing. Part 2 adds the equivalent (see "Notes for part 2").

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_extract_job.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.advhd_extract'`.

- [ ] **Step 3: Implement `backend/app/advhd_extract.py`**

The module is `app/yuris_extract.py` with AdvHD's names and its archive record. Write:

```python
"""Extract with bundled tools for an AdvHD game: our own reader unpacks each script archive, VNTextPatch reads each
script, and the pairs land in dump/ for the shared import at `<archive stem>/<name>.ws2` + `.json`, with
`archives.json` naming the archives the build will repack and the folder each one's scripts sit in.

Same shape as the BGI and Yu-ris jobs: stop-aware tool calls, the tree staged first and copied into dump/ only after
the last call, so a Stop or a failure leaves dump/ and the extracted folder as they were. Nothing is written to the
game folder. There is no job deadline: a call that hangs ends at its own 600 s.
"""

import json
import threading
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import update

from app import cxdec_extract as cx
from app.api.projects import _project_lock
from app.bgi_extract import Stopped, job_runner
from app.core.config import Settings
from app.core.tools import tool_path
from app.db.models import Job, Project
from app.db.session import INTERRUPTED_STATUSES
from app.dumping import dump_dir
from app.engines.advhd import extract
from app.engines.advhd.adapter import script_archives
from app.engines.base import ImportFailed
from app.engines.bgi.adapter import named
from app.engines.kirikiri.scn import VNTEXTPATCH
from app.extracting import _import_dump, _log
from app.projects import ProjectContext, check_inputs
from app.queries import active_extract_job_id
from app.siglus_extract import _publish
from app.translation.pipeline import _fails_job_on_error, _finish_job, _locked_job

WORK = "advhd-work"
MANIFEST = "archives.json"
```

`start_advhd_extract` is `start_yuris_extract` with the archive check replaced:

```python
        if not script_archives(game_path):  # reads each archive's index only, so it is cheap inside the request
            raise HTTPException(status_code=409, detail="no .ws2 script in any .arc archive")
```

`_extract` is Yu-ris's without `_excluded` (part 1 installs nothing, so there is no slot of ours to skip):
`extract.extract_scripts(settings, game_path, work / "tmp", <log>, job_runner(ctx, job_id))`, the same `Read N
messages from M scripts` info line and `guard` event for `unreadable`, then `_write_stage`, the cancelled check, and
`if not _publish(stage, dump_dir(ctx), ctx, job_id): return "cancelled", got.unreadable` in place of Yu-ris's
`_copy_tree`. `_publish` swaps the whole tree in, so a re-extraction leaves no stale archive folder or pair behind
(Yu-ris's merge would). `run_advhd_extract` is `run_yuris_extract` with the names changed. `_write_stage`:

```python
def _write_stage(stage: Path, got: extract.Extracted) -> None:
    """The job's folder layout: each script at `<archive stem>/<entry name>` with its JSON beside it (`[]` for a script
    with no text, which the import reads as parsed), and the archive record."""
    stage.mkdir(parents=True, exist_ok=True)
    for key, data in got.scripts.items():
        target = stage / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        (stage / f"{key}.json").write_text(json.dumps(got.entries.get(key, []), ensure_ascii=False), encoding="utf-8")
    record = {"archives": [{"path": str(p.resolve()), "folder": p.stem} for p in got.archives]}
    (stage / MANIFEST).write_text(json.dumps(record), encoding="utf-8")
```

- [ ] **Step 4: Route the request**

In `backend/app/api/extract.py`, `start_cxdec` gains the branch beside the others:

```python
    if engine == 'advhd':
        return {'job_id': _host_action(advhd_extract.start_advhd_extract, ctx, request)}
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_extract_job.py -v`
Expected: PASS, 11 tests.

- [ ] **Step 6: Commit**

```bash
git add backend/app/advhd_extract.py backend/app/api/extract.py backend/tests/engines/advhd/test_extract_job.py
git commit -m "feat: extract an AdvHD game's scripts as a job"
```

---

### Task 7: The frontend shows the engine

**Files:**
- Modify: `frontend/src/components/projects/projectList.ts` (`ENGINE_LABELS`)
- Modify: `frontend/src/context.ts` (`extractsByJob`, the doc comment)
- Modify: `frontend/src/components/projects/GetScriptsPanel.tsx` (the `advhd` branch and its intro)
- Test: `frontend/src/components/projects/GetScriptsPanel.test.tsx`, `frontend/src/components/projects/projectList.test.ts`

**Interfaces:**
- Consumes: nothing new from the backend; the route is already `POST /api/projects/{slug}/extract/cxdec`.
- Produces: an AdvHD project shows the same single-way panel BGI and Yu-ris do, with its own intro line.

- [ ] **Step 1: Write the failing tests**

In `GetScriptsPanel.test.tsx`, add the two tests the BGI and Yu-ris ones have (a test each, `engine: 'advhd'`):

```tsx
test('an AdvHD project gets Extract with bundled tools only', () => {
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { engine: 'advhd', isHost: false, hostActions: false })
  expect(screen.getByRole('button', { name: 'Extract with bundled tools' })).toBeInTheDocument()
  expect(screen.queryByText(/Dump by playing/)).not.toBeInTheDocument()
})

test('an AdvHD extraction needs no host', () => {
  render(<GetScriptsPanel slug="s" onImported={vi.fn()} />, { engine: 'advhd' })
  expect(screen.getByRole('button', { name: 'Extract with bundled tools' })).toBeEnabled()
})
```

In `projectList.test.ts`, the `engine labels` test pins the whole map and still asserts
`ENGINE_LABELS['siglus']` is undefined, a leftover from before the Siglus engine existed: Siglus projects show no
engine label on `main`. Replace both lines with:

```ts
expect(ENGINE_LABELS).toEqual({
  kirikiri: 'Kirikiri', bgi: 'BGI', yuris: 'Yu-ris', artemis: 'Artemis', siglus: 'Siglus', advhd: 'AdvHD',
})
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd frontend && npx vitest run src/components/projects/GetScriptsPanel.test.tsx -t "AdvHD"`
Expected: FAIL — no such button, because `GetScriptsPanel` returns `null` for an unknown engine.

- [ ] **Step 3: Implement**

`projectList.ts`: `siglus: 'Siglus',` and `advhd: 'AdvHD',` in `ENGINE_LABELS`.

`context.ts`: **append** to `extractsByJob` as it stands on `main`, so it becomes `return engine === 'bgi' || engine === 'yuris' || engine === 'artemis' || engine === 'siglus' || engine === 'advhd'`, and the doc comments on `EngineContext` and `extractsByJob` name `advhd`. Add an `extractsByJob('advhd')` case beside the existing ones in its test, if `context` has one.

`GetScriptsPanel.tsx`: add the branch and the intro beside the others:

```tsx
if (engine === 'advhd') return <JobWays slug={slug} onImported={onImported} onFailed={onFailed} autoStart={autoStart} intro={ADVHD_INTRO} />
```

```tsx
const ADVHD_INTRO = "Reads the story scripts out of the game's .arc archives with VNTextPatch and saves each one for import, without running the game. The game folder is not changed."
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd frontend && npx vitest run src/components/projects/GetScriptsPanel.test.tsx src/components/projects/projectList.test.ts`
Expected: PASS.

- [ ] **Step 5: Check the build, the linter and the layout sweep**

Run: `cd frontend && npm run build && npm run lint`
Expected: build passes; lint shows only the three existing `set-state-in-effect` warnings in `GetScriptsPanel.tsx`.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/projects/projectList.ts frontend/src/context.ts frontend/src/components/projects/GetScriptsPanel.tsx frontend/src/components/projects/GetScriptsPanel.test.tsx frontend/src/components/projects/projectList.test.ts
git commit -m "feat: show AdvHD as an engine and offer its extraction"
```

---

### Task 8: Docs and the part's status

**Files:**
- Modify: `AGENTS.md` (engine list, `Project.engine` values, the extraction route, test counts)
- Modify: `docs/handoff-detail.md` (a section for the part)
- Modify: `docs/known-limits.md` (the limits this part proves)
- Modify: `docs/superpowers/plans/2026-10-23-master-plan.md` (the part's row)

- [ ] **Step 1: Record what was built**

In `AGENTS.md`, update the engine layer paragraph (six implementations now, AdvHD registered last, after Siglus) and the data-model table so `Project.engine` reads `kirikiri`, `bgi`, `yuris`, `artemis`, `siglus` or `advhd`, and the extraction route section names the AdvHD job and the `dump/<archive stem>/<name>.ws2` layout. State plainly that **export, build and install are part 2 and raise `PART_TWO`**, so nobody thinks the engine is finished.

In `docs/known-limits.md`, add:

- Two of 虜ノ桜's 151 scripts (`T26_s1_15`, `T26_s4_05`) are a third script preamble VNTextPatch's three disassemblers reject; they hold 35 and 80 dialogue lines and are reported unreadable. Part 2 adds the preamble.
- A `.ws2` message is cp932 on 1.9.x and UTF-16LE on 2.1.x; the tool change makes both readable, and the cp932 build check in part 2 applies to both.
- A message's `{base:reading}` ruby reaches the model as `base《reading》` and is dropped on export, and a `%XS20`-style
  code is a kept `[Tn]` token; any other `{}` or `[]` markup makes the import name that script unreadable (measured:
  11 ruby spans and 2 codes in eromanga, none in 虜ノ桜).
- A `<@…>` speaker name (`<@FIRNAME>`, the player's own name) imports with no speaker: the line is dialogue, auto speaker naming skips it, and the sidecar keeps the macro for part 2's export.
- The same script name in two archives (`Rio.arc` and `Rio1.arc`) is imported twice, once under each archive's folder; whether the game uses only the later one is unmeasured.
- Only the `.arc` container is detected. A `.pfs` game is Artemis's, not this engine's.

In `docs/handoff-detail.md`, add a section: what the container is, the byte-rotation, the measured round-trip, the per-script extraction rule and why (the batch measurement), the `dump/` layout and `archives.json`, Task 1 Step 4's message-content counts and Task 2 Step 5's archive-overlap count, and the tool fork branch and commit.

- [ ] **Step 2: Set the part's status**

In the master plan, add the part under "Built, field check outstanding" with: what part 1 built, the branch name, the spec and plan paths, and the field check (import a real AdvHD game, run a draft, confirm lines and speakers).

- [ ] **Step 3: Commit**

```bash
git add AGENTS.md docs/handoff-detail.md docs/known-limits.md docs/superpowers/plans/2026-10-23-master-plan.md
git commit -m "docs: AdvHD part 1 built"
```

---

## Field check (after Task 8, before part 2)

On the owner's Windows box, with the real server started from `start.bat`:

1. Create a project on `E:\OFFICELOVE\[v53124] Ero Manga Onee-chan…\eromanga`. Expect engine `AdvHD`, and the Get Scripts panel showing only Extract with bundled tools.
2. Run it. Expect `Rio.arc` and `Rio1.arc` logged, 4,636 messages from 26 scripts in `Rio1.arc`, and the import landing lines. `dump/` holds a `Rio/` and a `Rio1/` folder and `archives.json`; Scripts lists files as `Rio1/01_00.ws2`.
3. Check Scripts: speakers show (`林田`), a `<@FIRNAME>` line is dialogue with no speaker, narration has no speaker, breaks are real line breaks. Note any "is in both" log lines.
4. Repeat on 虜ノ桜 and confirm 149 of 151 scripts read and the two odd ones are named in the log.
5. Run a small draft on one file and confirm translated lines appear — the pipeline is engine-neutral, so this is the proof that import fed it correctly. Settings > Characters gains no `<@FIRNAME>` character.

## Notes for part 2

- **Re-extracting after an install.** Install replaces the game's archive with ours, so a later Extract would read our
  translated scripts as source. The part 2 job reads `<name>.tsumugi-orig` in place of `<name>` whenever the archive in
  place is still the hash we wrote, the way Yu-ris's `_excluded` skips its own installed slot.
- **Install with a backup: generalise Siglus's, do not write a third copy.** Siglus already installs one replaced
  archive with `Scene.pck.tsumugi-orig` made once and never overwritten, refuses a file that is neither the original
  nor our last patch, and restores only while the file in place is ours (`siglus/adapter.py` `install_patch`,
  `uninstall_patch`). AdvHD needs the same for N archives keyed in `installed_files`. And `patching.build` now deletes
  the previous build's patch before exporting (`_remove(patch_path(...))`): for AdvHD that is `build/scripts/`, so the
  per-archive folders there are rebuilt from nothing on every build.
- **Build per archive.** A file's `relative_path` starts with its archive's folder, and `archives.json` maps each folder
  back to the archive's path, so the build groups exported scripts by that folder.
- **Markup on export.** The export runs each translated body through `markup.from_plain` with the tokens of that
  entry's raw message (`to_plain(entry["message"])[1]`), as `artemis/adapter.py` does, so `%XS20` comes back and the
  ruby hint is dropped.
- **The macro.** The export writes a `<@…>` name back as it stands (the sidecar has it); only the owner's call after
  the field check changes that.
- **Duplicate names.** If the field check shows the game reads only the later archive's copy of a shared name, part 2
  either skips the earlier copy on import or marks it, and says so in known-limits.
