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


def trim_result(data: dict) -> dict:
    encoded = json.dumps(data)
    if len(encoded) <= MAX_RESULT_CHARS:
        return data
    # Escaping the excerpt again can increase its size; bound the final JSON too.
    lo, hi = 0, len(encoded)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        result = {'truncated': True, 'text': encoded[:mid]}
        if len(json.dumps(result)) <= MAX_RESULT_CHARS:
            lo = mid
        else:
            hi = mid - 1
    return {'truncated': True, 'text': encoded[:lo]}
