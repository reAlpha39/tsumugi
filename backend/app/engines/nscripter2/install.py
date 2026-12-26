"""Put the patch's loose files into a game folder, and take them out again.

A loose file beats the archives, so an added script touches nothing the game shipped. A loose script of the game's own
is replaced, with its bytes kept beside it as `<name>.tsumugi-orig` for as long as ours stands there.

Every change is worked out before the first one is made, and a change that fails puts back the ones already made. The
order keeps our `system.lua` in the folder wherever an English script is: without it such a script stops the game.
"""

import hashlib
import json
import os
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path

from app.engines.archive_swap import BACKUP_SUFFIX
from app.engines.base import ImportFailed, InstallConflict, InstallResult
from app.engines.loose_install import _manifest
from app.engines.nscripter2.game_files import (
    _SCRIPT_NAME,
    META_FILE,
    _listing,
    game_state,
    past_our_install,
    read_game_files,
)

CHANGED = "the game's files changed; import the game again, then build"
NO_RECORD = "build the patch again"
UNREADABLE = "could not read the game's files: close the game and try again"
_SYSTEM = "system.lua"
_STAGING = ".tsumugi-new"  # not a name `read_game_files` takes for a script

_Change = tuple[Path, bytes | None]  # a path in the game folder and its new bytes, None to delete it


def install(patch: Path, game_path: Path, installed: Mapping[str, str]) -> InstallResult:
    """A script the last install wrote and this patch no longer holds is removed, or its backup restored."""
    recorded = _recorded_state(patch.parent / META_FILE)
    new = _patch_files(patch)
    try:
        # The patch is loose files: only the names and sizes of the archives matter here, not what is in them.
        game = read_game_files(game_path, installed, lambda *_: {})
        if game_state(game) != recorded:
            raise InstallConflict(CHANGED)
        names = _listing(game_path)
        changes: list[_Change] = []
        files = {}
        for name in sorted(new, key=lambda n: (n != _SYSTEM, n)):
            target = _target(game_path, names, name)
            own = game.files.get(name)
            if own is not None and own.origin == "loose":
                changes += _backup(target, names.get(name + BACKUP_SUFFIX), own.data)
                files[name + BACKUP_SUFFIX] = _sha(own.data)
            changes.append((target, new[name]))
            files[name] = _sha(new[name])
        for name in _installed_scripts(installed):
            if name not in new:
                changes += _removal(game_path, names, name, installed)
    except (ImportFailed, OSError) as error:
        raise _conflict(error) from error
    _apply(changes)
    return InstallResult(f"{len(new)} files", _manifest(files), False, files)


def uninstall(game_path: Path, installed: Mapping[str, str]) -> None:
    """`system.lua` goes last."""
    try:
        names = _listing(game_path)
        changes = [change for name in sorted(_installed_scripts(installed), key=lambda n: (n == _SYSTEM, n))
                   for change in _removal(game_path, names, name, installed)]
    except (ImportFailed, OSError) as error:
        raise _conflict(error) from error
    _apply(changes)


def _conflict(error: ImportFailed | OSError) -> InstallConflict:
    """`read_game_files` wraps a read that failed in `ImportFailed`, whose text would be the system's own."""
    unreadable = isinstance(error, OSError) or isinstance(error.__cause__, OSError)
    return InstallConflict(UNREADABLE if unreadable else str(error))


def _recorded_state(meta: Path) -> dict:
    """The game the built patch was made from, as `game_state` words it."""
    try:
        record = json.loads(meta.read_text(encoding="utf-8"))
        return {"archives": record["archives"], "loose": record["loose"]}
    except (OSError, ValueError, KeyError, TypeError):
        raise ValueError(NO_RECORD) from None


def _patch_files(patch: Path) -> dict[str, bytes]:
    paths = _listing(patch) if patch.is_dir() else {}
    if _SYSTEM not in paths:  # a refused Build leaves no folder, and no patch is without it
        raise ValueError(NO_RECORD)
    return {name: path.read_bytes() for name, path in paths.items() if _SCRIPT_NAME.fullmatch(name)}


def _installed_scripts(installed: Mapping[str, str]) -> list[str]:
    """The recorded names that are scripts; nothing else in the record is ever touched."""
    return sorted(filter(_SCRIPT_NAME.fullmatch, installed))


def _target(folder: Path, names: Mapping[str, Path], name: str) -> Path:
    """The path under the game's own capitals: the file's, or its backup's when the file is gone."""
    if name in names:
        return names[name]
    backup = names.get(name + BACKUP_SUFFIX)
    return folder / (backup.name[:-len(BACKUP_SUFFIX)] if backup else name)


def _backup(target: Path, kept: Path | None, own: bytes) -> list[_Change]:
    if kept is None:
        return [(target.with_name(target.name + BACKUP_SUFFIX), own)]
    if kept.read_bytes() != own:  # never written over
        raise InstallConflict(f"{kept.name} is not the game's own file; move it out first")
    return []


def _removal(folder: Path, names: Mapping[str, Path], name: str, installed: Mapping[str, str]) -> list[_Change]:
    """Take our file out: an added one is deleted, a replaced one gets the game's bytes back before its backup goes."""
    target = _target(folder, names, name)
    kept = names.get(name + BACKUP_SUFFIX)
    own, ours = past_our_install(target, kept, name, installed)
    if name + BACKUP_SUFFIX not in installed:
        return [(target, None)] if ours else []
    changes: list[_Change] = [(target, own)] if _read(target) != own else []
    if kept is not None and kept.read_bytes() == own:
        changes.append((kept, None))
    return changes


def _apply(changes: list[_Change]) -> None:
    done: list[_Change] = []  # each path with the bytes it held before
    for path, data in changes:
        try:
            before = _read(path)
            _put(path, data)
        except BaseException as error:
            lost = _put_back(done)
            if lost:
                raise InstallConflict(f"could not change {path.name}, and could not put back {', '.join(lost)}; "
                                      "close the game and try again. If that is refused, restore any .tsumugi-orig "
                                      "file and delete the other files Tsumugi added") from error
            if isinstance(error, OSError):
                raise InstallConflict(f"could not change {path.name}: close the game and try again") from error
            raise
        done.append((path, before))


def _put_back(done: list[_Change]) -> list[str]:
    """Undo, last first, and name what could not be undone.

    A script and its backup change together: when one cannot be put back the other is left as it is, because it may be
    the only place that still holds the game's bytes. `system.lua` ties them all: ours stays while any other file is
    stuck, and while it is stuck itself the scripts are left as they are, so no English script loses it.
    """
    lost: list[str] = []
    stuck: set[str] = set()
    for path, before in reversed(done):
        script = path.name.lower().removesuffix(BACKUP_SUFFIX)
        if not (script in stuck or _SYSTEM in stuck or script == _SYSTEM and stuck):
            try:
                _put(path, before)
                continue
            except OSError:
                stuck.add(script)
        lost.append(path.name)
    return lost


def _put(path: Path, data: bytes | None) -> None:
    """One step: written beside the target and moved into place, so no half a file is ever under a script's name."""
    if data is None:
        path.unlink(missing_ok=True)
        return
    staging = path.with_name(path.name + _STAGING)
    try:
        with staging.open("wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())  # or a power cut can leave a backup empty once the original is written over
        os.replace(staging, path)
    except BaseException:
        with suppress(OSError):
            staging.unlink(missing_ok=True)
        raise


def _read(path: Path) -> bytes | None:
    return path.read_bytes() if path.is_file() else None


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
