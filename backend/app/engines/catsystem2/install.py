"""Put `patch.int` into a game folder as one more `updateNN.int`, and take it out again.

The patch gets the number above the game's highest, so it wins over every update the game has. No file the game shipped
is written over, renamed or deleted: the only archive ever removed is the one this project recorded, while its hash is
still ours.
"""

import json
import re
from pathlib import Path

from app.engines.base import InstallConflict, InstallResult
from app.engines.catsystem2.kif import OUR_KEY_SEED, KifError, key_seed_of
from app.engines.yuris.adapter import _copy_in_place, _is_ours, _sha256

META_FILE = "catsystem2-meta.json"  # in workdir/source, and copied beside the built patch
SCENE = "scene.int"
UPDATE_NAME = re.compile(r"update([0-9]{2})\.int", re.IGNORECASE)
_HIGHEST = 99
CHANGED = "the game's archives changed; import the game again, then build"
NO_NUMBER = "the game folder already has update99.int, so no higher number is left"
NO_RECORD = "build the patch again"


def _number(path: Path) -> int | None:
    match = UPDATE_NAME.fullmatch(path.name)
    return int(match[1]) if match else None


def _ours(game_path: Path, name: str | None, sha: str | None) -> Path | None:
    """The archive this project installed, if it is still the file we wrote.

    The recorded name is only ever matched against the folder's own listing, never joined onto a path.
    """
    if name is None or not UPDATE_NAME.fullmatch(name):
        return None
    return next((p for p in game_path.iterdir()
                 if p.name.lower() == name.lower() and not p.is_symlink() and _is_ours(p, sha)), None)


def _recorded_archives(meta: Path) -> dict[str, int]:
    """The name and size of every archive the built patch was made from."""
    try:
        record = json.loads(meta.read_bytes())
        return {a["name"].lower(): int(a["size"]) for a in record["archives"]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ValueError(NO_RECORD) from None


def _game_archives(game_path: Path, ours: Path | None) -> dict[str, int]:
    """`scene.int` and every update that is the game's own, as the import counts them."""
    archives = {}
    for path in game_path.iterdir():
        is_update = _number(path) is not None
        if path == ours or not (is_update or path.name.lower() == SCENE):
            continue
        if not path.is_file():  # a link counts, as the import counts it
            continue
        if is_update and key_seed_of(path) == OUR_KEY_SEED:
            continue
        archives[path.name.lower()] = path.stat().st_size
    return archives


def _target(game_path: Path, ours: Path | None) -> Path:
    """Where the patch goes. Every other `updateNN.int` name takes its number, whatever it is."""
    taken = [_number(p) for p in game_path.iterdir() if p != ours]
    highest = max((n for n in taken if n is not None), default=0)
    if ours is not None and _number(ours) > highest:
        return ours
    if highest >= _HIGHEST:
        raise InstallConflict(NO_NUMBER)
    return game_path / f"update{highest + 1:02d}.int"


def install(patch: Path, game_path: Path, installed_name: str | None, installed_sha: str | None) -> InstallResult:
    """Everything is checked before the folder is touched, so a refused install changes nothing."""
    recorded = _recorded_archives(patch.parent / META_FILE)
    ours = _ours(game_path, installed_name, installed_sha)
    try:
        archives = _game_archives(game_path, ours)
    except KifError:
        raise InstallConflict(CHANGED) from None
    if archives != recorded:
        raise InstallConflict(CHANGED)
    target = _target(game_path, ours)
    _copy_in_place(patch, target)
    if ours is not None and ours != target:
        try:
            ours.unlink()
        except OSError:
            target.unlink()  # the old name stays on record, so the new copy would be an orphan
            raise
    return InstallResult(target.name, _sha256(target), False)


def uninstall(game_path: Path, installed_name: str | None, installed_sha: str | None) -> None:
    ours = _ours(game_path, installed_name, installed_sha)
    if ours is not None:
        ours.unlink()
