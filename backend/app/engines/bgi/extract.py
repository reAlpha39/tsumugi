"""BGI script extraction: which archives hold story scripts, and reading each script with VNTextPatch.

Every entry in a `BURIKO ARC20` archive is compressed, so the script magic is invisible until an entry is
decompressed. Decompressing an archive's **first** entry is the cheap way to tell a script archive from a media
one; size does not separate them.

`extractlocal` is all-or-nothing: one script it cannot read aborts the call and writes no JSON for any file in it
(measured: one bad script cost 24 of 29 scenes). So it is always called on exactly one file.
"""

import json
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from app import garbro
from app.core.config import Settings
from app.core.tools import TOOL_TIMEOUT_S, run_tool
from app.engines.bgi.adapter import bgi_archives
from app.engines.kirikiri.scn import VNTEXTPATCH

SYSTEM_ARCHIVES = frozenset({"system.arc", "sysprg.arc", "sysgrp.arc"})
SCRIPT_MAGIC = b"BurikoCompiledScript"
TOTAL_LINES = "Total lines:"  # the only sign that VNTextPatch read a script and found nothing in it


def _local(name: str) -> Path:
    """An archive entry name as a path under the folder GARbro wrote into."""
    return Path(*name.replace("\\", "/").split("/"))


def _decode(raw: bytes) -> str:
    """A Windows console writes its OEM codepage (cp932 here); newer tools write UTF-8. Entry names are load-bearing."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp932", errors="replace")


def _run(command: list[str], cwd: Path) -> tuple[int, list[str]]:
    """GARbro's helpers build the whole command, so there is no tool name to look up: an argument list, never a shell."""
    try:
        done = subprocess.run(command, cwd=cwd, capture_output=True, timeout=TOOL_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return -1, []  # a hung archive is skipped and logged, not allowed to end the whole extraction
    return done.returncode, _decode(done.stdout).splitlines()


def _list(settings: Settings, archive: Path, cwd: Path) -> list[str]:
    returncode, lines = _run(garbro.list_command(settings, archive), cwd)
    return garbro.parse_listing(lines) if returncode == 0 else []


def _extract(settings: Settings, archive: Path, names: list[str], cwd: Path) -> bool:
    """GARbro writes each named entry under `cwd`; False when it failed."""
    return all(_run(command, cwd)[0] == 0 for command in garbro.extract_commands(settings, archive, names))


def _is_script(settings: Settings, archive: Path, name: str, cwd: Path) -> bool:
    if not _extract(settings, archive, [name], cwd):
        return True  # unknown, so the extraction attempt reports it unread rather than dropping it silently
    with (cwd / _local(name)).open("rb") as f:
        return f.read(len(SCRIPT_MAGIC)) == SCRIPT_MAGIC


def is_script_archive(settings: Settings, archive: Path, work: Path) -> bool:
    """Decompress the archive's first entry and test its magic. True when the probe cannot be run: an archive this
    tool cannot read is not evidence of a media archive, and `extract_scripts` reports it instead of skipping it."""
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp)
        names = _list(settings, archive, folder)
        if not names:
            return False
        if garbro.unsafe_names(names[:1]):
            return True  # let `extract_scripts` name the unsafe entry
        try:
            return _is_script(settings, archive, names[0], folder)
        except OSError:
            return True


def read_one(settings: Settings, bgi_bytes: bytes, work: Path) -> list[dict] | None:
    """`extractlocal` on exactly one script, in its own folder.

    The parsed JSON; `[]` when it read the script and found no strings; None when it could not read it. VNTextPatch
    reports a disassembler crash by printing the message and still exiting 0, so the output is the only signal.
    """
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp)
        scn_dir, json_dir = folder / "script", folder / "json"
        scn_dir.mkdir()
        json_dir.mkdir()
        (scn_dir / "script.bgi").write_bytes(bgi_bytes)  # extractlocal only reads the extensions it knows
        try:
            done = run_tool(settings, VNTEXTPATCH, ["extractlocal", str(scn_dir), str(json_dir)])
        except subprocess.CalledProcessError:
            return None
        path = json_dir / "script.json"
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8-sig"))
        return [] if TOTAL_LINES in (done.stdout or "") else None


def extract_scripts(
    settings: Settings, game_path: Path, work: Path, log: Callable[[str], None]
) -> tuple[dict[str, bytes], list[str]]:
    """Every readable story script by entry name, and the names VNTextPatch could not read.

    Duplicate entry names across archives are resolved by the later archive winning (73 such names in one test game).
    That is an assumption pending the field check: archive load order is unverified, and this follows Kirikiri's
    later-wins convention.
    """
    work.mkdir(parents=True, exist_ok=True)
    taken: dict[str, bytes] = {}
    failed: list[str] = []  # entries of archives GARbro could not extract
    for archive in bgi_archives(game_path):
        if archive.name.lower() in SYSTEM_ARCHIVES:
            log(f"Skipped {archive.name}: engine and system scripts, not story")
            continue
        if not is_script_archive(settings, archive, work):
            log(f"Skipped {archive.name}: not a script archive")
            continue
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            folder = Path(tmp)
            names = _list(settings, archive, folder)
            if unsafe := garbro.unsafe_names(names):
                log(f"Skipped {archive.name}: unsafe entry name {unsafe[0]}")
                continue
            if names and not _extract(settings, archive, names, folder):
                # a story archive that will not come out must not look like an archive with nothing in it
                log(f"Could not extract {archive.name}; its {len(names)} entries are reported unread")
                failed.extend(names)
                continue
            scripts = 0
            for name in names:
                path = folder / _local(name)
                if not path.is_file() or path.is_symlink():
                    continue
                with path.open("rb") as f:  # a media entry in a script archive must not be read whole
                    if f.read(len(SCRIPT_MAGIC)) != SCRIPT_MAGIC:
                        continue
                taken[name] = path.read_bytes()  # the later archive wins
                scripts += 1
            log(f"Extracted {scripts} scripts from {archive.name}")

    readable: dict[str, bytes] = {}
    unreadable = [name for name in failed if name not in taken]  # a later archive may hold the same name
    for name, data in taken.items():
        entries = read_one(settings, data, work)
        if entries is None:
            unreadable.append(name)
            log(f"VNTextPatch could not read {name}")
            continue
        readable[name] = data
        log(f"Read {len(entries)} messages from {name}")
    return readable, unreadable
