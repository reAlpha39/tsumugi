import threading

import pytest
from sqlalchemy import exc as sa_exc

from app.assistant import cards, store
from app.assistant.engine import TurnHandle
from app.assistant.registry import default_registry
from app.assistant.store import pending_card
from app.assistant.tools.base import Caller, ToolEnv, ToolError
from app.db.models import AiResponse, JobEvent, Line, Project, Revision
from app.qc.rules import apply_qc
from tests.assistant.fakes import invoke
from tests.fakes import FakeRunner
from tests.fixtures import SAMPLE_CONFIG

NAMES = ['retranslate_line', 'autofix_line', 'fix_punctuation', 'dismiss_qc_issue']
BAD_IDS = [None, 0, -1, 2**63, 2**70, True, '1', 1.5, [], {}, [1], {'a': 1}, 'abc']


class HeldRunner(FakeRunner):
    """Holds its call until released, so a test can change the line while the runner works."""

    def __init__(self):
        super().__init__()
        self.entered = threading.Event()
        self.gate = threading.Event()

    def translate(self, req, on_retry=None):
        self.entered.set()
        assert self.gate.wait(10)
        return super().translate(req, on_retry)


@pytest.fixture
def setup(app, project_slug, ctx_for, client, monkeypatch):
    ctx = ctx_for(project_slug)
    monkeypatch.setattr('app.api.lines.runner_for', lambda *a: FakeRunner())
    with ctx.Session() as db:
        line_id = db.query(Line).order_by(Line.id).all()[1].id
    return app, ctx, client, project_slug, line_id


def set_line(ctx, line_id, status='drafted', translation='Night', overflow=False):
    with ctx.Session() as db:
        line = db.get(Line, line_id)
        line.status, line.translation = status, translation
        if overflow:
            apply_qc(line, SAMPLE_CONFIG)
            assert line.qc_status != 'clean'
        db.commit()


def state(ctx, line_id):
    with ctx.Session() as db:
        line = db.get(Line, line_id)
        return line.status, line.translation


def counts(ctx, line_id):
    with ctx.Session() as db:
        return (db.query(Revision).filter_by(line_id=line_id).count(), db.query(AiResponse).filter_by(line_id=line_id).count())


def card_of(ctx):
    with ctx.Session() as db:
        row = pending_card(db)
        card = dict(row.card)
        row.card = {**card, 'state': 'declined'}
        db.commit()
        return row.id, card


def answer(app, ctx, card_id):
    with ctx.Session() as db:
        row = pending_card(db)
        assert row.id == card_id
        db.expunge(row)
    cards.answer_card(app, ctx, Caller(True), TurnHandle(), row, 'run', default_registry())


def test_registry_has_the_four_tools_with_the_brief_flags():
    registry = default_registry()
    for name in NAMES:
        tool = registry.get(name)
        assert tool.group == 'line_repair' and tool.writes
        assert tool.protects_person_lines == (name != 'dismiss_qc_issue')
    assert registry.get('dismiss_qc_issue').parameters['required'] == ['reason', 'line_id', 'rule']


@pytest.mark.parametrize('status', ['reviewed', 'approved'])
@pytest.mark.parametrize('mode', ['approval', 'yolo'])
def test_retranslate_on_reviewed_line_asks_in_both_modes_with_notice(setup, status, mode):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id, status, 'Mine')
    assert invoke(app, ctx, 'retranslate_line', {'reason': 'redo', 'line_id': line_id}, mode)[2] == 'card'
    _, card = card_of(ctx)
    assert f'This replaces a line you {status}' in card['notice']
    assert card['ask'] == 'locked' and "'Mine'" in card['summary'] and card['snapshot'] == {'status': status, 'translation': 'Mine'}
    assert state(ctx, line_id) == (status, 'Mine')


def test_retranslate_on_drafted_line_runs_in_yolo_and_asks_in_approval(setup):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id)
    assert invoke(app, ctx, 'retranslate_line', {'reason': 'redo', 'line_id': line_id}, 'approval')[2] == 'card'
    assert state(ctx, line_id) == ('drafted', 'Night')
    result, summary, ok = invoke(app, ctx, 'retranslate_line', {'reason': 'redo', 'line_id': line_id}, 'yolo')
    assert ok is None and summary == f'Re-translated line #{line_id}'
    assert result == {'line_id': line_id, 'status': 'drafted', 'qc_status': result['qc_status'], 'translation': f'EN{line_id}'}
    assert state(ctx, line_id) == ('drafted', f'EN{line_id}')
    with ctx.Session() as db:
        event = db.query(JobEvent).filter_by(kind='assistant').one()
        assert event.data['tool'] == 'retranslate_line' and event.line_ids == [line_id]


def test_approved_card_runs_after_the_owner_says_run(setup):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id, 'approved', 'Mine')
    invoke(app, ctx, 'retranslate_line', {'reason': 'redo', 'line_id': line_id}, 'yolo')
    with ctx.Session() as db:
        card_id = pending_card(db).id
    answer(app, ctx, card_id)
    assert state(ctx, line_id) == ('drafted', f'EN{line_id}')


@pytest.mark.parametrize('human', ['edit', 'approve'])
def test_card_run_after_the_line_was_reviewed_meanwhile_is_refused_and_leaves_the_text(setup, human):
    app, ctx, client, slug, line_id = setup
    set_line(ctx, line_id, 'drafted', 'Night')
    invoke(app, ctx, 'retranslate_line', {'reason': 'x', 'line_id': line_id}, 'approval')
    with ctx.Session() as db:
        card_id = pending_card(db).id
    url = f'/api/projects/{slug}/lines/{line_id}'
    if human == 'edit':
        assert client.patch(url, json={'translation': 'Night falls.'}).status_code == 200
    else:
        assert client.post(f'{url}/approve').status_code == 200
    before = state(ctx, line_id)
    answer(app, ctx, card_id)
    assert state(ctx, line_id) == before
    with ctx.Session() as db:
        result = [m for m in store.history(db) if m.role == 'tool'][-1].result
        assert result == {'error': 'The line changed since this card was made. Ask again.'}


def run_in_thread(app, ctx, name, args):
    out = []
    thread = threading.Thread(target=lambda: out.append(invoke(app, ctx, name, args, 'yolo')))
    thread.start()
    return thread, out


@pytest.mark.parametrize('tool', ['retranslate_line', 'autofix_line'])
@pytest.mark.parametrize('human', ['edit', 'approve'])
def test_yolo_call_loses_a_race_with_a_person_and_writes_nothing(setup, monkeypatch, tool, human):
    app, ctx, client, slug, line_id = setup
    runner = HeldRunner()
    monkeypatch.setattr('app.api.lines.runner_for', lambda *a: runner)
    set_line(ctx, line_id, 'drafted', 'Too long text …', overflow=True)
    url = f'/api/projects/{slug}/lines/{line_id}'
    thread, out = run_in_thread(app, ctx, tool, {'reason': 'redo', 'line_id': line_id})
    try:
        assert runner.entered.wait(5)
        if human == 'edit':
            assert client.patch(url, json={'translation': 'Mine now.'}).status_code == 200
        else:
            assert client.post(f'{url}/approve').status_code == 200
        mine = state(ctx, line_id)
        before = counts(ctx, line_id)
    finally:
        runner.gate.set()
        thread.join(10)
    result, _, ok = out[0]
    assert ok is False and result['error'].startswith('409: the line changed while the assistant worked')
    assert state(ctx, line_id) == mine and mine[0] in ('reviewed', 'approved')
    assert counts(ctx, line_id) == before
    with ctx.Session() as db:
        assert db.query(JobEvent).filter_by(kind='assistant').count() == 0


def test_the_plain_retranslate_route_still_replaces_a_person_edit_made_meanwhile(setup, monkeypatch):
    app, ctx, client, slug, line_id = setup
    runner = HeldRunner()
    monkeypatch.setattr('app.api.lines.runner_for', lambda *a: runner)
    set_line(ctx, line_id)
    url = f'/api/projects/{slug}/lines/{line_id}'
    out = []
    thread = threading.Thread(target=lambda: out.append(client.post(f'{url}/retranslate')))
    thread.start()
    try:
        assert runner.entered.wait(5)
        assert client.patch(url, json={'translation': 'Mine now.'}).status_code == 200
    finally:
        runner.gate.set()
        thread.join(10)
    assert out[0].status_code == 200
    assert state(ctx, line_id) == ('drafted', f'EN{line_id}')


def test_autofix_returns_outcome_and_note(setup):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id, 'drafted', 'Too long text …', overflow=True)
    result, summary, ok = invoke(app, ctx, 'autofix_line', {'reason': 'fix', 'line_id': line_id})
    assert ok is None and result['outcome'] == 'fixed' and result['note'] == f'note {line_id}'
    assert result['translation'] == f'EN{line_id}' and result['status'] == 'drafted' and result['qc_status'] == 'clean'
    assert summary == f'Auto-fix of line #{line_id}: fixed. note {line_id}'


def test_autofix_on_a_clean_line_is_the_routes_409(setup):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id)
    result, _, ok = invoke(app, ctx, 'autofix_line', {'reason': 'fix', 'line_id': line_id})
    assert ok is False and result == {'error': '409: nothing to fix'}


def test_fix_punctuation_on_approved_line_asks_in_yolo_and_runs_when_answered(setup):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id, 'approved', 'Hello。')
    assert invoke(app, ctx, 'fix_punctuation', {'reason': 'ascii', 'line_id': line_id}, 'yolo')[2] == 'card'
    card_id, card = card_of(ctx)
    assert 'This replaces a line you approved' in card['notice'] and 'changes' in card['summary']
    assert state(ctx, line_id) == ('approved', 'Hello。')
    invoke(app, ctx, 'fix_punctuation', {'reason': 'ascii', 'line_id': line_id}, 'yolo')
    answer(app, ctx, pending_id(ctx))
    assert state(ctx, line_id)[1] == 'Hello.'


def pending_id(ctx):
    with ctx.Session() as db:
        return pending_card(db).id


def test_fix_punctuation_after_a_person_edit_is_refused_under_the_lock(setup):
    app, ctx, client, slug, line_id = setup
    set_line(ctx, line_id, 'drafted', 'Hello。')
    from app.api import qc
    from fastapi import HTTPException
    set_line(ctx, line_id, 'reviewed', 'Hello！')
    with pytest.raises(HTTPException) as exc:
        qc.fix_punctuation_line(line_id, ctx, {'status': 'drafted', 'translation': 'Hello。'})
    assert exc.value.status_code == 409
    assert state(ctx, line_id) == ('reviewed', 'Hello！')


def test_dismiss_error_issue_is_409_tool_error(setup):
    app, ctx, _, _, line_id = setup
    with ctx.Session() as db:
        db.get(Line, line_id).qc_issues = [{'rule': 'TAGS', 'severity': 'error'}]
        db.commit()
    result, _, ok = invoke(app, ctx, 'dismiss_qc_issue', {'reason': 'x', 'line_id': line_id, 'rule': 'TAGS'})
    assert ok is False and result == {'error': '409: cannot dismiss error issues'}


def test_dismiss_a_warning_follows_the_mode_even_on_a_reviewed_line(setup):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id, 'reviewed', 'Too long text …', overflow=True)
    with ctx.Session() as db:
        rule = next(i['rule'] for i in db.get(Line, line_id).qc_issues if i['severity'] == 'warning')
    args = {'reason': 'fine', 'line_id': line_id, 'rule': rule}
    assert invoke(app, ctx, 'dismiss_qc_issue', args, 'approval')[2] == 'card'
    assert rule in card_of(ctx)[1]['summary']
    result, _, ok = invoke(app, ctx, 'dismiss_qc_issue', args, 'yolo')
    assert ok is None and result['status'] == 'reviewed'
    with ctx.Session() as db:
        assert rule in db.get(Line, line_id).qc_ignored


@pytest.mark.parametrize('name', NAMES)
@pytest.mark.parametrize('mode', ['approval', 'yolo'])
def test_bad_arguments_make_no_card_and_run_nothing(setup, recwarn, caplog, name, mode):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id)
    extra = {'rule': 'X'} if name == 'dismiss_qc_issue' else {}
    for bad in BAD_IDS:
        result, _, ok = invoke(app, ctx, name, {'reason': 'x', 'line_id': bad, **extra}, mode)
        assert (ok, result) == (False, {'error': '422: invalid line_id'}), bad
    for args in ({'reason': 'x'}, {'reason': 'x', 'line_id': line_id, 'bogus': 1}, {'line_id': line_id, **extra}):
        assert invoke(app, ctx, name, args, mode)[2] is False
    if name == 'dismiss_qc_issue':
        assert invoke(app, ctx, name, {'reason': 'x', 'line_id': line_id, 'rule': 5}, mode)[2] is False
    with ctx.Session() as db:
        assert pending_card(db) is None
    assert state(ctx, line_id) == ('drafted', 'Night')
    assert not [w for w in recwarn if issubclass(w.category, sa_exc.SAWarning)]
    assert not [r for r in caplog.records if r.levelname == 'ERROR']


@pytest.mark.parametrize('name', ['retranslate_line', 'autofix_line', 'fix_punctuation'])
@pytest.mark.parametrize('current,snapshot', [
    (('reviewed', 'Hello。'), {'status': 'drafted', 'translation': 'Hello。'}),  # a person reviewed it since the snapshot
    (('drafted', 'Hello。'), {'status': 'reviewed', 'translation': 'Hello。'}),  # the snapshot is used, not a fresh read
    (('drafted', 'Hello。'), {'status': 'drafted', 'translation': 'Hello!'}),
])
def test_tool_run_refuses_when_the_line_differs_from_the_given_snapshot(setup, name, current, snapshot):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id, *current, overflow=name == 'autofix_line')
    before = (state(ctx, line_id), counts(ctx, line_id))
    env = ToolEnv(app, ctx, Caller(True), approval_snapshot=snapshot)
    with pytest.raises(ToolError, match='409: the line changed while the assistant worked'):
        default_registry().get(name).run(env, {'reason': 'x', 'line_id': line_id})
    assert (state(ctx, line_id), counts(ctx, line_id)) == before


@pytest.mark.parametrize('name', ['retranslate_line', 'autofix_line', 'fix_punctuation'])
@pytest.mark.parametrize('snapshot', [{}, {'status': 'drafted'}])
def test_an_empty_or_incomplete_snapshot_is_refused_not_replaced_by_a_fresh_one(setup, name, snapshot):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id, 'drafted', 'Hello。', overflow=name == 'autofix_line')
    before = (state(ctx, line_id), counts(ctx, line_id))
    env = ToolEnv(app, ctx, Caller(True), approval_snapshot=snapshot)
    with pytest.raises(ToolError, match='409'):
        default_registry().get(name).run(env, {'reason': 'x', 'line_id': line_id})
    assert (state(ctx, line_id), counts(ctx, line_id)) == before


def test_tool_run_with_a_matching_snapshot_writes(setup):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id, 'drafted', 'Hello。')
    env = ToolEnv(app, ctx, Caller(True), approval_snapshot={'status': 'drafted', 'translation': 'Hello。'})
    default_registry().get('fix_punctuation').run(env, {'reason': 'x', 'line_id': line_id})
    assert state(ctx, line_id)[1] == 'Hello.'


def test_unknown_line_is_a_404_tool_error_without_a_card(setup):
    app, ctx, _, _, _ = setup
    for name in NAMES:
        extra = {'rule': 'X'} if name == 'dismiss_qc_issue' else {}
        for mode in ('approval', 'yolo'):
            result, _, ok = invoke(app, ctx, name, {'reason': 'x', 'line_id': 999999, **extra}, mode)
            assert ok is False and '404' in result['error']
    with ctx.Session() as db:
        assert pending_card(db) is None


@pytest.mark.parametrize('tool', ['retranslate_line', 'autofix_line'])
def test_assistant_repair_rejects_policy_change(setup, monkeypatch, tool):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id, 'drafted', 'Too long text …', overflow=True)
    with ctx.Session() as db:
        db.query(Project).one().engine = 'hibiki'
        db.commit()
    class ChangingRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db:
                db.query(Project).one().parser_config = {'semantic_macros': {'一人称': 'first_person'}}
                db.commit()
            return super().translate(req, on_retry)
    monkeypatch.setattr('app.api.lines.runner_for', lambda *a: ChangingRunner())
    before, before_counts = state(ctx, line_id), counts(ctx, line_id)
    result, _, ok = invoke(app, ctx, tool, {'reason': 'redo', 'line_id': line_id}, 'yolo')
    assert ok is False and result['error'] == '409: settings changed while translating; try again'
    assert state(ctx, line_id) == before and counts(ctx, line_id) == before_counts
