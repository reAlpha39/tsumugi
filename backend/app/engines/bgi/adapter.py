from pathlib import Path

from app.core.config import Settings
from app.engines.base import EngineAdapter

BGI_MAGIC = b"BURIKO ARC20"


def _is_bgi_archive(path: Path) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as f:
        return f.read(len(BGI_MAGIC)) == BGI_MAGIC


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
    ):
        raise NotImplementedError

    def export_scripts(self, workdir: Path, config: dict, messages: dict, out_dir: Path):
        raise NotImplementedError

    def build_patch(self, scripts_dir: Path, out_dir: Path):
        raise NotImplementedError

    def install_patch(self, patch: Path, game_path: Path, needs_dll: bool, installed_name, installed_sha):
        raise NotImplementedError

    def uninstall_patch(self, game_path: Path, installed_name, installed_sha, installed_dll):
        raise NotImplementedError
