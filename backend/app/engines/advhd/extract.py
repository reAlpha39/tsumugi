"""AdvHD extraction: our own reader unpacks each script archive (`arc.parse_arc`), and one it cannot open goes to
`unpack` (GARbro, then msg-tool). No script is judged here: the import that follows reads them, and says which it could
not.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from app import garbro
from app.engines.advhd.adapter import broken_archive, is_script_entry, script_archives
from app.engines.advhd.arc import ArcEntry, ArcFormatError, parse_arc, read_bytes
from app.engines.base import ImportFailed
from app.engines.kirikiri.adapter import _safe_relative
from app.engines.unpack import Unpack, all_failed, no_tools, none_found

Log = Callable[[str], None]


@dataclass(frozen=True)
class Extracted:
    """What an extraction unpacked. `scripts` is keyed `<archive stem>/<entry name>`: the script's path under dump/, so
    two archives cannot collide. `originals` is the bytes of the file each archive was read from, keyed by archive stem:
    the build repacks from it. `by_tool` names the archives only another tool could open: Build cannot read those."""
    scripts: dict[str, bytes]
    archives: list[Path]
    originals: dict[str, bytes]
    by_tool: list[str] = field(default_factory=list)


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


def extract_scripts(game_path: Path, log: Log, read_from: Callable[[Path], Path] = lambda p: p,
                    known: frozenset[str] = frozenset(), unpack: Unpack = no_tools) -> Extracted:
    """Every `.ws2` of every script archive. An archive that cannot be unpacked is an `ImportFailed`, so nothing is
    written and no line is orphaned. `known` is passed to `script_archives`.

    `read_from` says which file to read for a script archive: the job passes the game's own copy from
    `archive_swap.original_for_read`, because while our patch is installed the archive holds our English.
    """
    archives = script_archives(game_path, known, keep_broken=True)
    _check_unique_stems(archives)
    scripts: dict[str, bytes] = {}
    originals: dict[str, bytes] = {}
    read: list[Path] = []
    wanted = {rel.lower() for rel in known}
    by_tool: list[str] = []
    failures: list[ImportFailed] = []
    first_seen: dict[str, str] = {}  # entry name -> the archive it was first read from
    for archive in archives:
        source = read_from(archive)
        try:
            raw = read_bytes(source)
        except ArcFormatError as e:
            raise broken_archive(archive, e) from e
        try:
            found = [e for e in parse_arc(raw, source.name) if is_script_entry(e.name)]
        except ArcFormatError as e:
            try:
                reason = broken_archive(archive, e).reason
                files = unpack(source, is_script_entry, reason)
                if not files and archive.relative_to(game_path).as_posix().lower() in wanted:
                    raise none_found(archive, reason)
            except ImportFailed as failed:
                failures.append(ImportFailed(archive.name, 0, failed.reason))
                continue
            found = [ArcEntry(name, data) for name, data in files.items()]
            by_tool += [archive.name] if found else []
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
        for entry, rel in zip(found, rels):
            earlier = first_seen.setdefault(rel.lower(), archive.name)
            if earlier != archive.name:
                log(f"{rel} is in both {earlier} and {archive.name}; the import keeps one of them")
            scripts[_key(archive, rel)] = entry.data
        read.append(archive)
        originals[archive.stem] = raw
    if failures:
        raise all_failed(failures)
    if not scripts:
        raise ImportFailed("", 0, "no .ws2 scripts found in any .arc archive")
    return Extracted(scripts, read, originals, by_tool)
