"""Which scripts Read-through and Link routes leave out whole, by the names the scripts have in the game."""

from collections.abc import Mapping
from pathlib import Path

from app.db.models import Project
from app.engines.yuris.script_names import script_names
from app.translation.explicit import is_explicit_script


def names_in_game(source: Path, engine: str, paths: Mapping[int, str]) -> dict[int, str]:
    """The path of each script, but a Yu-ris script is only a number and the game keeps its name in a list."""
    names = script_names(source) if engine == "yuris" else {}
    return {i: names.get(Path(path).stem, path) for i, path in paths.items()}


def scripts_left_out(source: Path, project: Project, paths: Mapping[int, str], *, guard: bool) -> frozenset[int]:
    """The explicit scripts among `paths`, unless the project includes them. The content guard keeps them out anyway."""
    if project.route_explicit and not guard:
        return frozenset()
    return frozenset(i for i, name in names_in_game(source, project.engine, paths).items() if is_explicit_script(name))
