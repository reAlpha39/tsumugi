"""BGI script extraction: which archives hold story scripts, and reading each script (`engines.bgi.script`).

Every entry in a `BURIKO ARC20` archive is compressed, so the script magic is invisible until an entry is
decompressed. Decompressing an archive's **first** entry is the cheap way to tell a script archive from a media
one; size does not separate them. An archive GARbro cannot read in full is unpacked once by msg-tool (`take`).

Every subprocess goes through the `run` callback, which the caller supplies. That keeps this module testable with fakes:
the extraction job passes a stop-aware runner (Stop and the job deadline kill the tool), and `subprocess_run` is the
plain default, where a hung tool ends at `TOOL_TIMEOUT_S`.
"""

import shutil
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from app import garbro, msg_tool
from app.core.config import Settings
from app.core.proc import ToolStillRunning
from app.core.tools import TOOL_TIMEOUT_S
from app.engines.bgi.adapter import bgi_archives
from app.engines.bgi.script import ScriptError, as_json, read_script

SYSTEM_ARCHIVES = frozenset({"system.arc", "sysprg.arc", "sysgrp.arc"})
SCRIPT_MAGIC = b"BurikoCompiledScript"

# `run(command, cwd)` returns (exit code, output lines). The caller wires this to its stop-aware runner.
Run = Callable[[list[str], Path], "tuple[int, list[str]]"]
Log = Callable[[str], None]


@dataclass(frozen=True)
class Script:
    """A readable story script: its bytes and the entries read from it (`[]` when it has no strings)."""
    data: bytes
    entries: list[dict]


@dataclass(frozen=True)
class Taken:
    """What one tool got out of one archive: its scripts, and the names it could not give (the archive's own name when
    it could not even be listed). `incomplete`: another tool may get more."""
    scripts: dict[str, bytes]
    failed: list[str]
    incomplete: bool = False


@contextmanager
def scratch(work: Path) -> Iterator[Path]:
    """A temporary folder under `work`. It stays when a program that works in it could not be stopped."""
    folder, keep = Path(tempfile.mkdtemp(dir=work)), False
    try:
        yield folder
    except ToolStillRunning:
        keep = True
        raise
    finally:
        if not keep:
            shutil.rmtree(folder, ignore_errors=True)  # the job removes the whole work folder at its end


def take(settings: Settings, archive: Path, work: Path, log: Log, run: Run,
         by_garbro: Callable[..., Taken], by_msg_tool: Callable[..., Taken]) -> Taken:
    """GARbro's result. When that is incomplete, msg-tool unpacks the whole archive once, and GARbro's result fills in
    only what msg-tool did not write; when msg-tool fails too, GARbro's result stands."""
    said: list[str] = []  # held back: msg-tool may still get what GARbro reports as unread
    with scratch(work) as tmp:
        got = by_garbro(settings, archive, tmp, said.append, run)
    if got.incomplete:
        log(f"GARbro could not read all of {archive.name}")
        with scratch(work) as tmp:
            names = msg_tool.unpack(settings, archive, tmp / "out", run, log)
            try:
                other = by_msg_tool(archive, tmp / "out", names, log) if names is not None else None
            except OSError as e:
                log(f"What msg-tool unpacked from {archive.name} could not be read: {e}")
                other = None
        if other is not None:
            written = set(names)
            left = [name for name in got.failed if name != archive.name and name.replace("\\", "/") not in written]
            return Taken({**got.scripts, **other.scripts}, [*other.failed, *left])
    for line in said:
        log(line)
    return got


def _head(path: Path) -> bytes:
    with path.open("rb") as f:  # a media entry in a script archive must not be read whole
        return f.read(len(SCRIPT_MAGIC))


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


def _extract(settings: Settings, archive: Path, names: list[str], cwd: Path, run: Run) -> bool | None:
    """GARbro writes each named entry under `cwd`. False when it failed, None when an error ended a call early: it exits
    0 then, and the last entry it wrote may be cut off."""
    clean = True
    for command in garbro.extract_commands(settings, archive, names):
        returncode, lines = run(command, cwd)
        if returncode != 0:
            return False
        if garbro.extract_failed(returncode, lines):
            clean = None
    return clean


def _is_script(settings: Settings, archive: Path, name: str, cwd: Path, run: Run) -> bool | None:
    """True/False from the entry's magic, None when it could not be extracted."""
    extracted = _extract(settings, archive, [name], cwd, run)
    if extracted is False:
        return None
    try:
        if _head(cwd / _local(name)) == SCRIPT_MAGIC:
            return True
    except OSError:
        return None
    return None if extracted is None else False  # after an error, a file without the magic may be a damaged script


def is_script_archive(settings: Settings, archive: Path, work: Path, run: Run = subprocess_run) -> bool | None:
    """Decompress the archive's first entry and test its magic.

    None when the probe could not run (unlistable archive, unextractable or unsafe entry): that archive is neither a
    script archive nor evidence of a media one, and `extract_scripts` reports it instead of skipping it silently.
    """
    work.mkdir(parents=True, exist_ok=True)
    with scratch(work) as folder:
        names = _list(settings, archive, folder, run)
        if names is None:
            return None
        if not names:
            return False
        if garbro.unsafe_names(names[:1]):
            return None
        return _is_script(settings, archive, names[0], folder, run)


def read_one(data: bytes) -> tuple[list[dict] | None, str]:
    """The script's entries (`[]` when it has no strings) and "", or None and why it cannot be read."""
    try:
        return as_json(read_script(data)), ""
    except ScriptError as error:
        return None, str(error)


def _by_garbro(settings: Settings, archive: Path, folder: Path, log: Log, run: Run) -> Taken:
    probe = is_script_archive(settings, archive, folder, run)
    if probe is None:
        log(f"Could not read {archive.name}; its entries are reported unread")
        return Taken({}, [archive.name], incomplete=True)
    if not probe:
        log(f"Skipped {archive.name}: not a script archive")
        return Taken({}, [])
    names = _list(settings, archive, folder, run)
    if names is None:
        log(f"Could not list {archive.name}; its entries are reported unread")
        return Taken({}, [archive.name], incomplete=True)
    if unsafe := garbro.unsafe_names(names):
        log(f"Skipped {archive.name}: unsafe entry name {unsafe[0]}")
        return Taken({}, unsafe)
    extracted = _extract(settings, archive, names, folder, run)
    if extracted is False:
        # a story archive that will not come out must not look like an archive with nothing in it
        log(f"Could not extract {archive.name}; its {len(names)} entries are reported unread")
        return Taken({}, names, incomplete=True)
    scripts, failed, incomplete = {}, [], extracted is None
    for name in names:
        path = folder / _local(name)
        if path.is_symlink():
            log(f"Skipped {archive.name}/{name}: it is a link")
            failed.append(name)
        elif not path.is_file():  # listed, exit 0, nothing written: it may be a scene, so report it
            log(f"Skipped {archive.name}/{name}: GARbro wrote no file for it")
            failed.append(name)
            incomplete = True
        elif _head(path) == SCRIPT_MAGIC:
            scripts[name] = path.read_bytes()
    log(f"Extracted {len(scripts)} scripts from {archive.name}")
    return Taken(scripts, failed, incomplete)


def _by_msg_tool(archive: Path, folder: Path, names: list[str], log: Log) -> Taken:
    """msg-tool wrote every file already, so each one is tested, not only the first."""
    heads = {name: _head(folder / name) for name in names}
    scripts = {name: (folder / name).read_bytes() for name, head in heads.items() if head == SCRIPT_MAGIC}
    if not scripts:
        log(f"Skipped {archive.name}: not a script archive")
        return Taken({}, [])
    empty = [name for name, head in heads.items() if not head]
    for name in empty:
        log(f"Skipped {archive.name}/{name}: msg-tool wrote an empty file for it")
    log(f"Extracted {len(scripts)} scripts from {archive.name}")
    return Taken(scripts, empty)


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
    failed: list[str] = []  # entries of archives no tool could read or extract
    for archive in bgi_archives(game_path):
        if archive.name.lower() in SYSTEM_ARCHIVES:
            log(f"Skipped {archive.name}: engine and system scripts, not story")
            continue
        got = take(settings, archive, work, log, run, _by_garbro, _by_msg_tool)
        failed.extend(got.failed)
        for name in got.scripts.keys() & taken.keys():
            log(f"{name} in {archive.name} replaces the copy from an earlier archive")
        taken.update(got.scripts)  # the later archive wins

    readable: dict[str, Script] = {}
    unreadable: list[str] = []
    for name, data in taken.items():
        entries, reason = read_one(data)
        if entries is None:
            unreadable.append(name)
            log(f"Could not read {name}: {reason}")
            continue
        readable[name] = Script(data, entries)
    # A failed archive's names are reported only when nothing else supplied them; a name is reported once.
    unreadable.extend(name for name in dict.fromkeys(failed) if name not in taken)
    return readable, list(dict.fromkeys(unreadable))
