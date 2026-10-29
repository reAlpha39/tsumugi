from types import SimpleNamespace

import pytest

from app.assistant.engine import TurnHandle, advance
from app.assistant.store import add_message, history, pending_card
from app.assistant.tools.base import Caller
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
