"""The game exe a row cap build replaces beside the patch's archive slot: `archive_swap`'s rules for one more file.

The install plans the exe and the slot before changing either (`plan_install`, `plan_restore` write nothing), then
`apply`s the exe, copies the archive, and `undo`es the exe when that copy fails, else `finish`es it. An exe swap is
recorded in `installed_files` as `{exe: our hash, exe + ".tsumugi-orig": the game's hash}`.
"""

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from app.engines.archive_swap import (
    BACKUP_SUFFIX,
    backup_of,
    check_install,
    check_uninstall,
    finish_uninstall,
    make_backup,
)
from app.engines.base import InstallConflict
from app.engines.yuris.adapter import _copy_in_place, _sha256

logger = logging.getLogger(__name__)

STALE_EXE = "build the patch again: the build record does not match its exe"
REDO = "import the game again, then build"


@dataclass(frozen=True)
class ExeStep:
    target: Path
    rel: str
    original: str | None  # the game's own exe, as the backup must hash
    source: Path | None = None  # copied into place: our build's exe, or the backup to restore; None writes nothing
    needs_backup: bool = False  # the backup is made by this install, so a failure removes it again
    done_with_backup: bool = False  # the original is back in place, so the backup goes once the install succeeds
    recorded: dict[str, str] = field(default_factory=dict)  # this step's keys in `installed_files`


def _name_only(rel: object) -> bool:
    """An exe sits in the game folder's root: a bare file name, never a path out of it."""
    return isinstance(rel, str) and rel not in ("", ".", "..") and Path(rel).name == rel


def recorded_exe(files: dict[str, str]) -> str | None:
    """The exe an earlier install swapped, from its two keys in `installed_files`, or None."""
    return next((k for k in files if k.lower().endswith(".exe") and k + BACKUP_SUFFIX in files and _name_only(k)),
                None)


def plan_restore(game_path: Path, files: dict[str, str]) -> ExeStep | None:
    """Put back the exe an earlier install swapped (the backup while ours is in place), or None when none was."""
    rel = recorded_exe(files)
    if rel is None:
        return None
    target = game_path / rel
    original = files[rel + BACKUP_SUFFIX]
    restore = check_uninstall(target, files[rel], original, rel)  # refuses an exe we cannot account for
    return ExeStep(target, rel, original, backup_of(target) if restore else None, done_with_backup=True)


def plan_install(built: object, build_dir: Path, game_path: Path, files: dict[str, str]) -> ExeStep | None:
    """The build's exe (its `exe` record, None without one) checked against the game's. Writes nothing."""
    if built is None:  # no row cap: whatever an earlier install put in place goes back
        return plan_restore(game_path, files)
    if (not isinstance(built, dict) or not _name_only(built.get("rel"))
            or not all(isinstance(built.get(k), str) for k in ("original_sha256", "patch_sha256"))):
        raise ValueError(STALE_EXE)
    rel, original, ours = built["rel"], built["original_sha256"], built["patch_sha256"]
    source = build_dir / rel
    if _sha256(source) != ours:
        raise ValueError(STALE_EXE)
    target = game_path / rel
    needs_backup = check_install(target, original, files.get(rel), files.get(rel + BACKUP_SUFFIX), rel,
                                 redo=REDO)  # the import, not an extraction, reads the game's exe
    return ExeStep(target, rel, original, source, needs_backup=needs_backup,
                   recorded={rel: ours, rel + BACKUP_SUFFIX: original})


def apply(step: ExeStep | None) -> bytes | None:
    """Back the exe up (once) and copy `step.source` over it; the exe's bytes before, for `undo`."""
    if step is None or step.source is None:
        return None
    if step.needs_backup:
        make_backup(step.target, step.original)
    try:
        prior = step.target.read_bytes()
        _copy_in_place(step.source, step.target)
    except OSError as e:  # the game is running: the exe is locked
        if step.needs_backup:
            backup_of(step.target).unlink(missing_ok=True)
        raise InstallConflict(f"could not replace {step.rel}: close the game and try again") from e
    return prior


def undo(step: ExeStep | None, prior: bytes | None) -> None:
    """Put back the exe `apply` replaced, and drop a backup it made."""
    if step is None or prior is None:
        return
    staging = step.target.with_name(f"{step.target.name}.part")
    try:
        staging.write_bytes(prior)
        os.replace(staging, step.target)
    except OSError as e:  # the backup stays: it is the only copy of the game's own exe
        staging.unlink(missing_ok=True)
        raise InstallConflict(f"the install failed and could not put the exe back: {step.rel} in the game folder is "
                              f"still our patch; the original is {backup_of(step.target).name}; close the game and "
                              "copy it back by hand") from e
    if step.needs_backup:
        backup_of(step.target).unlink(missing_ok=True)


def finish(step: ExeStep | None) -> None:
    """Once the install succeeded: clear the backup of an exe that is the original again."""
    if step is None or not step.done_with_backup:
        return
    try:
        finish_uninstall(step.target, False, step.original)  # removes the backup only when it is the original
    except OSError as e:  # the folder is already right; a leftover backup must not undo the install's record
        logger.warning("could not remove %s after restoring %s: %s", backup_of(step.target).name, step.rel, e)


def uninstall(step: ExeStep | None) -> None:
    """Restore the exe `plan_restore` checked: the backup moves back in one step, or a hand restore clears it."""
    if step is not None:
        finish_uninstall(step.target, step.source is not None, step.original)
