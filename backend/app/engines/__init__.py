from pathlib import Path

from app.core.config import Settings
from app.engines.base import EngineAdapter
from app.engines.bgi.adapter import BgiAdapter
from app.engines.kirikiri.adapter import KirikiriAdapter

# Kirikiri first: a folder holding both a .xp3 and a BURIKO archive keeps detecting as Kirikiri.
ADAPTERS: list[type[EngineAdapter]] = [KirikiriAdapter, BgiAdapter]


def detect(settings: Settings, game_path: Path) -> EngineAdapter | None:
    for cls in ADAPTERS:
        adapter = cls(settings)
        if adapter.identify(game_path):
            return adapter
    return None
