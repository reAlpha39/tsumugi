"""The rules for one archive an engine replaces, and the backup kept beside it.

An engine that ships its text inside one archive per file (Siglus's `Scene.pck`, AdvHD's `Rio.arc` and `Rio1.arc`)
installs by replacing each of those files, and the game's own copy cannot be got back from anywhere else, so it is kept
beside the file as `<name>.tsumugi-orig`. The rules are the same for every such file, and they are the ones that keep a
half-identified game folder safe:

- the backup is made once and never overwritten, so a reinstall swaps only the patch;
- a file that is neither the game's own nor our last patch is refused untouched, because a game update or a second
  project on one folder would otherwise be silently destroyed;
- an uninstall acts only while the file in place is still ours, and clears a backup only when it hashes to the original
  this project recorded.

Every function here is about one file: the caller decides which files exist, checks them all before changing any, and
owns the rollback when a later file refuses. `siglus/adapter.py` is the first user; AdvHD is the second.
"""

import os
from pathlib import Path

from app.engines.base import ImportFailed, InstallConflict
from app.engines.yuris.adapter import _copy_in_place, _is_ours, _sha256

# The original is the one file that cannot be got back, so it is kept beside the file it replaced.
BACKUP_SUFFIX = ".tsumugi-orig"


def backup_of(target: Path) -> Path:
    """The path the game's own copy of `target` is kept at."""
    return target.with_name(target.name + BACKUP_SUFFIX)


def require_backup(backup: Path, original: str | None, reason: str) -> None:
    """The backup must be the original this project recorded, or nothing is touched."""
    if original is None or not _is_ours(backup, original):
        raise InstallConflict(f"{backup.name} is missing or is not the original this project backed up; {reason}")


def check_install(target: Path, original: str, installed_sha: str | None, recorded_original: str | None,
                  label: str, redo: str = "extract and build again") -> bool:
    """Refuses a `label` that is not the game's or our last patch; True when the backup is still to be made.

    `original` is the hash the build says it was made from, `installed_sha` the hash of the patch we installed last
    time (None on a first install) and `recorded_original` the hash install recorded for the backup. `redo` is what
    the owner does to refresh the original (an engine that reads it at import says so). Writes nothing.
    """
    current = _sha256(target)
    if installed_sha is not None and current == installed_sha:  # ours: only the patch changes
        if original != recorded_original:
            raise InstallConflict(f"this patch was built from a different {label} than the one this project "
                                  f"backed up; {redo}")
        require_backup(backup_of(target), recorded_original, "restore it by hand before installing again")
        return False
    if current != original:
        raise InstallConflict(f"the {label} in the game folder is neither the one this patch was built from nor "
                              f"our last patch; the game may have been updated: {redo}")
    # the first install, or the original put back by hand
    backup = backup_of(target)
    if backup.exists() and not _is_ours(backup, original):  # never overwritten
        raise InstallConflict(f"the game folder already has a {backup.name} that is not this game's "
                              f"{label}; move it out first")
    return not backup.exists()


def make_backup(target: Path, original: str | None) -> None:
    """Copy the game's own file beside it, keeping the copy only when it hashes to `original`."""
    backup = backup_of(target)
    _copy_in_place(target, backup)
    if not _is_ours(backup, original):  # a full disk, a scanner: the copy is not what we asked for
        backup.unlink(missing_ok=True)  # or every later install refuses a backup it cannot explain
        raise InstallConflict(f"could not back up {target.name} as {backup.name}; nothing was changed")


def check_uninstall(target: Path, installed_sha: str, recorded_original: str | None, label: str) -> bool:
    """True when the file in place is still our patch and the backup can be restored; False when the original was put
    back by hand; `InstallConflict` naming `label` for a file we cannot account for. Writes nothing."""
    backup = backup_of(target)
    current = _sha256(target)
    if current == installed_sha:  # still our patch: the original goes back
        require_backup(backup, recorded_original, "nothing was changed")
        return True
    if recorded_original is not None and current == recorded_original:  # the owner put the original back by hand
        return False
    raise InstallConflict(f"the {label} in the game folder is not the patch we installed; nothing was changed")


def finish_uninstall(target: Path, restore: bool, recorded_original: str | None) -> None:
    """Put the original back, or clear the backup only when it is ours to clear."""
    backup = backup_of(target)
    if restore:
        os.replace(backup, target)  # restore and delete the backup in one step
    elif _is_ours(backup, recorded_original):
        backup.unlink()  # ours to clear, so the project can forget the install


def original_for_read(target: Path, installed_sha: str | None, label: str) -> Path:
    """The game's own `label` for an extraction to read: the backup while our patch is in place, else the file itself.

    A backup beside a file that is neither the recorded patch nor the backup's own bytes means the folder holds a patch
    this project has no record of (a second project on one game folder, a restored `project.db`): reading the file would
    extract our English and orphan every Japanese line, so it refuses instead. The owner who put the original back by
    hand has a file equal to the backup, and that is read as it is.
    """
    backup = backup_of(target)
    if _is_ours(target, installed_sha):
        if not backup.is_file():
            raise ImportFailed("", 0, f"the game's {label} is our patch and its backup is missing; "
                                      "uninstall or restore the original first")
        return backup
    if backup.is_file() and not _is_ours(target, _sha256(backup)):  # a patch nothing in the record explains
        # Three ways out, because a leftover backup can sit beside a legitimately different file (an official update
        # after an old project, a copy the owner made): restoring it then would put a stale archive back.
        raise ImportFailed("", 0, f"the game folder holds a {label} this project has no record of, with "
                                  f"{backup.name} beside it; uninstall the patch, restore the original "
                                  f"{label}, or delete the backup, first")
    return target
