import json
from types import SimpleNamespace

import pytest

from app.assistant.store import add_message, history
from app.assistant.tools.base import Caller, Tool, ToolResult
from app.core.config import Settings
from app.db.models import AssistantMessage, Project
from app.db.session import open_db
from app.projects import ProjectContext
from app.translation.chat import ChatResult, ToolCall
from tests.assistant.fakes import ScriptedChat


def test_prompt_context_and_whole_turn_trimming():
    from app.assistant.prompt import render_context, to_wire, trim_history
    assert render_context({'page': 'Scripts', 'line_id': 3366, 'job_id': 34, 'file_id': 29}) == 'Looking at: Scripts, line #3366, run 34, file 29'
    rows = [AssistantMessage(role='user', text='old'), AssistantMessage(role='assistant', text='old answer'),
            AssistantMessage(role='user', text='new', context={'line_id': 3}),
            AssistantMessage(role='assistant', tool_calls=[{'id': 'c', 'name': 'lookup', 'raw': '{}'}]),
            AssistantMessage(role='card', card={}), AssistantMessage(role='tool', tool_call_id='c', result={'ok': True})]
    wire = to_wire(rows)
    assert wire[-1] == {'role': 'tool', 'tool_call_id': 'c', 'content': json.dumps({'ok': True})}
    assert trim_history(wire, 1) == wire[2:]


def test_assistant_request_defers_honorifics_to_the_project_style_guide(app, project_ctx, monkeypatch):
    from app.assistant.engine import TurnHandle, advance
    from app.assistant.registry import ToolRegistry

    with project_ctx.Session() as db:
        add_message(db, 'user', text='Check 下僕ちゃん against the guide; keep Yuuto-kun and Senpai.')
        db.commit()
    runner = ScriptedChat([ChatResult('I will read the project guide.', (), 1, 2, None, 1, 'fake')])
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: runner)
    advance(app, project_ctx, Caller(True), TurnHandle(), registry=ToolRegistry([]))
    request = runner.requests[0]
    assert "Follow the project style guide for honorifics" in request.system
    assert "Keep honorifics." not in request.system
    assert "Never touch reviewed or approved lines." in request.system
    assert "下僕ちゃん" in request.messages[0]['content']


def test_turn_executes_calls_and_records_result(tmp_path, monkeypatch):
    from app.assistant.engine import TurnHandle, advance
    from app.assistant.registry import ToolRegistry
    session = open_db(tmp_path / 'p.db')
    ctx = ProjectContext('p', tmp_path, session)
    with session() as db:
        db.add(Project(id='p', title='P', game_path='.', assistant_mode='yolo'))
        add_message(db, 'user', text='please')
        db.commit()
    settings = Settings()
    app = SimpleNamespace(state=SimpleNamespace(settings=settings))
    tool = Tool('lookup', 'read', 'Lookup', '', {'type': 'object', 'properties': {}},
                lambda env, args: ToolResult('found', {'value': 4}), writes=False)
    class Runner:
        requests = []
        def chat(self, req, **_):
            self.requests.append(req)
            if len(self.requests) == 1:
                return ChatResult(None, (ToolCall('c', 'lookup', {}, '{}'),), 1, 2, .1, 1, 'fake')
            return ChatResult('done', (), 3, 4, .2, 1, 'fake')
    runner = Runner()
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: runner)
    advance(app, ctx, Caller(True), TurnHandle(), registry=ToolRegistry([tool]))
    with session() as db:
        rows = history(db)
        assert [r.role for r in rows] == ['user', 'assistant', 'tool', 'assistant']
        assert rows[2].result == {'value': 4}
        assert rows[3].text == 'done' and rows[3].cost == .2
    assert runner.requests[1].messages[-1]['role'] == 'tool'


def test_action_trace_standing_job(tmp_path):
    from app.assistant.events import record_action
    from app.db.models import Job, JobEvent
    session = open_db(tmp_path / 'p.db')
    tool = Tool('write', 'run_control', 'Write', '', {}, lambda env, args: None)
    with session() as db:
        record_action(db, tool, {'reason': 'why', 'line_id': 7}, 'why', ToolResult('ok', {}, line_ids=(7,)), 'yolo')
        db.commit()
        job = db.query(Job).one()
        event = db.query(JobEvent).one()
        assert (job.stage, job.status, job.options) == ('assistant', 'done', {'assistant': True})
        assert job.finished_at and event.decision and event.line_ids == [7]


def test_refused_and_over_limit_calls_get_paired_results(tmp_path, monkeypatch):
    from app.assistant.engine import TurnHandle, advance
    from app.assistant.registry import ToolRegistry
    session = open_db(tmp_path / 'limit.db')
    ctx = ProjectContext('p', tmp_path, session)
    with session() as db:
        db.add(Project(id='p', title='P', game_path='.'))
        add_message(db, 'user', text='go')
        db.commit()
    settings = Settings()
    settings.assistant.max_tool_calls = 2
    app = SimpleNamespace(state=SimpleNamespace(settings=settings))
    class Runner:
        def chat(self, req, **_):
            return ChatResult(None, tuple(ToolCall(str(i), 'missing', {}, '{}') for i in range(3)), None, None, None, None, 'fake')
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: Runner())
    advance(app, ctx, Caller(True), TurnHandle(), registry=ToolRegistry([]))
    with session() as db:
        rows = history(db)
        assert [r.role for r in rows] == ['user', 'assistant', 'tool', 'tool', 'tool', 'assistant']
        assert all(not r.ok for r in rows[2:5])
        assert rows[4].result == {'error': 'Not run: tool-call limit reached.'}
        assert rows[5].kind == 'limit'


def test_approval_write_does_not_run(tmp_path, monkeypatch):
    from app.assistant.engine import TurnHandle, advance
    from app.assistant.registry import ToolRegistry
    session = open_db(tmp_path / 'approval.db')
    ctx = ProjectContext('p', tmp_path, session)
    with session() as db:
        db.add(Project(id='p', title='P', game_path='.'))
        add_message(db, 'user', text='go')
        db.commit()
    settings = Settings()
    app = SimpleNamespace(state=SimpleNamespace(settings=settings))
    ran = []
    tool = Tool('write', 'run_control', 'Write', '', {'properties': {'reason': {}}},
                lambda env, args: ran.append(True))
    class Runner:
        n = 0
        def chat(self, req, **_):
            self.n += 1
            return (ChatResult(None, (ToolCall('c', 'write', {'reason': 'why'}, '{"reason":"why"}'),), None, None, None, None, 'fake')
                    if self.n == 1 else ChatResult('done', (), None, None, None, None, 'fake'))
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: Runner())
    advance(app, ctx, Caller(True), TurnHandle(), registry=ToolRegistry([tool]))
    with session() as db:
        assert history(db)[2].card['state'] == 'pending'
    assert ran == []


def test_registry_identity_and_stop():
    from app.assistant.engine import TurnRegistry, TurnHandle
    registry = TurnRegistry()
    a = registry.start('a')
    assert a and registry.start('a') is None and registry.start('b')
    registry.finish('a', TurnHandle())
    assert registry.stop('a') and a.stop.is_set() and not registry.running('a')
    registry.finish('a', a)
    assert not registry.running('a') and not registry.stop('a')


def test_runner_error_redacts_credentials(tmp_path, monkeypatch):
    from app.assistant.engine import TurnHandle, advance
    from app.translation.runners import RunnerError
    session = open_db(tmp_path / 'secret.db')
    ctx = ProjectContext('p', tmp_path, session)
    with session() as db:
        db.add(Project(id='p', title='P', game_path='.'))
        db.commit()
    app = SimpleNamespace(state=SimpleNamespace(settings=Settings(access_token='token-test')))
    class Runner:
        _api_key = 'key-test'
        def chat(self, req, **_):
            raise RunnerError('key-test token-test failed')
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: Runner())
    advance(app, ctx, Caller(True), TurnHandle())
    with session() as db:
        assert history(db)[-1].text == '*** *** failed'


def test_mode_is_read_again_before_each_call(tmp_path, monkeypatch):
    from app.assistant.engine import TurnHandle, advance
    from app.assistant.registry import ToolRegistry
    from app.db.models import JobEvent
    session = open_db(tmp_path / 'mode.db')
    ctx = ProjectContext('p', tmp_path, session)
    with session() as db:
        db.add(Project(id='p', title='P', game_path='.', assistant_mode='yolo'))
        add_message(db, 'user', text='go')
        db.commit()
    app = SimpleNamespace(state=SimpleNamespace(settings=Settings()))
    ran = []
    def run(env, args):
        ran.append(args['reason'])
        with session() as db:
            db.get(Project, 'p').assistant_mode = 'approval'
            db.commit()
        return ToolResult('ok', {})
    tool = Tool('write', 'run_control', 'Write', '', {'properties': {'reason': {}}}, run)
    class Runner:
        n = 0
        def chat(self, req, **_):
            self.n += 1
            if self.n == 1:
                return ChatResult(None, tuple(ToolCall(str(i), 'write', {'reason': str(i)}, '{"reason":"x"}') for i in range(2)), None, None, None, None, 'fake')
            return ChatResult('done', (), None, None, None, None, 'fake')
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: Runner())
    advance(app, ctx, Caller(True), TurnHandle(), registry=ToolRegistry([tool]))
    with session() as db:
        assert ran == ['0']
        assert [row.ok for row in history(db) if row.role == 'tool'] == [True]
        assert history(db)[-1].card['state'] == 'pending'
        assert db.query(JobEvent).count() == 1


def test_late_response_after_stop_is_discarded(tmp_path, monkeypatch):
    from app.assistant.engine import TurnHandle, advance
    session = open_db(tmp_path / 'stop.db')
    ctx = ProjectContext('p', tmp_path, session)
    with session() as db:
        db.add(Project(id='p', title='P', game_path='.'))
        add_message(db, 'user', text='go')
        db.commit()
    app = SimpleNamespace(state=SimpleNamespace(settings=Settings()))
    handle = TurnHandle()
    class Runner:
        def chat(self, req, **_):
            handle.stop.set()
            return ChatResult('late', (), None, None, None, None, 'fake')
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: Runner())
    advance(app, ctx, Caller(True), handle)
    with session() as db:
        assert [row.role for row in history(db)] == ['user']


def exercise(tmp_path, monkeypatch, steps, tools=(), settings=None, mode='yolo'):
    from app.assistant.engine import TurnHandle, advance
    from app.assistant.registry import ToolRegistry
    session = open_db(tmp_path / 'exercise.db')
    ctx = ProjectContext('p', tmp_path, session)
    with session() as db:
        db.add(Project(id='p', title='P', game_path='.', assistant_mode=mode))
        add_message(db, 'user', text='go')
        db.commit()
    app = SimpleNamespace(state=SimpleNamespace(settings=settings or Settings()))
    runner = ScriptedChat(steps)
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: runner)
    advance(app, ctx, Caller(True), TurnHandle(), registry=ToolRegistry(tools))
    with session() as db:
        rows = history(db)
        db.expunge_all()
    return rows, runner.requests


def reply(text=None, calls=()):
    return ChatResult(text, tuple(calls), 10, 20, .5, 100, 'fake')


@pytest.mark.parametrize('call,group,settings', [
    (ToolCall('c', 'unknown', {}, '{}'), 'read', Settings()),
    (ToolCall('c', 'read', None, 'bad json'), 'read', Settings()),
    (ToolCall('c', 'read', {}, '{}'), 'run_control', Settings(assistant={'groups': {'run_control': False}})),
])
def test_bad_unknown_and_disabled_calls_continue(tmp_path, monkeypatch, call, group, settings):
    ran = []
    tool = Tool('read', group, 'Read', '', {'properties': {}}, lambda env, args: ran.append(1), writes=False)
    rows, requests = exercise(tmp_path, monkeypatch, [reply(calls=[call]), reply('done')], [tool], settings)
    assert not ran and rows[2].ok is False and rows[3].text == 'done'
    assert requests[1].messages[-1]['role'] == 'tool'
    if group == 'run_control':
        assert requests[0].tools == []


def test_missing_reason_is_refused(tmp_path, monkeypatch):
    ran = []
    tool = Tool('write', 'run_control', 'Write', '', {'properties': {'reason': {}}}, lambda env, args: ran.append(1))
    rows, _ = exercise(tmp_path, monkeypatch, [reply(calls=[ToolCall('c', 'write', {}, '{}')]), reply('done')], [tool])
    assert not ran and not rows[2].ok and 'reason' in rows[2].summary


def test_tool_exception_has_no_event(tmp_path, monkeypatch):
    from app.assistant.tools.base import ToolError
    from app.db.models import JobEvent
    def fail(env, args):
        raise ToolError('failed')
    tool = Tool('write', 'run_control', 'Write', '', {'properties': {'reason': {}}}, fail)
    rows, _ = exercise(tmp_path, monkeypatch, [reply(calls=[ToolCall('c', 'write', {'reason': 'x'}, '{}')]), reply('done')], [tool])
    assert rows[2].result == {'error': 'failed'}
    with open_db(tmp_path / 'exercise.db')() as db:
        assert db.query(JobEvent).count() == 0


def test_text_and_calls_continue_and_runner_error_does_not_retry(tmp_path, monkeypatch):
    from app.translation.runners import RunnerError
    tool = Tool('read', 'read', 'Read', '', {'properties': {}}, lambda env, args: ToolResult('ok', {}), writes=False)
    rows, requests = exercise(tmp_path, monkeypatch, [reply('thinking', [ToolCall('c', 'read', {}, '{}')]), RunnerError('failed')], [tool])
    assert rows[1].text == 'thinking' and rows[2].ok and rows[-1].kind == 'error'
    assert rows[-1].text == 'failed' and len(requests) == 2


def test_resolve_refuses_ineligible_runners():
    from app.assistant.engine import AssistantRunnerError, resolve_chat_runner
    from app.core.config import RunnerConfig
    for settings in (Settings(), Settings(assistant={'runner': 'missing'}),
                     Settings(assistant={'runner': 'batch'}, runners=[RunnerConfig(name='batch', base_url='https://example.org', model='m', batch=True)])):
        with pytest.raises(AssistantRunnerError):
            resolve_chat_runner(settings)


def test_thread_releases_handle_on_exception(monkeypatch, tmp_path):
    import time
    from app.assistant.engine import TurnRegistry, start_turn
    registry = TurnRegistry()
    handle = registry.start('p')
    app = SimpleNamespace(state=SimpleNamespace(assistant_turns=registry))
    ctx = SimpleNamespace(slug='p')
    def fail(*args, **kwargs):
        raise RuntimeError('expected')
    monkeypatch.setattr('app.assistant.engine.advance', fail)
    monkeypatch.setattr('threading.excepthook', lambda args: None)
    start_turn(app, ctx, Caller(True), handle)
    deadline = time.monotonic() + 3
    while registry.running('p') and time.monotonic() < deadline:
        time.sleep(.01)
    assert not registry.running('p')


def test_mirror_event_and_bounded_args(tmp_path):
    from app.assistant.events import record_action, short_args
    from app.db.models import Job, JobEvent
    session = open_db(tmp_path / 'mirror.db')
    tool = Tool('start', 'run_control', 'Start', '', {}, lambda env, args: None)
    with session() as db:
        job = Job(stage='draft', status='queued', options={'pipeline': True})
        db.add(job)
        db.flush()
        record_action(db, tool, {'text': 'x' * 500, 'reason': 'why'}, 'why', ToolResult('ok', {}, job_id=job.id), 'yolo')
        db.commit()
        events = db.query(JobEvent).all()
        assert len(events) == 2 and {e.job_id for e in events} == {job.id, job.id + 1}
        assert all(e.decision and len(e.message) < 200 for e in events)
        assert len(short_args({'a': 'x' * 500, 'b': 'y' * 500, 'c': 'z' * 500, 'd': 'q' * 500})) == 200


def test_standing_job_is_invisible_and_does_not_block_pipeline(client, project_slug, ctx_for, monkeypatch):
    from app.assistant.events import assistant_job_id
    from app.api import jobs
    ctx = ctx_for(project_slug)
    with ctx.Session() as db:
        assistant_job_id(db)
        db.commit()
    assert client.get(f'/api/projects/{project_slug}/jobs').json()['total'] == 0
    assert client.get(f'/api/projects/{project_slug}/jobs/latest').status_code == 404
    monkeypatch.setattr(jobs, 'runner_for', lambda *args: SimpleNamespace(name='fake', model='fake', author='api:fake'))
    monkeypatch.setattr(jobs, 'threading', SimpleNamespace(Thread=lambda **kwargs: SimpleNamespace(start=lambda: None)))
    assert client.post(f'/api/projects/{project_slug}/pipeline', json={}).status_code == 201


def test_result_and_action_trace_redact_credentials(tmp_path, monkeypatch):
    from app.assistant.engine import TurnHandle, advance
    from app.assistant.registry import ToolRegistry
    from app.db.models import JobEvent
    session = open_db(tmp_path / 'redaction.db')
    ctx = ProjectContext('p', tmp_path, session)
    with session() as db:
        db.add(Project(id='p', title='P', game_path='.', assistant_mode='yolo'))
        add_message(db, 'user', text='go')
        db.commit()
    app = SimpleNamespace(state=SimpleNamespace(settings=Settings(access_token='token-test')))
    tool = Tool('write', 'run_control', 'Write', '', {'properties': {'reason': {}}},
                lambda env, args: ToolResult('key-test', {'value': 'token-test key-test'}))
    class Runner:
        _api_key = 'key-test'
        n = 0
        def chat(self, req, **_):
            self.n += 1
            if self.n == 1:
                return reply('key-test', [ToolCall('c', 'write', {'reason': 'token-test'}, '{"reason":"token-test"}')])
            return reply('done')
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: Runner())
    advance(app, ctx, Caller(True), TurnHandle(), registry=ToolRegistry([tool]))
    with session() as db:
        rows = history(db)
        event = db.query(JobEvent).one()
        combined = str([(r.text, r.tool_calls, r.result, r.summary) for r in rows]) + str(event.data) + event.message
        assert 'token-test' not in combined and 'key-test' not in combined


def test_stop_before_step_never_calls_runner(tmp_path, monkeypatch):
    from app.assistant.engine import TurnHandle, advance
    session = open_db(tmp_path / 'stopped.db')
    ctx = ProjectContext('p', tmp_path, session)
    app = SimpleNamespace(state=SimpleNamespace(settings=Settings()))
    handle = TurnHandle()
    handle.stop.set()
    class Runner:
        def chat(self, req, **_):
            raise AssertionError('called after stop')
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: Runner())
    advance(app, ctx, Caller(True), handle)
    with session() as db:
        assert history(db) == []


def test_runner_error_scrubs_token_before_truncating(tmp_path, monkeypatch):
    from app.assistant.engine import TurnHandle, advance
    from app.translation.runners import RunnerError
    session = open_db(tmp_path / 'boundary.db')
    ctx = ProjectContext('p', tmp_path, session)
    app = SimpleNamespace(state=SimpleNamespace(settings=Settings(access_token='token-test-long')))
    class Runner:
        _api_key = 'key-test'
        def chat(self, req, **_):
            raise RunnerError('x' * 290 + 'token-test-long')
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: Runner())
    advance(app, ctx, Caller(True), TurnHandle())
    with session() as db:
        assert history(db)[-1].text == 'x' * 290 + '***'


def test_nested_tuple_result_scrubs_selected_key(tmp_path, monkeypatch):
    from app.assistant.engine import TurnHandle, advance
    from app.assistant.registry import ToolRegistry
    session = open_db(tmp_path / 'tuple.db')
    ctx = ProjectContext('p', tmp_path, session)
    with session() as db:
        db.add(Project(id='p', title='P', game_path='.'))
        add_message(db, 'user', text='go')
        db.commit()
    app = SimpleNamespace(state=SimpleNamespace(settings=Settings()))
    tool = Tool('read', 'read', 'Read', '', {'properties': {}},
                lambda env, args: ToolResult('ok', {'items': [({'tuple': ('key-test',)},)]}), writes=False)
    class Runner:
        _api_key = 'key-test'
        requests = []
        def chat(self, req, **_):
            self.requests.append(req)
            return reply(calls=[ToolCall('c', 'read', {}, '{}')]) if len(self.requests) == 1 else reply('done')
    runner = Runner()
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: runner)
    advance(app, ctx, Caller(True), TurnHandle(), registry=ToolRegistry([tool]))
    with session() as db:
        assert 'key-test' not in json.dumps(history(db)[2].result)
    assert 'key-test' not in runner.requests[1].messages[-1]['content']


@pytest.mark.parametrize('exception', ['tool', 'http'])
def test_failure_result_wire_is_bounded(tmp_path, monkeypatch, exception):
    from fastapi import HTTPException
    from app.assistant.tools.base import MAX_RESULT_CHARS, ToolError
    def fail(env, args):
        if exception == 'http':
            raise HTTPException(status_code=400, detail='x' * 9000)
        raise ToolError('x' * 9000)
    tool = Tool('read', 'read', 'Read', '', {'properties': {}}, fail, writes=False)
    rows, requests = exercise(tmp_path, monkeypatch, [reply(calls=[ToolCall('c', 'read', {}, '{}')]), reply('done')], [tool])
    assert rows[2].ok is False
    assert len(requests[1].messages[-1]['content']) <= MAX_RESULT_CHARS


def test_reusable_fakes_supply_scripted_chat_and_tools():
    from tests.assistant.fakes import ScriptedChat, text, calls, read_tool, write_tool, registry_of
    from app.translation.chat import ChatRequest
    runner = ScriptedChat([calls(('read', {})), text('done')])
    req = ChatRequest('', [], [])
    assert runner.chat(req).tool_calls[0].name == 'read'
    assert runner.chat(req).text == 'done' and runner.requests == [req, req]
    assert [tool.name for tool in registry_of(read_tool(), write_tool()).offered(Settings())] == ['read', 'write']


def test_wire_pairs_card_result_across_stop_note():
    from app.assistant.prompt import to_wire
    rows = [AssistantMessage(role='user', text='go'),
            AssistantMessage(role='assistant', tool_calls=[{'id': 'c', 'name': 'write', 'raw': '{}'}]),
            AssistantMessage(role='card', card={}),
            AssistantMessage(role='assistant', kind='note', text='Stopped.'),
            AssistantMessage(role='tool', tool_call_id='c', result={'ok': True}),
            AssistantMessage(role='assistant', text='done')]
    wire = to_wire(rows)
    assert [row['role'] for row in wire] == ['user', 'assistant', 'tool', 'assistant', 'assistant']
    assert wire[2]['content'] == '{"ok": true}'


def test_resolve_agy_uses_resolved_path(monkeypatch):
    from app.assistant.engine import resolve_chat_runner
    from app.assistant.agy_chat import AgyChatRunner
    from app.core.config import RunnerConfig
    monkeypatch.setattr('app.assistant.engine.resolve_agy', lambda path: '/bin/agy' if path == 'agy' else None)
    settings = Settings(agy_path='agy', assistant={'runner': 'agy'}, runners=[RunnerConfig(name='agy', type='agy', model='m')])
    runner = resolve_chat_runner(settings)
    assert isinstance(runner, AgyChatRunner) and runner.command('p')[0] == '/bin/agy'


def test_turn_owners_are_unique_and_advance_uses_owner(tmp_path, monkeypatch):
    from app.assistant.engine import TurnRegistry, advance, turn_owner
    from app.core import proc
    from app.assistant.registry import ToolRegistry
    turns = TurnRegistry()
    h1 = turns.start('p')
    assert turns.stop('p') is h1
    h2 = turns.start('p')
    assert turn_owner('p', h1) != turn_owner('p', h2)
    session = open_db(tmp_path / 'p.db')
    ctx = ProjectContext('p', tmp_path, session)
    with session() as db:
        db.add(Project(id='p', title='P', game_path='.')); db.commit()
    seen = []
    class Runner:
        def chat(self, req, **_):
            seen.append(proc.current_owner.get())
            return ChatResult('done', (), 0, 0, 0, 0, 'fake')
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: Runner())
    advance(SimpleNamespace(state=SimpleNamespace(settings=Settings())), ctx, Caller(True), h2, registry=ToolRegistry([]))
    assert seen == [turn_owner('p', h2)]
