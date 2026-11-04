# AdvHD engine, part 1: container, detection, extraction and import

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An AdvHD game detects as its own engine, its `*.arc` archives are read by an Extract with bundled tools job that leaves `<name>.ws2` + `<name>.ws2.json` pairs in `dump/`, and the import turns those pairs into `Line` rows — so a 1.9.x or 2.1.x game becomes a project with lines, ready to translate.

**Architecture:** A new `app/engines/advhd/` package holds a pure container reader/writer (`arc.py`), the extraction (`extract.py`, one VNTextPatch call per script behind a `run(command, cwd)` callback) and the adapter (`adapter.py`, detection and import; export/build/install are part 2). `app/advhd_extract.py` is the job, the shape of `app/yuris_extract.py`. The bundled VNTextPatch is rebuilt from the `tsumugi/advhd-wide-strings` branch so 2.1.x scripts read at all.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; the bundled GARbro console and VNTextPatch (tests use fakes); React/TypeScript, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-04-advhd-engine-design.md`. Read it with this plan: it holds every measurement these decisions rest on. Part 2 (export, build, install, the two odd scripts, the patch screen) is a separate plan.

## Global Constraints

- `AdvhdAdapter`: `engine_name()` `"advhd"`, `writes_cp932()` True, `is_sidecar(rel)` True for `.ws2` (case-insensitive), `patch_filename()` `""`, registered in `ADAPTERS` **last** (a folder holding a `.xp3`, a BURIKO archive or a `.ypf` keeps its earlier engine).
- Detection: an `.exe` in the folder root **and** an `*.arc` at the root or one level down whose first 8 bytes parse as this container (non-zero count and index size, and `8 + index_size` within the file). Only the first 8 bytes are read, so a 500 MB media archive is never read whole.
- The container is `[uint32 count][uint32 index_size]`, then per entry `[uint32 size][uint32 offset][UTF-16LE name][NUL NUL]`, payloads from `8 + index_size`. `.ws2` and `.json` payloads are byte-rotated (`b >> 2 | b << 6` to read, `b << 2 | b >> 6` to write); everything else is stored raw. **A rebuild of an unmodified archive is byte-identical** (measured on `Scn.arc` 151 entries and `Rio.arc` 97).
- `extractlocal` is called **once per script, never batched**: a batch is all-or-nothing (measured: 151 scripts batched gave 81 files and 1,236 messages; per script gave 149 files and 15,770).
- Only `.ws2` entries are read. `.json`, `.lua`, `.dat` and media entries are never extracted. The game's `.arc` files are never written in this part.
- Every subprocess is an argument list, never a shell; the job's calls go through `bgi_extract.job_runner` so Stop kills them.
- Owner's rules: tests first (RED, GREEN), each new rule or branch gets a passing and a failing test; immutable updates; small files; commit messages `<type>: <description>`; `git add` explicit paths, never `git add .` or `git commit -a`; never commit `tools/VNTextPatch/names.xml`.
- Kirikiri, BGI and Yu-ris behaviour must not change: their existing tests pass unchanged after every task.
- Test fixtures are invented text, never lines copied from a real game.

## Review Focus

1. **The container read against a hostile archive.** A count or index size that overruns the file, an entry whose `offset + size` passes the end, a truncated UTF-16 name, a name with no terminator, a duplicate name, an empty archive. Expected: `ArcFormatError` naming the reason, never an `IndexError`, a huge allocation or a silent empty read. (Task 2)
2. **Detection that must not misfire.** A folder with `.xp3` + `AdvHD.exe`, a folder with a `.ypf` + an `.arc`, an `.arc` that is a media archive only, an `AdvHD.exe` with no archive, an archive whose header is 8 bytes of a 4-byte file. Expected: the earlier engine wins, or no engine at all; `advhd` only when both facts hold. (Tasks 1, 5)
3. **Extraction that loses or invents scripts.** A script VNTextPatch cannot read (2.1.x before the rebuild, the odd preamble), a script that parses with no text, two archives holding the same script name, an entry name with a backslash or `..`, an archive GARbro cannot list. Expected: unreadable names reported and never written; a silent script yields a `[]` sidecar; the later archive wins with a log line; unsafe names refused; a failed archive logged, not fatal. (Tasks 3, 4)
4. **Stop and failure in the job.** Stop mid-GARbro and mid-VNTextPatch; a failure after some pairs are staged. Expected: the tool dies, `dump/` and `extracted_dir` are unchanged, and no partial tree is published. (Tasks 4, 6)
5. **Import against a broken folder.** A pair whose JSON is missing, not JSON, not a list, or an entry with no `message`; every pair broken; a `.ws2` with no JSON beside it. Expected: the bad ones named in `unreadable`; all of them failing is an import failure, not an empty success. (Task 5)

---

## File Structure

- `backend/app/engines/advhd/__init__.py` — empty, marks the package.
- `backend/app/engines/advhd/arc.py` — the container: `is_arc`, `read_arc`, `write_arc`, `ArcFormatError`, `encrypt`, `decrypt`, `is_script_file`.
- `backend/app/engines/advhd/adapter.py` — `AdvhdAdapter` (detection, import; export/build/install raise `PART_TWO`), `advhd_archives`, `NOTHING_TO_EXTRACT`, the `.ws2`/JSON helpers.
- `backend/app/engines/advhd/extract.py` — `extract_scripts(settings, game_path, work, log, run) -> Extracted`: GARbro listing/extract, then one `extractlocal` per script.
- `backend/app/advhd_extract.py` — `start_advhd_extract`, `run_advhd_extract`: the job, the shape of `yuris_extract.py`.
- `backend/tests/engines/advhd/` — `conftest.py`, `helpers.py`, `test_arc.py`, `test_detect.py`, `test_extract.py`, `test_import.py`, `test_extract_job.py`.
- `backend/tests/fixtures/advhd/` — invented `.ws2` fixtures and their `.json`, built by a helper rather than copied from a game.
- `tools/VNTextPatch/VNTextPatch.Shared.dll` — rebuilt from the fork branch (Task 1).

---

### Task 1: Rebuild the bundled VNTextPatch from the fork

The tool change is already committed (`7718cb4`, branch `tsumugi/advhd-wide-strings` in `D:\Code\oss\VNTranslationTools`). This task gets that build into the repo and records it, so every later task runs against a tool that can read 2.1.x.

**Files:**
- Modify: `tools/VNTextPatch/VNTextPatch.Shared.dll` (replaced by a build)
- Modify: `tools/README.md` (the "Our change" section gains a second entry)
- Test: `backend/tests/test_bundled_tools.py` (the recorded hash)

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

- [ ] **Step 4: Record the new hash and the change**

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

- [ ] **Step 5: Update the pinned hash test**

In `backend/tests/test_bundled_tools.py`, find the assertion that pins `VNTextPatch.Shared.dll`'s sha256 and replace the recorded value with the one from Step 4.

Run: `cd backend && .venv/bin/python -m pytest tests/test_bundled_tools.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add tools/VNTextPatch/VNTextPatch.Shared.dll tools/README.md backend/tests/test_bundled_tools.py
git commit -m "chore: rebuild the bundled VNTextPatch for AdvHD 2.x UTF-16LE scripts"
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
  - `is_arc(path: Path) -> bool` — reads 8 bytes; True when the header parses and `8 + index_size <= file size`.
  - `read_arc(path: Path) -> list[ArcEntry]` — every entry in archive order.
  - `write_arc(target: Path, entries: Sequence[ArcEntry]) -> None` — header, index, payloads; re-encrypts `.ws2`/`.json`.
  - `encrypt(data: bytes) -> bytes`, `decrypt(data: bytes) -> bytes` — the byte-rotate.
  - `is_script_file(name: str) -> bool` — True for `.ws2` and `.json`.

- [ ] **Step 1: Write the failing tests**

`backend/tests/engines/advhd/test_arc.py`:

```python
"""The AdvHD ARC container: header, UTF-16LE index, byte-rotated script payloads."""

import struct

import pytest

from app.engines.advhd.arc import ArcEntry, ArcFormatError, decrypt, encrypt, is_arc, is_script_file, read_arc, write_arc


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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_arc.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.engines.advhd'`.

- [ ] **Step 3: Implement `backend/app/engines/advhd/arc.py`**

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
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Sequence

_HEADER = struct.Struct("<II")
_ENTRY = struct.Struct("<II")
_SCRIPTS = frozenset({".ws2", ".json"})


class ArcFormatError(Exception):
    """The file is not a readable ARC archive."""


@dataclass(frozen=True)
class ArcEntry:
    name: str
    data: bytes  # decoded: the rotation already undone for a script


def is_script_file(name: str) -> bool:
    return Path(name).suffix.lower() in _SCRIPTS


def decrypt(data: bytes) -> bytes:
    return bytes(((b >> 2) | (b << 6)) & 0xFF for b in data)


def encrypt(data: bytes) -> bytes:
    return bytes(((b << 2) | (b >> 6)) & 0xFF for b in data)


def is_arc(path: Path) -> bool:
    """True when the first 8 bytes parse as this container, so a 500 MB media archive is never read whole."""
    try:
        with path.open("rb") as f:
            head = f.read(_HEADER.size)
        if len(head) < _HEADER.size:
            return False
        count, index_size = _HEADER.unpack(head)
        return count > 0 and 8 + index_size <= path.stat().st_size
    except OSError:
        return False


def read_arc(path: Path) -> list[ArcEntry]:
    """Every entry in archive order, payloads decoded."""
    try:
        raw = path.read_bytes()
    except OSError as e:
        raise ArcFormatError(f"cannot read {path.name}: {e}") from e
    if len(raw) < _HEADER.size:
        raise ArcFormatError(f"{path.name} is too small to be an ARC archive")
    count, index_size = _HEADER.unpack_from(raw, 0)
    base = _HEADER.size + index_size
    if base > len(raw):
        raise ArcFormatError(f"{path.name}: index size {index_size} runs past the end of the file")
    entries: list[ArcEntry] = []
    pos = _HEADER.size
    for _ in range(count):
        if pos + _ENTRY.size > base:
            raise ArcFormatError(f"{path.name}: the index ends before its {count} entries")
        size, offset = _ENTRY.unpack_from(raw, pos)
        pos += _ENTRY.size
        end = pos
        while end + 1 < base and raw[end:end + 2] != b"\x00\x00":
            end += 2
        if end + 1 >= base:
            raise ArcFormatError(f"{path.name}: an entry name has no terminator")
        try:
            name = raw[pos:end].decode("utf-16-le")
        except UnicodeDecodeError as e:
            raise ArcFormatError(f"{path.name}: an entry name is not UTF-16") from e
        pos = end + 2
        start, stop = base + offset, base + offset + size
        if stop > len(raw):
            raise ArcFormatError(f"{path.name}: entry {name!r} runs past the end of the file")
        data = raw[start:stop]
        entries.append(ArcEntry(name, decrypt(data) if is_script_file(name) else data))
    if pos != base:
        raise ArcFormatError(f"{path.name}: the index size does not match its entries")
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
Expected: PASS, 9 tests.

- [ ] **Step 5: Prove it against a real archive**

```bash
cd /d/Code/oss/game-translator && backend/.venv/Scripts/python.exe - <<'EOF'
import sys, os
sys.path.insert(0, "backend")
from pathlib import Path
from app.engines.advhd.arc import read_arc, write_arc, is_arc
base = Path(r"E:\OFFICELOVE\虜ノ桜 美しく咲き、淫らに散らされる処女たち ifエロパッチ対応版")
for name in ("Scn.arc", "Rio.arc"):
    p = base / name
    assert is_arc(p), name
    original = p.read_bytes()
    out = Path(os.environ["TEMP"], "rt.arc")
    write_arc(out, read_arc(p))
    print(f"{name:9} {len(read_arc(p)):4} entries  byte-identical={out.read_bytes() == original}")
EOF
```

Expected: both lines print `byte-identical=True`. This is the measured claim from the spec, reproduced through the real module.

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
- Consumes: `is_arc`, `read_arc`, `ArcEntry` from Task 2.
- Produces:
  - `advhd_archives(game_path: Path) -> list[Path]` — every `*.arc` at the root or one level down whose header parses, sorted by path.
  - `script_archives(game_path: Path) -> list[Path]` — those whose entries include at least one `.ws2`.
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
FAKE_GARBRO = Path(__file__).parents[2] / "fake_garbro.py"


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

from app.engines.advhd.arc import ArcEntry, ArcFormatError, is_arc, read_arc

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
    """The archives holding at least one `.ws2`. Media archives are read whole to answer this, so the caller
    keeps the result rather than asking twice."""
    found = []
    for path in advhd_archives(game_path):
        try:
            if any(entry.name.lower().endswith(".ws2") for entry in read_arc(path)):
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
Expected: PASS, 6 tests.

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
- Consumes: `script_archives`, `ArcEntry` from Tasks 2 and 3; `subprocess_run` from `app.engines.bgi.extract`; `TOOL_TIMEOUT_S` from `app.core.tools`.
- Produces:
  - `@dataclass(frozen=True) class Extracted: scripts: dict[str, bytes]; entries: dict[str, list[dict]]; archives: list[Path]; unreadable: list[str]` — keyed by `<archive stem>/<entry name>` (e.g. `Rio1/01_00.ws2`), so two archives holding the same name cannot collide.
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
caller cannot go by the exit code alone.
"""
import json
import os
import sys
from pathlib import Path

EMPTY = b"\x16\x00\x00\x64EMPTY"
FAILED = "Failed to read file"


def main() -> int:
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
"""AdvHD extraction: GARbro lists and unpacks the archives, then one VNTextPatch call per script."""

from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.advhd.extract import extract_scripts
from tests.engines.advhd.helpers import advhd_game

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


def test_the_same_name_in_two_archives_does_not_collide(tools, tmp_path):
    game = advhd_game(tmp_path, {"Rio.arc": {"CG_PAGE.ws2": SCENE_A}, "Rio1.arc": {"CG_PAGE.ws2": SCENE_B}})
    got = extract_scripts(tools.settings, game, tmp_path / "work", lambda _: None, tools.run)
    assert sorted(got.scripts) == ["Rio/CG_PAGE.ws2", "Rio1/CG_PAGE.ws2"]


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

`backend/tests/engines/advhd/conftest.py` (the `tools` fixture, the shape of the BGI one):

```python
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from tests.engines.advhd.helpers import FAKE_GARBRO, FIXTURES

FAKE_VNTEXTPATCH = Path(__file__).parents[2] / "fake_advhd_vntextpatch.py"


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """GARbro and VNTextPatch replaced by fakes through the `run` callback; `calls` records each command."""
    plan = tmp_path / "garbro-plan.json"
    plan.write_text("{}")
    monkeypatch.setenv("FAKE_GARBRO_PLAN", str(plan))
    monkeypatch.setenv("FAKE_VNTEXTPATCH_KNOWN", str(FIXTURES))
    calls = []

    def run(command, cwd):
        calls.append(command)
        script = FAKE_VNTEXTPATCH if "extractlocal" in command else FAKE_GARBRO
        done = subprocess.run(
            [sys.executable, str(script), *command[1:]], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
        )
        return done.returncode, done.stdout.splitlines()

    tool_dir = tmp_path / "tools"
    (tool_dir / "GARbro").mkdir(parents=True)
    (tool_dir / "VNTextPatch").mkdir(parents=True)
    (tool_dir / "GARbro" / "GARbro.Console.exe").write_bytes(b"")
    (tool_dir / "VNTextPatch" / "VNTextPatch.exe").write_bytes(b"")
    return SimpleNamespace(plan=plan, calls=calls, run=run, settings=Settings(tool_dir=tool_dir))
```

- [ ] **Step 4: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_extract.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.engines.advhd.extract'`.

- [ ] **Step 5: Implement `backend/app/engines/advhd/extract.py`**

The module follows `app/engines/bgi/extract.py` for the GARbro calls (`garbro.list_command`, `garbro.parse_listing`, `garbro.unsafe_names`, `garbro.extract_commands`) and `app/engines/yuris/extract.py` for the per-script VNTextPatch call. Write:

```python
"""AdvHD extraction: our own reader lists each archive, GARbro unpacks the scripts, VNTextPatch reads each one.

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
from app.core.tools import TOOL_TIMEOUT_S, tool_path
from app.engines.advhd.adapter import script_archives
from app.engines.advhd.arc import ArcEntry, ArcFormatError, read_arc
from app.engines.base import ImportFailed
from app.engines.bgi.extract import _decode, subprocess_run
from app.engines.kirikiri.adapter import _safe_relative
from app.engines.kirikiri.scn import VNTEXTPATCH

TOTAL_LINES = "Total lines:"  # the only sign the tool parsed a script; it exits 0 either way

Run = Callable[[list[str], Path], "tuple[int, list[str]]"]
Log = Callable[[str], None]


@dataclass(frozen=True)
class Extracted:
    """What an extraction read, keyed `<archive stem>/<entry name>` so two archives cannot collide.
    `entries` is `[]` for a script that parsed with no text; `unreadable` is sorted."""
    scripts: dict[str, bytes]
    entries: dict[str, list[dict]]
    archives: list[Path]
    unreadable: list[str]


def _key(archive: Path, name: str) -> str:
    return f"{archive.stem}/{name}"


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
    work.mkdir(parents=True, exist_ok=True)
    scripts: dict[str, bytes] = {}
    entries: dict[str, list[dict]] = {}
    unreadable: list[str] = []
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
Expected: PASS, 8 tests.

- [ ] **Step 7: Commit**

```bash
git add backend/app/engines/advhd/extract.py backend/tests/engines/advhd/conftest.py backend/tests/engines/advhd/test_extract.py backend/tests/fake_advhd_vntextpatch.py backend/tests/fixtures/advhd/
git commit -m "feat: extract AdvHD scripts one VNTextPatch call at a time"
```

---

### Task 5: The adapter — detection and import

**Files:**
- Modify: `backend/app/engines/advhd/adapter.py` (add the class below the discovery functions)
- Modify: `backend/app/engines/__init__.py` (register it, add its refusal)
- Modify: `backend/app/dumping.py:17` (`SCRIPT_SUFFIXES`)
- Test: `backend/tests/engines/advhd/test_import.py`

**Interfaces:**
- Consumes: `advhd_archives`, `script_archives`, `has_exe`, `NOTHING_TO_EXTRACT`, `PART_TWO` from Task 3.
- Produces:
  - `class AdvhdAdapter(EngineAdapter)` with `engine_name() -> "advhd"`, `writes_cp932() -> True`, `is_sidecar(rel) -> rel.lower().endswith(".ws2")`, `patch_filename() -> ""`, `identify(game_path) -> bool`, `import_scripts(...)` implemented; `export_scripts`, `build_patch`, `install_patch`, `uninstall_patch` raising `ValueError(PART_TWO)`.
  - `extraction_refusal("advhd") == NOTHING_TO_EXTRACT`.

- [ ] **Step 1: Write the failing tests**

`backend/tests/engines/advhd/test_import.py`:

```python
"""AdvHD import: the pairs an extraction job left in dump/, read without a tool call."""

import json
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.advhd.adapter import AdvhdAdapter
from app.engines.base import ImportFailed, NeedsExtraction
from tests.engines.advhd.helpers import advhd_game

FIXTURES = Path(__file__).parents[2] / "fixtures/advhd"
SCENE_A = (FIXTURES / "scene_a.ws2").read_bytes()
ENTRIES_A = json.loads((FIXTURES / "scene_a.json").read_text(encoding="utf-8"))


def dump(tmp_path, pairs):
    """An extracted folder: `<name>.ws2` and its `<name>.ws2.json`."""
    folder = tmp_path / "dump"
    folder.mkdir(exist_ok=True)
    for name, (data, entries) in pairs.items():
        (folder / name).write_bytes(data)
        if entries is not None:
            (folder / f"{name}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    return folder


def run(game, folder, work):
    return AdvhdAdapter(load_settings()).import_scripts(game, folder, work, {}, frozenset(), None)


def test_a_pair_becomes_one_file_with_its_messages(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    got = run(game, dump(tmp_path, {"01_00.ws2": (SCENE_A, ENTRIES_A)}), tmp_path / "w")
    (file,) = got.files
    assert file.relative_path == "01_00.ws2"
    assert [(m.ordinal, m.line_type, m.speaker_raw, m.source_raw) for m in file.messages] == [
        (0, "dialogue", "少女", "「おはよう」"),
        (1, "narration", None, "朝の光が窓から差し込んでいた。"),
        (2, "dialogue", "少女", "「今日は早いのね」"),
    ]
    assert got.unreadable == []


def test_a_missing_json_is_named_and_skipped(tmp_path):
    """One bad pair costs only itself: the good one still imports, and the bad one is named."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    got = run(game, dump(tmp_path, {"01_00.ws2": (SCENE_A, ENTRIES_A), "02_00.ws2": (b"\x16\x00\x00\x64B", None)}),
              tmp_path / "w")
    assert [f.relative_path for f in got.files] == ["01_00.ws2"]
    assert got.unreadable == ["02_00.ws2"]


def test_a_json_that_is_not_a_list_of_entries_is_unreadable(tmp_path):
    folder = tmp_path / "dump"
    folder.mkdir()
    (folder / "01_00.ws2").write_bytes(SCENE_A)
    (folder / "01_00.ws2.json").write_text('{"not": "a list"}', encoding="utf-8")
    got = run(advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}}), folder, tmp_path / "w")
    assert got.unreadable == ["01_00.ws2"]


def test_an_entry_with_no_message_is_unreadable(tmp_path):
    folder = tmp_path / "dump"
    folder.mkdir()
    (folder / "01_00.ws2").write_bytes(SCENE_A)
    (folder / "01_00.ws2.json").write_text('[{"name": "x"}]', encoding="utf-8")
    got = run(advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}}), folder, tmp_path / "w")
    assert got.unreadable == ["01_00.ws2"]


def test_a_folder_with_no_ws2_needs_extraction(tmp_path):
    empty = tmp_path / "dump"
    empty.mkdir()
    with pytest.raises(NeedsExtraction):
        run(advhd_game(tmp_path, {}), empty, tmp_path / "w")


def test_every_pair_failing_is_an_import_failure(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    with pytest.raises(ImportFailed, match="could not read"):
        run(game, dump(tmp_path, {"01_00.ws2": (SCENE_A, None)}), tmp_path / "w")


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


def test_a_ws2_script_is_a_sidecar_and_the_engine_writes_cp932():
    adapter = AdvhdAdapter(load_settings())
    assert adapter.is_sidecar("01_00.WS2") is True
    assert adapter.is_sidecar("01_00.ks") is False
    assert adapter.writes_cp932() is True
    assert adapter.patch_filename() == ""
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
        """Stage every readable pair of the extracted folder. The folder is what the extraction job filled; this only
        reads it, so no tool runs and no archive is opened. A pair whose JSON is missing or unusable is named in
        `unreadable`; every pair failing is an import failure, since importing nothing would orphan every line."""
        found = sorted(
            (p for p in (extracted_dir.iterdir() if extracted_dir and extracted_dir.is_dir() else ())
             if p.suffix.lower() == ".ws2" and p.is_file()),
            key=lambda p: p.name.lower(),
        )
        if not found:
            raise NeedsExtraction()
        stage = workdir / "source.new"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        unreadable: list[str] = []
        try:
            _check_unique_basenames([p.name for p in found])
            files = self._stage(stage, found, unreadable)
            if not files:
                raise ImportFailed("", 0, _nothing_read(unreadable))
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
            raise
        if unreadable:
            logger.warning("Import could not read %d scripts: %s", len(unreadable), ", ".join(unreadable))
        return ImportResult(sorted(files, key=lambda f: f.relative_path), False, unreadable=unreadable)

    def _stage(self, stage: Path, scripts: list[Path], unreadable: list[str]) -> list[ExtractedFile]:
        """Write each script and its sidecar; a script with no usable JSON is reported, not dropped."""
        files = []
        for script in scripts:
            entries = _read_entries(script.with_name(script.name + ".json"))
            if entries is None:
                unreadable.append(script.name)
                continue
            if not entries:  # read fine, no text: nothing to translate and nothing to patch
                continue
            data = script.read_bytes()
            (stage / script.name).write_bytes(data)
            (stage / f"{script.name}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
            files.append(ExtractedFile(script.name, hashlib.sha256(data).hexdigest(), _messages(entries, script.name)))
        return files

    def export_scripts(self, workdir, config, messages, out_dir, names=None):
        raise ValueError(PART_TWO)

    def build_patch(self, scripts_dir, out_dir, workdir):
        raise ValueError(PART_TWO)

    def install_patch(self, patch, game_path, needs_dll, installed_name, installed_sha, installed_files=None):
        raise ValueError(PART_TWO)

    def uninstall_patch(self, game_path, installed_name, installed_sha, installed_dll, installed_files=None):
        raise ValueError(PART_TWO)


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


def _messages(entries: list[dict], rel: str) -> list[ExtractedMessage]:
    """One message per entry, `ordinal` being its index. A `.ws2` message is plain text, so it is kept verbatim; the
    speaker is the entry's `name`, and a `<@…>` macro is kept as the game wrote it (part 2 decides what to export)."""
    return [
        ExtractedMessage(
            i,
            "dialogue" if e.get("name") else "narration",
            e.get("name"),
            e["message"],
            scn.entry_hash(e.get("name"), e["message"]),
        )
        for i, e in enumerate(entries)
    ]


def _nothing_read(unreadable: list[str]) -> str:
    if not unreadable:
        return "the extracted folder holds no script with any text in it"
    return f"could not read any story script: {', '.join(unreadable[:5])}"
```

Add the imports the class needs at the top of the file (`hashlib`, `json`, `shutil`, `Settings`, the base types, `scn`, `_check_unique_basenames`).

- [ ] **Step 4: Register the adapter and its refusal**

In `backend/app/engines/__init__.py`, add `AdvhdAdapter` to `ADAPTERS` **last** and give `extraction_refusal` its branch:

```python
from app.engines.advhd.adapter import NOTHING_TO_EXTRACT as ADVHD_NOTHING_TO_EXTRACT, AdvhdAdapter
...
ADAPTERS: list[type[EngineAdapter]] = [KirikiriAdapter, BgiAdapter, YurisAdapter, AdvhdAdapter]
...
    if adapter is BgiAdapter:
        return NOTHING_TO_EXTRACT
    if adapter is YurisAdapter:
        return YURIS_NOTHING_TO_EXTRACT
    return ADVHD_NOTHING_TO_EXTRACT
```

- [ ] **Step 5: Let dump/ counting see a `.ws2`**

In `backend/app/dumping.py:17`, change `SCRIPT_SUFFIXES` to include `.ws2`:

```python
SCRIPT_SUFFIXES = (".ks", ".scn", ".bgi", ".ybn", ".ws2")
```

and at `dumping.py:140` add `.ws2` to the sidecar-copying tuple so a re-import keeps its JSON:

```python
if path.suffix.lower() in (".bgi", ".ybn", ".ws2") and sidecar.is_file():
```

- [ ] **Step 6: Run the tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/ -v`
Expected: PASS, all of Tasks 2–5.

- [ ] **Step 7: Run the whole backend suite for regressions**

Run: `cd backend && .venv/bin/python -m pytest -n auto -q`
Expected: PASS. The only failures allowed are the two documented flakes in `docs/known-limits.md`; rerun those alone.

- [ ] **Step 8: Commit**

```bash
git add backend/app/engines/advhd/adapter.py backend/app/engines/__init__.py backend/app/dumping.py backend/tests/engines/advhd/test_import.py
git commit -m "feat: import an AdvHD project's scripts"
```

---

### Task 6: The extraction job

**Files:**
- Create: `backend/app/advhd_extract.py`
- Modify: `backend/app/api/extract.py` (route an `advhd` project to the new job)
- Test: `backend/tests/engines/advhd/test_extract_job.py`

**Interfaces:**
- Consumes: `extract_scripts`, `Extracted` from Task 4; `AdvhdAdapter` from Task 5; `bgi_extract.Stopped`, `bgi_extract.job_runner`; `extracting._import_dump`, `extracting._log`; `cxdec_extract._cleanup`, `_status`.
- Produces:
  - `start_advhd_extract(ctx: ProjectContext, settings: Settings) -> int` — the job id; 409 when a run is active, 409 when the folder has no script archive, 409 when VNTextPatch is missing.
  - `run_advhd_extract(ctx: ProjectContext, settings: Settings, job_id: int) -> None`
  - `WORK = "advhd-work"`

- [ ] **Step 1: Write the failing tests**

Copy the shape of `backend/tests/engines/yuris/test_yuris_extract_job.py`, adapting the names. The eight tests this task must have:

```python
"""The AdvHD extraction job: a staged tree published only after the last tool call."""

# test_a_run_writes_the_tree_sets_extracted_dir_and_imports
# test_a_script_with_no_text_keeps_an_empty_sidecar
# test_an_unreadable_script_is_logged_and_reported_and_not_written
# test_nothing_readable_ends_done_with_errors_without_importing
# test_stop_kills_the_tool_and_leaves_dump_and_extracted_dir
# test_a_cancelled_job_spawns_no_further_tool
# test_the_game_folder_is_unchanged
# test_start_needs_a_script_archive
```

Each is written against the `make` / `run_job` fixtures in that file; read it first and copy its fixture bodies, changing `data.ypf` for an `.arc` built with `tests.engines.advhd.helpers.build_arc` and `yst00001.ybn` for `01_00.ws2`.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/engines/advhd/test_extract_job.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.advhd_extract'`.

- [ ] **Step 3: Implement `backend/app/advhd_extract.py`**

The module is `app/yuris_extract.py` with AdvHD's names and its archive record. Write:

```python
"""Extract with bundled tools for an AdvHD game: GARbro unpacks each script archive, VNTextPatch reads each script,
and the pairs `<name>.ws2` + `<name>.ws2.json` land in dump/ for the shared import, with `archives.json` naming the
archives the build will repack.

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
from app.engines.advhd.adapter import AdvhdAdapter
from app.engines.kirikiri.scn import VNTEXTPATCH
from app.extracting import _import_dump, _log
from app.projects import ProjectContext, check_inputs
from app.queries import active_extract_job_id
from app.translation.pipeline import _fails_job_on_error, _finish_job, _locked_job

WORK = "advhd-work"
MANIFEST = "archives.json"
```

`start_advhd_extract` mirrors `start_yuris_extract`, raising `409 "no .ws2 script in any .arc archive"` when
`script_archives(game_path)` is empty. `run_advhd_extract` mirrors `run_yuris_extract`. `_write_stage` writes
`<key's basename>.ws2`, its `.json`, and the manifest:

```python
def _write_stage(stage: Path, got: extract.Extracted) -> None:
    """The job's folder layout: flat pairs, as the import reads a flat folder, plus the archive record."""
    stage.mkdir(parents=True, exist_ok=True)
    for key, data in got.scripts.items():
        name = key.rsplit("/", 1)[-1]
        (stage / name).write_bytes(data)
        entries = got.entries.get(key, [])
        (stage / f"{name}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    record = {"archives": [{"path": str(p.resolve()),
                            "scripts": sorted(k.rsplit("/", 1)[-1] for k in got.scripts if k.startswith(f"{p.stem}/"))}
                           for p in got.archives]}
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
Expected: PASS, 8 tests.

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

In `projectList.test.ts`, extend the engine-label assertion to include `advhd: 'AdvHD'`.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd frontend && npx vitest run src/components/projects/GetScriptsPanel.test.tsx -t "AdvHD"`
Expected: FAIL — no such button, because `GetScriptsPanel` returns `null` for an unknown engine.

- [ ] **Step 3: Implement**

`projectList.ts`: `advhd: 'AdvHD',` in `ENGINE_LABELS`.

`context.ts`: `extractsByJob` becomes `return engine === 'bgi' || engine === 'yuris' || engine === 'advhd'`, and the doc comments on `EngineContext` and `extractsByJob` name `advhd`.

`GetScriptsPanel.tsx`: add the branch and the intro beside the others:

```tsx
if (engine === 'advhd') return <JobWays slug={slug} onImported={onImported} onFailed={onFailed} autoStart={autoStart} intro={ADVHD_INTRO} />
```

```tsx
const ADVHD_INTRO = "Reads the game's .arc archives with GARbro and VNTextPatch and saves each story script for import, without running the game. The game folder is not changed."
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

In `AGENTS.md`, update the engine layer paragraph and the data-model table so `Project.engine` reads `kirikiri`, `bgi`, `yuris` or `advhd`, and the extraction route section names the AdvHD job. State plainly that **export, build and install are part 2 and raise `PART_TWO`**, so nobody thinks the engine is finished.

In `docs/known-limits.md`, add:

- Two of 虜ノ桜's 151 scripts (`T26_s1_15`, `T26_s4_05`) are a third script preamble VNTextPatch's three disassemblers reject; they hold 35 and 80 dialogue lines and are reported unreadable. Part 2 adds the preamble.
- A `.ws2` message is cp932 on 1.9.x and UTF-16LE on 2.1.x; the tool change makes both readable, and the cp932 build check in part 2 applies to both.
- `.pfs` containers (`root.pfs`, `*.pfs.000`) are not detected: only the `.arc` header is.

In `docs/handoff-detail.md`, add a section: what the container is, the byte-rotation, the measured round-trip, the per-script extraction rule and why (the batch measurement), and the tool fork branch and commit.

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
2. Run it. Expect `Rio.arc` and `Rio1.arc` logged, 4,636 messages from 26 scripts in `Rio1.arc`, and the import landing lines.
3. Check Scripts: speakers show (`林田`, `<@FIRNAME>`), narration has no speaker, breaks are real line breaks.
4. Repeat on 虜ノ桜 and confirm 149 of 151 scripts read and the two odd ones are named in the log.
5. Run a small draft on one file and confirm translated lines appear — the pipeline is engine-neutral, so this is the proof that import fed it correctly.
