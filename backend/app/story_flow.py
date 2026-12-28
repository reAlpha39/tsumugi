"""The order a script plays other scripts in. Some games keep their story in a script that plays a scene, waits for it to
come back and plays the next, so its steps are followed here; the readers in `engines/` say what the steps are."""

from collections.abc import Collection, Iterable, Iterator
from typing import NamedTuple


class Flow[T](NamedTuple):
    """One script as numbered steps."""

    then: list[list[int]]  # the steps that can run after each step, none where the script ends
    plays: dict[int, list[T]]  # the scripts a step plays
    chooses: Collection[int]  # of those steps, the ones that only choose what a later step plays


def played[T](flow: Flow[T], starts: Iterable[int]) -> Iterator[tuple[T | None, T]]:
    """(a script, one that can be played right after it), and None before the first. What no start reaches is a
    leftover."""
    reached: set[int] = set()
    for start in starts:
        reached |= _reach(flow, start, over_scenes=True)
        yield from ((None, other) for other in _first(flow, start))
    for step in sorted(reached & flow.plays.keys()):
        if step not in flow.chooses:
            after = {other: None for then in flow.then[step] for other in _first(flow, then)}
            yield from ((one, other) for one in flow.plays[step] for other in after if one != other)


def _reach(flow: Flow, start: int, over_scenes: bool = False) -> set[int]:
    """The steps that can run from here, up to the first script played unless `over_scenes`."""
    seen: set[int] = set()
    waiting = [start]
    while waiting:
        step = waiting.pop()
        if step in seen or step >= len(flow.then):
            continue
        seen.add(step)
        if over_scenes or step not in flow.plays or step in flow.chooses:
            waiting += flow.then[step]
    return seen


def _first[T](flow: Flow[T], start: int) -> list[T]:
    return [other for step in sorted(_reach(flow, start) & flow.plays.keys()) for other in flow.plays[step]]
