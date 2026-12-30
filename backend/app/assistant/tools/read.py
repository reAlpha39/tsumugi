from fastapi.encoders import jsonable_encoder

from app.api import characters, glossary, jobs, lines, patch, projects, setup, style_guide
from app.assistant.tools.base import MAX_RESULT_CHARS, AppRequest, Tool, ToolError, ToolResult, call_route
from app.translation.prepare_style import STYLE_GUIDE_CUT

# edit_style_guide writes back what get_style_guide read, so the read holds a whole guide up to STYLE_GUIDE_CUT
# even when its Japanese is escaped (json.dumps writes each non-ASCII character as six).
STYLE_RESULT_CHARS = 3 * STYLE_GUIDE_CUT


def without_paths(readiness: dict) -> dict:
    """Patch readiness without its file paths: the assistant's answers go to an outside model."""
    return {**readiness,
            'build': {k: v for k, v in readiness['build'].items() if k != 'file'},
            'install': {k: v for k, v in readiness['install'].items() if k not in ('folder', 'exe')}}


def _number(args, name, default, minimum):
    value = args.get(name, default)
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ToolError(f'422: invalid {name}')
    return value


def _line_text(value):
    if isinstance(value, dict):
        return {k: (v[:240] if k in ('source', 'translation') and isinstance(v, str) else _line_text(v))
                for k, v in value.items()}
    if isinstance(value, list):
        return [_line_text(v) for v in value]
    return value


def _window(env, args, needs_you=False):
    offset = _number(args, 'offset', 0, 0)
    limit = min(_number(args, 'limit', 20, 1), 20)
    result = call_route(lines.window, offset=offset, limit=limit, file_id=args.get('file_id'),
        speaker=args.get('speaker'), status=args.get('status'), qc=args.get('qc'), q=args.get('q'),
        needs_you=needs_you, reason=args.get('reason'), ctx=env.ctx)
    fields = ('id', 'file_id', 'file_path', 'ordinal', 'speaker_raw', 'source', 'translation', 'status', 'qc_status', 'reasons')
    return _line_text({**result, 'items': [{k: item[k] for k in fields} for item in result['items']]})


def _status(env, args):
    project = call_route(projects.get_one, ctx=env.ctx)
    try:
        latest = call_route(jobs.latest, ctx=env.ctx)
    except ToolError as exc:
        if not str(exc).startswith('404:'):
            raise
        latest = 'no run yet'
    waiting = call_route(lines.needs_you_counts, ctx=env.ctx)
    return {'project': {k: project[k] for k in ('id', 'title', 'progress', 'pending_proposals')},
            'needs_you': {k: waiting[k] for k in ('total', 'groups')}, 'latest_run': latest if isinstance(latest, str) else _run_fields(latest)}


def _run_fields(job):
    return {k: job[k] for k in ('id', 'stage', 'status', 'chunks_done', 'chunks_total', 'created_at',
                                  'started_at', 'finished_at', 'log', 'summary', 'stats', 'files', 'stages')}


def _explain(env, args):
    line_id = _number(args, 'line_id', None, 1)
    detail = call_route(lines.detail, line_id=line_id, ctx=env.ctx)
    history = call_route(lines.history, line_id=line_id, ctx=env.ctx)
    detail['line'].pop('preview', None)
    return _line_text({**detail, 'history': {'entries': history['entries'][:8]}})


def _run(env, args):
    job_id = _number(args, 'job_id', None, 1)
    job = call_route(jobs.get_job, job_id=job_id, ctx=env.ctx)
    after, tail = 0, []
    while True:
        page = call_route(jobs.log, job_id=job_id, after=after, limit=500, decisions=True, ctx=env.ctx)
        tail = (tail + page)[-15:]
        if len(page) < 500:
            break
        after = page[-1]['id']
    return {**_run_fields(job), 'decisions': tail}


def _proposals(env, args):
    kind = args.get('kind')
    if kind not in ('glossary', 'character', 'style_guide'):
        raise ToolError('422: unknown kind')
    data = call_route(setup.get_proposals, kind=kind, ctx=env.ctx)
    remaining = 20
    items = []
    for item in data['items'][:20]:
        samples = item.get('samples', [])[:remaining]
        remaining -= len(samples)
        items.append({**item, 'samples': samples})
    return _line_text({**data, 'items': items})


def _simple(fn, key):
    return lambda env, args: {key: call_route(fn, ctx=env.ctx)}


def _list_runs(env, args):
    return call_route(jobs.list_jobs, limit=min(_number(args, 'limit', 20, 1), 20), offset=0, ctx=env.ctx)


def _style(env, args):
    return {'style_guide': call_route(style_guide.history, ctx=env.ctx)['style_guide']}


def _count_summary(data):
    # a list is a count; a dict counts only through its `items` key (a run or a line holds other lists that are not results)
    items = data if isinstance(data, list) else data.get('items')
    return f'{len(items)} found' if isinstance(items, list) else 'Done'


def _tool(name, description, path, fn, properties=None, required=(), result_limit=MAX_RESULT_CHARS):
    params = {'type': 'object', 'properties': properties or {}, 'additionalProperties': False}
    if required:
        params['required'] = list(required)
    def run(env, args):
        for key, value in args.items():
            kind = params['properties'][key]['type']
            if (kind == 'string' and not isinstance(value, str)) or (kind == 'integer' and (not isinstance(value, int) or isinstance(value, bool))):
                raise ToolError(f'422: invalid {key}')
            if kind == 'integer' and key != 'limit' and not -(2**63) <= value < 2**63:
                raise ToolError(f'422: invalid {key}')
        data = jsonable_encoder(fn(env, args))
        return ToolResult(_count_summary(data), data)
    return Tool(name, 'read', name.replace('_', ' ').capitalize(), description, params, run,
                route=('GET', '/api/projects/{slug}' + path), writes=False, result_limit=result_limit)


_STRING = {'type': 'string'}
_INT = {'type': 'integer'}
_PAGE = {'limit': _INT, 'offset': _INT}


def read_tools():
    return [
        _tool('project_status', 'Read project progress and latest run', '', _status),
        _tool('needs_you', 'List lines needing attention', '/lines', lambda e, a: _window(e, a, True), {'reason': _STRING, **_PAGE}),
        _tool('search_lines', 'Search project lines', '/lines', _window, {'q': _STRING, 'file_id': _INT, 'status': _STRING, 'qc': _STRING, 'speaker': _STRING, **_PAGE}),
        _tool('list_files', 'List script files', '/files', _simple(lines.files, 'items')),
        _tool('explain_line', 'Read a line and its history', '/lines/{line_id}/detail', _explain, {'line_id': _INT}, ('line_id',)),
        _tool('list_runs', 'List runs: Pipeline, Reference, Audit terms, Name speakers and Extract; each item has a kind (pipeline, prepare, audit, names, extract), and files and lines count only for pipeline', '/jobs', _list_runs, {'limit': _INT}),
        _tool('get_run', 'Read a run and its decisions', '/jobs/{job_id}', _run, {'job_id': _INT}, ('job_id',)),
        _tool('list_characters', 'List characters', '/characters', _simple(characters.list_characters, 'items')),
        _tool('speakers_without_character', 'List speakers without a character', '/speakers', _simple(characters.speakers, 'items')),
        _tool('list_glossary', 'List glossary entries', '/glossary', _simple(glossary.list_glossary, 'items')),
        _tool('list_proposals', 'List reference proposals', '/proposals', _proposals, {'kind': {'type': 'string', 'enum': ['glossary', 'character', 'style_guide']}}, ('kind',)),
        _tool('get_style_guide', 'Read the style guide', '/style-guide/history', _style, result_limit=STYLE_RESULT_CHARS),
        _tool('patch_readiness', 'Read whether the patch can be built and what it would hold', '/patch/readiness',
              lambda e, a: without_paths(call_route(patch.get_readiness, request=AppRequest(e.app), ctx=e.ctx))),
    ]
