"""Read-only AGY account capacity, shared by the server's authenticated sessions."""

import subprocess
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import suppress
from datetime import datetime, timezone
from threading import Lock

from pydantic import AwareDatetime, BaseModel, Field, ValidationError

from app.core import proc
from app.core.agy import AGY_NO_TOOLS, resolve_agy


class UsageLimit(BaseModel):
    name: str
    remaining_percent: float = Field(ge=0, le=100, allow_inf_nan=False)
    resets_at: AwareDatetime | None  # None: AGY names no reset (a full limit)


class UsageGroup(BaseModel):
    name: str
    limits: list[UsageLimit]


class UsageSnapshot(BaseModel):
    groups: list[UsageGroup] = Field(default_factory=list)
    checked_at: AwareDatetime | None = None
    stale: bool = False
    error: str | None = None


class UsageReadError(Exception):
    """A short app-owned message, never raw CLI diagnostics."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_usage(stdout: str) -> list[UsageGroup]:
    groups: dict[str, UsageGroup] = {}
    try:
        for row in stdout.splitlines():
            if not row.strip():
                continue
            group, name, percent, reset = row.split("\t")
            if not group.strip() or not name.strip() or not percent.endswith("%"):
                raise ValueError
            limit = UsageLimit(name=name, remaining_percent=float(percent[:-1]),
                               resets_at=datetime.fromisoformat(reset) if reset else None)
            if group not in groups:
                groups[group] = UsageGroup(name=group, limits=[])
            groups[group].limits.append(limit)
        if not groups:
            raise ValueError
    except (ValueError, ValidationError):
        raise UsageReadError("AGY returned unreadable usage") from None
    return list(groups.values())


def _stop(child: subprocess.Popen) -> None:
    # Always try to reap, even when killing the tree fails. Tracking retains any still-live child.
    with suppress(Exception):
        proc.kill_tree(child)
    with suppress(Exception):
        child.communicate(timeout=5)


def read_usage(path: str) -> list[UsageGroup]:
    executable = resolve_agy(path)
    if executable is None:
        raise UsageReadError("Set the AGY path in Settings" if not path else "AGY executable was not found")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        try:
            child = subprocess.Popen(
                [executable, "-p", "/usage", "--settings", AGY_NO_TOOLS],
                cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace", **proc.NEW_GROUP,
            )
        except OSError:
            raise UsageReadError("Could not start AGY usage check") from None
        with proc.tracked(child):
            try:
                stdout, _ = child.communicate(timeout=30)
            except subprocess.TimeoutExpired:
                _stop(child)
                raise UsageReadError("AGY usage check timed out") from None
            except BaseException as error:
                _stop(child)
                if not isinstance(error, Exception):
                    raise
                raise UsageReadError("AGY usage check failed") from None
    if child.returncode:
        raise UsageReadError(f"AGY usage check exited with code {child.returncode}")
    return parse_usage(stdout)


class AgyUsageService:
    def __init__(self, read: Callable[[str], list[UsageGroup]] = read_usage, *,
                 clock: Callable[[], float] = time.monotonic, now: Callable[[], datetime] = utc_now):
        self._read, self._clock, self._now = read, clock, now
        self._lock = Lock()
        self._path: str | None = None
        self._snapshot = UsageSnapshot()
        self._finished: float | None = None
        self._future: Future | None = None

    def get(self, path: str | None, *, refresh: bool = False) -> UsageSnapshot:
        with self._lock:
            if path != self._path:
                self._path = path
                self._snapshot = UsageSnapshot()
                self._finished = None
                self._future = None
            if self._future is not None:
                future, leader = self._future, False
            elif not refresh and self._finished is not None and self._clock() - self._finished < 60:
                return self._snapshot
            else:
                future, leader = Future(), True
                self._future = future
            previous = self._snapshot
        if not leader:
            return future.result()

        interrupted = None
        finished = None
        try:
            if not path:
                raise UsageReadError("Set the AGY path in Settings")
            groups = self._read(path)
            snapshot = UsageSnapshot(groups=groups, checked_at=self._now())
            finished = self._clock()
        except BaseException as error:
            message = str(error) if isinstance(error, UsageReadError) else "AGY usage check failed"
            snapshot = previous.model_copy(update={"stale": previous.checked_at is not None, "error": message})
            if not isinstance(error, Exception):
                interrupted = error
        with self._lock:
            # A path change can start another read before this one finishes.
            if self._future is future:
                self._snapshot = snapshot
                if finished is not None:
                    self._finished = finished
                self._future = None
        future.set_result(snapshot)
        if interrupted is not None:
            raise interrupted
        return snapshot
