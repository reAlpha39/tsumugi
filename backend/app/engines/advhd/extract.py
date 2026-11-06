"""AdvHD extraction: our own reader unpacks each script archive (`arc.parse_arc`), VNTextPatch reads each script.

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
from dataclasses import dataclass, field
from pathlib import Path

from app import garbro
from app.core.config import Settings
from app.core.tools import tool_path
from app.engines.advhd.adapter import script_archives
from app.engines.advhd.arc import ArcFormatError, is_script_file, parse_arc, read_bytes
from app.engines.advhd.reader import is_readers_line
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
    cannot collide. `entries` is `[]` for a script that parsed with no text; `unreadable` is sorted. `originals` is the
    bytes of the file each script archive was read from, keyed by archive stem: the build repacks from it, and an
    archive whose every script was unreadable is not in it, since there is nothing to put in it."""
    scripts: dict[str, bytes]
    entries: dict[str, list[dict]]
    archives: list[Path]
    unreadable: list[str]
    originals: dict[str, bytes] = field(default_factory=dict)


def _key(archive: Path, name: str) -> str:
    return f"{archive.stem}/{name}"


def _unsafe_segment(name: str) -> bool:
    """A part Win32 would strip to nothing (`a.`, `a `), which makes two different entry names one file."""
    return any(part != part.rstrip(" .") for part in name.split("/"))


def _check_unique_keys(keys: list[tuple[str, str]]) -> None:
    """`(key, entry name)` per script. Two entries of one archive that map to one key would silently replace each
    other: Windows reads `a\\b.ws2` and `a/b.ws2` as one path and compares case-insensitively."""
    seen: dict[str, str] = {}
    for key, name in keys:
        other = seen.setdefault(key.lower(), name)
        if other != name:
            raise ImportFailed(name, 0, f"{other!r} and {name!r} would both be written as {key}")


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
    reason = [line for line in lines if not line.endswith((".ws2", ".scn")) and line not in filenames
              and not is_readers_line(line)]
    return "; ".join(reason) or "VNTextPatch read no script"


def extract_scripts(settings: Settings, game_path: Path, work: Path, log: Log, run: Run = subprocess_run,
                    read_from: Callable[[Path], Path] = lambda p: p) -> Extracted:
    """Every readable `.ws2` of every script archive, one tool call each.

    An entry VNTextPatch cannot read is skipped and named in `unreadable` (logged with the tool's message), because
    one bad scene must not cost the run. A run that reads nothing at all is an `ImportFailed`, not an extraction of
    nothing: it means the archives hold no script or the tool cannot read this generation.

    `read_from` says which file to read for a script archive: the job passes the game's own copy from
    `archive_swap.original_for_read`, because while our patch is installed the archive holds our English.
    """
    archives = script_archives(game_path)
    if not archives:
        raise ImportFailed("", 0, "no .ws2 scripts found in any .arc archive")
    _check_unique_stems(archives)
    work.mkdir(parents=True, exist_ok=True)
    scripts: dict[str, bytes] = {}
    entries: dict[str, list[dict]] = {}
    originals: dict[str, bytes] = {}
    unreadable: list[str] = []
    first_seen: dict[str, str] = {}  # entry name -> the archive it was first read from
    for archive in archives:
        source = read_from(archive)
        try:
            raw = read_bytes(source)
            found = [e for e in parse_arc(raw, source.name) if e.name.lower().endswith(".ws2")
                     and is_script_file(e.name)]
        except ArcFormatError as e:
            log(f"{archive.name} could not be read: {e}")
            unreadable.append(archive.name)
            continue
        if not found:
            continue
        unsafe = garbro.unsafe_names([e.name for e in found])
        if unsafe:
            raise ImportFailed(unsafe[0], 0, f"unsafe entry name in {archive.name}")
        rels = [_safe_relative(e.name.replace("\\", "/")) for e in found]
        stripped = [rel for rel in rels if _unsafe_segment(rel)]
        if stripped:
            raise ImportFailed(stripped[0], 0, f"unsafe entry name in {archive.name}: a part ends in a dot or a space")
        _check_unique_keys([(_key(archive, rel), e.name) for rel, e in zip(rels, found)])
        log(f"{archive.name}: {len(found)} scripts")
        kept = False
        for entry, rel in zip(found, rels):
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
            kept = True
        if kept:
            originals[archive.stem] = raw
    if not scripts:
        raise ImportFailed("", 0, f"could not read any story script: {', '.join(unreadable[:5]) or 'no .ws2 entries'}")
    return Extracted(scripts, entries, archives, sorted(unreadable), originals)
