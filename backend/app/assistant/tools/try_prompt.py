import json

from app.api import prompts
from app.assistant.tools.base import MAX_RESULT_CHARS, AppRequest, ToolError, ToolResult, action_tool, bounded_id as _id, build_body, call_route
from app.db.models import Project
from app.translation.prompt import active_template
from app.translation.studio import STUDIO_STAGES

_BASE = '/api/projects/{slug}/prompts'
MAX_LINES = 20
MAX_TEMPLATES = 2
MAX_TRY_ID = 64
MAX_CELL_TEXT = 400
_STAGE = {'type': 'string', 'enum': list(STUDIO_STAGES)}
_TEMPLATE = {'type': 'object', 'properties': {'system': {'type': 'string'}, 'user': {'type': 'string'}},
             'required': ['system', 'user'], 'additionalProperties': False}


def _stage(args):
    stage = args.get('stage')
    if stage not in STUDIO_STAGES:
        raise ToolError('422: invalid stage')
    return stage


def _list(args, name, low, high):
    value = args.get(name)
    if not isinstance(value, list) or not low <= len(value) <= high:
        raise ToolError(f'422: {name} must have {low} to {high} items')
    return value


def _runner_name(env, stage, args):
    name = args.get('runner')
    if name is not None:
        if not isinstance(name, str) or not name or len(name) > 200:
            raise ToolError('422: invalid runner')
        return name
    with env.ctx.Session() as db:
        stage_runners = db.get(Project, env.ctx.slug).stage_runners or {}
    name = stage_runners.get('escalate' if stage in ('escalate_group', 'rereview_check', 'rereview_check_group') else stage) or (stage_runners.get('draft') if stage == 'autofix' else None)
    if not name:
        raise ToolError(f'409: no runner set for {stage} stage')
    return name


def _templates(env, stage, args):
    if 'templates' in args:
        return [build_body(prompts.TemplateBody, t) for t in _list(args, 'templates', 1, MAX_TEMPLATES)]
    with env.ctx.Session() as db:
        saved = active_template(db, stage)
    return [prompts.TemplateBody(system=saved.system, user=saved.user)]


def _try(env, args):
    stage = _stage(args)
    line_ids = [_id(value, 'line_ids') for value in _list(args, 'line_ids', 1, MAX_LINES)]
    body = prompts.TryBody(line_ids=line_ids, runner=_runner_name(env, stage, args), templates=_templates(env, stage, args))
    data = call_route(prompts.create_try, stage=stage, body=body, request=AppRequest(env.app), ctx=env.ctx)
    return ToolResult(f"Started try {data['id']} on {len(set(line_ids))} lines; poll it with get_try", {'try_id': data['id'], 'stage': stage})


def _fit(data):
    """Cell strings cut shorter until the whole result fits MAX_RESULT_CHARS, so trim_result never cuts mid-cell."""
    limit = MAX_CELL_TEXT
    while True:
        cells = [{key: value[:limit] if isinstance(value, str) else value for key, value in cell.items()} for cell in data['cells']]
        if limit <= 10 or len(json.dumps({**data, 'cells': cells})) <= MAX_RESULT_CHARS:
            return {**data, 'cells': cells}
        limit //= 2


def _get_try(env, args):
    stage = _stage(args)
    try_id = args.get('try_id')
    if not isinstance(try_id, str) or not 0 < len(try_id) <= MAX_TRY_ID:
        raise ToolError('422: invalid try_id')
    data = call_route(prompts.poll_try, stage=stage, try_id=try_id, ctx=env.ctx)
    result = _fit({'try_id': try_id, 'stage': stage, 'done': data['done'], 'cells': data['cells']})
    cells = result['cells']
    done = sum(cell['status'] != 'pending' for cell in cells)
    return ToolResult(f"Try {try_id}: {done} of {len(cells)} cells {'done' if data['done'] else 'finished so far'}", result)


def try_prompt_tools():
    return [
        action_tool('try_prompt', 'try_prompt', 'Try a prompt', 'Run a stage prompt on 1 to 20 lines with a runner, one call per line and template, and write nothing. '
                    'Returns a try id at once; poll it with get_try. Defaults: the saved template and the stage runner.',
                    _try, ('POST', f'{_BASE}/{{stage}}/try'),
                    {'stage': _STAGE, 'line_ids': {'type': 'array', 'items': {'type': 'integer'}, 'minItems': 1, 'maxItems': MAX_LINES},
                     'runner': {'type': 'string'}, 'templates': {'type': 'array', 'items': _TEMPLATE, 'minItems': 1, 'maxItems': MAX_TEMPLATES}},
                    ('stage', 'line_ids'), writes=False),
        action_tool('try_prompt', 'get_try', 'Get try', 'The state and answers of a try started with try_prompt',
                    _get_try, ('GET', f'{_BASE}/{{stage}}/try/{{try_id}}'), {'stage': _STAGE, 'try_id': {'type': 'string'}},
                    ('stage', 'try_id'), writes=False),
    ]
