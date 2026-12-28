import json
import threading
import time

import pytest

from app.assistant.engine import TurnHandle, _call
from app.assistant.registry import default_registry
from app.assistant.tools.base import Caller
from app.db.models import Job, JobEvent, Line, Project, Revision, ScriptFile
from app.engines.bgi.encoding import UnencodableText
from app.translation.chat import ToolCall
from tests.assistant.fakes import invoke
from tests.fakes import FakeRunner

NAMES = ['start_run', 'pause_run', 'resume_run', 'stop_run', 'start_prepare', 'qc_recheck_preview', 'qc_recheck_apply', 'build_patch']


class GateRunner(FakeRunner):
    """Holds every chunk until released, so a test can look at a run that is still going."""

    def __init__(self):
        super().__init__()
        self.gate = threading.Event()

    def translate(self, req, on_retry=None):
        assert self.gate.wait(10)
        return super().translate(req, on_retry)


@pytest.fixture
def setup(app, project_slug, ctx_for):
    return app, ctx_for(project_slug)


def wait_for_status(ctx, job_id, status, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with ctx.Session() as db:
            if db.get(Job, job_id).status == status:
                return
        time.sleep(.02)
    raise AssertionError(f'job {job_id} never became {status}')


def test_start_run_returns_the_job_id_at_once_and_runs_in_the_background(setup, monkeypatch):
    app, ctx = setup
    runner = GateRunner()
    monkeypatch.setattr('app.api.jobs.runner_for', lambda *a: runner)
    try:
        result, summary, ok = invoke(app, ctx, 'start_run', {'reason': 'draft it'})
        assert ok is None and result == {'job_id': result['job_id']}
        with ctx.Session() as db:
            assert db.get(Job, result['job_id']).status in ('queued', 'running')
            assert db.query(Line).filter(Line.translation.like('EN%')).count() == 0
    finally:
        runner.gate.set()
    wait_for_status(ctx, result['job_id'], 'done')
    with ctx.Session() as db:
        assert db.query(Line).filter(Line.translation.like('EN%')).count() > 0


def test_started_run_gets_the_mirror_event(setup, monkeypatch):
    app, ctx = setup
    runner = GateRunner()
    runner.gate.set()
    monkeypatch.setattr('app.api.jobs.runner_for', lambda *a: runner)
    result, _, _ = invoke(app, ctx, 'start_run', {'reason': 'draft it'})
    wait_for_status(ctx, result['job_id'], 'done')
    with ctx.Session() as db:
        events = db.query(JobEvent).filter(JobEvent.job_id == result['job_id'], JobEvent.kind == 'assistant').all()
        assert len(events) == 1 and events[0].data['tool'] == 'start_run' and events[0].data['note'] == 'draft it'


def test_start_run_is_refused_like_the_page_when_review_is_off_and_routes_wait(setup, monkeypatch):
    app, ctx = setup
    monkeypatch.setattr('app.api.jobs.runner_for', lambda _s, _p, stage: None if stage == 'review' else FakeRunner())
    with ctx.Session() as db:
        script = db.query(ScriptFile.id).scalar()
        db.query(Project).update({'route_review': True, 'routes': [{'name': 'Nana', 'before': [], 'scripts': [script]}],
                                  'stage_runners': {'draft': 'd'}})
        db.commit()
    result, _, ok = invoke(app, ctx, 'start_run', {'reason': 'read the routes'})
    assert ok is False and result == {'error': '409: Route review needs a Review runner.'}


def test_start_run_when_a_run_is_active_is_the_routes_409_as_tool_error(setup, make_job_ctx, monkeypatch):
    app, ctx = setup
    monkeypatch.setattr('app.api.jobs.runner_for', lambda *a: FakeRunner())
    make_job_ctx(ctx, stage='draft', options={'pipeline': True}, status='paused')
    result, _, ok = invoke(app, ctx, 'start_run', {'reason': 'again'})
    assert ok is False and result == {'error': '409: a run is already active'}


def test_start_run_without_a_draft_runner_is_the_routes_409(setup):
    result, _, ok = invoke(*setup, 'start_run', {'reason': 'go'})
    assert ok is False and result == {'error': '409: no draft runner'}


def test_start_run_schema_has_no_overwrite_reviewed_and_extra_keys_are_refused(setup, monkeypatch):
    app, ctx = setup
    monkeypatch.setattr('app.api.jobs.runner_for', lambda *a: FakeRunner())
    tool = default_registry().get('start_run')
    assert 'overwrite_reviewed' not in json.dumps(tool.parameters)
    assert tool.parameters['properties']['options']['properties'].keys() == {
        'include_drafted', 'review_accepted', 'review_again', 'fluency_accepted', 'fluency_again', 'escalate_again'}
    assert tool.parameters['properties']['options']['additionalProperties'] is False
    for args in [{'options': {'overwrite_reviewed': True}}, {'options': {'bogus': True}}, {'options': {'review_again': 'yes'}},
                 {'options': []}, {'scope': {'file_ids': [1]}}, {'file_ids': []}, {'file_ids': 'all'}, {'file_ids': [True]},
                 {'file_ids': [0]}, {'file_ids': [2**63]}, {'file_ids': list(range(1, 102))}]:
        for mode in ('yolo', 'approval'):
            result, _, ok = invoke(app, ctx, 'start_run', {'reason': 'go', **args}, mode)
            assert ok is False and 'error' in result, (args, mode)
    with ctx.Session() as db:
        assert db.query(Job).filter(Job.stage == 'draft').count() == 0


def test_start_run_in_approval_makes_a_card_with_counts_and_in_yolo_runs(setup, monkeypatch):
    app, ctx = setup
    runner = GateRunner()
    monkeypatch.setattr('app.api.jobs.runner_for', lambda *a: runner)
    with ctx.Session() as db:
        file_id = db.query(ScriptFile).one().id
        db.get(Project, ctx.slug).stage_runners = {'review': 'r', 'escalate': 'e'}
        db.query(Line).filter(Line.ordinal == 1).update({'status': 'accepted'})
        db.commit()
        expected = db.query(Line).filter(Line.status.in_(('untranslated', 'drafted'))).count()
    try:
        _, _, ok = invoke(app, ctx, 'start_run', {'reason': 'go', 'file_ids': [file_id]}, 'approval')
        assert ok == 'card'
        with ctx.Session() as db:
            from app.assistant.store import pending_card
            card = pending_card(db).card
            assert card['summary'] == f'Run pipeline on file {file_id}, review on, escalate on, about {expected} lines'
            assert db.query(Job).filter(Job.stage == 'draft').count() == 0
        result, _, ok = invoke(app, ctx, 'start_run', {'reason': 'go'}, 'yolo')
        assert ok is None
        with ctx.Session() as db:
            assert db.get(Job, result['job_id']).options['pipeline'] is True
    finally:
        runner.gate.set()
    wait_for_status(ctx, result['job_id'], 'done')


def test_pause_resume_stop_follow_the_routes_transitions(setup, make_job_ctx):
    app, ctx = setup
    job_id = make_job_ctx(ctx, stage='draft', options={'pipeline': True}, status='running')
    args = {'reason': 'why', 'job_id': job_id}
    result, _, ok = invoke(app, ctx, 'resume_run', args)
    assert ok is False and '409' in result['error']
    assert invoke(app, ctx, 'pause_run', args)[0] == {'job_id': job_id, 'status': 'paused'}
    assert invoke(app, ctx, 'resume_run', args)[0] == {'job_id': job_id, 'status': 'running'}
    assert invoke(app, ctx, 'stop_run', args)[0] == {'job_id': job_id, 'status': 'cancelled'}
    assert invoke(app, ctx, 'pause_run', args)[2] is False
    with ctx.Session() as db:
        assert db.get(Job, job_id).status == 'cancelled'
        assert [e.data['tool'] for e in db.query(JobEvent).filter(JobEvent.job_id == job_id, JobEvent.kind == 'assistant')] == [
            'pause_run', 'resume_run', 'stop_run']


@pytest.mark.parametrize('job_id', [0, -1, 2**63, True, '1', None, 1.5])
def test_job_id_is_bounded_and_never_crashes(setup, job_id):
    for mode in ('yolo', 'approval'):
        result, _, ok = invoke(*setup, 'stop_run', {'reason': 'x', 'job_id': job_id}, mode)
        assert ok is False and 'error' in result


def test_stop_unknown_job_is_the_routes_404_and_missing_arguments_are_refused(setup):
    result, _, ok = invoke(*setup, 'stop_run', {'reason': 'x', 'job_id': 999})
    assert ok is False and '404' in result['error']
    assert invoke(*setup, 'stop_run', {'reason': 'x'})[0]['error'].startswith('Missing required argument')
    assert invoke(*setup, 'pause_run', {'job_id': 1})[0]['error'].startswith('Missing required argument: reason')


def test_start_prepare_and_409_without_runner(setup, monkeypatch):
    app, ctx = setup
    result, _, ok = invoke(app, ctx, 'start_prepare', {'reason': 'setup'})
    assert ok is False and result == {'error': '409: no prepare runner'}
    monkeypatch.setattr('app.api.setup.prepare_runner_for', lambda *a: FakeRunner())
    monkeypatch.setattr('app.api.setup.run_prepare', lambda *a: None)
    result, _, ok = invoke(app, ctx, 'start_prepare', {'reason': 'setup', 'include_declined': True})
    assert ok is None
    with ctx.Session() as db:
        job = db.get(Job, result['job_id'])
        assert job.stage == 'prepare' and job.options == {'prepare': True, 'include_declined': True, 'fallback': False}
        assert db.query(JobEvent).filter(JobEvent.job_id == job.id, JobEvent.kind == 'assistant').count() == 1
    for bad in ('yes', 1, None):
        assert invoke(app, ctx, 'start_prepare', {'reason': 'x', 'include_declined': bad})[2] is False


def test_preview_runs_without_a_card_in_approval_and_apply_asks(setup):
    app, ctx = setup
    preview = default_registry().get('qc_recheck_preview')
    assert preview.writes is False and 'reason' not in preview.parameters['properties']
    result, summary, ok = invoke(app, ctx, 'qc_recheck_preview', {}, 'approval')
    assert ok is None and {'checked', 'would_send_back', 'by_reason', 'samples'} <= result.keys()
    assert invoke(app, ctx, 'qc_recheck_apply', {'reason': 'check'}, 'approval')[2] == 'card'
    result, _, ok = invoke(app, ctx, 'qc_recheck_apply', {'reason': 'check'}, 'yolo')
    assert ok is None and {'checked', 'sent_back', 'by_reason'} <= result.keys()
    assert invoke(app, ctx, 'qc_recheck_preview', {'reason': 'x'})[2] is False


def test_recheck_is_the_routes_409_while_a_run_is_active(setup, make_job_ctx):
    app, ctx = setup
    make_job_ctx(ctx, stage='draft', options={'pipeline': True}, status='running')
    for name, args in [('qc_recheck_preview', {}), ('qc_recheck_apply', {'reason': 'x'})]:
        result, _, ok = invoke(app, ctx, name, args)
        assert ok is False and '409' in result['error']


def test_group_switch_off_hides_these_tools(setup):
    app, ctx = setup
    assert [t.name for t in default_registry().offered(app.state.settings) if t.group == 'run_control'] == NAMES
    app.state.settings.assistant.groups.run_control = False
    offered = [t.name for t in default_registry().offered(app.state.settings)]
    assert not set(NAMES) & set(offered)
    result, _, ok = invoke(app, ctx, 'qc_recheck_preview', {})
    assert ok is False and result == {'error': 'Unknown or disabled tool.'}


def test_reviewed_lines_are_never_overwritten_by_an_assistant_started_run(setup, monkeypatch):
    app, ctx = setup
    runner = GateRunner()
    runner.gate.set()
    monkeypatch.setattr('app.api.jobs.runner_for', lambda *a: runner)
    with ctx.Session() as db:
        lines = db.query(Line).order_by(Line.ordinal).all()
        lines[0].status, lines[0].translation = 'reviewed', 'mine'
        lines[1].status, lines[1].translation = 'approved', 'also mine'
        db.commit()
        reviewed, approved = lines[0].id, lines[1].id
    options = {'include_drafted': True, 'review_accepted': True, 'review_again': True, 'fluency_accepted': True,
               'fluency_again': True, 'escalate_again': True}
    result, _, ok = invoke(*setup, 'start_run', {'reason': 'redo all', 'options': options})
    assert ok is None
    wait_for_status(ctx, result['job_id'], 'done')
    with ctx.Session() as db:
        assert db.get(Line, reviewed).translation == 'mine' and db.get(Line, reviewed).status == 'reviewed'
        assert db.get(Line, approved).translation == 'also mine' and db.get(Line, approved).status == 'approved'
        assert db.query(Revision).filter(Revision.line_id.in_((reviewed, approved))).count() == 0
        assert db.get(Job, result['job_id']).options['overwrite_reviewed'] is False
        assert db.query(Line).filter(Line.translation.like('EN%')).count() > 0


def test_card_counts_accepted_lines_and_names_options_when_include_drafted_is_on(setup):
    app, ctx = setup
    from app.assistant.store import pending_card
    with ctx.Session() as db:
        db.query(Line).filter(Line.ordinal <= 2).update({'status': 'accepted'})
        db.commit()
        plain = db.query(Line).filter(Line.status.in_(('untranslated', 'drafted'))).count()
        total = plain + db.query(Line).filter(Line.status == 'accepted').count()
    assert total > plain
    for args, count, suffix in [({}, plain, ''),
                                ({'options': {'include_drafted': True, 'review_accepted': True}}, total, ', options: include_drafted, review_accepted'),
                                ({'options': {'review_again': True, 'escalate_again': False}}, plain, ', options: review_again')]:
        assert invoke(app, ctx, 'start_run', {'reason': 'go', **args}, 'approval')[2] == 'card'
        with ctx.Session() as db:
            row = pending_card(db)
            assert row.card['summary'] == f'Run pipeline on all files, about {count} lines{suffix}'
            row.card = {**row.card, 'state': 'declined'}
            db.commit()


@pytest.mark.parametrize('stage,option', [('review', 'review_accepted'), ('fluency', 'fluency_accepted')])
def test_card_counts_accepted_lines_when_a_stage_will_work_on_them(setup, stage, option):
    app, ctx = setup
    from app.assistant.store import pending_card
    with ctx.Session() as db:
        db.query(Line).filter(Line.ordinal <= 2).update({'status': 'accepted'})
        db.commit()
        plain = db.query(Line).filter(Line.status.in_(('untranslated', 'drafted'))).count()
        total = plain + db.query(Line).filter(Line.status == 'accepted').count()
    assert total > plain
    for runner, count in [(False, plain), (True, total)]:
        with ctx.Session() as db:
            db.get(Project, ctx.slug).stage_runners = {stage: 'r'} if runner else {}
            db.commit()
        assert invoke(app, ctx, 'start_run', {'reason': 'go', 'options': {option: True}}, 'approval')[2] == 'card'
        with ctx.Session() as db:
            row = pending_card(db)
            stage_text = f', {stage} on' if runner else ''
            assert row.card['summary'] == f'Run pipeline on all files{stage_text}, about {count} lines, options: {option}'
            row.card = {**row.card, 'state': 'declined'}
            db.commit()


def test_build_patch_asks_then_builds_and_a_refusal_is_a_tool_error(setup, monkeypatch):
    app, ctx = setup
    monkeypatch.setattr('app.patching.build', lambda ctx, settings: 'patch.xp3')
    assert invoke(app, ctx, 'build_patch', {'reason': 'ship it'}, 'approval')[2] == 'card'
    result, _, ok = invoke(app, ctx, 'build_patch', {'reason': 'ship it'})
    assert ok is None and result['patch'] == 'patch.xp3'

    def empty(ctx, settings):
        raise ValueError('empty')
    monkeypatch.setattr('app.patching.build', empty)
    result, _, ok = invoke(app, ctx, 'build_patch', {'reason': 'ship it'})
    assert ok is False and '409' in result['error']


def test_build_patch_names_the_lines_shift_jis_cannot_store(setup, monkeypatch):
    app, ctx = setup

    def refuses(ctx, settings):
        raise UnencodableText([('a.bgi', 3)])
    monkeypatch.setattr('app.patching.build', refuses)
    result, _, ok = invoke(app, ctx, 'build_patch', {'reason': 'ship it'})
    assert ok is False and '422' in result['error'] and 'a.bgi:3' in result['error']


def test_patch_tools_leave_out_the_paths(setup, monkeypatch):
    app, ctx = setup
    monkeypatch.setattr('app.patching.build', lambda ctx, settings: 'patch.xp3')
    read, _, _ = invoke(app, ctx, 'patch_readiness', {})
    built, _, _ = invoke(app, ctx, 'build_patch', {'reason': 'ship it'})
    for readiness in (read, built['readiness']):
        assert readiness['build']['state'] == 'not_built'
        assert 'file' not in readiness['build']
        assert 'folder' not in readiness['install'] and 'exe' not in readiness['install']


def test_qc_tool_descriptions_say_no_agent_is_called():
    tools = {t.name: t for t in default_registry()._tools.values()}
    for name in ('qc_recheck_preview', 'qc_recheck_apply'):
        assert 'no agent call' in tools[name].description
