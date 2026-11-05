"""AdvHD: the ARC container read with our own reader, and the scripts VNTextPatch reads out of it.

Detection and import live here. The export, build and install are part 2 of the engine: they raise `PART_TWO`
until it lands, so a project cannot quietly build a patch that does nothing.
"""

import logging
from pathlib import Path

from app.engines.advhd.arc import ArcFormatError, is_arc, list_names

# Kirikiri's dump and agent extraction refuse an AdvHD project with this.
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; an AdvHD game's scripts come from "
    "Extract with bundled tools"
)

PART_TWO = "AdvHD export, build and install are not built yet; this project can be translated but not patched"

logger = logging.getLogger(__name__)


def _arc_files(game_path: Path) -> list[Path]:
    """Every *.arc at the root or one level down, sorted. `*.arc.000` and the like are not matched."""
    found = [*game_path.glob("*.arc"), *game_path.glob("*/*.arc")]
    return sorted(p for p in found if p.is_file())


def advhd_archives(game_path: Path) -> list[Path]:
    """The archives whose header parses as this container. Only 8 bytes of each are read."""
    return [p for p in _arc_files(game_path) if is_arc(p)]


def script_archives(game_path: Path) -> list[Path]:
    """The archives holding at least one `.ws2`. Only each archive's index is read (`list_names`), never a payload, so
    this is cheap enough to run inside a request."""
    found = []
    for path in advhd_archives(game_path):
        try:
            if any(name.lower().endswith(".ws2") for name in list_names(path)):
                found.append(path)
        except ArcFormatError as e:  # a header that parses but an index that does not: not ours to guess at
            logger.warning("cannot read %s: %s", path.name, e)
    return found


def has_exe(game_path: Path) -> bool:
    """An `.exe` in the folder root. AdvHD games ship `AdvHD.exe`; a launcher-wrapped one still has some .exe."""
    try:
        return any(p.suffix.lower() == ".exe" for p in game_path.iterdir())
    except OSError:
        return False
