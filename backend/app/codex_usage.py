"""Read-only Codex plan usage, through `codex app-server`'s `account/rateLimits/read`: no model call, no quota spent."""

import json
import queue
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timezone

from app.agy_usage import UsageGroup, UsageLimit, UsageReadError, _stop
from app.core import proc
from app.core.codex import resolve_codex

READ_TIMEOUT_S = 30
REQUESTS = (
    {"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "tsumugi", "title": "Tsumugi", "version": "1.0"}}},
    {"method": "initialized"},
    {"id": 2, "method": "account/rateLimits/read"},
)
WINDOW_NAMES = {300: "Five-hour", 10_080: "Weekly"}


def _window_name(minutes: int) -> str:
    if minutes in WINDOW_NAMES:
        return WINDOW_NAMES[minutes]
    return f"{minutes // 1440} days" if minutes % 1440 == 0 else f"{round(minutes / 60)} hours"


def _limit(window) -> UsageLimit | None:
    if not isinstance(window, dict):
        return None
    used, minutes, resets = window.get("usedPercent"), window.get("windowDurationMins"), window.get("resetsAt")
    if isinstance(used, bool) or not isinstance(used, (int, float)) or not isinstance(minutes, int):
        return None
    return UsageLimit(
        name=_window_name(minutes),
        remaining_percent=round(min(100.0, max(0.0, 100 - used)), 2),
        resets_at=datetime.fromtimestamp(resets, timezone.utc) if isinstance(resets, int) else None,
    )


def parse_rate_limits(result: dict) -> list[UsageGroup]:
    """The reply's `result`: one group per limit id, one limit per window (primary, then secondary)."""
    by_id = result.get("rateLimitsByLimitId") if isinstance(result, dict) else None
    if not isinstance(by_id, dict):
        single = result.get("rateLimits") if isinstance(result, dict) else None
        by_id = {"codex": single} if isinstance(single, dict) else None
    if not by_id:
        raise UsageReadError("Codex returned unreadable usage")
    groups = []
    for limit in by_id.values():
        if not isinstance(limit, dict):
            continue
        name = limit.get("limitName")
        limits = [l for l in (_limit(limit.get("primary")), _limit(limit.get("secondary"))) if l]
        groups.append(UsageGroup(name=f"Codex {name}" if isinstance(name, str) and name else "Codex", limits=limits))
    if not groups:
        raise UsageReadError("Codex returned unreadable usage")
    return groups


def _ask(child: subprocess.Popen) -> dict:
    """Sends the three requests and returns the `result` of the reply with id 2; other lines are skipped."""
    for message in REQUESTS:
        child.stdin.write(json.dumps(message) + "\n")
    child.stdin.flush()
    lines: queue.Queue = queue.Queue()

    def pump() -> None:  # stdout has no timeout of its own; the deadline below bounds the wait
        for line in child.stdout:
            lines.put(line)

    threading.Thread(target=pump, daemon=True).start()
    deadline = time.monotonic() + READ_TIMEOUT_S
    while (left := deadline - time.monotonic()) > 0:
        try:
            line = lines.get(timeout=left)
        except queue.Empty:
            break
        try:
            reply = json.loads(line)
        except ValueError:
            continue
        if isinstance(reply, dict) and reply.get("id") == 2:
            if not isinstance(reply.get("result"), dict):
                error = reply.get("error")
                reason = error.get("message") if isinstance(error, dict) else None
                raise UsageReadError(f"Codex returned no usage: {reason}" if reason else "Codex returned no usage")
            return reply["result"]
    raise UsageReadError("Codex usage check timed out")


def read_codex_usage(path: str) -> list[UsageGroup]:
    executable = resolve_codex(path)
    if executable is None:
        raise UsageReadError("Set the Codex path in Settings" if not path else "Codex executable was not found")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        try:
            child = subprocess.Popen(
                [executable, "app-server"], cwd=tmp, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", **proc.NEW_GROUP,
            )
        except OSError:
            raise UsageReadError("Could not start Codex usage check") from None
        with proc.tracked(child):
            try:
                result = _ask(child)
            except UsageReadError:
                raise
            except Exception:
                raise UsageReadError("Codex usage check failed") from None
            finally:
                _stop(child)
    return parse_rate_limits(result)
