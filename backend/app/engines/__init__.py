from pathlib import Path

from app.core.config import Settings
from app.engines.base import EngineAdapter
from app.engines.bgi.adapter import NOTHING_TO_EXTRACT, BgiAdapter
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.engines.yuris.adapter import YurisAdapter

# Kirikiri first: a folder holding both a .xp3 and a BURIKO archive keeps detecting as Kirikiri.
ADAPTERS: list[type[EngineAdapter]] = [KirikiriAdapter, BgiAdapter, YurisAdapter]
# Project.engine to the adapter that handles it. A new engine is one line here and one in ADAPTERS.
BY_ENGINE: dict[str, type[EngineAdapter]] = {cls.engine_name(): cls for cls in ADAPTERS}
FALLBACK_ENGINE = KirikiriAdapter.engine_name()  # an unknown or missing Project.engine reads as Kirikiri


def detect(settings: Settings, game_path: Path) -> EngineAdapter | None:
    for cls in ADAPTERS:
        adapter = cls(settings)
        if adapter.identify(game_path):
            return adapter
    return None


def extraction_refusal(engine: str) -> str | None:
    """Why Kirikiri's ways of getting raw scripts (Dump by playing, Let an agent extract, its bundled-tool chain) do not
    apply to this engine, or None for Kirikiri. BGI has its own Extract with bundled tools; any other engine reads its
    archives at import."""
    adapter = BY_ENGINE.get(engine, KirikiriAdapter)  # as the registry does, an unknown engine reads as Kirikiri
    if adapter is KirikiriAdapter:
        return None
    if adapter is BgiAdapter:
        return NOTHING_TO_EXTRACT
    return (
        "Dump by playing, Let an agent extract and Extract with bundled tools are Kirikiri's; "
        f"a {engine} game's scripts are read from its archives at import"
    )
