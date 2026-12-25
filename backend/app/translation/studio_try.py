"""Run Prompt Studio comparisons without writing project data."""

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from itertools import count
from threading import Event, Lock, Thread
from uuid import uuid4

from app.core.proc import kill_owned, owned_by
from app.db.models import Line, Project
from app.projects import ProjectContext
from app.translation.agy_runner import NO_USABLE_ENTRY
from app.translation.escalate import runner_prompt_cap
from app.translation.prompt import TemplateText
from app.translation.runners import Runner, RunnerError
from app.translation.studio import NotRenderable, build_studio_request

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TryCell:
    line_id: int
    column: int
    status: str
    action: str | None = None
    text: str | None = None
    note: str | None = None
    detail: str | None = None
    reason: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None


@dataclass
class _Try:
    slug: str
    stage: str
    owner: tuple[str, int]
    cells: list[TryCell]
    stop: Event
    done: bool = False


_lock = Lock()
_counter = count()
_tries: dict[str, _Try] = {}
_active: dict[str, int] = {}


def has_active_try(slug: str | None = None) -> bool:
    """Whether a try works in this project, or in any project without a slug."""
    with _lock:
        return bool(_active.get(slug) if slug is not None else _active)


def start_try(ctx: ProjectContext, stage: str, line_ids: list[int], runner: Runner,
              templates: list[TemplateText]) -> str:
    capped = runner_prompt_cap(runner) is not None  # a runner with a prompt cap gets a grouped Escalate prompt that fits it
    try_id = uuid4().hex
    # Import lazily to share the project lock without a module import cycle.
    from app.api.projects import _project_lock

    with _project_lock(ctx), _lock:
        _active[ctx.slug] = _active.get(ctx.slug, 0) + 1
        state = _Try(ctx.slug, stage, (f'try:{ctx.slug}', next(_counter)),
                     [TryCell(line_id, column, 'pending') for line_id in line_ids
                      for column in range(len(templates))], Event())
        _tries[try_id] = state
        # ponytail: 20 tries in memory, oldest finished first; drop on poll timeout if memory matters
        while len(_tries) > 20:
            del _tries[next(iter([key for key, held in _tries.items() if held.done] or _tries))]

    def work(index: int, cell: TryCell) -> None:
        if state.stop.is_set():
            return
        try:
            with owned_by(state.owner, state.stop):
                with ctx.Session() as db:
                    project = db.get(Project, ctx.slug)
                    line = db.get(Line, cell.line_id)
                    if project is None or line is None:
                        raise NotRenderable('project or line not found')
                    request = build_studio_request(db, project, stage, line, templates[cell.column], capped)
                # Admission is atomic with Stop; admitted calls may finish after Stop.
                with _lock:
                    if state.stop.is_set():
                        return
                result = runner.translate(request)
            reply = result.replies.get(cell.line_id)
            if reply is None:
                updated = replace(cell, status='no_answer')
            else:
                updated = replace(cell, status='done', action=reply.extra.get('action'), text=reply.text,
                                  note=reply.note, tokens_in=result.tokens_in, tokens_out=result.tokens_out)
        except RunnerError as exc:
            if str(exc).startswith(NO_USABLE_ENTRY):  # agy appends its reply text
                updated = replace(cell, status='no_answer', detail=exc.detail)
            else:
                updated = replace(cell, status='failed', detail=str(exc),
                                  reason='blocked' if exc.reason == 'blocked' else None)
        except NotRenderable as exc:
            updated = replace(cell, status='failed', detail=str(exc))
        except Exception:
            logger.exception('prompt try call failed (line %s)', cell.line_id)
            updated = replace(cell, status='failed', detail='unexpected error')
        with _lock:
            if not state.stop.is_set():
                state.cells[index] = updated

    def run() -> None:
        try:
            with ThreadPoolExecutor(max_workers=runner.max_concurrency) as pool:
                list(pool.map(lambda item: work(*item), enumerate(state.cells)))
        finally:
            with _lock:
                state.done = True
                _active[ctx.slug] -= 1
                if not _active[ctx.slug]:
                    del _active[ctx.slug]

    Thread(target=run, daemon=True).start()
    return try_id


def get_try(try_id: str) -> dict | None:
    with _lock:
        state = _tries.get(try_id)
        if state is None:
            return None
        return {'id': try_id, 'stage': state.stage, 'done': state.done,
                'cells': [asdict(cell) for cell in state.cells]}


def try_belongs_to(try_id: str, slug: str, stage: str) -> bool:
    with _lock:
        state = _tries.get(try_id)
        return state is not None and state.slug == slug and state.stage == stage


def stop_try(try_id: str) -> bool:
    with _lock:
        state = _tries.get(try_id)
        if state is None:
            return False
        state.stop.set()
        state.cells = [replace(cell, status='cancelled') if cell.status == 'pending' else cell
                       for cell in state.cells]
    kill_owned(state.owner)
    return True
