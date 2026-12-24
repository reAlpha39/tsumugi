import time
from types import SimpleNamespace

import pytest
from fastapi.routing import APIRoute, iter_route_contexts
from sqlalchemy import inspect

from app.assistant.registry import default_registry
from app.assistant.store import pending_card
from app.assistant.tools.try_prompt import _runner_name
from app.db.models import AiResponse, Job, JobEvent, Line, Project, Revision, SpotCheckSample
from tests.assistant.fakes import invoke
from tests.fakes import FakeRunner

TEMPLATE = {'system': 'x', 'user': '{{lines}}'}


@pytest.fixture
def setup(app, project_slug, ctx_for):
    return app, ctx_for(project_slug)


def accept_all(ctx):
    with ctx.Session() as db:
        for line in db.query(Line).all():
            line.status, line.translation = 'accepted', f'EN{line.id}'
        db.commit()


def test_spot_check_status_runs_without_card(setup):
    app, ctx = setup
    result, summary, ok = invoke(app, ctx, 'spot_check_status', {}, 'approval')
    assert ok is None and result == {'pool': 0, 'sample': None} and summary == 'No sample drawn (pool 0)'
    with ctx.Session() as db:
        assert pending_card(db) is None


def test_draw_sample_asks_in_approval_and_empty_pool_is_409(setup):
    app, ctx = setup
    accept_all(ctx)
    assert invoke(app, ctx, 'draw_spot_check_sample', {'reason': 'audit'}, 'approval')[2] == 'card'
    with ctx.Session() as db:
        assert pending_card(db).card['summary'] == 'Draw a new Spot-check sample of accepted lines'
        assert db.query(SpotCheckSample).count() == 0
        for line in db.query(Line).all():
            line.status = 'drafted'
        db.commit()
    result, _, ok = invoke(app, ctx, 'draw_spot_check_sample', {'reason': 'audit'}, 'yolo')
    assert ok is False and result == {'error': '409: no accepted lines to sample'}


def test_draw_sample_in_yolo_runs_and_status_shows_it(setup):
    app, ctx = setup
    accept_all(ctx)
    result, _, ok = invoke(app, ctx, 'draw_spot_check_sample', {'reason': 'audit'}, 'yolo')
    assert ok is None and len(result['sample']['items']) == result['pool'] > 0
    assert set(result['sample']['items'][0]) == {'line_id', 'verdict', 'reason', 'status'}
    status = invoke(app, ctx, 'spot_check_status', {}, 'yolo')[0]
    assert status['sample']['id'] == result['sample']['id']
    with ctx.Session() as db:
        assert db.query(JobEvent).filter_by(kind='assistant').count() == 1


def test_no_verdict_tool_exists(app):
    routes = {route.path for route in iter_route_contexts(app.routes) if isinstance(route.original_route, APIRoute)}
    verdict = next(path for path in routes if path.endswith('/spot-check/lines/{line_id}/verdict'))
    for tool in default_registry().offered(app.state.settings):
        assert 'verdict' not in tool.name and (tool.route is None or tool.route[1] != verdict)
    assert default_registry().get('set_verdict') is None


def patch_runner(monkeypatch):
    names = []

    def named(settings, name):
        names.append(name)
        return FakeRunner()
    monkeypatch.setattr('app.api.prompts.runner_named', named)
    return names


def start(app, ctx, args, mode='approval'):
    return invoke(app, ctx, 'try_prompt', {'stage': 'draft', **args}, mode)


def wait(app, ctx, try_id, stage='draft'):
    for _ in range(300):
        result = invoke(app, ctx, 'get_try', {'stage': stage, 'try_id': try_id})[0]
        if result['done']:
            return result
        time.sleep(.01)
    pytest.fail('try did not finish')


def columns(db, ids):
    return [[getattr(db.get(Line, i), c.key) for c in inspect(Line).columns] for i in ids]


def test_try_prompt_returns_id_at_once_and_writes_nothing(setup, monkeypatch):
    app, ctx = setup
    patch_runner(monkeypatch)
    with ctx.Session() as db:
        db.get(Project, ctx.slug).stage_runners = {'draft': 'fake'}
        ids = [line.id for line in db.query(Line).limit(2)]
        before = columns(db, ids)
        tables = [db.query(model).count() for model in (Revision, AiResponse, JobEvent, Job)]
        db.commit()
    result, summary, ok = start(app, ctx, {'line_ids': ids, 'templates': [TEMPLATE, TEMPLATE]})
    assert ok is None and set(result) == {'try_id', 'stage'} and result['try_id'] in summary
    done = wait(app, ctx, result['try_id'])
    assert len(done['cells']) == 4 and all(cell['status'] == 'done' for cell in done['cells'])
    with ctx.Session() as db:
        assert [db.query(model).count() for model in (Revision, AiResponse, JobEvent, Job)] == tables
        assert columns(db, ids) == before


def test_try_prompt_defaults_to_the_stage_runner_and_the_saved_template(setup, monkeypatch):
    app, ctx = setup
    sent = []
    monkeypatch.setattr('app.api.prompts.start_try', lambda ctx_, stage, ids, runner, templates, capped=True: sent.append((stage, ids, runner, templates)) or 'id1')
    names = patch_runner(monkeypatch)
    with ctx.Session() as db:
        db.get(Project, ctx.slug).stage_runners = {'draft': 'drafter', 'review': 'reviewer'}
        line = db.query(Line).first()
        line.translation = 'T'
        line_id = line.id
        db.commit()
    assert start(app, ctx, {'line_ids': [line_id]})[0]['try_id'] == 'id1'
    assert invoke(app, ctx, 'try_prompt', {'stage': 'autofix', 'line_ids': [line_id]})[2] is None  # falls back to draft
    assert invoke(app, ctx, 'try_prompt', {'stage': 'review', 'line_ids': [line_id], 'runner': 'other'})[2] is None
    assert names == ['drafter', 'drafter', 'other']
    from app.translation.prompt import active_template
    with ctx.Session() as db:
        saved = active_template(db, 'draft')
    assert [t.system for t in sent[0][3]] == [saved.system] and [t.user for t in sent[0][3]] == [saved.user]


def test_try_prompt_without_a_runner_is_a_409_tool_error(setup):
    app, ctx = setup
    with ctx.Session() as db:
        line_id = db.query(Line).first().id
    result, _, ok = start(app, ctx, {'line_ids': [line_id]})
    assert ok is False and result == {'error': '409: no runner set for draft stage'}


def test_try_prompt_rejects_more_than_20_lines_and_three_templates(setup, monkeypatch):
    app, ctx = setup
    patch_runner(monkeypatch)
    with ctx.Session() as db:
        db.get(Project, ctx.slug).stage_runners = {'draft': 'fake'}
        line_id = db.query(Line).first().id
        db.commit()
    bad = [{'line_ids': list(range(1, 22))}, {'line_ids': []}, {'line_ids': [line_id], 'templates': [TEMPLATE] * 3},
           {'line_ids': [line_id], 'templates': []}, {'line_ids': [line_id], 'templates': [{'system': 'x'}]},
           {'line_ids': [line_id], 'templates': [{'system': '', 'user': '{{lines}}'}]},
           {'line_ids': [line_id], 'templates': [{**TEMPLATE, 'extra': 1}]}, {'line_ids': 'all'}, {'line_ids': [0]},
           {'line_ids': [True]}, {'line_ids': [2**63]}, {'line_ids': [line_id], 'runner': ''}, {'line_ids': [line_id], 'runner': 5},
           {'line_ids': [line_id], 'bogus': 1}, {'stage': 'nope', 'line_ids': [line_id]}, {'stage': 5, 'line_ids': [line_id]}]
    for args in bad:
        result, _, ok = start(app, ctx, args)
        assert ok is False and 'error' in result, args
    result, _, ok = start(app, ctx, {'line_ids': [999999]})
    assert ok is False and result == {'error': '404: line not found'}


def test_get_try_other_projects_id_is_404(setup, client, sample_game, ctx_for, monkeypatch):
    app, ctx = setup
    patch_runner(monkeypatch)
    with ctx.Session() as db:
        db.get(Project, ctx.slug).stage_runners = {'draft': 'fake'}
        line_id = db.query(Line).first().id
        db.commit()
    try_id = start(app, ctx, {'line_ids': [line_id]})[0]['try_id']
    other = client.post('/api/projects', json={'title': 'Other', 'game_path': str(sample_game), 'game_exe': 'game.exe'}).json()['id']
    assert other != ctx.slug
    result, _, ok = invoke(app, ctx_for(other), 'get_try', {'stage': 'draft', 'try_id': try_id})
    assert ok is False and result == {'error': '404: try not found'}
    assert invoke(app, ctx, 'get_try', {'stage': 'review', 'try_id': try_id})[0] == {'error': '404: try not found'}
    for args in ({'stage': 'draft', 'try_id': 5}, {'stage': 'draft', 'try_id': ''}, {'stage': 'draft', 'try_id': 'x' * 65}, {'stage': 'bogus', 'try_id': try_id}):
        assert invoke(app, ctx, 'get_try', args)[2] is False


def test_try_runs_in_approval_without_a_card_and_get_try_cells_are_trimmed(setup, monkeypatch):
    app, ctx = setup

    class Long(FakeRunner):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            return type(result)({i: type(r)('x' * 5000, 'n' * 5000) for i, r in result.replies.items()}, 1, 1, 1, 'm')
    monkeypatch.setattr('app.api.prompts.runner_named', lambda settings, name: Long())
    with ctx.Session() as db:
        db.get(Project, ctx.slug).stage_runners = {'draft': 'fake'}
        ids = [line.id for line in db.query(Line).limit(7)]
        db.commit()
    result, _, ok = start(app, ctx, {'line_ids': ids, 'templates': [TEMPLATE, TEMPLATE]}, 'approval')
    assert ok is None
    with ctx.Session() as db:
        assert pending_card(db) is None
    done = wait(app, ctx, result['try_id'])
    assert len(done['cells']) == 14 and all(len(c['text']) <= 400 and len(c['note']) <= 400 for c in done['cells'])
    assert 'truncated' not in done


def test_get_try_at_the_tools_maximum_fits_the_result_budget(setup, monkeypatch):
    import json

    from app.assistant.tools.base import MAX_RESULT_CHARS

    app, ctx = setup

    class Long(FakeRunner):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            return type(result)({i: type(r)('x' * 5000, 'n' * 5000) for i, r in result.replies.items()}, 1, 1, 1, 'm')
    monkeypatch.setattr('app.api.prompts.runner_named', lambda settings, name: Long())
    with ctx.Session() as db:
        db.get(Project, ctx.slug).stage_runners = {'draft': 'fake'}
        line = db.query(Line).first()
        db.commit()
        line_id = line.id
        for n in range(30):  # the sample project has 7 lines; 20 distinct ones are needed
            db.add(Line(file_id=line.file_id, ordinal=1000 + n, line_type=line.line_type, source_raw=f'jp{n}', source_hash=f'h{n}'))
        db.commit()
        ids = [row.id for row in db.query(Line).limit(20)]
    assert len(ids) == 20 and line_id in ids
    result, _, ok = start(app, ctx, {'line_ids': ids, 'templates': [TEMPLATE, TEMPLATE]})
    assert ok is None
    done = wait(app, ctx, result['try_id'])
    assert 'truncated' not in done and len(done['cells']) == 40
    assert all(cell['status'] == 'done' and cell['text'] for cell in done['cells'])
    assert len(json.dumps(done)) <= MAX_RESULT_CHARS


@pytest.mark.parametrize('stage', ['rereview_check', 'rereview_check_group'])
def test_try_runs_both_verify_stages_on_the_escalate_runner(setup, stage):
    app, ctx = setup
    with ctx.Session() as db:
        db.get(Project, ctx.slug).stage_runners = {'escalate': 'esc'}
        db.commit()
    assert _runner_name(SimpleNamespace(ctx=ctx), stage, {}) == 'esc'
