"""Installing a Kirikiri patch through the KrkrPatch loader: four loose files beside the game exe.

KrkrPatchLoader.exe starts the game with KrkrPatch.dll injected, and the DLL reads a plain `patch.xp3` named in
KrkrPatch.json. It replaces the `version.dll` route (which a game may reject), so the two never share a game folder.
The copying, the per-file hash guard and the all-or-nothing rollback are `loose_install`'s.
"""

import dataclasses
import hashlib
import json
from pathlib import Path

from app.core.config import Settings
from app.core.tools import tool_path
from app.engines import loose_install
from app.engines.base import InstallConflict, InstallResult
from app.engines.kirikiri.adapter import DLL as VERSION_DLL
from app.engines.kirikiri.adapter import OVERRIDE_ARCHIVE

RECORD_NAME = "krkrpatch"
LOADER = "KrkrPatchLoader.exe"
KRKRPATCH_DLL = "KrkrPatch.dll"
CONFIG = "KrkrPatch.json"
PATCH = "patch.xp3"
FILES = (LOADER, KRKRPATCH_DLL, CONFIG, PATCH)
_BUNDLE = "KrkrPatch"  # the bundled tools' subfolder


def config_json(game_exe: str) -> str:
    """The loader's config: the game exe it starts and the one archive it reads patches from."""
    return json.dumps(
        {
            "gameExecutableFile": game_exe,
            "gameCommandLine": "",
            "logLevel": 0,
            "patchProtocols": ["arc://", "archive://"],
            "patchArchives": [PATCH],
            "patchNoProtocol": True,
        },
        indent=2,
        ensure_ascii=True,
    )


def install(
    settings: Settings,
    patch: Path,
    game_path: Path,
    game_exe: str | None,
    installed_files: dict[str, str] | None,
    build_dir: Path,
) -> InstallResult:
    """Place the loader, its DLL, the config and the patch in the game folder.

    Everything is checked before anything is written. `loose_install` would adopt a file that is byte-for-byte what we
    are about to write, but for the loader and DLL that would take over a file someone else put there, so a file of
    ours must be recorded in `installed_files` to be replaced.
    """
    if not game_exe:
        raise ValueError("KrkrPatch needs the game exe set")
    exe = game_path / game_exe  # Settings stores an absolute path, which replaces game_path here
    if exe.parent.resolve() != game_path.resolve():
        raise ValueError("KrkrPatch needs the game exe directly in the game folder")
    if not exe.is_file():
        raise ValueError(f"game executable not found: {game_exe}")
    for name in (VERSION_DLL, OVERRIDE_ARCHIVE):
        if (game_path / name).exists():
            raise InstallConflict(f"the game folder has a {name}; uninstall the version.dll patch or move it out first")
    ours = installed_files or {}
    for name in FILES:
        if (game_path / name).exists() and not _is_ours(game_path / name, ours.get(name)):
            raise InstallConflict(f"the game folder already has a {name} that is not ours; move it out first")
    loader = tool_path(settings, f"{_BUNDLE}/{LOADER}")
    dll = tool_path(settings, f"{_BUNDLE}/{KRKRPATCH_DLL}")
    config = build_dir / CONFIG
    config.write_text(config_json(exe.name), encoding="utf-8")
    result = loose_install.install(
        [(LOADER, loader), (KRKRPATCH_DLL, dll), (CONFIG, config), (PATCH, patch)], game_path, installed_files
    )
    return dataclasses.replace(result, name=RECORD_NAME)


def uninstall(game_path: Path, installed_files: dict[str, str] | None) -> list[str]:
    """Remove the files still ours; return the recorded names left in place because a person changed them."""
    ours = installed_files or {}
    kept = [n for n, digest in ours.items() if (game_path / n).is_file() and not _is_ours(game_path / n, digest)]
    loose_install.uninstall(game_path, installed_files)
    return kept


def our_archives(game_path: Path, installed_files: dict[str, str] | None) -> frozenset[str]:
    """`patch.xp3` while it is still the file we wrote; once a person changed it, it is theirs and not listed."""
    if _is_ours(game_path / PATCH, (installed_files or {}).get(PATCH)):
        return frozenset({PATCH})
    return frozenset()


def launch_args(game_path: Path, locale_emulator: str | None) -> list[str]:
    """The command that starts the game through the loader, wrapped by Locale Emulator when one is set."""
    loader = game_path / LOADER
    if not loader.is_file():
        raise ValueError(f"install the patch first: {LOADER} is not in the game folder")
    return [locale_emulator, "-run", str(loader)] if locale_emulator else [str(loader)]


def _is_ours(path: Path, sha256: str | None) -> bool:
    if sha256 is None or not path.is_file():
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == sha256
