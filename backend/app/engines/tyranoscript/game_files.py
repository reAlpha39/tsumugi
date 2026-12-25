"""Which `app.asar` is the game's own.

Install puts a patched archive in its place, which holds `tsumugi.json`, and keeps the game's own beside it as
`app.asar.tsumugi-orig`. An import must read the game's own, or it would take our English for the source. A backup beside
an archive without that file is left alone: the game may have been updated since.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.engines.archive_swap import backup_of
from app.engines.base import ImportFailed
from app.engines.tyranoscript.asar import Archive, AsarError, open_archive
from app.engines.yuris.adapter import _is_ours

ARCHIVE = "resources/app.asar"
META_FILE = "tyranoscript-import.json"  # the import record, in `source/`
MARKER = "tsumugi.json"  # in our patched archive only: {"project": ..., "original_sha256": ...}

_FIRST_SCENE = "data/scenario/first.ks"
_PLUGIN = "tyrano/plugins/kag/"
_NO_ORIGINAL = ("this archive is a Tsumugi patch, and app.asar.tsumugi-orig is missing or is not the original; "
                "put the game's own app.asar back first")


def is_game_folder(folder: Path) -> bool:
    try:
        names = open_archive(folder / ARCHIVE).entries
    except (OSError, ValueError):
        return False
    return _FIRST_SCENE in names and any(name.startswith(_PLUGIN) for name in names)


def open_game(folder: Path) -> Archive:
    path = folder / ARCHIVE
    try:
        archive = open_archive(path)
        if MARKER not in archive.entries:
            return archive
        backup = backup_of(path)
        if not _is_ours(backup, _original_sha256(archive)):
            raise ImportFailed(ARCHIVE, 0, _NO_ORIGINAL)
        original = open_archive(backup)
        if MARKER in original.entries:  # the hash matches, but the backup is a patch of ours itself
            raise ImportFailed(ARCHIVE, 0, _NO_ORIGINAL)
        return original
    except (OSError, AsarError) as error:
        raise ImportFailed(ARCHIVE, 0, str(error)) from error


def _original_sha256(patch: Archive) -> str | None:
    """The hash our marker records, or None when the marker cannot be read."""
    try:
        marker = json.loads(patch.read(MARKER))
    except (ValueError, RecursionError):
        return None
    sha256 = marker.get("original_sha256") if isinstance(marker, dict) else None
    return sha256 if isinstance(sha256, str) else None
