from pathlib import Path

from app.core.config import Settings
from app.engines.base import EngineAdapter
from app.engines.bgi.adapter import NOTHING_TO_EXTRACT, BgiAdapter
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.engines.siglus.adapter import NOTHING_TO_EXTRACT as SIGLUS_NOTHING_TO_EXTRACT, SiglusAdapter
from app.engines.yuris.adapter import NOTHING_TO_EXTRACT as YURIS_NOTHING_TO_EXTRACT, YurisAdapter

# Kirikiri first: a folder holding both a .xp3 and a BURIKO archive keeps detecting as Kirikiri.
ADAPTERS: list[type[EngineAdapter]] = [KirikiriAdapter, BgiAdapter, YurisAdapter, SiglusAdapter]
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
    apply to this engine, or None for Kirikiri. Every other engine has its own Extract with bundled tools."""
    adapter = BY_ENGINE.get(engine, KirikiriAdapter)  # as the registry does, an unknown engine reads as Kirikiri
    return _REFUSALS.get(adapter)


_REFUSALS: dict[type[EngineAdapter], str | None] = {
    KirikiriAdapter: None,
    BgiAdapter: NOTHING_TO_EXTRACT,
    YurisAdapter: YURIS_NOTHING_TO_EXTRACT,
    SiglusAdapter: SIGLUS_NOTHING_TO_EXTRACT,
}
