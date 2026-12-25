"""Base Codex sessions that hold a stage's rules and style guide, so calls forked from one read them from the cache.

OpenAI saves a cache entry only at the end of a request's last message. In a one-message prompt that is after the lines,
which differ every time, so the guide in front of them was paid in full on every call. A base session ends its message
right after the guide, and a fork finds that entry (docs/records/2026-12-22-pipeline-quality-token-research.md)."""

import atexit
import logging
import subprocess
from collections.abc import Callable, Hashable
from dataclasses import dataclass, replace
from threading import Lock

logger = logging.getLogger(__name__)

IDLE_S = 25 * 60  # OpenAI keeps an entry at least 30 minutes after its last read
DELETE_TIMEOUT_S = 20


@dataclass(frozen=True)
class Base:
    codex_path: str
    session: str
    usage: dict  # a fork reports the whole session's tokens, these included


@dataclass(frozen=True)
class _Entry:
    used: float
    base: Base | None = None
    closed: bool = False  # being opened by another call, or could not be opened: calls go out whole


def delete_session(base: Base) -> None:
    """Removes the session Codex saved on disk. A failure is logged: a leftover file does no harm."""
    try:
        done = subprocess.run([base.codex_path, "delete", "--force", base.session], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=DELETE_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as e:
        logger.warning("could not delete codex session %s: %s", base.session, e)
        return
    if done.returncode:
        logger.warning("could not delete codex session %s: %s", base.session, (done.stderr or "").strip()[-300:])


class BaseSessions:
    """Shared by every Codex runner of the server, because a runner is made anew for each stage and job."""

    def __init__(self, delete: Callable[[Base], None] = delete_session):
        self._delete = delete
        self._lock = Lock()
        self._entries: dict[Hashable, _Entry] = {}

    def lease(self, key: Hashable, opener: Callable[[], Base], now: float) -> tuple[Base | None, bool]:
        """The base to fork from, and whether this call opened it. None the first time a key is seen (a single call
        would not earn the base back), while another call opens it, and after a failure until the entry idles out."""
        with self._lock:
            idle = [k for k, e in self._entries.items() if now - e.used > IDLE_S]
            dropped = [self._entries.pop(k) for k in idle]
            entry = self._entries.get(key)
            opening = entry is not None and entry.base is None and not entry.closed
            if entry is None:
                self._entries[key] = _Entry(used=now)
            elif opening:
                self._entries[key] = _Entry(used=now, closed=True)
            elif entry.base is not None:
                self._entries[key] = replace(entry, used=now)
        for old in dropped:
            if old.base is not None:
                self._delete(old.base)
        if not opening:
            return (entry.base if entry else None), False
        base = opener()  # an error leaves the entry closed
        with self._lock:
            self._entries[key] = _Entry(used=now, base=base)
        return base, True

    def close(self, key: Hashable, now: float) -> None:
        """A fork failed: calls with this key go out whole until the entry idles out."""
        with self._lock:
            entry = self._entries.get(key)
            self._entries[key] = _Entry(used=now, closed=True)
        if entry is not None and entry.base is not None:
            self._delete(entry.base)

    def clear(self) -> None:
        with self._lock:
            entries, self._entries = list(self._entries.values()), {}
        for entry in entries:
            if entry.base is not None:
                self._delete(entry.base)


SESSIONS = BaseSessions()
atexit.register(SESSIONS.clear)
