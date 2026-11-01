from pathlib import Path

from app.core.config import Settings
from app.engines.base import EngineAdapter, ExportMessage, ImportResult, InstallResult

BGI_MAGIC = b"BURIKO ARC20"


def _is_bgi_archive(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        with path.open("rb") as f:
            return f.read(len(BGI_MAGIC)) == BGI_MAGIC
    except OSError:
        return False  # a locked or unreadable archive is not evidence of this engine


def bgi_archives(game_path: Path) -> list[Path]:
    """Every BURIKO ARC20 archive in the folder or one level down, sorted by path."""
    candidates = list(game_path.glob("*.arc")) + list(game_path.glob("*/*.arc"))
    return sorted(p for p in candidates if _is_bgi_archive(p))


class BgiAdapter(EngineAdapter):
    engine_id = "bgi"

    def __init__(self, settings: Settings):
        self.settings = settings

    def identify(self, game_path: Path) -> bool:
        return bool(bgi_archives(game_path)) and any(p.suffix.lower() == ".exe" for p in game_path.iterdir())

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
        raise NotImplementedError

    def export_scripts(
        self, workdir: Path, config: dict, messages: dict[str, list[ExportMessage]], out_dir: Path
    ) -> list[Path]:
        raise NotImplementedError

    def build_patch(self, scripts_dir: Path, out_dir: Path) -> Path:
        raise NotImplementedError

    def install_patch(
        self, patch: Path, game_path: Path, needs_dll: bool, installed_name: str | None, installed_sha: str | None
    ) -> InstallResult:
        raise NotImplementedError

    def uninstall_patch(
        self, game_path: Path, installed_name: str | None, installed_sha: str | None, installed_dll: bool
    ) -> None:
        raise NotImplementedError
