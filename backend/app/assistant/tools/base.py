import json
from dataclasses import dataclass
from typing import Callable, Literal

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import is_host
from app.projects import ProjectContext

MAX_RESULT_CHARS = 8000
MAX_ID = 2**63 - 1  # SQLite integers are 64-bit signed


@dataclass(frozen=True)
class Caller:
    is_host: bool


def caller_from_request(request) -> Caller:
    return Caller(is_host=is_host(request))


@dataclass(frozen=True)
class ToolEnv:
    app: object
    ctx: ProjectContext
    caller: Caller
    approval_snapshot: dict | None = None

    @property
    def settings(self) -> Settings:
        return self.app.state.settings


@dataclass(frozen=True)
class ToolResult:
    summary: str
    data: dict
    job_id: int | None = None
    line_ids: tuple[int, ...] = ()


class ToolError(Exception):
    pass


def call_route(fn, **kwargs):
    try:
        return fn(**kwargs)
    except HTTPException as exc:
        raise ToolError(f'{exc.status_code}: {exc.detail}') from exc
    except ValidationError as exc:
        raise ToolError(f'422: {exc}') from exc


@dataclass(frozen=True)
class AppRequest:
    app: object


@dataclass(frozen=True)
class CardText:
    summary: str
    notice: str | None = None
    diff: dict | None = None


@dataclass(frozen=True)
class Tool:
    name: str
    group: str
    label: str
    description: str
    parameters: dict
    run: Callable[[ToolEnv, dict], ToolResult]
    route: tuple[str, str] | None = None
    writes: bool = True
    ask: Literal['mode', 'always'] = 'mode'
    protects_person_lines: bool = False
    describe: Callable[[Session, dict], CardText] | None = None
    needs: Literal['host_action'] | None = None
    result_limit: int = MAX_RESULT_CHARS  # trim_result's bound for this tool's result


def line_snapshot(line) -> dict:
    """What a person-line write must still find; the one place that says which fields count."""
    return {'status': line.status, 'translation': line.translation}


def checked_snapshot(snapshot: dict | None) -> dict | None:
    """None means no check was asked for; anything else must be complete, so an empty one cannot disable the check."""
    if snapshot is not None and not {'status', 'translation'} <= snapshot.keys():
        raise ToolError('409: the line snapshot is incomplete')
    return snapshot


def trim_result(data: dict, limit: int = MAX_RESULT_CHARS) -> dict:
    encoded = json.dumps(data)
    if len(encoded) <= limit:
        return data
    # Escaping the excerpt again can increase its size; bound the final JSON too.
    lo, hi = 0, len(encoded)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        result = {'truncated': True, 'text': encoded[:mid]}
        if len(json.dumps(result)) <= limit:
            lo = mid
        else:
            hi = mid - 1
    return {'truncated': True, 'text': encoded[:lo]}


def bounded_id(value, name):
    if not isinstance(value, int) or isinstance(value, bool) or not 0 < value <= MAX_ID:
        raise ToolError(f'422: invalid {name}')
    return value


def build_body(model, data):
    """A route's own pydantic body from a model's arguments, so the route's 422 rules are the tool's."""
    if not isinstance(data, dict):
        raise ToolError('422: invalid arguments')
    unknown = data.keys() - model.model_fields.keys()
    if unknown:
        raise ToolError(f'422: unknown field: {str(sorted(unknown)[0])[:40]}')
    try:
        return model(**data)
    except ValidationError as exc:
        raise ToolError('422: ' + '; '.join(': '.join(filter(None, ('.'.join(map(str, e['loc'])), e['msg']))) for e in exc.errors())) from exc


_REASON = {'type': 'string', 'description': 'Why you are doing this, in one sentence'}


def action_tool(group, name, label, description, run, route, properties=None, required=(), *, writes=True, describe=None, protects_person_lines=False, ask='mode'):
    properties = {**({'reason': _REASON} if writes else {}), **(properties or {})}
    needed = [*(['reason'] if writes else []), *required]
    params = {'type': 'object', 'properties': properties, 'additionalProperties': False, **({'required': needed} if needed else {})}
    return Tool(name, group, label, description, params, run, route=route, writes=writes, describe=describe,
                protects_person_lines=protects_person_lines, ask=ask)


def started(label, job):
    return ToolResult(f"Started {label} {job['id']}", {'job_id': job['id']}, job_id=job['id'])
