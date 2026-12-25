"""Put a patched `app.asar` in the game's place, and take it out again.

The game's own archive cannot be got back from anywhere else. It is kept beside ours as `app.asar.tsumugi-orig`, and
nothing here writes over, renames or deletes an archive it has not identified. A cut-off install leaves a state the next
one reads: the new archive is made under a third name, and only renames follow.
"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path

from app.engines.archive_swap import backup_of, check_uninstall, finish_uninstall, require_backup
from app.engines.base import InstallConflict, InstallResult
from app.engines.tyranoscript.asar import AsarError, is_rewrite_of, open_archive, rewrite
from app.engines.tyranoscript.electron import CHECKED, checks_archive
from app.engines.tyranoscript.game_files import ARCHIVE, MARKER, META_FILE, read_marker
from app.engines.yuris.adapter import _is_ours

NO_RECORD = "build the patch again"
CHANGED = "the game's archive changed; import the game again, then build"
PUT_BACK = "put the game's own app.asar back first"
REPACKED = f"app.asar was changed after Tsumugi patched it; {PUT_BACK}"
HELD = "could not change app.asar: close the game and try again"
_STAGING = ".tsumugi-new"


def install(patch: Path, game_path: Path) -> InstallResult:
    """Always made from the game's own archive, so a second install holds nothing of the first."""
    original, files = _read_patch(patch)
    target = game_path / ARCHIVE
    staged = target.with_name(target.name + _STAGING)
    try:
        if checks_archive(game_path):  # the import asks too, but the exe may have been replaced since
            raise InstallConflict(CHECKED)
        source = _own_archive(target, original, patch.parents[1].name)
        try:
            staged.unlink(missing_ok=True)  # before the space is looked at
            _check_space(source, files)
            sha256 = rewrite(source, files, staged)
            _swap(staged, target)
        finally:
            with suppress(OSError):  # or it hides why the install failed
                staged.unlink(missing_ok=True)
    except AsarError as error:
        raise InstallConflict(str(error)) from error
    except OSError as error:
        raise InstallConflict(f"{HELD}\n{error}") from error
    return InstallResult(target.name, sha256, False, {backup_of(target).name: original})


def uninstall(game_path: Path, installed_sha: str | None, installed: Mapping[str, str]) -> None:
    if installed_sha is None:
        return
    target = game_path / ARCHIVE
    recorded = installed.get(backup_of(target).name)
    try:
        restore = check_uninstall(target, installed_sha, recorded, target.name)
        target.with_name(target.name + _STAGING).unlink(missing_ok=True)
        finish_uninstall(target, restore, recorded)
    except OSError as error:
        raise InstallConflict(f"{HELD}\n{error}") from error


def _read_patch(patch: Path) -> tuple[str, dict[str, bytes]]:
    """The hash of the archive the build was made from, and what goes into it, our marker included."""
    try:
        record = json.loads((patch.parent / META_FILE).read_bytes())
        original = record["sha256"]
        files = {record["scripts"][path.name]: path.read_bytes() for path in patch.iterdir()}
    except (OSError, ValueError, KeyError, TypeError):
        raise ValueError(NO_RECORD) from None
    marker = {"project": patch.parents[1].name, "original_sha256": original}
    return original, {**files, MARKER: json.dumps(marker).encode()}


def _own_archive(target: Path, original: str, project: str) -> Path:
    """Where the game's own archive is. The one write is putting it back when nothing has its name.

    Our patch is known by its marker, not by the recorded hash: a cut-off install records nothing.
    """
    backup = backup_of(target)
    if not target.exists():
        require_backup(backup, original, PUT_BACK)
        os.replace(backup, target)
        return target
    try:
        archive = open_archive(target)
    except AsarError as error:
        raise InstallConflict(CHANGED) from error
    if MARKER not in archive.entries:
        if not _is_ours(target, original):
            raise InstallConflict(CHANGED)
        if backup.exists() and not _is_ours(backup, original):
            raise InstallConflict(f"the game folder already has an {backup.name} that is not this game's original; "
                                  "move it out first")
        return target
    owner = read_marker(archive).get("project")
    if not isinstance(owner, str):
        raise InstallConflict(CHANGED)
    if owner != project:
        raise InstallConflict(f'this game has the patch of the project "{owner}"; uninstall it in that project first')
    require_backup(backup, original, PUT_BACK)
    if not is_rewrite_of(archive, open_archive(backup)):
        raise InstallConflict(REPACKED)
    return backup


def _check_space(source: Path, files: Mapping[str, bytes]) -> None:
    needed = source.stat().st_size + sum(map(len, files.values()))
    free = shutil.disk_usage(source.parent).free
    if free < needed:
        raise InstallConflict(f"the game's drive has {free >> 20:,} MB free and the patch needs "
                              f"{-(-needed >> 20):,} MB")


def _swap(staged: Path, target: Path) -> None:
    backup = backup_of(target)
    # Looked at only now: another project on this folder may have installed while the archive was copied.
    first = not backup.exists()
    if first:
        os.replace(target, backup)
    try:
        os.replace(staged, target)
    except OSError as error:
        if first:
            try:
                os.replace(backup, target)
            except OSError:
                raise InstallConflict(f"could not change app.asar, and app.asar is now called {backup.name}; close "
                                      f"the game and use Install, which puts it right\n{error}") from error
        raise
