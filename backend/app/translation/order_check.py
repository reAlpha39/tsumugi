"""Check reading order in the background: its calls take minutes, so the page starts it, asks how far it is and can
stop it. One check a project, kept in memory; nothing is written."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import count
from threading import Event, Lock, Thread
from uuid import uuid4

from app.core.proc import kill_owned, owned_by
from app.projects import ProjectContext
from app.routes import StoryRoute
from app.translation.route_order import find_links
from app.translation.runners import ChunkRequest, Runner, RunnerError, RunnerResult

logger = logging.getLogger(__name__)


@dataclass
class _Check:
    id: str
    owner: tuple[str, int]
    stop: Event
    answers: int = 0
    done: bool = False
    links: tuple[dict, ...] = ()
    unproven: tuple[dict, ...] = ()
    error: str | None = None


_lock = Lock()
_counter = count()
_checks: dict[str, _Check] = {}  # by project: a new check takes the place of the last one


class _Counted:
    """The runner, its calls counted and ended by Stop."""

    def __init__(self, runner: Runner, state: _Check) -> None:
        self._runner, self._state = runner, state
        self.max_concurrency = runner.max_concurrency
        self.prompt_cap = getattr(runner, "prompt_cap", None)

    def translate(self, request: ChunkRequest) -> RunnerResult:
        with owned_by(self._state.owner, self._state.stop):
            if self._state.stop.is_set():
                raise RunnerError("stopped")
            result = self._runner.translate(request)
        with _lock:
            self._state.answers += 1
        return result


def has_active_check(slug: str | None = None) -> bool:
    """Whether a check works in this project, or in any project without a slug."""
    with _lock:
        return any(not state.done for name, state in _checks.items() if slug in (None, name))


def start_check(ctx: ProjectContext, routes: Sequence[StoryRoute], runner: Runner, *, guard: bool) -> str:
    number = next(_counter)
    state = _Check(uuid4().hex, (f"order:{ctx.slug}", number), Event())
    with _lock:
        last, _checks[ctx.slug] = _checks.get(ctx.slug), state
    if last is not None:
        _end(last)

    def run() -> None:
        links, unproven, error = (), (), None
        try:
            found = find_links(ctx, routes, _Counted(runner, state), guard=guard)
            links = tuple(link._asdict() for link in found.links)
            unproven = tuple({"route": route, "reads": reads} for route, reads in found.unproven)
        except RunnerError as e:
            error = f"Runner error: {e}"
        except Exception:
            logger.exception("reading order check failed (%s)", ctx.slug)
            error = "unexpected error"
        with _lock:
            state.links, state.unproven, state.error, state.done = links, unproven, error, True

    Thread(target=run, daemon=True).start()
    return state.id


def get_check(slug: str, check_id: str) -> dict | None:
    with _lock:
        state = _checks.get(slug)
        if state is None or state.id != check_id:
            return None
        return {"done": state.done, "answers": state.answers, "links": list(state.links),
                "unproven": list(state.unproven), "error": state.error}


def stop_check(slug: str, check_id: str) -> bool:
    with _lock:
        state = _checks.get(slug)
    if state is None or state.id != check_id:
        return False
    _end(state)
    return True


def _end(state: _Check) -> None:
    state.stop.set()
    kill_owned(state.owner)
