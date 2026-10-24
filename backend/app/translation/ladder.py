"""The failure ladder: splits a failing chunk down to single lines and retries it."""

from collections.abc import Sequence
from dataclasses import dataclass

from app.db.models import Line


@dataclass(frozen=True)
class Step:
    label: str
    history: int | None
    characters: bool


BLOCKED_STEPS: tuple[Step, ...] = (
    Step("4 lines of history", 4, True),
    Step("no history", 0, True),
    Step("no history and no characters block", 0, False),
)



def describe_lines(ids: Sequence[int]) -> str:
    count = len(ids)
    if count == 1:
        return f"line #{ids[0]}"
    if count in (2, 3):
        return f"lines {', '.join(f'#{i}' for i in ids)}"
    if count > 3:
        return f"{count} lines, #{ids[0]} to #{ids[-1]}"
    return ""


def split(piece: list[Line]) -> tuple[list[Line], list[Line]]:
    mid = len(piece) // 2
    return piece[:mid], piece[mid:]
