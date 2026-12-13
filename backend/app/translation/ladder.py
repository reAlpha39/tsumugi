"""The failure ladder: splits a failing chunk down to single lines and retries it."""

import threading
from collections.abc import Sequence
from dataclasses import dataclass

from app.db.models import Line

FAILED_LIMIT = 15
BLOCKED_LIMIT = 30


class Streaks:
    """Run-wide failure and blocked streaks. A run stops early when agy keeps failing or keeps being blocked."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._failed = 0
        self._blocked = 0
        self.halted = threading.Event()
        self.message: str = ""
        self.diagnostics: dict | None = None  # the call that tripped the halt, for the "Run stopped" event's details

    def reply(self) -> None:
        with self._lock:
            self._failed = 0
            self._blocked = 0

    def rescued(self) -> None:
        """The fallback runner answered a blocked prompt: the block is no reason to halt, a failure streak still is."""
        with self._lock:
            self._blocked = 0

    def failed(self, error: str, diagnostics: dict | None = None) -> None:
        with self._lock:
            self._failed += 1
            if self._failed >= FAILED_LIMIT:
                self._halt(f"agy keeps failing: {error}", diagnostics)

    def blocked(self, text: str, diagnostics: dict | None = None) -> None:
        with self._lock:
            self._failed = 0
            self._blocked += 1
            if self._blocked >= BLOCKED_LIMIT:
                self._halt(f"agy blocks every prompt: {text}", diagnostics)

    def _halt(self, message: str, diagnostics: dict | None) -> None:
        if not self.message:  # the first halt is the one told
            self.message, self.diagnostics = message, diagnostics
        self.halted.set()


@dataclass(frozen=True)
class Step:
    label: str
    history: int | None
    characters: bool
    answered_with: str | None = None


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
