from pathlib import Path

from app.core.config import Settings
from app.engines.base import EngineAdapter
from app.engines.artemis.adapter import ArtemisAdapter
from app.engines.advhd.adapter import AdvhdAdapter
from app.engines.bgi.adapter import BgiAdapter
from app.engines.catsystem2.adapter import CatSystem2Adapter
from app.engines.hibiki.adapter import HibikiAdapter
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.engines.nscripter2.adapter import NScripter2Adapter
from app.engines.siglus.adapter import SiglusAdapter
from app.engines.tyranoscript.adapter import TyranoScriptAdapter
from app.engines.yuris.adapter import YurisAdapter

# Kirikiri first: a folder holding both a .xp3 and a BURIKO archive keeps detecting as Kirikiri. AdvHD is last: its
# `.exe` + `.arc` check is the loosest detection, so any folder an earlier engine claims keeps that engine.
ADAPTERS: list[type[EngineAdapter]] = [
    KirikiriAdapter, BgiAdapter, YurisAdapter, ArtemisAdapter, SiglusAdapter, HibikiAdapter,
    CatSystem2Adapter, NScripter2Adapter, TyranoScriptAdapter, AdvhdAdapter,
]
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
    return BY_ENGINE.get(engine, KirikiriAdapter).nothing_to_extract()
