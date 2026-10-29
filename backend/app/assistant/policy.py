from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from app.assistant.tools.base import Caller, Tool, ToolError, bounded_id
from app.core.config import Settings
from app.db.models import Line


@dataclass(frozen=True)
class Decision:
    action: Literal['run', 'ask']
    ask: Literal['mode', 'always', 'locked'] | None = None
    notice: str | None = None


def decide(tool: Tool, args: dict, mode: str, db: Session) -> Decision:
    if not tool.writes:
        return Decision('run')
    if tool.ask == 'always':
        return Decision('ask', 'always')
    if tool.protects_person_lines and 'line_id' in args:
        line = db.get(Line, args['line_id'])
        if line is None:
            return Decision('run')
        if line.status in ('reviewed', 'approved'):
            return Decision('ask', 'locked', f'This replaces a line you {line.status}')
    if tool.group in ('read', 'try_prompt') or mode == 'yolo':
        return Decision('run')
    return Decision('ask', 'mode')


def authorize(tool: Tool, caller: Caller, settings: Settings) -> None:
    if tool.needs == 'host_action' and not (caller.is_host or settings.lan_host_actions):
        raise ToolError('host only')


def check_args(tool: Tool, args: dict) -> None:
    required = set(tool.parameters.get('required', []))
    missing = required - args.keys()
    if missing:
        raise ToolError(f'Missing required argument: {sorted(missing)[0]}')
    unknown = args.keys() - tool.parameters.get('properties', {}).keys()
    if unknown:
        raise ToolError(f'Unexpected argument: {sorted(unknown)[0]}')
    if 'line_id' in args:  # before decide, the engine and the card read the line with it
        bounded_id(args['line_id'], 'line_id')
    if tool.writes:
        reason = args.get('reason')
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 300:
            raise ToolError('reason must be nonblank and at most 300 characters')
