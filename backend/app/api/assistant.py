from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from app.api.projects import project_ctx
from app.assistant import cards, engine, store
from app.assistant.registry import default_registry
from app.assistant.scrub import scrub
from app.assistant.tools.base import caller_from_request
from app.core import proc
from app.core.secrets import get_key
from app.db.models import AssistantMessage, Project, Proposal
from app.projects import list_projects, open_project

router = APIRouter()
MAX_ID = 2**63 - 1
Id = Annotated[int, Field(ge=0, le=MAX_ID)]
After = Annotated[int, Query(ge=0, le=MAX_ID)]
_LABELS = {tool.name: tool.label for tool in default_registry()._tools.values()}
_WRITES = {tool.name for tool in default_registry()._tools.values() if tool.writes}


class Context(BaseModel):
    page: str | None = Field(default=None, max_length=40)
    line_id: Id | None = None
    job_id: Id | None = None
    file_id: Id | None = None
    proposal_id: Id | None = None


def with_proposal(db, context: dict | None) -> dict | None:
    """Adds what the selected Reference proposal holds, as it is now, so the model sees the item the person picked."""
    proposal = db.get(Proposal, context['proposal_id']) if context and 'proposal_id' in context else None
    if proposal is None:
        return context
    payload = {k: v for k, v in (proposal.payload or {}).items() if k not in ('sample_line_ids', 'based_on')}
    return {**context, 'proposal': {'kind': proposal.kind, 'key': proposal.key, 'status': proposal.status,
                                    'note': proposal.note, **payload}}


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    context: Context | None = None

    @field_validator('text', mode='before')
    @classmethod
    def strip(cls, value):
        return value.strip() if isinstance(value, str) else value


class Answer(BaseModel):
    answer: Literal['run', 'cancel']


class Mode(BaseModel):
    mode: Literal['approval', 'yolo']


def runner_state(settings):
    name = settings.assistant.runner
    config = next((r for r in settings.runners if r.name == name), None)
    return {'name': name, 'ok': bool(config and config.type in ('api', 'agy') and not config.batch)}


def _label(row):
    return _LABELS.get(row.tool_name if row.role == 'tool' else (row.card or {}).get('tool') if row.role == 'card' else None)


def _out(row):
    # writes: a tool row of a tool that changes project data, so a page showing that data reads it again.
    return {**store.message_out(row, _label(row)), 'writes': row.role == 'tool' and row.tool_name in _WRITES}


def state(request, ctx, after=0):
    turns = request.app.state.assistant_turns
    settings = request.app.state.settings
    with ctx.Session() as db:
        if not turns.running(ctx.slug) and not turns.winding_down(ctx.slug) and store.settle_interrupted(db):
            db.commit()
        rows = db.scalars(select(AssistantMessage).where(AssistantMessage.id > after).order_by(AssistantMessage.id)).all()
        # A card row changes in place, and each change but pending -> running comes with a tool row of its call id.
        called = {row.tool_call_id for row in rows if row.role == 'tool'}
        older = db.scalars(select(AssistantMessage).where(AssistantMessage.id <= after, AssistantMessage.role == 'card')).all()
        resent = [row for row in older if row.card.get('state') == 'running' or row.card.get('tool_call_id') in called]
        rows = sorted([*resent, *rows], key=lambda row: row.id)
        card = store.pending_card(db)
        return {'messages': [_out(row) for row in rows], 'turn': {'running': turns.running(ctx.slug), 'partial': turns.partial(ctx.slug)},
                'last_id': db.scalar(select(func.max(AssistantMessage.id))),
                'card': _out(card) if card else None,
                'mode': store.effective_mode(db.get(Project, ctx.slug), settings),
                'runner': runner_state(settings), 'limits': {'max_tool_calls': settings.assistant.max_tool_calls}}


@router.get('/api/projects/{slug}/assistant')
def get_chat(slug: str, request: Request, after: After = 0):
    ctx = project_ctx(slug, request)
    with request.app.state.assistant_turns.locked():
        return state(request, ctx, after)


@router.post('/api/projects/{slug}/assistant/messages', status_code=202)
def post_message(slug: str, body: Message, request: Request, after: After = 0):
    ctx = project_ctx(slug, request)
    turns = request.app.state.assistant_turns
    with turns.locked():
        if turns.running(slug):
            raise HTTPException(409, 'a turn is already running')
        settings = request.app.state.settings
        if not runner_state(settings)['ok']:
            raise HTTPException(409, 'no assistant runner set')
        handle = turns.start(slug)
        try:
            config = next(r for r in settings.runners if r.name == settings.assistant.runner)
            secrets = (settings.access_token, get_key(config.name, config.base_url) if config.type == 'api' else None)
            with ctx.Session() as db:
                cards.decline_pending(db)
                context = with_proposal(db, body.context.model_dump(exclude_none=True) if body.context else None)
                store.add_message(db, 'user', text=scrub(body.text, secrets), context=scrub(context, secrets))
                db.commit()
            engine.start_turn(request.app, ctx, caller_from_request(request), handle)
        except BaseException:
            turns.finish(slug, handle)
            raise
        return state(request, ctx, after)


@router.post('/api/projects/{slug}/assistant/cards/{card_id}', status_code=202)
def answer_card(slug: str, body: Answer, request: Request, card_id: int = Path(ge=0, le=MAX_ID), after: After = 0):
    ctx = project_ctx(slug, request)
    turns = request.app.state.assistant_turns
    with turns.locked():
        if turns.running(slug):
            raise HTTPException(409, 'a turn is already running')
        with ctx.Session() as db:
            card = db.get(AssistantMessage, card_id)
            if not card or card.role != 'card':
                raise HTTPException(404, 'card not found')
            if card.card.get('state') != 'pending':
                raise HTTPException(409, 'card not pending')
        handle = turns.start(slug)
        try:
            engine.start_turn(request.app, ctx, caller_from_request(request), handle, answer=(card_id, body.answer))
        except BaseException:
            turns.finish(slug, handle)
            raise
        return state(request, ctx, after)


@router.post('/api/projects/{slug}/assistant/stop')
def stop(slug: str, request: Request, after: After = 0):
    ctx = project_ctx(slug, request)
    turns = request.app.state.assistant_turns
    with turns.locked():
        handle = turns.stop(slug)
        if handle:
            with ctx.Session() as db:
                store.add_message(db, 'assistant', kind='note', text='Stopped.')
                db.commit()
        result = state(request, ctx, after)
    if handle:
        proc.kill_owned(engine.turn_owner(slug, handle))
    return result


@router.put('/api/projects/{slug}/assistant/mode')
def put_mode(slug: str, body: Mode, request: Request):
    ctx = project_ctx(slug, request)
    with ctx.Session() as db:
        db.get(Project, slug).assistant_mode = body.mode
        db.commit()
    return {'mode': body.mode}


@router.delete('/api/projects/{slug}/assistant', status_code=204)
def clear_chat(slug: str, request: Request):
    ctx = project_ctx(slug, request)
    turns = request.app.state.assistant_turns
    with turns.locked():
        if turns.running(slug):
            raise HTTPException(409, 'stop the turn first')
        with ctx.Session() as db:
            store.clear(db)
            db.commit()
    return Response(status_code=204)


@router.delete('/api/assistant/chats')
def clear_all(request: Request):
    turns = request.app.state.assistant_turns
    with turns.locked():
        if turns.running_any():
            raise HTTPException(409, 'stop the turn first')
        settings = request.app.state.settings
        count = 0
        for project in list_projects(settings):
            with open_project(settings, project.id).Session() as db:
                count += store.clear(db)
                db.commit()
        return {'cleared': count}
