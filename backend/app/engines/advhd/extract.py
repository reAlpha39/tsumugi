"""AdvHD extraction: our own reader unpacks each script archive (`arc.parse_arc`), VNTextPatch reads each script.

No GARbro call: the container is ours, so the script bytes come straight out of the archive.

One `extractlocal` call per script, never a batch: a batch is all-or-nothing, so one script the tool cannot read
costs every script in it (measured on a real game: 151 scripts batched gave 81 JSON files and 1,236 messages,
against 149 files and 15,770 messages one call each).

Every subprocess goes through the `run` callback, which the caller supplies: the job passes a stop-aware runner, and
`subprocess_run` is the plain default, where a hung tool ends at `TOOL_TIMEOUT_S`.
"""

import json
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from app import garbro
from app.core.config import Settings
from app.core.tools import tool_path
from app.engines.advhd.adapter import script_archives
from app.engines.advhd.arc import ArcFormatError, is_script_file, parse_arc, read_bytes
from app.engines.advhd.reader import READERS, Readers, is_readers_line, parse_readers, pinned_settings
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
    reader: str = ""  # the game's script reader: every script is read, and later written, with it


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


@dataclass(frozen=True)
class Read:
    """One script's read: `entries` is None when no reader read it, `message` the tool's own words then."""
    entries: list[dict] | None
    readers: Readers | None
    message: str = ""


def _read_one(settings: Settings, rel: str, data: bytes, work: Path, run: Run) -> Read:
    """`extractlocal` on exactly one script: its entries (`[]` when it parsed with no text) and the readers that
    reached its end. A script that read but names no reader means the bundled DLL predates the readers line."""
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
            return Read(None, None, _tool_message(output, {name}))
        readers = parse_readers(output)
        if readers is None:
            raise ImportFailed(rel, 0, "VNTextPatch read the script but did not say which reader it used: the bundled "
                                       "VNTextPatch.Shared.dll is too old")
        path = json_dir / f"{Path(name).stem}.json"
        if not path.is_file():
            return Read([], readers)
        try:
            entries = json.loads(path.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError, OSError):
            return Read(None, None, f"{name}: VNTextPatch wrote an unreadable JSON")
        if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
            return Read(None, None, f"{name}: VNTextPatch wrote a JSON that is not a list of entries")
        return Read(entries, readers)


def _tool_message(output: str, filenames: set[str]) -> str:
    """The tool's own error line: its output lists the files it looked at before saying what went wrong."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    reason = [line for line in lines if not line.endswith((".ws2", ".scn")) and line not in filenames
              and not is_readers_line(line)]
    return "; ".join(reason) or "VNTextPatch read no script"


_SHOWN = 5  # names a message lists before "and n more"


def _names(keys: list[str]) -> str:
    return ", ".join(keys[:_SHOWN]) + (f" and {len(keys) - _SHOWN} more" if len(keys) > _SHOWN else "")


def choose_reader(voters: dict[str, Readers], with_text: dict[str, Readers]) -> tuple[str, bool]:
    """The game's reader and whether it was measured. `voters` (scripts with text that exactly one reader accepts)
    must agree on one reader: two readers is an `ImportFailed` naming the scripts and readers. With no voter the
    reader is a fallback: the first reader (VNTextPatch's own order) that accepts every script of `with_text`, the
    one the tool picks today. No such reader, or no script with text, is an `ImportFailed`: nothing is guessed."""
    by_reader: dict[str, list[str]] = {}
    for key, readers in voters.items():
        by_reader.setdefault(readers.used, []).append(key)
    if len(by_reader) > 1:
        seen = "; ".join(f"{reader}: {_names(keys)}" for reader, keys in sorted(by_reader.items()))
        raise ImportFailed("", 0, f"the scripts only one reader accepts do not agree on one reader ({seen}); "
                                  "nothing was extracted")
    if by_reader:
        return next(iter(by_reader)), True
    shared = set.intersection(*(set(r.accepted) for r in with_text.values())) if with_text else set()
    if not shared:
        seen = _names([f"{key} ({', '.join(r.accepted)})" for key, r in sorted(with_text.items())])
        raise ImportFailed("", 0, "no script with text is accepted by exactly one reader and no one reader accepts "
                                  f"them all, so the game's reader cannot be told{': ' + seen if seen else ''}; "
                                  "nothing was extracted")
    return min(shared, key=READERS.index), False


def _read_again(settings: Settings, reader: str, redo: list[str], scripts: dict[str, bytes], work: Path,
                run: Run) -> dict[str, Read]:
    """Reads each of `redo` with `reader` pinned in a copy of the tool folder, made once and removed whatever happens.
    A script the pin cannot read is absent from the result."""
    pinned, stage = pinned_settings(settings, reader, work)
    try:
        again = {key: _read_one(pinned, key, scripts[key], work, run) for key in redo}
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return {key: got for key, got in again.items() if got.entries is not None}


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
    first: dict[str, Readers] = {}  # script key -> the readers that reached its end in pass 1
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
            got = _read_one(settings, rel, entry.data, work, run)
            if got.entries is None:
                log(f"{rel} could not be read: {got.message}")
                unreadable.append(key)
                continue
            scripts[key] = entry.data
            entries[key] = got.entries
            first[key] = got.readers
            kept = True
        if kept:
            originals[archive.stem] = raw
    if not scripts:
        raise ImportFailed("", 0, f"could not read any story script: {', '.join(unreadable[:5]) or 'no .ws2 entries'}")
    reader = _pin_game_reader(settings, first, scripts, entries, work, run, log)
    return Extracted(scripts, entries, archives, sorted(unreadable), originals, reader)


def _pin_game_reader(settings: Settings, first: dict[str, Readers], scripts: dict[str, bytes],
                     entries: dict[str, list[dict]], work: Path, run: Run, log: Log) -> str:
    """Picks the game's reader and reads again, pinned, every script pass 1 read with another. `entries` is updated
    in place. A script the game's reader cannot read keeps its pass-1 read: dropping it would orphan its lines."""
    with_text = {key: r for key, r in first.items() if entries[key]}
    voters = {key: r for key, r in with_text.items() if len(r.accepted) == 1}
    reader, measured = choose_reader(voters, with_text)
    if measured:
        log(f"The game's script reader is {reader}: {len(voters)} scripts decide it")
    else:
        log(f"The game's script reader is {reader}, a fallback, not measured: no script is accepted by exactly one "
            f"reader, so it is the first reader that accepts every script with text ({_names(sorted(with_text))})")
    redo = sorted(key for key, r in first.items() if r.used != reader)
    if not redo:
        return reader
    again = _read_again(settings, reader, redo, scripts, work, run)
    for key in sorted(k for k in redo if k not in again):
        if entries[key]:
            log(f"{key} cannot be read by {reader}; kept as {first[key].used} read it. A Build that includes a "
                "translated line of it will refuse")
        else:
            log(f"{key} has no text and {reader} cannot read it; left as {first[key].used} read it")
    for key in sorted(k for k, got in again.items() if len(got.entries) < len(entries[k])):
        log(f"{key}: {reader} read {len(again[key].entries)} entries and {first[key].used} read {len(entries[key])}; "
            f"kept the {first[key].used} read")
        del again[key]  # replacing it could orphan lines on import
    for key, got in again.items():
        entries[key] = got.entries
    if again:
        log(f"Read again with {reader}: {_names(sorted(again))}")
    return reader
