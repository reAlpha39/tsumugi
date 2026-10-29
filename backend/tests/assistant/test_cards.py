from types import SimpleNamespace

import pytest

from app.assistant.engine import TurnHandle, advance
from app.assistant.store import add_message, history, pending_card
from app.assistant.tools.base import Caller, ToolResult
from app.core.config import Settings
from app.db.models import Project, Line, ScriptFile, JobEvent
from app.db.session import open_db
from app.projects import ProjectContext
from tests.assistant.fakes import ScriptedChat, calls, text, write_tool, read_tool, registry_of


@pytest.fixture
def setup(tmp_path, monkeypatch):
    session = open_db(tmp_path / 'cards.db')
    ctx = ProjectContext('p', tmp_path, session)
    with session() as db:
        db.add(Project(id='p', title='P', game_path='.'))
        db.add(ScriptFile(id=1, relative_path='a', source_sha256='a'))
        db.flush()
        db.add(Line(id=1, file_id=1, ordinal=1, line_type='dialogue', source_raw='jp', source_hash='h', status='drafted', translation='old'))
        add_message(db, 'user', text='go')
        db.commit()
    app = SimpleNamespace(state=SimpleNamespace(settings=Settings()))
    runner = ScriptedChat([calls(('write', {'reason': 'why', 'line_id': 1})), text('done')])
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: runner)
    written = []
    tool = write_tool(run=lambda env, args: (written.append(dict(args)) or ToolResult('saved', {'saved': True})),
                      parameters={'properties': {'reason': {}, 'line_id': {}}}, protects_person_lines=True)
    return app, ctx, runner, written, registry_of(tool)


def run(s, answer=None, caller=Caller(True), registry=None):
    app, ctx, _, _, reg = s
    advance(app, ctx, caller, TurnHandle(), registry=registry or reg, answer=answer)


def card(s):
    with s[1].Session() as db:
        row = pending_card(db)
        return (row.id, dict(row.card)) if row else None


def rows(s):
    with s[1].Session() as db:
        result = history(db)
        db.expunge_all()
        return result


def test_approval_mode_stores_a_card_and_does_not_run_the_tool(setup):
    run(setup)
    assert card(setup)[1]['state'] == 'pending'
    assert setup[3] == []
    assert [r.role for r in rows(setup)] == ['user', 'assistant', 'card']


def test_run_stores_result_event_and_continues_to_final_text(setup):
    run(setup)
    run(setup, (card(setup)[0], 'run'))
    assert setup[3] == [{'reason': 'why', 'line_id': 1}]
    assert [r.role for r in rows(setup)] == ['user', 'assistant', 'card', 'tool', 'assistant']
    assert rows(setup)[-1].text == 'done'
    with setup[1].Session() as db:
        assert db.query(JobEvent).one().data['via'] == 'approved'


def test_cancel_tells_the_model_the_owner_declined_and_continues(setup):
    run(setup)
    run(setup, (card(setup)[0], 'cancel'))
    assert setup[3] == []
    assert rows(setup)[3].result == {'error': 'The owner declined this action.'}
    assert rows(setup)[-1].text == 'done'


@pytest.mark.parametrize('field,value', [('status', 'reviewed'), ('translation', 'new')])
def test_changed_line_refuses_run(setup, field, value):
    run(setup)
    cid = card(setup)[0]
    with setup[1].Session() as db:
        setattr(db.get(Line, 1), field, value)
        db.commit()
    run(setup, (cid, 'run'))
    assert setup[3] == []
    assert rows(setup)[3].result == {'error': 'The line changed since this card was made. Ask again.'}


def test_run_uses_the_clicking_callers_rights(setup):
    tool = write_tool(needs='host_action', parameters={'properties': {'reason': {}, 'line_id': {}}},
                      run=lambda env, args: (setup[3].append(args) or ToolResult('saved', {})))
    reg = registry_of(tool)
    run(setup, registry=reg)
    run(setup, (card(setup)[0], 'run'), Caller(False), reg)
    assert not setup[3]
    assert 'host only' in rows(setup)[3].summary


def test_two_action_calls_one_at_a_time(setup):
    setup[2].steps = iter([calls(('write', {'reason': 'first', 'line_id': 1}), ('write', {'reason': 'second', 'line_id': 1})), text('done')])
    run(setup)
    run(setup, (card(setup)[0], 'run'))
    assert len(setup[3]) == 1 and card(setup)
    run(setup, (card(setup)[0], 'run'))
    assert [v['reason'] for v in setup[3]] == ['first', 'second']
    assert rows(setup)[-1].text == 'done'


def test_decline_pending_pairs_all_remaining_calls(setup):
    from app.assistant.cards import decline_pending
    setup[2].steps = iter([calls(('write', {'reason': 'first', 'line_id': 1}), ('write', {'reason': 'second', 'line_id': 1}))])
    run(setup)
    with setup[1].Session() as db:
        assert decline_pending(db)
        add_message(db, 'user', text='do something else')
        db.commit()
    assert rows(setup)[2].card['state'] == 'declined'
    assert rows(setup)[-1].text == 'do something else'
    assert [r.result['error'] for r in rows(setup) if r.role == 'tool'] == ['The owner declined this action.', 'Not run: the owner sent a new message.']


def test_resume_respects_tool_call_limit(setup):
    setup[0].state.settings.assistant.max_tool_calls = 1
    setup[2].steps = iter([calls(('write', {'reason': 'first', 'line_id': 1}), ('write', {'reason': 'second', 'line_id': 1}))])
    run(setup)
    run(setup, (card(setup)[0], 'run'))
    assert len(setup[3]) == 1
    assert rows(setup)[-2].result == {'error': 'Not run: tool-call limit reached.'}
    assert rows(setup)[-1].kind == 'limit'


def test_always_ask_and_reviewed_notices_in_yolo(setup):
    with setup[1].Session() as db:
        db.get(Project, 'p').assistant_mode = 'yolo'
        db.get(Line, 1).status = 'reviewed'
        db.commit()
    run(setup)
    assert 'This replaces a line you reviewed' in card(setup)[1]['notice']


def test_always_ask_line_edit_in_yolo(setup):
    with setup[1].Session() as db:
        db.get(Project, 'p').assistant_mode = 'yolo'
        db.commit()
    tool = write_tool(group='line_edit', ask='always', parameters={'properties': {'reason': {}, 'line_id': {}}})
    run(setup, registry=registry_of(tool))
    assert 'Line edits always ask, even in Yolo' in card(setup)[1]['notice']


def test_live_group_switch_refuses_card(setup):
    run(setup)
    setup[0].state.settings.assistant.groups.run_control = False
    run(setup, (card(setup)[0], 'run'))
    assert not setup[3]
    assert rows(setup)[3].result == {'error': 'Unknown or disabled tool.'}


def test_read_before_action_runs_first(setup):
    setup[2].steps = iter([calls(('read', {}), ('write', {'reason': 'why', 'line_id': 1}))])
    run(setup, registry=registry_of(read_tool(), setup[4].get('write')))
    assert [r.role for r in rows(setup)] == ['user', 'assistant', 'tool', 'card']


def test_last_allowed_call_card_stops_without_another_model_step(setup):
    setup[0].state.settings.assistant.max_tool_calls = 1
    run(setup)
    run(setup, (card(setup)[0], 'run'))
    assert len(setup[2].requests) == 1
    assert rows(setup)[-1].kind == 'limit'


def test_new_spot_check_notice_requires_new_card(setup):
    from app.db.models import SpotCheckSample, SpotCheckItem
    with setup[1].Session() as db:
        db.get(Line, 1).status = 'accepted'
        db.commit()
    tool = write_tool(group='line_edit', ask='always', parameters={'properties': {'reason': {}, 'line_id': {}}},
                      run=lambda env, args: (setup[3].append(args) or ToolResult('saved', {})))
    reg = registry_of(tool)
    run(setup, registry=reg)
    cid = card(setup)[0]
    with setup[1].Session() as db:
        sample = SpotCheckSample()
        db.add(sample)
        db.flush()
        db.add(SpotCheckItem(sample_id=sample.id, line_id=1))
        db.commit()
    run(setup, (cid, 'run'), registry=reg)
    assert not setup[3]
    assert rows(setup)[3].result == {'error': 'The line changed since this card was made. Ask again.'}


def test_approved_tool_receives_trusted_snapshot(setup):
    tool = write_tool(parameters={'properties': {'reason': {}, 'line_id': {}}},
                      run=lambda env, args: (setup[3].append(env.approval_snapshot) or ToolResult('saved', {})))
    reg = registry_of(tool)
    run(setup, registry=reg)
    run(setup, (card(setup)[0], 'run'), registry=reg)
    assert setup[3] == [{'status': 'drafted', 'translation': 'old'}]


def test_yolo_protected_tool_receives_trusted_snapshot(setup):
    with setup[1].Session() as db:
        db.get(Project, 'p').assistant_mode = 'yolo'
        db.commit()
    tool = write_tool(protects_person_lines=True, parameters={'properties': {'reason': {}, 'line_id': {}}},
                      run=lambda env, args: (setup[3].append(env.approval_snapshot) or ToolResult('saved', {})))
    run(setup, registry=registry_of(tool))
    assert setup[3] == [{'status': 'drafted', 'translation': 'old'}]


def test_group_switch_is_rechecked_between_calls_in_same_step(setup):
    with setup[1].Session() as db:
        db.get(Project, 'p').assistant_mode = 'yolo'
        db.commit()
    def disable(env, args):
        env.settings.assistant.groups.run_control = False
        return ToolResult('disabled', {})
    first = write_tool(name='disable', run=disable)
    setup[2].steps = iter([calls(('disable', {'reason': 'why'}), ('write', {'reason': 'why', 'line_id': 1})), text('done')])
    run(setup, registry=registry_of(first, setup[4].get('write')))
    assert not setup[3]
    assert rows(setup)[3].result == {'error': 'Unknown or disabled tool.'}


def test_spot_check_notice_for_line_repair(setup):
    from app.db.models import SpotCheckSample, SpotCheckItem
    with setup[1].Session() as db:
        db.get(Line, 1).status = 'accepted'
        sample = SpotCheckSample()
        db.add(sample)
        db.flush()
        db.add(SpotCheckItem(sample_id=sample.id, line_id=1))
        db.commit()
    run(setup)
    assert 'In a Spot-check sample, editing drops it from the sample' in card(setup)[1]['notice']


def test_yolo_snapshot_matches_the_line_used_for_decision(setup, monkeypatch):
    from app.assistant import policy
    original = policy.decide
    def race(tool, args, mode, db):
        decision = original(tool, args, mode, db)
        with setup[1].Session() as other:
            other.get(Line, 1).status = 'reviewed'
            other.commit()
        return decision
    monkeypatch.setattr(policy, 'decide', race)
    with setup[1].Session() as db:
        db.get(Project, 'p').assistant_mode = 'yolo'
        db.commit()
    tool = write_tool(protects_person_lines=True, parameters={'properties': {'reason': {}, 'line_id': {}}},
                      run=lambda env, args: (setup[3].append(env.approval_snapshot) or ToolResult('saved', {})))
    run(setup, registry=registry_of(tool))
    assert setup[3] == [{'status': 'drafted', 'translation': 'old'}]


def test_old_spot_check_item_does_not_claim_live_membership(setup):
    from app.db.models import SpotCheckSample, SpotCheckItem
    with setup[1].Session() as db:
        sample = SpotCheckSample()
        db.add(sample)
        db.flush()
        db.add(SpotCheckItem(sample_id=sample.id, line_id=1))
        db.commit()
    run(setup)
    assert 'In a Spot-check sample' not in (card(setup)[1]['notice'] or '')


def test_turn_ends_at_a_card_with_no_thread_left_running(setup, monkeypatch):
    import time
    from app.assistant.engine import TurnRegistry, start_turn
    turns = TurnRegistry()
    setup[0].state.assistant_turns = turns
    monkeypatch.setattr('app.assistant.engine.default_registry', lambda: setup[4])
    handle = turns.start('p')
    start_turn(setup[0], setup[1], Caller(True), handle)
    deadline = time.monotonic() + 3
    while turns.running('p') and time.monotonic() < deadline:
        time.sleep(.01)
    assert not turns.running('p')
    assert card(setup) and not setup[3]
    assert turns.start('p') is not None


def test_pending_card_survives_a_fresh_registry_and_still_answers(setup):
    from app.assistant.engine import TurnRegistry
    run(setup)
    cid = card(setup)[0]
    fresh_app = SimpleNamespace(state=SimpleNamespace(settings=Settings(), assistant_turns=TurnRegistry()))
    fresh_ctx = ProjectContext('p', setup[1].dir, setup[1].Session)
    handle = fresh_app.state.assistant_turns.start('p')
    advance(fresh_app, fresh_ctx, Caller(True), handle,
            registry=registry_of(setup[4].get('write')), answer=(cid, 'run'))
    fresh_app.state.assistant_turns.finish('p', handle)
    assert setup[3] == [{'reason': 'why', 'line_id': 1}]
    assert rows(setup)[-1].text == 'done'
    assert card(setup) is None


def test_run_executes_the_stored_args_not_changed_assistant_call(setup):
    run(setup)
    cid = card(setup)[0]
    with setup[1].Session() as db:
        step = next(row for row in history(db) if row.tool_calls)
        step.tool_calls = [{**step.tool_calls[0], 'args': {'reason': 'different', 'line_id': 1}}]
        db.commit()
    run(setup, (cid, 'run'))
    assert setup[3] == [{'reason': 'why', 'line_id': 1}]


@pytest.mark.parametrize('status', ['reviewed', 'approved'])
def test_protected_line_in_yolo_asks_with_notice(setup, status):
    with setup[1].Session() as db:
        db.get(Project, 'p').assistant_mode = 'yolo'
        db.get(Line, 1).status = status
        db.commit()
    run(setup)
    assert not setup[3]
    assert card(setup)[1]['notice'] == f'This replaces a line you {status}'


def test_protected_drafted_line_in_yolo_runs_without_card(setup):
    with setup[1].Session() as db:
        db.get(Project, 'p').assistant_mode = 'yolo'
        db.commit()
    run(setup)
    assert setup[3] == [{'reason': 'why', 'line_id': 1}]
    assert card(setup) is None
    assert rows(setup)[-1].text == 'done'


def test_approved_result_is_redacted_capped_and_recorded(setup):
    import json
    from app.assistant.tools.base import MAX_RESULT_CHARS
    setup[0].state.settings.access_token = 'secret-token'
    setup[2]._api_key = 'secret-key'
    tool = write_tool(parameters={'properties': {'reason': {}, 'line_id': {}}},
                      run=lambda env, args: ToolResult('secret-key', {'data': 'secret-token' + 'x' * 10000}))
    reg = registry_of(tool)
    run(setup, registry=reg)
    run(setup, (card(setup)[0], 'run'), registry=reg)
    result = rows(setup)[3]
    assert result.ok and result.summary == '***'
    assert len(json.dumps(result.result)) <= MAX_RESULT_CHARS
    assert 'secret-token' not in json.dumps(result.result)
    with setup[1].Session() as db:
        assert db.query(JobEvent).one().data['via'] == 'approved'


def test_card_contains_description_reason_diff_and_line_snapshot(setup):
    from app.assistant.tools.base import CardText
    tool = write_tool(parameters={'properties': {'reason': {}, 'line_id': {}}},
                      describe=lambda db, args: CardText('Edit line', 'Careful',
                                                          {'japanese': 'jp', 'current': 'old', 'proposed': 'new'}))
    run(setup, registry=registry_of(tool))
    data = card(setup)[1]
    assert data['summary'] == 'Edit line' and data['reason'] == 'why'
    assert data['notice'] == 'Careful'
    assert data['diff'] == {'japanese': 'jp', 'current': 'old', 'proposed': 'new'}
    assert data['snapshot'] == {'status': 'drafted', 'translation': 'old'}
    assert data['ask'] == 'mode' and data['state'] == 'pending' and data['outcome'] is None


@pytest.mark.parametrize('answer', ['cancel', 'run'])
@pytest.mark.parametrize('error_type', ['configuration', 'runner'])
def test_card_answer_settles_when_chat_runner_is_unavailable(setup, monkeypatch, answer, error_type):
    from app.assistant.engine import AssistantRunnerError
    from app.translation.runners import RunnerError
    run(setup)
    cid = card(setup)[0]
    def unavailable(settings):
        exc_type = AssistantRunnerError if error_type == 'configuration' else RunnerError
        raise exc_type('No assistant runner is set.')
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', unavailable)
    run(setup, (cid, answer))
    result = rows(setup)
    assert card(setup) is None
    assert result[2].card['state'] == ('cancelled' if answer == 'cancel' else 'ran')
    assert result[3].result == ({'error': 'The owner declined this action.'} if answer == 'cancel' else {'saved': True})
    assert setup[3] == ([] if answer == 'cancel' else [{'reason': 'why', 'line_id': 1}])
    assert result[-1].kind == 'error' and result[-1].text == 'No assistant runner is set.'
