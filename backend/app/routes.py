"""The routes of a story: the lists of scripts one Route review session reads in order."""

import re
from collections import Counter
from graphlib import CycleError, TopologicalSorter
from os.path import commonprefix

from pydantic import BaseModel

from app.importer import _file_key
from app.translation.explicit import H_FILE

MIN_LINES = 20  # a smaller group is a menu or a test script, not a route
# Parts of a script name that say what kind of scene it is, not whose route.
NOT_A_ROUTE = frozenset({"h", "sub", "ev", "ep", "after"})
READ_FIRST = ("pro", "prologue", "op", "com", "common", "共通", "プロローグ", "start")


class StoryRoute(BaseModel):
    name: str
    before: list[str] = []  # the routes a reader has read when this one starts
    scripts: list[int] = []  # ScriptFile ids, in story order


def check_routes(routes: list[StoryRoute], script_ids: set[int]) -> None:
    """Raises ValueError, with the text the owner sees, for routes that no run could read in order."""
    names = [route.name for route in routes]
    if not all(name.strip() for name in names):
        raise ValueError("Give every route a name.")
    for name, count in Counter(names).items():
        if count > 1:
            raise ValueError(f'Two routes are named "{name}".')
    used = [script for route in routes for script in route.scripts]
    if len(used) != len(set(used)):
        raise ValueError("A script can be in one route only.")
    if not script_ids.issuperset(used):
        raise ValueError("A script in a route is not in this project.")
    for route in routes:
        for name in route.before:
            if name not in names:
                raise ValueError(f'"{route.name}" reads "{name}" first, but there is no route "{name}".')
    try:
        TopologicalSorter({route.name: route.before for route in routes}).prepare()
    except CycleError as e:
        one, other = e.args[1][:2]
        raise ValueError(f'"{one}" and "{other}" wait for each other.') from None


def _natural(name: str) -> list[str | int]:
    """Sort key that reads digit runs as numbers (`0_2` before `0_10`)."""
    return [int(part) if i % 2 else part for i, part in enumerate(re.split(r"(\d+)", name))]


def _group(name: str) -> str:
    """The first two words of a script name that can name a route, each cut at its first digit."""
    words = [re.match(r"[^\W\d]*", part)[0] for part in re.split(r"[_\- ]", name)]
    return " ".join([word for word in words if word and word not in NOT_A_ROUTE][:2])


def suggest_routes(scripts: list[tuple[int, str, int]]) -> list[StoryRoute]:
    """Routes read from the script names, as (id, relative path, live lines). h-scenes and small groups stay out."""
    files = sorted(((_file_key(path), script, lines) for script, path, lines in scripts), key=lambda f: _natural(f[0]))
    stems = [name.split(".")[0] for name, _, _ in files]
    # The shared start never ends inside a word, or `ran` and `rena` would become `an` and `ena`.
    start = re.sub(r"[^\W\d_]+$", "", commonprefix(stems))
    groups: dict[str, list[tuple[int, int]]] = {}
    for stem, (name, script, lines) in zip(stems, files):
        if (group := _group(stem[len(start):])) and not H_FILE.search(name):
            groups.setdefault(group, []).append((script, lines))
    kept = {group: [script for script, _ in rows] for group, rows in groups.items()
            if sum(lines for _, lines in rows) >= MIN_LINES}
    first = [group for group in kept if group.startswith(READ_FIRST)]
    before = [group.title() for group in first]
    return [StoryRoute(name=group.title(), scripts=kept[group]) for group in first] + [
        StoryRoute(name=group.title(), before=before, scripts=ids) for group, ids in kept.items() if group not in first]
