from dataclasses import replace
from types import SimpleNamespace
import json
import pytest
from fastapi import HTTPException
from pydantic import BaseModel
from starlette.requests import Request
from app.assistant.policy import authorize, check_args, decide
from app.assistant.tools.base import AppRequest, Caller, Tool, ToolEnv, ToolError, call_route, caller_from_request, trim_result
from app.core.config import Settings
from app.db.models import Line, ScriptFile
from app.db.session import open_db


@pytest.fixture
def db(tmp_path):
    with open_db(tmp_path / 'test.sqlite')() as session:
        session.add(ScriptFile(id=1, relative_path='test.ks', source_sha256='x'))
        session.flush()
        yield session


def tool(group='run_control', **kwargs):
    return Tool(name='test', group=group, label='Test', description='test', parameters={'type': 'object', 'properties': {'reason': {}, 'line_id': {}}, 'required': ['reason']}, run=lambda env, args: None, **kwargs)


@pytest.mark.parametrize('mode', ['approval', 'yolo'])
@pytest.mark.parametrize('group', ['read', 'try_prompt'])
def test_read_and_try_run_in_both_modes(db, mode, group):
    assert decide(tool(group), {}, mode, db).action == 'run'


@pytest.mark.parametrize(('mode', 'action', 'ask'), [('approval', 'ask', 'mode'), ('yolo', 'run', None)])
@pytest.mark.parametrize('group', ['run_control', 'setup_names', 'line_repair', 'spot_check'])
def test_switchable_group_asks_in_approval_runs_in_yolo(db, mode, action, ask, group):
    decision = decide(tool(group), {}, mode, db)
    assert (decision.action, decision.ask) == (action, ask)


def test_always_ask_asks_in_yolo(db):
    assert decide(tool('line_edit', ask='always'), {}, 'yolo', db).ask == 'always'


@pytest.mark.parametrize('status', ['reviewed', 'approved'])
def test_protected_tool_on_person_line_asks_in_yolo_with_notice(db, status):
    line = Line(file_id=1, ordinal=1, line_type='dialogue', source_raw='x', source_hash='x', status=status)
    db.add(line); db.flush()
    decision = decide(tool(protects_person_lines=True), {'line_id': line.id}, 'yolo', db)
    assert (decision.action, decision.ask, decision.notice) == ('ask', 'locked', f'This replaces a line you {status}')


@pytest.mark.parametrize(('mode', 'action'), [('approval', 'ask'), ('yolo', 'run')])
def test_protected_tool_on_drafted_or_missing_line_follows_mode(db, mode, action):
    line = Line(file_id=1, ordinal=1, line_type='dialogue', source_raw='x', source_hash='x', status='drafted')
    db.add(line); db.flush()
    t = tool(protects_person_lines=True)
    assert decide(t, {'line_id': line.id}, mode, db).action == action
    assert decide(t, {'line_id': 9999}, mode, db).action == 'run'


def test_writes_false_never_asks(db):
    assert decide(tool(writes=False, ask='always'), {}, 'approval', db).action == 'run'


def test_authorize_host_action_follows_caller_and_live_switch():
    t = tool(needs='host_action'); settings = Settings(); lan = Caller(False)
    with pytest.raises(ToolError, match='host only'): authorize(t, lan, settings)
    settings.lan_host_actions = True
    authorize(t, lan, settings)
    settings.lan_host_actions = False
    with pytest.raises(ToolError, match='host only'): authorize(t, lan, settings)
    authorize(t, Caller(True), settings)
    authorize(tool(), lan, settings)


@pytest.mark.parametrize('args', [{}, {'reason': ''}, {'reason': '  '}, {'reason': 'x' * 301}, {'reason': 'ok', 'extra': 1}, {'reason': 42}])
def test_check_args_rejects_missing_unknown_and_blank_reason(args):
    with pytest.raises(ToolError): check_args(tool(), args)


def test_check_args_accepts_valid_and_read_tool_without_reason():
    check_args(tool(), {'reason': 'x' * 300, 'line_id': 1})
    check_args(replace(tool(writes=False), parameters={'properties': {}}), {})


def test_route_errors_and_request_caller():
    def fail(): raise HTTPException(status_code=404, detail='missing')
    with pytest.raises(ToolError, match='404: missing'): call_route(fail)
    class Input(BaseModel): value: int
    with pytest.raises(ToolError, match='422:'): call_route(Input, value='bad')
    assert call_route(lambda x: x, x=3) == 3
    app = SimpleNamespace(state=SimpleNamespace(settings=Settings()))
    env = ToolEnv(app, None, Caller(False))
    assert AppRequest(app).app is app
    assert env.settings is app.state.settings
    app.state.settings = Settings(lan_host_actions=True)
    assert env.settings.lan_host_actions
    assert caller_from_request(Request({'type': 'http', 'client': ('127.0.0.1', 1)})).is_host
    assert not caller_from_request(Request({'type': 'http', 'client': ('192.168.1.2', 1)})).is_host


def test_trim_result_preserves_small_and_bounds_large_result():
    assert trim_result({'text': 'short'}) == {'text': 'short'}
    result = trim_result({'text': 'x' * 10000})
    assert result['truncated'] is True
    assert len(json.dumps(result, ensure_ascii=False)) <= 8000


def test_trim_result_bounds_escaped_unicode():
    result = trim_result({'text': '日' * 5000})
    assert result['truncated'] is True
    assert len(json.dumps(result)) <= 8000
