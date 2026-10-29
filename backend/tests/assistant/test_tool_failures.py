from types import SimpleNamespace

import pytest

from app.assistant.engine import TurnHandle, advance
from app.assistant.store import add_message, history, pending_card
from app.assistant.tools.base import Caller, ToolResult
from app.core.config import Settings
from app.db.models import Project
from app.db.session import open_db
from app.projects import ProjectContext
from tests.assistant.fakes import ScriptedChat, calls, registry_of, text, write_tool

SECRET = 'fixture-access-secret'
KEY = 'fixture-key-secret'


def boom(env, args):
    raise RuntimeError(f'database exploded {SECRET} {KEY}')


@pytest.fixture
def setup(tmp_path, monkeypatch):
    session = open_db(tmp_path / 'failures.db')
    ctx = ProjectContext('p', tmp_path, session)
    with session() as db:
        db.add(Project(id='p', title='P', game_path='.'))
        add_message(db, 'user', text='go')
        db.commit()
    settings = Settings()
    settings.access_token = SECRET
    app = SimpleNamespace(state=SimpleNamespace(settings=settings))
    runner = ScriptedChat([calls(('write', {'reason': 'why'})), text('done')])
    runner._api_key = KEY
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: runner)
    return app, ctx


def mode(ctx, value):
    with ctx.Session() as db:
        db.get(Project, 'p').assistant_mode = value
        db.commit()


def run(setup, registry, answer=None):
    advance(setup[0], setup[1], Caller(True), TurnHandle(), registry=registry, answer=answer)


def card_id(ctx):
    with ctx.Session() as db:
        return pending_card(db).id


def rows(ctx):
    with ctx.Session() as db:
        result = history(db)
        db.expunge_all()
        return result


def test_a_tool_raising_in_yolo_is_an_error_result_and_the_turn_goes_on(setup, caplog):
    mode(setup[1], 'yolo')
    run(setup, registry_of(write_tool(run=boom)))
    result = rows(setup[1])
    assert [r.role for r in result] == ['user', 'assistant', 'tool', 'assistant']
    assert result[2].ok is False and result[2].result == {'error': 'Tool failed: RuntimeError'}
    assert result[2].tool_call_id == 'call-1' and result[-1].text == 'done'
    assert SECRET not in str([r.result for r in result]) + str([r.summary for r in result])
    assert 'RuntimeError' in caplog.text and 'database exploded' in caplog.text
    assert SECRET not in caplog.text and KEY not in caplog.text


def test_a_tool_raising_in_a_card_run_marks_the_card_failed_with_one_tool_row(setup, caplog):
    registry = registry_of(write_tool(run=boom))
    run(setup, registry)
    cid = card_id(setup[1])
    run(setup, registry, (cid, 'run'))
    result = rows(setup[1])
    assert [r.role for r in result] == ['user', 'assistant', 'card', 'tool', 'assistant']
    assert result[2].card['state'] == 'failed' and result[2].card['outcome'] == 'Tool failed: RuntimeError'
    assert result[3].result == {'error': 'Tool failed: RuntimeError'} and result[-1].text == 'done'
    assert SECRET not in str(result[2].card) and 'RuntimeError' in caplog.text
    assert SECRET not in caplog.text and KEY not in caplog.text


def test_a_describe_raising_makes_no_card_and_an_error_result(setup):
    def describe(db, args):
        raise RuntimeError(f'bad {SECRET}')
    run(setup, registry_of(write_tool(describe=describe)))
    result = rows(setup[1])
    assert [r.role for r in result] == ['user', 'assistant', 'tool', 'assistant']
    assert result[2].result == {'error': 'Tool failed: RuntimeError'} and result[-1].text == 'done'


def test_a_describe_raising_at_answer_time_fails_the_card(setup):
    state = {'raise': False}
    def describe(db, args):
        if state['raise']:
            raise RuntimeError('late')
        from app.assistant.tools.base import CardText
        return CardText('ok')
    registry = registry_of(write_tool(describe=describe))
    run(setup, registry)
    cid = card_id(setup[1])
    state['raise'] = True
    run(setup, registry, (cid, 'run'))
    result = rows(setup[1])
    assert result[2].card['state'] == 'failed' and result[3].result == {'error': 'Tool failed: RuntimeError'}


def test_an_unexpected_exception_in_a_turn_writes_a_scrubbed_error_row(setup, monkeypatch, caplog):
    def broken(settings):
        raise RuntimeError(f'keyring exploded {SECRET} {KEY}')
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', broken)
    run(setup, registry_of(write_tool()))
    result = rows(setup[1])
    assert [(r.role, r.kind) for r in result] == [('user', 'text'), ('assistant', 'error')]
    assert 'RuntimeError' in result[-1].text and 'restarted' not in result[-1].text
    assert SECRET not in result[-1].text and KEY not in result[-1].text
    assert 'RuntimeError' in caplog.text and SECRET not in caplog.text
    with setup[1].Session() as db:
        from app.assistant.store import settle_interrupted
        assert not settle_interrupted(db)  # a crash is not relabelled "server restarted"


def test_an_unexpected_exception_after_a_stop_writes_nothing(setup, monkeypatch):
    handle = TurnHandle()
    handle.stop.set()
    def broken(settings):
        raise RuntimeError('late')
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', broken)
    advance(setup[0], setup[1], Caller(True), handle, registry=registry_of(write_tool()))
    assert [r.role for r in rows(setup[1])] == ['user']


def _fail_record_once(monkeypatch):
    """The first trace write raises; later ones work."""
    import app.assistant.events as events
    real = events.record_action
    seen = []

    def flaky(*args, **kwargs):
        seen.append(1)
        if len(seen) == 1:
            raise RuntimeError(f'commit failed {SECRET}')
        return real(*args, **kwargs)
    monkeypatch.setattr(events, 'record_action', flaky)


def test_a_failure_recording_a_yolo_action_says_it_ran_not_tool_failed(setup, monkeypatch):
    mode(setup[1], 'yolo')
    ran = []
    _fail_record_once(monkeypatch)
    run(setup, registry_of(write_tool(run=lambda env, args: (ran.append(1) or ToolResult('written', {})))))
    result = rows(setup[1])
    tool_row = next(r for r in result if r.role == 'tool')
    assert ran == [1] and tool_row.ok is False
    assert 'ran' in tool_row.summary and 'could not be recorded' in tool_row.summary and 'Tool failed' not in tool_row.summary
    assert SECRET not in tool_row.summary


def test_a_failure_finishing_a_card_run_ends_the_card_ran_with_a_note_and_a_trace(setup, monkeypatch):
    registry = registry_of(write_tool())
    run(setup, registry)
    cid = card_id(setup[1])
    _fail_record_once(monkeypatch)
    run(setup, registry, (cid, 'run'))
    result = rows(setup[1])
    card = next(r for r in result if r.role == 'card')
    assert card.card['state'] == 'ran' and 'could not be recorded' in card.card['outcome']
    tool_rows = [r for r in result if r.role == 'tool']
    assert len(tool_rows) == 1 and tool_rows[0].tool_call_id == 'call-1' and 'could not be recorded' in tool_rows[0].summary
    with setup[1].Session() as db:
        from app.db.models import JobEvent
        assert db.query(JobEvent).filter_by(kind='assistant').count() == 1  # the action's trace
    assert result[-1].text == 'done'


def test_a_failure_finishing_a_failed_card_still_ends_it_failed(setup, monkeypatch):
    registry = registry_of(write_tool(run=boom))
    run(setup, registry)
    cid = card_id(setup[1])
    import app.assistant.cards as cards_module
    real = cards_module._result
    state = {'n': 0}
    def flaky(*args, **kwargs):
        state['n'] += 1
        if state['n'] == 1:
            raise RuntimeError('write failed')
        return real(*args, **kwargs)
    monkeypatch.setattr(cards_module, '_result', flaky)
    run(setup, registry, (cid, 'run'))
    card = next(r for r in rows(setup[1]) if r.role == 'card')
    assert card.card['state'] == 'failed'
