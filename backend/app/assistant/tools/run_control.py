import json

from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from app.api import jobs, patch, qc, setup
from app.assistant.tools.base import AppRequest, CardText, ToolError, ToolResult, action_tool, bounded_id as _id, call_route, started
from app.assistant.tools.read import without_paths
from app.db.models import Line, Project

MAX_FILES = 100
# `overwrite_reviewed` is left out on purpose: an assistant run never replaces a line a person reviewed.
RUN_OPTIONS = ('include_drafted', 'review_accepted', 'review_again', 'fluency_accepted', 'fluency_again', 'escalate_again')
OPTIONAL_STAGES = ('review', 'fluency', 'escalate', 'judge')


def _run_body(args):
    file_ids = args.get('file_ids')
    if file_ids is not None:
        if not isinstance(file_ids, list) or not 0 < len(file_ids) <= MAX_FILES:
            raise ToolError('422: invalid file_ids')
        file_ids = [_id(value, 'file_ids') for value in file_ids]
    options = args.get('options', {})
    if not isinstance(options, dict):
        raise ToolError('422: invalid options')
    for key, value in options.items():
        if key not in RUN_OPTIONS:
            raise ToolError(f'422: unknown option: {str(key)[:40]}')
        if not isinstance(value, bool):
            raise ToolError(f'422: invalid option {key}')
    return jobs.RunIn(scope=jobs.Scope(file_ids=file_ids), options=jobs.Options(**options))


def _describe_run(db, args):
    body = _run_body(args)
    file_ids = body.scope.file_ids
    scope = 'all files' if file_ids is None else f"file{'s' if len(file_ids) > 1 else ''} {', '.join(map(str, file_ids))}"
    stage_runners = db.query(Project).one().stage_runners or {}
    # select_lines takes untranslated lines, and drafted and accepted ones with include_drafted. Drafted lines are
    # also what the review, fluency and escalate stages work on, and a stage with its runner set and its
    # *_accepted option on works on accepted lines too, so all of those count.
    options = body.options
    accepted = options.include_drafted or any(
        getattr(options, f'{stage}_accepted') and stage_runners.get(stage) for stage in ('review', 'fluency'))
    statuses = ('untranslated', 'drafted', 'accepted') if accepted else ('untranslated', 'drafted')
    count = select(func.count(Line.id)).where(Line.status.in_(statuses))
    if file_ids is not None:
        count = count.where(Line.file_id.in_(file_ids))
    parts = [scope, *(f'{stage} on' for stage in OPTIONAL_STAGES if stage_runners.get(stage)),
             f'about {db.scalar(count)} lines']
    enabled = [name for name in RUN_OPTIONS if getattr(body.options, name)]
    return CardText(f"Run pipeline on {', '.join(parts)}" + (f", options: {', '.join(enabled)}" if enabled else ''))


def _start_run(env, args):
    return started('run', call_route(jobs.start_pipeline, body=_run_body(args), request=AppRequest(env.app), ctx=env.ctx))


def _include_declined(args):
    value = args.get('include_declined', False)
    if not isinstance(value, bool):
        raise ToolError('422: invalid include_declined')
    return value


def _start_prepare(env, args):
    body = setup.PrepareIn(include_declined=_include_declined(args))
    return started('prepare', call_route(setup.start_prepare, request=AppRequest(env.app), body=body, ctx=env.ctx))


def _control(fn, past):
    def run(env, args):
        job_id = _id(args['job_id'], 'job_id')
        job = call_route(fn, job_id=job_id, ctx=env.ctx)
        return ToolResult(f'{past} run {job_id}', {'job_id': job_id, 'status': job['status']}, job_id=job_id)
    return run


def _describe_control(verb):
    return lambda db, args: CardText(f"{verb} run {_id(args['job_id'], 'job_id')}")


def _preview(env, args):
    data = call_route(qc.preview_qc_recheck, ctx=env.ctx)
    return ToolResult(f"Re-check would send back {data['would_send_back']} of {data['checked']} lines", data)


def _apply(env, args):
    data = call_route(qc.apply_qc_recheck, ctx=env.ctx)
    return ToolResult(f"Re-checked {data['checked']} lines, sent back {data['sent_back']}", data)


def _build_patch(env, args):
    data = call_route(patch.build, request=AppRequest(env.app), ctx=env.ctx)
    if isinstance(data, JSONResponse):  # the route answers stale, empty and Shift-JIS refusals itself, not by raising
        body = json.loads(data.body)
        detail = f"{body['detail']} ({body['file']})" if body.get('file') else body['detail']
        raise ToolError(f'{data.status_code}: {detail}')
    return ToolResult(f"Built the patch: {data['patch']}", {**data, 'readiness': without_paths(data['readiness'])})


_QC_IN_CODE = 'it runs the QC rules in code (Japanese left, Japanese punctuation, missing symbols (hearts), too long for the box, glossary), with no agent call'
_JOB_ID = {'job_id': {'type': 'integer', 'description': 'The run id'}}
_BASE = '/api/projects/{slug}'


def _tool(*args, **kwargs):
    return action_tool('run_control', *args, **kwargs)


def run_control_tools():
    return [
        _tool('start_run', 'Run pipeline', 'Start a pipeline run over all files or the given ones; it returns at once with the run id',
              _start_run, ('POST', f'{_BASE}/pipeline'),
              {'file_ids': {'type': 'array', 'items': {'type': 'integer'}, 'minItems': 1, 'maxItems': MAX_FILES},
               'options': {'type': 'object', 'properties': {name: {'type': 'boolean'} for name in RUN_OPTIONS},
                           'additionalProperties': False}},
              describe=_describe_run),
        *(_tool(name, label, f'{label} the run with this id', _control(jobs_fn, past),
                ('POST', f'{_BASE}/jobs/{{job_id}}/{name.split("_")[0]}'), _JOB_ID, ('job_id',), describe=_describe_control(label))
          for name, label, past, jobs_fn in (('pause_run', 'Pause', 'Paused', jobs.pause), ('resume_run', 'Resume', 'Resumed', jobs.resume),
                                             ('stop_run', 'Stop', 'Stopped', jobs.stop))),
        _tool('start_prepare', 'Run Reference', 'Start a prepare run: it asks the agent for glossary, speaker and style guide proposals',
              _start_prepare, ('POST', f'{_BASE}/prepare'), {'include_declined': {'type': 'boolean'}}),
        _tool('qc_recheck_preview', 'Preview QC re-check', f'Count how many translated lines a QC re-check would send back; changes nothing; {_QC_IN_CODE}',
              _preview, ('POST', f'{_BASE}/qc/recheck/preview'), writes=False),
        _tool('qc_recheck_apply', 'Re-check QC', f'Re-check every translated line and send an accepted one with a QC issue back to drafted (Triage); {_QC_IN_CODE}. '
              'The next pipeline run auto-fixes them with the Auto-fix runner',
              _apply, ('POST', f'{_BASE}/qc/recheck')),
        _tool('build_patch', 'Build patch', 'Build the game patch from the translated lines into the workspace; installing it is the owner\'s',
              _build_patch, ('POST', f'{_BASE}/patch/build')),
    ]
