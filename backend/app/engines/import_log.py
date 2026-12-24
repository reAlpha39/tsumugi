"""What a streaming import shares between engines: its step log and its Stop signal."""

from collections.abc import Callable
from datetime import datetime, timezone


class ImportCancelled(Exception):
    """Raised mid-import when the caller's `cancelled()` hook asks to stop; `source.new` is cleaned up."""


class EventLog:
    """The import's step log, in the `JobEvent`/`EventOut` shape the UI's `ActivityLog` renders.

    A streaming caller gets each event the moment it is logged through `on_event`.
    """

    def __init__(self, on_event: Callable[[dict], None] | None = None) -> None:
        self.events: list[dict] = []
        self._on_event = on_event

    def add(self, kind: str, message: str, *, decision: bool = False, data: dict | None = None) -> None:
        event = {
            "id": len(self.events) + 1,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "stage": "import",
            "kind": kind,
            "decision": decision,
            "message": message,
            "line_ids": [],
            "data": data or {},
        }
        self.events.append(event)
        if self._on_event is not None:
            self._on_event(event)
