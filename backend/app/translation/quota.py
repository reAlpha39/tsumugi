"""One run's view of the runners whose quota has run out: what a quota hit decides, and where a call about to be
made should go. Pure (no DB, no logging) and thread-safe; the pipeline owns the writes and the log lines."""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

Decision = Literal["wait", "fallback", "fail"]
Route = Literal["go", "wait", "fallback"]


@dataclass(frozen=True)
class Hit:
    runner: str
    resets_at: datetime | None  # None when the runner named no reset time
    decision: Decision
    opened: bool  # true only for the call that opened the hit: it alone logs it and asks


@dataclass
class _Open:
    resets_at: datetime | None
    until: datetime  # when the run tries the runner again; a guess of `max_wait_s` when no reset time was given
    decision: Decision
    fallback: str | None


class QuotaGate:
    """`action` is the project's setting ("ask" | "wait" | "fallback"); `max_wait_s` the longest wait it accepts."""

    def __init__(self, action: str, max_wait_s: int, clock: Callable[[], datetime]):
        self.action, self.max_wait_s, self._clock = action, max_wait_s, clock
        self._lock = threading.Lock()
        self._open: dict[str, _Open] = {}

    def hit(self, runner: str, reset_s: int | None, fallback: str | None) -> Hit:
        """A call to `runner` met its quota, `reset_s` seconds before it resets. A hit already open for it is joined."""
        with self._lock:
            now = self._clock()
            held = self._open.get(runner)
            if held is not None and now < held.until:
                return Hit(runner, held.resets_at, held.decision, False)
            resets_at = now + timedelta(seconds=max(reset_s, 1)) if reset_s is not None else None
            if resets_at is None or reset_s > self.max_wait_s:
                decision: Decision = "fallback" if fallback else "fail"
            elif self.action == "fallback" and fallback:
                decision = "fallback"
            else:
                decision = "wait"  # Ask me, Wait, and Use the fallback with no fallback runner
            if decision == "fail":
                self._open.pop(runner, None)  # nothing to wait for or route around: the lines fail
            else:
                until = resets_at or now + timedelta(seconds=self.max_wait_s)
                self._open[runner] = _Open(resets_at, until, decision, fallback)
            return Hit(runner, resets_at, decision, True)

    def route(self, runner: str) -> Route:
        """Where a call about to be made to `runner` goes: "go" when no hit is open or its reset time has passed."""
        with self._lock:
            held = self._open.get(runner)
            if held is None or self._clock() >= held.until:
                return "go"
            return held.decision  # type: ignore[return-value]  # an open hit is never "fail"

    def decide(self, runner: str, choice: Literal["wait", "fallback"]) -> bool:
        """The owner's answer: "fallback" turns a waiting hit into a rerouting one. True when it changed something."""
        with self._lock:
            held = self._open.get(runner)
            if held is None or self._clock() >= held.until:
                return False
            if choice == "fallback" and held.decision == "wait" and held.fallback:
                held.decision = "fallback"
                return True
            return False

    def close(self, runner: str) -> bool:
        """Ends the hit for `runner`; True for the one caller that ended it."""
        with self._lock:
            return self._open.pop(runner, None) is not None

    def resets_at(self, runner: str) -> datetime | None:
        """When the open hit for `runner` resets (None with no hit or no reset time)."""
        with self._lock:
            held = self._open.get(runner)
            return held.resets_at if held else None
