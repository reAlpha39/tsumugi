"""The routes of a story: the lists of scripts one Route review session reads in order."""

import re
from collections import Counter
from graphlib import CycleError, TopologicalSorter
from os.path import commonprefix
from typing import Annotated

from pydantic import BaseModel, StringConstraints

from app.importer import _file_key
from app.translation.explicit import H_FILE

MIN_LINES = 20  # a smaller group is a menu or a test script, not a route
# Parts of a script name that say what kind of scene it is, not whose route.
NOT_A_ROUTE = frozenset({"h", "sub", "ev", "ep", "after"})
# How the groups every route reads first begin, in story order.
READ_FIRST = (("pro", "prologue", "プロローグ"), ("op", "start"), ("com", "common", "共通"))

RouteName = Annotated[str, StringConstraints(strip_whitespace=True)]  # "Nana" and "Nana " would look like one route


class StoryRoute(BaseModel):
    name: RouteName
    before: list[RouteName] = []  # the routes read first; those they read first come along (`read_before`)
    scripts: list[int] = []  # ScriptFile ids, in story order


def check_routes(routes: list[StoryRoute], script_ids: set[int]) -> None:
    """Raises ValueError, with the text the owner sees, for routes that no run could read in order."""
    names = [route.name for route in routes]
    if not all(names):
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


def _story_order(before: dict[str, list[str]]) -> list[str]:
    """Every route after all it reads first: down one branch to its end, then the next, branches in list order."""
    order: dict[str, None] = {}
    waiting = [name for name in reversed(before) if not before[name]]
    while waiting:
        name = waiting.pop()
        order[name] = None
        waiting += [other for other in reversed(before) if name in before[other] and order.keys() >= set(before[other])]
    return list(order)


def read_before(routes: list[dict], name: str) -> list[dict]:
    """The routes a reader has read when this one starts, in story order: its "Read first", and what those read first."""
    by_name = {route["name"]: route for route in routes}
    story: list[dict] = []
    wanted = set(by_name[name]["before"])
    for other in reversed(_story_order({n: route["before"] for n, route in by_name.items()})):
        if other in wanted:
            story.append(by_name[other])
            wanted.update(by_name[other]["before"])
    return story[::-1]


def _natural(name: str) -> list[str | int]:
    """Sort key that reads digit runs as numbers (`0_2` before `0_10`)."""
    return [int(part) if i % 2 else part for i, part in enumerate(re.split(r"(\d+)", name))]


def _group(name: str) -> str:
    """The first two words of a script name that can name a route, each cut at its first digit."""
    words = [re.match(r"[^\W\d]*", part)[0] for part in re.split(r"[_\- ]", name)]
    return " ".join([word for word in words if word and word not in NOT_A_ROUTE][:2])


def _rank(group: str) -> int:
    """Where a group stands in the story: the opening it is named like, or after all of them."""
    return next((rank for rank, starts in enumerate(READ_FIRST) if group.startswith(starts)), len(READ_FIRST))


def suggest_routes(scripts: list[tuple[int, str, int]]) -> list[StoryRoute]:
    """Routes read from the script names, as (id, relative path, live lines). h-scenes and small groups stay out."""
    files = sorted(((_file_key(path), script, lines) for script, path, lines in scripts if lines),
                   key=lambda f: _natural(f[0]))
    stems = [name.split(".")[0] for name, _, _ in files]
    # The shared start never ends inside a word, or `ran` and `rena` would become `an` and `ena`.
    start = re.sub(r"[^\W\d_]+$", "", commonprefix(stems))
    groups: dict[str, list[tuple[int, int]]] = {}
    for stem, (name, script, lines) in zip(stems, files):
        group = _group(stem[len(start):]) or _group(stem)  # the shared start can be all the name a script has
        if group and not H_FILE.search(name):
            groups.setdefault(group, []).append((script, lines))
    kept = {group: [script for script, _ in rows] for group, rows in groups.items()
            if sum(lines for _, lines in rows) >= MIN_LINES}
    ordered = sorted(kept, key=_rank)
    return [StoryRoute(name=group.title(), scripts=kept[group],
                       before=[other.title() for other in ordered if _rank(other) < _rank(group)])
            for group in ordered]
