"""Which scripts are the game's own: the archives, the loose files over them, and what our install put there.

A loose file beats every archive and a higher archive beats a lower one, as in the game. Install puts loose files there,
so an import after an install must read past ours: `installed` (`Project.installed_files`) maps a file's name to the
hash of what we wrote, and `<name>.tsumugi-orig` to the hash of the game's own file where we replaced one.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from app.engines.archive_swap import BACKUP_SUFFIX, original_for_read
from app.engines.base import ImportFailed
from app.engines.nscripter2.archive import Archive, Ns2Error, open_archive
from app.engines.unpack import Unpack, all_failed, no_tools

MARKER = "-- Patched by Tsumugi"  # the first line of every `system.lua` we install
META_FILE = "nscripter2-import.json"  # what the import records beside the staged scripts

_LOOSE = "loose"
_ARCHIVE_NAME = re.compile(r"[0-9]{2}\.ns2")
_SCRIPT_NAME = re.compile(r"root\.lua|system\.lua|[0-9]{2}\.txt")
_NOT_OURS = ("this game folder holds a Tsumugi patch that this project did not install; uninstall it in that project "
             "first, or delete the loose files it added and restore any .tsumugi-orig file")
_CHANGED = ("Tsumugi installed this file and it has been changed since; move it out of the game folder and put the "
            ".tsumugi-orig copy, if there is one, in its place, then try again")
_NO_BACKUP = "the backup of the game's own file is missing or has been changed; restore the game's file, then try again"


@dataclass(frozen=True)
class GameFile:
    name: str  # lower case
    data: bytes
    origin: str  # "loose" or the archive's file name


@dataclass(frozen=True)
class GameFiles:
    files: Mapping[str, GameFile]
    archives: tuple[Path, ...]
    skipped: tuple[str, ...]  # our installed files that were read past


def is_game_folder(folder: Path) -> bool:
    try:
        names = _listing(folder)
    except OSError:
        return False
    return any(_ARCHIVE_NAME.fullmatch(name) for name in names) or {"root.lua", "system.lua"} <= names.keys()


def read_game_files(folder: Path, installed: Mapping[str, str], unpack: Unpack = no_tools) -> GameFiles:
    """`unpack` is asked for the scripts of an archive our reader cannot open."""
    try:
        return _read(_listing(folder), folder, installed, unpack)
    except OSError as error:
        raise ImportFailed("", 0, str(error)) from error


def game_state(game: GameFiles) -> dict:
    """What the import records of the game, and Install holds the folder to."""
    return {
        "archives": [{"name": path.name, "size": path.stat().st_size} for path in game.archives],
        "loose": {name: hashlib.sha256(file.data).hexdigest()
                  for name, file in game.files.items() if file.origin == "loose"},
    }


def _listing(folder: Path) -> dict[str, Path]:
    return {path.name.lower(): path for path in folder.iterdir() if path.is_file()}


def _read(names: Mapping[str, Path], folder: Path, installed: Mapping[str, str], unpack: Unpack) -> GameFiles:
    # Before any backup is judged: that message offers to delete it, and it is the only copy of the game's own file.
    loose = names.get("system.lua")
    if loose and "system.lua" not in installed and loose.read_bytes().startswith(MARKER.encode()):
        raise ImportFailed("system.lua", 0, _NOT_OURS)
    archives = _open_all([names[name] for name in sorted(names) if _ARCHIVE_NAME.fullmatch(name)], unpack)
    held = {name: archive for archive in archives for name in archive.entries if _SCRIPT_NAME.fullmatch(name)}
    files = {name: _from_archive(archive, name) for name, archive in held.items()}
    skipped = []
    # A script can be gone while its backup or our record of it remains, so the loose files alone are not enough.
    candidates = {name.removesuffix(BACKUP_SUFFIX) for name in (*names, *installed)}
    for name in sorted(filter(_SCRIPT_NAME.fullmatch, candidates)):
        path = names.get(name, folder / name)
        if name in installed:
            data, ours = past_our_install(path, names.get(name + BACKUP_SUFFIX), name, installed)
            if ours:
                skipped.append(name)
        elif name in names or name + BACKUP_SUFFIX in names:
            data = original_for_read(path, None, name).read_bytes()
        else:
            continue
        if data is not None:
            files[name] = GameFile(name, data, _LOOSE)
    return GameFiles(files, tuple(archive.path for archive in archives), tuple(skipped))


def past_our_install(path: Path, backup: Path | None, name: str,
                      installed: Mapping[str, str]) -> tuple[bytes | None, bool]:
    """The game's own loose file behind what we installed (None: it had none), and whether ours was in place.

    Not `original_for_read`: it refuses a missing file and takes a backup without checking its hash.
    """
    original = installed.get(name + BACKUP_SUFFIX)
    data = path.read_bytes() if path.is_file() else None
    digest = None if data is None else hashlib.sha256(data).hexdigest()
    if original is not None and digest == original:  # the game's own file is back
        return data, False
    ours = digest == installed[name]
    if data is not None and not ours:
        raise ImportFailed(name, 0, _CHANGED)
    if original is None:
        return None, ours
    kept = backup.read_bytes() if backup is not None else None
    if kept is None or hashlib.sha256(kept).hexdigest() != original:
        raise ImportFailed(name + BACKUP_SUFFIX, 0, _NO_BACKUP)
    return kept, ours


@dataclass(frozen=True)
class _Unpacked:
    """An archive another tool opened, in the shape of `Archive`: only its scripts, by lower-case name."""
    path: Path
    entries: Mapping[str, bytes]

    def read(self, name: str) -> bytes:
        return self.entries[name]


def _open_all(paths: list[Path], unpack: Unpack) -> list[Archive | _Unpacked]:
    archives, failures = [], []
    for path in paths:
        try:
            archives.append(_open(path, unpack))
        except ImportFailed as failed:
            failures.append(failed)
    if failures:
        raise all_failed(failures)
    return archives


def _open(path: Path, unpack: Unpack) -> Archive | _Unpacked:
    try:
        return open_archive(path)
    except Ns2Error as error:
        found = unpack(path, lambda name: bool(_SCRIPT_NAME.fullmatch(name.lower())), str(error))
        return _Unpacked(path, {name.lower(): data for name, data in found.items()})


def _from_archive(archive: Archive | _Unpacked, name: str) -> GameFile:
    try:
        return GameFile(name, archive.read(name), archive.path.name)
    except Ns2Error as error:
        raise ImportFailed(archive.path.name, 0, str(error)) from error
