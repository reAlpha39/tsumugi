"""SiglusEngine: the game is recognised by its exe and `Scene.pck`.

Part 1 detects the engine and refuses the rest loudly. `import_scripts` is the next task (the `.ss` scenes and their
`.dat.csv` text maps come from Extract with bundled tools). `export_scripts` and `build_patch` are part 2 of this
engine, and `install_patch` and `uninstall_patch` with them: until then they raise `PART_TWO`, which the routes
already answer with a message the owner can read.

The refusals are not one exception type by accident. The build route reads a `ValueError` as "nothing to export" and
answers 409, so the build's refusals are `RuntimeError`s (424, with the message); the install and uninstall routes
answer a `ValueError` with 422 and would turn a `RuntimeError` into a 500, so theirs are `ValueError`s.
"""

from pathlib import Path

from app.core.config import Settings
from app.engines.base import (
    EngineAdapter,
    ExportMessage,
    ImportResult,
    InstallResult,
)

# Kirikiri's dump and agent extraction refuse a Siglus project with this.
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; a Siglus game's scripts come from Extract with bundled tools"
)
# What the build, install and uninstall say until part 2 replaces them.
PART_TWO = (
    "Siglus builds arrive in part 2 of the Siglus engine; this version imports and translates a Siglus game but cannot "
    "build a patch yet"
)

_EXE_NAMES = frozenset({"siglusengine.exe", "siglusengine.exe.org"})
_PCK_NAME = "scene.pck"


def siglus_files(game_path: Path) -> tuple[Path, Path] | None:
    """The engine's exe and the `Scene.pck` it reads, or None when either is missing.

    Both may sit in a subfolder (`StartData/GameData` is where the test games keep them), so every file is looked at.
    A folder holding several `Scene.pck` files has one the exe actually reads: the one beside the exe, else the first
    by sorted path.
    """
    exes: list[Path] = []
    pcks: list[Path] = []
    for path in sorted(game_path.rglob("*")):
        name = path.name.lower()
        if name in _EXE_NAMES:
            exes.append(path)
        elif name == _PCK_NAME:
            pcks.append(path)
    if not exes or not pcks:
        return None
    exe = exes[0]
    return exe, next((p for p in pcks if p.parent == exe.parent), pcks[0])


class SiglusAdapter(EngineAdapter):
    def __init__(self, settings: Settings):
        self.settings = settings

    @classmethod
    def engine_name(cls) -> str:
        return "siglus"

    @classmethod
    def writes_cp932(cls) -> bool:
        return True  # a `.ss` script is cp932 text

    def is_sidecar(self, rel: str) -> bool:
        return rel.lower().endswith(".ss")  # a `.ss` has no regions to parse: the export writes it whole

    def patch_filename(self) -> str:
        return "Scene.pck"

    def identify(self, game_path: Path) -> bool:
        return siglus_files(game_path) is not None

    def import_scripts(
        self,
        game_path: Path,
        extracted_dir: Path | None,
        workdir: Path,
        config: dict,
        exclude_archives: frozenset[str],
        encrypted: bool | None,
        first_import: bool = False,
    ) -> ImportResult:
        raise NotImplementedError("the Siglus import arrives in the next task")

    def export_scripts(
        self, workdir: Path, config: dict, messages: dict[str, list[ExportMessage]], out_dir: Path
    ) -> list[Path]:
        raise RuntimeError(PART_TWO)

    def build_patch(self, scripts_dir: Path, out_dir: Path, workdir: Path) -> Path:
        raise RuntimeError(PART_TWO)

    def install_patch(
        self,
        patch: Path,
        game_path: Path,
        needs_dll: bool,
        installed_name: str | None,
        installed_sha: str | None,
        installed_files: dict[str, str] | None = None,
    ) -> InstallResult:
        raise ValueError(PART_TWO)

    def uninstall_patch(
        self,
        game_path: Path,
        installed_name: str | None,
        installed_sha: str | None,
        installed_dll: bool,
        installed_files: dict[str, str] | None = None,
    ) -> None:
        raise ValueError(PART_TWO)
