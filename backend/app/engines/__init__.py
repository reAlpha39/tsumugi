from pathlib import Path

from app.core.config import Settings
from app.engines.base import EngineAdapter
from app.engines.kirikiri.adapter import KirikiriAdapter

ADAPTERS: list[type[EngineAdapter]] = [KirikiriAdapter]


def detect(settings: Settings, game_path: Path) -> EngineAdapter | None:
    for cls in ADAPTERS:
        adapter = cls(settings)
        if adapter.identify(game_path):
            return adapter
    return None
