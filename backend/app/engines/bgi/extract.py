"""BGI script extraction: which archives hold story scripts, and reading each script with VNTextPatch.

Every entry in a `BURIKO ARC20` archive is compressed, so the script magic is invisible until an entry is
decompressed. Decompressing an archive's **first** entry is the cheap way to tell a script archive from a media
one; size does not separate them.

`extractlocal` is all-or-nothing: one script it cannot read aborts the call and writes no JSON for any file in it
(measured: one bad script cost 24 of 29 scenes). So it is always called on exactly one file.

Every subprocess goes through the `run` callback, which the caller supplies. That keeps this module testable with fakes:
the extraction job passes a stop-aware runner (Stop and the job deadline kill the tool), and `subprocess_run` is the
plain default, where a hung tool ends at `TOOL_TIMEOUT_S`.
"""

import json
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app import garbro
from app.core.config import Settings
from app.core.tools import TOOL_TIMEOUT_S, tool_path
from app.engines.bgi.adapter import bgi_archives
from app.engines.kirikiri.scn import VNTEXTPATCH

SYSTEM_ARCHIVES = frozenset({"system.arc", "sysprg.arc", "sysgrp.arc"})
SCRIPT_MAGIC = b"BurikoCompiledScript"
TOTAL_LINES = "Total lines:"  # the only sign that VNTextPatch read a script and found nothing in it

# `run(command, cwd)` returns (exit code, output lines). The caller wires this to its stop-aware runner.
Run = Callable[[list[str], Path], "tuple[int, list[str]]"]
Log = Callable[[str], None]


@dataclass(frozen=True)
class Script:
    """A readable story script: its bytes and what VNTextPatch read from it (`[]` when it found no strings)."""
    data: bytes
    entries: list[dict]


def _local(name: str) -> Path:
    """An archive entry name as a path under the folder GARbro wrote into."""
    return Path(*name.replace("\\", "/").split("/"))


def _decode(raw: bytes) -> str:
    """A Windows console writes its OEM codepage (cp932 here); newer tools write UTF-8. Entry names are load-bearing,
    so a name that cannot be decoded is kept as raw bytes rather than replaced with U+FFFD: a replacement character
    would match no file on disk and the entry would vanish without being reported."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp932", errors="surrogateescape")


def subprocess_run(command: list[str], cwd: Path) -> tuple[int, list[str]]:
    """The default runner: an argument list, never a shell. A hung tool is skipped, not allowed to end the extraction.
    stderr is merged into stdout because GARbro reports an unreadable archive there and still exits 0."""
    try:
        done = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=TOOL_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return -1, []
    return done.returncode, _decode(done.stdout).splitlines()


def _list(settings: Settings, archive: Path, cwd: Path, run: Run) -> list[str] | None:
    """The archive's entry names, or None when GARbro could not list it. The two must stay distinct: an archive we
    cannot read is reported, not mistaken for one with nothing in it."""
    returncode, lines = run(garbro.list_command(settings, archive), cwd)
    if returncode != 0:
        return None
    if any(garbro.UNKNOWN_FORMAT in line and not garbro.parse_listing([line]) for line in lines):
        return None  # GARbro exits 0 for a format it does not know; only the output says so
    return garbro.parse_listing(lines)

def _extract(settings: Settings, archive: Path, names: list[str], cwd: Path, run: Run) -> bool:
    """GARbro writes each named entry under `cwd`; False when it failed."""
    return all(run(command, cwd)[0] == 0 for command in garbro.extract_commands(settings, archive, names))


def _is_script(settings: Settings, archive: Path, name: str, cwd: Path, run: Run) -> bool | None:
    """True/False from the entry's magic, None when it could not be extracted."""
    if not _extract(settings, archive, [name], cwd, run):
        return None
    path = cwd / _local(name)
    try:
        with path.open("rb") as f:
            return f.read(len(SCRIPT_MAGIC)) == SCRIPT_MAGIC
    except OSError:
        return None


def is_script_archive(settings: Settings, archive: Path, work: Path, run: Run = subprocess_run) -> bool | None:
    """Decompress the archive's first entry and test its magic.

    None when the probe could not run (unlistable archive, unextractable or unsafe entry): that archive is neither a
    script archive nor evidence of a media one, and `extract_scripts` reports it instead of skipping it silently.
    """
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp)
        names = _list(settings, archive, folder, run)
        if names is None:
            return None
        if not names:
            return False
        if garbro.unsafe_names(names[:1]):
            return None
        return _is_script(settings, archive, names[0], folder, run)


def read_one(settings: Settings, bgi_bytes: bytes, work: Path, run: Run = subprocess_run
             ) -> tuple[list[dict] | None, str]:
    """`extractlocal` on exactly one script, in its own folder.

    The parsed JSON; `[]` when it read the script and found no strings; None with the reason when it could not read
    it. VNTextPatch reports a disassembler crash by printing the message and still exiting 0, so the output is the
    only signal — and since 2026-12-05 that message names the opcode and offset it choked on.
    """
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp)
        scn_dir, json_dir = folder / "script", folder / "json"
        scn_dir.mkdir()
        json_dir.mkdir()
        (scn_dir / "script.bgi").write_bytes(bgi_bytes)  # extractlocal only reads the extensions it knows
        command = [str(tool_path(settings, VNTEXTPATCH)), "extractlocal", str(scn_dir), str(json_dir)]
        returncode, lines = run(command, folder)
        path = json_dir / "script.json"
        if path.is_file():
            try:
                return json.loads(path.read_text(encoding="utf-8-sig")), ""
            except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                return None, "VNTextPatch wrote a JSON that cannot be read"  # must not end the whole extraction
        if returncode != 0 or not any(TOTAL_LINES in line for line in lines):
            return None, _message(lines)
        return [], ""


def _message(lines: list[str]) -> str:
    """The tool's own last word on a failure: its output names the file before saying what went wrong."""
    said = [line.strip() for line in lines if line.strip()]
    return said[-1] if said else ""


def extract_scripts(
    settings: Settings, game_path: Path, work: Path, log: Log, run: Run = subprocess_run
) -> tuple[dict[str, Script], list[str]]:
    """Every readable story script by entry name, and the names it could not read.

    Duplicate entry names across archives are resolved by the later archive winning (73 such names in one test game).
    That is an assumption pending the field check: archive load order is unverified, and this follows Kirikiri's
    later-wins convention.
    """
    work.mkdir(parents=True, exist_ok=True)
    taken: dict[str, bytes] = {}
    failed: list[str] = []  # entries of archives GARbro could not read or extract
    for archive in bgi_archives(game_path):
        if archive.name.lower() in SYSTEM_ARCHIVES:
            log(f"Skipped {archive.name}: engine and system scripts, not story")
            continue
        probe = is_script_archive(settings, archive, work, run)
        if probe is None:
            log(f"Could not read {archive.name}; its entries are reported unread")
            failed.append(archive.name)
            continue
        if not probe:
            log(f"Skipped {archive.name}: not a script archive")
            continue
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            folder = Path(tmp)
            names = _list(settings, archive, folder, run)
            if names is None:
                log(f"Could not list {archive.name}; its entries are reported unread")
                failed.append(archive.name)
                continue
            if unsafe := garbro.unsafe_names(names):
                log(f"Skipped {archive.name}: unsafe entry name {unsafe[0]}")
                failed.extend(unsafe)
                continue
            if names and not _extract(settings, archive, names, folder, run):
                # a story archive that will not come out must not look like an archive with nothing in it
                log(f"Could not extract {archive.name}; its {len(names)} entries are reported unread")
                failed.extend(names)
                continue
            scripts = 0
            for name in names:
                path = folder / _local(name)
                if path.is_symlink():
                    log(f"Skipped {archive.name}/{name}: it is a link")
                    failed.append(name)
                    continue
                if not path.is_file():  # listed, exit 0, nothing written: it may be a scene, so report it
                    log(f"Skipped {archive.name}/{name}: GARbro wrote no file for it")
                    failed.append(name)
                    continue
                with path.open("rb") as f:  # a media entry in a script archive must not be read whole
                    if f.read(len(SCRIPT_MAGIC)) != SCRIPT_MAGIC:
                        continue
                if name in taken:
                    log(f"{name} in {archive.name} replaces the copy from an earlier archive")
                taken[name] = path.read_bytes()  # the later archive wins
                scripts += 1
            log(f"Extracted {scripts} scripts from {archive.name}")

    readable: dict[str, Script] = {}
    unreadable: list[str] = []
    for name, data in taken.items():
        entries, reason = read_one(settings, data, work, run)
        if entries is None:
            unreadable.append(name)
            log(f"VNTextPatch could not read {name}" + (f": {reason}" if reason else ""))
            continue
        readable[name] = Script(data, entries)
    # A failed archive's names are reported only when nothing else supplied them; a name is reported once.
    unreadable.extend(name for name in dict.fromkeys(failed) if name not in taken)
    return readable, list(dict.fromkeys(unreadable))
