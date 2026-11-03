import threading
import time
import pytest
from app.assistant import store
from app.core.config import RunnerConfig
from tests.assistant.fakes import ScriptedChat, text, calls, registry_of, write_tool, wait_idle


def url(slug): return f'/api/projects/{slug}/assistant'

@pytest.fixture
def ready(app, monkeypatch):
    app.state.settings.assistant.runner = 'fake'
    app.state.settings.runners = [RunnerConfig(name='fake', base_url='https://example.org', model='m')]
    runner = ScriptedChat([text('answer')])
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: runner)
    return runner


def test_chat_starts_empty_with_mode_and_runner_state(client, project_slug):
    assert client.get(url(project_slug)).json() == {'messages': [], 'turn': {'running': False, 'partial': None}, 'card': None, 'mode': 'approval', 'runner': {'name': None, 'ok': False}, 'limits': {'max_tool_calls': 10}, 'last_id': None}


def test_post_message_runs_a_turn_and_the_answer_is_listed(client, project_slug, ready):
    assert client.post(url(project_slug) + '/messages', json={'text': ' hello '}).status_code == 202
    rows = wait_idle(client, project_slug)['messages']
    assert [(r['role'], r['text']) for r in rows] == [('user', 'hello'), ('assistant', 'answer')]
    assert client.get(url(project_slug), params={'after': rows[0]['id']}).json()['messages'] == rows[1:]
    assert client.get(url(project_slug), params={'after': 2**100}).status_code == 422


def test_running_stop_and_late_reply(client, project_slug, ready):
    first, release, second, release2 = (threading.Event() for _ in range(4))
    n = iter([1, 2])
    def gated(req, **_):
        if next(n) == 1:
            first.set(); release.wait(5); return text('late')
        second.set(); release2.wait(5); return text('new')
    ready.chat = gated
    try:
        client.post(url(project_slug) + '/messages', json={'text': 'first'})
        assert first.wait(2)
        assert client.post(url(project_slug) + '/messages', json={'text': 'second'}).status_code == 409
        assert client.delete(url(project_slug)).status_code == 409
        assert client.delete('/api/assistant/chats').status_code == 409
        assert client.post(url(project_slug) + '/stop').json()['messages'][-1]['text'] == 'Stopped.'
        assert client.post(url(project_slug) + '/messages', json={'text': 'second'}).status_code == 202
        assert second.wait(2)
        release.set(); time.sleep(.1)
        state = client.get(url(project_slug)).json()
        assert state['turn']['running'] and 'late' not in [r['text'] for r in state['messages']]
    finally:
        release.set(); release2.set(); wait_idle(client, project_slug)


@pytest.mark.parametrize('runner', [None, 'missing', 'batch'])
def test_post_without_a_runner_is_409(client, project_slug, app, runner):
    app.state.settings.assistant.runner = runner
    app.state.settings.runners = [RunnerConfig(name='batch', base_url='https://example.org', model='m', batch=True), RunnerConfig(name='agy', type='agy', model='m')]
    r = client.post(url(project_slug) + '/messages', json={'text': 'hello'})
    assert r.status_code == 409 and r.json()['detail'] == 'no assistant runner set'
    assert not client.get(url(project_slug)).json()['messages']


@pytest.mark.parametrize('value', ['', '   ', 'x' * 4001])
def test_blank_and_over_long_text_422(client, project_slug, value):
    assert client.post(url(project_slug) + '/messages', json={'text': value}).status_code == 422


def test_context_is_stored_and_sent_to_the_model(client, project_slug, ready):
    context = {'page': 'Scripts', 'line_id': 4, 'job_id': 2, 'file_id': 3}
    client.post(url(project_slug) + '/messages', json={'text': 'hello', 'context': context})
    assert wait_idle(client, project_slug)['messages'][0]['context'] == context
    assert 'line #4' in str(ready.requests[0].messages)
    assert client.post(url(project_slug) + '/messages', json={'text': 'x', 'context': {'page': 'x' * 41}}).status_code == 422


def test_card_flow_over_http(client, project_slug, ready, monkeypatch, ctx_for):
    from app.assistant.tools.base import ToolResult
    from app.db.models import Line, JobEvent
    ctx = ctx_for(project_slug)
    with ctx.Session() as db: line_id = db.query(Line).first().id
    def run(env, args):
        with env.ctx.Session() as db:
            db.get(Line, line_id).translation = 'changed'; db.commit()
        return ToolResult('changed', {}, line_ids=(line_id,))
    monkeypatch.setattr('app.assistant.engine.default_registry', lambda: registry_of(write_tool(run=run)))
    ready.steps = iter([calls(('write', {'reason': 'test'})), text('done')])
    client.post(url(project_slug) + '/messages', json={'text': 'do it'})
    card = wait_idle(client, project_slug)['card']
    assert card['card']['state'] == 'pending'
    assert client.post(url(project_slug) + f"/cards/{card['id']}", json={'answer': 'run'}).status_code == 202
    assert wait_idle(client, project_slug)['card'] is None
    with ctx.Session() as db:
        assert db.get(Line, line_id).translation == 'changed'
        assert db.query(JobEvent).count() == 1
    assert client.post(url(project_slug) + f"/cards/{card['id']}", json={'answer': 'run'}).status_code == 409


def test_unknown_card_404(client, project_slug):
    assert client.post(url(project_slug) + '/cards/123', json={'answer': 'run'}).status_code == 404
    assert client.post(url(project_slug) + f'/cards/{2**100}', json={'answer': 'run'}).status_code == 422


def test_mode_put_get_and_invalid_422(client, project_slug):
    assert client.put(url(project_slug) + '/mode', json={'mode': 'yolo'}).json() == {'mode': 'yolo'}
    assert client.get(url(project_slug)).json()['mode'] == 'yolo'
    assert client.put(url(project_slug) + '/mode', json={'mode': 'bad'}).status_code == 422


def test_lan_session_may_post_flip_and_clear(lan_client, project_slug, ready):
    assert lan_client.put(url(project_slug) + '/mode', json={'mode': 'yolo'}).status_code == 200
    assert lan_client.post(url(project_slug) + '/messages', json={'text': 'hello'}).status_code == 202
    wait_idle(lan_client, project_slug)
    assert lan_client.delete(url(project_slug)).status_code == 204


def test_clear_all_chats_counts_every_project(client, project_slug, project_ctx, ready):
    with project_ctx.Session() as db:
        store.add_message(db, 'user', text='other'); db.commit()
    client.post(url(project_slug) + '/messages', json={'text': 'hello'})
    wait_idle(client, project_slug)
    assert client.delete(url(project_slug)).status_code == 204
    with project_ctx.Session() as db: assert len(store.history(db)) == 1
    ready.steps = iter([text('answer')])
    client.post(url(project_slug) + '/messages', json={'text': 'hello'})
    wait_idle(client, project_slug)
    assert client.delete('/api/assistant/chats').json() == {'cleared': 3}


def test_idle_get_settles_interrupted(client, project_slug, ctx_for):
    with ctx_for(project_slug).Session() as db:
        store.add_message(db, 'user', text='unfinished'); db.commit()
    assert client.get(url(project_slug)).json()['messages'][-1]['kind'] == 'error'
    assert len(client.get(url(project_slug)).json()['messages']) == 2


def test_card_can_be_answered_after_runner_removed(client, project_slug, ready, monkeypatch, app):
    monkeypatch.setattr('app.assistant.engine.default_registry', lambda: registry_of(write_tool()))
    ready.steps = iter([calls(('write', {'reason': 'test'}))])
    client.post(url(project_slug) + '/messages', json={'text': 'do it'})
    card = wait_idle(client, project_slug)['card']
    app.state.settings.assistant.runner = None
    from app.assistant.engine import AssistantRunnerError
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: (_ for _ in ()).throw(AssistantRunnerError('missing')))
    assert client.post(url(project_slug) + f"/cards/{card['id']}", json={'answer': 'run'}).status_code == 202
    rows = wait_idle(client, project_slug)['messages']
    assert next(r for r in rows if r['id'] == card['id'])['card']['state'] == 'ran'
    assert any(r['role'] == 'tool' and r['ok'] for r in rows)


def test_new_message_declines_pending_card(client, project_slug, ready, monkeypatch):
    monkeypatch.setattr('app.assistant.engine.default_registry', lambda: registry_of(write_tool()))
    ready.steps = iter([calls(('write', {'reason': 'test'})), text('done')])
    client.post(url(project_slug) + '/messages', json={'text': 'do it'})
    card = wait_idle(client, project_slug)['card']
    assert client.post(url(project_slug) + '/stop').json()['card']['id'] == card['id']
    client.post(url(project_slug) + '/messages', json={'text': 'instead'})
    rows = wait_idle(client, project_slug)['messages']
    assert next(r for r in rows if r['id'] == card['id'])['card']['state'] == 'declined'
    assert any(r['summary'] == 'The owner declined this action.' for r in rows)


def test_stop_during_card_preparation_does_not_create_card(client, project_slug, ready, monkeypatch):
    from app.assistant import policy
    entered, release = threading.Event(), threading.Event()
    decide = policy.decide
    def gated(*args):
        entered.set(); release.wait(5); return decide(*args)
    monkeypatch.setattr(policy, 'decide', gated)
    monkeypatch.setattr('app.assistant.engine.default_registry', lambda: registry_of(write_tool()))
    ready.steps = iter([calls(('write', {'reason': 'test'}))])
    try:
        client.post(url(project_slug) + '/messages', json={'text': 'do it'})
        assert entered.wait(2)
        assert client.post(url(project_slug) + '/stop').status_code == 200
        release.set(); time.sleep(.1)
        assert client.get(url(project_slug)).json()['card'] is None
    finally:
        release.set()


def test_stop_before_card_execution_keeps_card_pending(client, project_slug, ready, monkeypatch):
    from app.assistant import policy
    monkeypatch.setattr('app.assistant.engine.default_registry', lambda: registry_of(write_tool()))
    ready.steps = iter([calls(('write', {'reason': 'test'}))])
    client.post(url(project_slug) + '/messages', json={'text': 'do it'})
    card = wait_idle(client, project_slug)['card']
    entered, release = threading.Event(), threading.Event()
    decide = policy.decide
    def gated(*args):
        entered.set(); release.wait(5); return decide(*args)
    monkeypatch.setattr(policy, 'decide', gated)
    try:
        assert client.post(url(project_slug) + f"/cards/{card['id']}", json={'answer': 'run'}).status_code == 202
        assert entered.wait(2)
        client.post(url(project_slug) + '/stop')
        release.set(); time.sleep(.1)
        assert client.get(url(project_slug)).json()['card']['id'] == card['id']
    finally:
        release.set()


def test_next_message_pairs_calls_interrupted_by_stop(client, project_slug, ready, monkeypatch):
    from app.assistant import policy
    entered, release, finished = threading.Event(), threading.Event(), threading.Event()
    decide = policy.decide
    def gated(*args):
        entered.set(); release.wait(5)
        try: return decide(*args)
        finally: finished.set()
    monkeypatch.setattr(policy, 'decide', gated)
    monkeypatch.setattr('app.assistant.engine.default_registry', lambda: registry_of(write_tool()))
    ready.steps = iter([calls(('write', {'reason': 'test'})), text('next answer')])
    try:
        client.post(url(project_slug) + '/messages', json={'text': 'do it'})
        assert entered.wait(2)
        client.post(url(project_slug) + '/stop')
        release.set(); assert finished.wait(2)
        assert client.post(url(project_slug) + '/messages', json={'text': 'next'}).status_code == 202
        wait_idle(client, project_slug)
        wire = ready.requests[-1].messages
        step = next(i for i, row in enumerate(wire) if row.get('tool_calls'))
        assert wire[step + 1]['role'] == 'tool'
        assert wire[step + 1]['tool_call_id'] == wire[step]['tool_calls'][0]['id']
        assert 'stopped' in wire[step + 1]['content'].lower()
        assert wire[step + 2]['content'] == 'Stopped.'
    finally:
        release.set()


# --- Stop writes nothing afterwards (fix round 1) ---------------------------------------------------------

def wind_down(app, slug, timeout=5):
    """Wait until a stopped worker has ended: the registry drops its handle in the worker's finally."""
    turns = app.state.assistant_turns
    deadline = time.monotonic() + timeout
    while turns.winding_down(slug) or turns.running(slug):
        assert time.monotonic() < deadline, 'worker did not end'
        time.sleep(.01)


def assert_valid_wire(messages):
    """Providers reject a tool message that does not answer the call just before it."""
    expected = set()
    for m in messages:
        if m['role'] == 'tool':
            assert m['tool_call_id'] in expected, f'orphan tool message {m}'
            expected.discard(m['tool_call_id'])
        else:
            assert not expected, 'a call has no result'
            expected = {c['id'] for c in m.get('tool_calls', [])}
    assert not expected


def tool_content(messages, call_id='call-1'):
    return next(m['content'] for m in messages if m['role'] == 'tool' and m['tool_call_id'] == call_id)


@pytest.fixture
def blocked(monkeypatch):
    """A tool that blocks inside run until released; `make(factory)` registers it."""
    from app.assistant.tools.base import ToolResult
    entered, release = threading.Event(), threading.Event()
    def run(env, args):
        entered.set(); release.wait(5)
        return ToolResult('ran it', {'seen': 'real result'})
    def make(factory):
        monkeypatch.setattr('app.assistant.engine.default_registry', lambda: registry_of(factory(run=run)))
    yield make, entered, release
    release.set()


def test_late_tool_result_after_stop_is_paired_and_no_false_restart_error(client, project_slug, ready, app, blocked):
    make, entered, release = blocked
    from tests.assistant.fakes import read_tool
    make(read_tool)
    ready.steps = iter([calls(('read', {})), text('second answer'), text('third answer')])
    client.post(url(project_slug) + '/messages', json={'text': 'one'})
    assert entered.wait(2)
    client.post(url(project_slug) + '/stop')
    assert client.post(url(project_slug) + '/messages', json={'text': 'two'}).status_code == 202
    wait_idle(client, project_slug)
    assert_valid_wire(ready.requests[1].messages)
    release.set(); wind_down(app, project_slug)
    rows = client.get(url(project_slug)).json()['messages']
    assert [r['kind'] for r in rows if r['role'] == 'assistant'] == ['text', 'note', 'text']
    assert [r['kind'] for r in rows if r['role'] == 'tool'] == ['late']
    client.post(url(project_slug) + '/messages', json={'text': 'three'}); wait_idle(client, project_slug)
    wire = ready.requests[-1].messages
    assert_valid_wire(wire)
    assert 'real result' in tool_content(wire) and 'Not run' not in tool_content(wire)


def test_late_yolo_write_after_stop_keeps_its_trace_and_result(client, project_slug, ready, app, blocked, ctx_for):
    from app.db.models import JobEvent
    from tests.assistant.fakes import write_tool
    make, entered, release = blocked
    make(write_tool)
    client.put(url(project_slug) + '/mode', json={'mode': 'yolo'})
    ready.steps = iter([calls(('write', {'reason': 'test'})), text('second answer'), text('third answer')])
    client.post(url(project_slug) + '/messages', json={'text': 'one'})
    assert entered.wait(2)
    client.post(url(project_slug) + '/stop')
    client.post(url(project_slug) + '/messages', json={'text': 'two'}); wait_idle(client, project_slug)
    release.set(); wind_down(app, project_slug)
    with ctx_for(project_slug).Session() as db: assert db.query(JobEvent).count() == 1
    client.post(url(project_slug) + '/messages', json={'text': 'three'}); wait_idle(client, project_slug)
    wire = ready.requests[-1].messages
    assert_valid_wire(wire)
    assert 'real result' in tool_content(wire)
    assert not [r for r in client.get(url(project_slug)).json()['messages'] if r['kind'] == 'error']


def test_late_write_after_stop_and_clear_keeps_only_its_trace(client, project_slug, ready, app, blocked, ctx_for):
    from app.db.models import JobEvent
    from tests.assistant.fakes import write_tool
    make, entered, release = blocked
    make(write_tool)
    client.put(url(project_slug) + '/mode', json={'mode': 'yolo'})
    ready.steps = iter([calls(('write', {'reason': 'test'}))])
    client.post(url(project_slug) + '/messages', json={'text': 'one'})
    assert entered.wait(2)
    client.post(url(project_slug) + '/stop')
    assert client.delete(url(project_slug)).status_code == 204
    release.set(); wind_down(app, project_slug)
    assert client.get(url(project_slug)).json()['messages'] == []
    with ctx_for(project_slug).Session() as db: assert db.query(JobEvent).count() == 1


def test_card_executing_at_stop_is_not_declined_and_commits_once(client, project_slug, ready, app, blocked):
    from tests.assistant.fakes import write_tool
    make, entered, release = blocked
    make(write_tool)
    ready.steps = iter([calls(('write', {'reason': 'test'})), text('second answer'), text('third answer')])
    client.post(url(project_slug) + '/messages', json={'text': 'one'})
    card = wait_idle(client, project_slug)['card']
    assert client.post(url(project_slug) + f"/cards/{card['id']}", json={'answer': 'run'}).status_code == 202
    assert entered.wait(2)
    state = client.get(url(project_slug)).json()
    assert state['card'] is None and next(r for r in state['messages'] if r['id'] == card['id'])['card']['state'] == 'running'
    client.post(url(project_slug) + '/stop')
    assert client.post(url(project_slug) + f"/cards/{card['id']}", json={'answer': 'run'}).status_code == 409
    client.post(url(project_slug) + '/messages', json={'text': 'two'}); wait_idle(client, project_slug)
    assert_valid_wire(ready.requests[1].messages)
    # winding down: a GET must not settle the running card as if the server had restarted
    assert next(r for r in client.get(url(project_slug)).json()['messages'] if r['id'] == card['id'])['card']['state'] == 'running'
    release.set(); wind_down(app, project_slug)
    rows = client.get(url(project_slug)).json()['messages']
    assert next(r for r in rows if r['id'] == card['id'])['card']['state'] == 'ran'
    assert [r['kind'] for r in rows if r['role'] == 'tool'] == ['late']
    assert not [r for r in rows if r['kind'] == 'error']
    client.post(url(project_slug) + '/messages', json={'text': 'three'}); wait_idle(client, project_slug)
    wire = ready.requests[-1].messages
    assert_valid_wire(wire)
    assert 'real result' in tool_content(wire)


def test_card_left_running_by_a_restart_settles_failed_and_never_reruns(client, project_slug, ctx_for):
    from app.assistant.cards import build_card  # noqa: F401  (a card row shaped like a real one)
    with ctx_for(project_slug).Session() as db:
        store.add_message(db, 'assistant', tool_calls=[{'id': 'call-1', 'name': 'write', 'args': {}, 'raw': '{}'}])
        store.add_message(db, 'card', card={'tool_call_id': 'call-1', 'tool': 'write', 'args': {}, 'state': 'running', 'outcome': None})
        db.commit()
    rows = client.get(url(project_slug)).json()['messages']
    assert next(r for r in rows if r['role'] == 'card')['card']['state'] == 'failed'
    assert [r['ok'] for r in rows if r['role'] == 'tool'] == [False]
    assert rows[-1]['kind'] == 'error'
    assert client.get(url(project_slug)).json()['messages'] == rows
    assert client.post(url(project_slug) + f"/cards/{rows[1]['id']}", json={'answer': 'run'}).status_code == 409


def test_stopped_worker_adds_no_limit_note(client, project_slug, ready, app, blocked):
    from tests.assistant.fakes import read_tool
    make, entered, release = blocked
    make(read_tool)
    app.state.settings.assistant.max_tool_calls = 1
    ready.steps = iter([calls(('read', {}))])
    client.post(url(project_slug) + '/messages', json={'text': 'one'})
    assert entered.wait(2)
    client.post(url(project_slug) + '/stop')
    release.set(); wind_down(app, project_slug)
    assert not [r for r in client.get(url(project_slug)).json()['messages'] if r['kind'] == 'limit']


def test_limit_note_is_still_written_when_not_stopped(client, project_slug, ready, app, blocked):
    from tests.assistant.fakes import read_tool
    make, entered, release = blocked
    make(read_tool); release.set()
    app.state.settings.assistant.max_tool_calls = 1
    ready.steps = iter([calls(('read', {}))])
    client.post(url(project_slug) + '/messages', json={'text': 'one'})
    assert [r['kind'] for r in wait_idle(client, project_slug)['messages'] if r['role'] == 'assistant'][-1] == 'limit'


def test_token_and_key_are_scrubbed_from_text_and_context_but_normal_text_is_not(client, project_slug, ready, app, monkeypatch):
    token, key = 'tok-0123456789abcdef', 'sk-test-key-98765'
    app.state.settings.access_token = token
    monkeypatch.setattr('app.api.assistant.get_key', lambda name, base_url: key)
    ready.steps = iter([text('a'), text('b'), text('c')])
    client.post(url(project_slug) + '/messages', json={'text': f'use {token} and {key} now', 'context': {'page': token}})
    wait_idle(client, project_slug)
    client.post(url(project_slug) + '/messages', json={'text': 'second', 'context': {'page': key}})
    wait_idle(client, project_slug)
    client.post(url(project_slug) + '/messages', json={'text': 'plain text, 100%', 'context': {'page': 'Scripts'}})
    rows = wait_idle(client, project_slug)['messages']
    users = [r for r in rows if r['role'] == 'user']
    assert users[0]['text'] == 'use *** and *** now' and users[0]['context'] == {'page': '***'}
    assert users[1]['context'] == {'page': '***'}
    assert users[2]['text'] == 'plain text, 100%' and users[2]['context'] == {'page': 'Scripts'}
    stored = str([(r['text'], r['context']) for r in rows])
    sent = str([r.messages for r in ready.requests])
    for secret in (token, key):
        assert secret not in stored and secret not in sent


def _pending_card(client, slug, ready, monkeypatch):
    monkeypatch.setattr('app.assistant.engine.default_registry', lambda: registry_of(write_tool()))
    ready.steps = iter([calls(('write', {'reason': 'test'})), text('done')])
    client.post(url(slug) + '/messages', json={'text': 'do it'})
    return wait_idle(client, slug)


def test_after_resends_a_card_that_settled(client, project_slug, ready, monkeypatch):
    state = _pending_card(client, project_slug, ready, monkeypatch)
    card_id, seen = state['card']['id'], state['last_id']
    client.post(url(project_slug) + f'/cards/{card_id}', json={'answer': 'cancel'})
    wait_idle(client, project_slug)
    rows = client.get(url(project_slug), params={'after': seen}).json()
    ids = [r['id'] for r in rows['messages']]
    assert card_id in ids and ids == sorted(set(ids))
    assert next(r for r in rows['messages'] if r['id'] == card_id)['card']['state'] == 'cancelled'
    assert any(r['role'] == 'tool' for r in rows['messages'])
    again = client.get(url(project_slug), params={'after': rows['last_id']}).json()
    assert again['messages'] == []


def test_after_resends_a_running_card_on_every_poll(client, project_slug, ready, monkeypatch, ctx_for):
    state = _pending_card(client, project_slug, ready, monkeypatch)
    card_id, last = state['card']['id'], state['last_id']
    with ctx_for(project_slug).Session() as db:
        row = db.get(store.AssistantMessage, card_id)
        row.card = {**row.card, 'state': 'running'}
        db.commit()
    for _ in range(2):
        rows = client.get(url(project_slug), params={'after': last}).json()['messages']
        assert [r['id'] for r in rows if r['id'] <= last] == [card_id]


def test_last_id_is_none_when_empty_and_max_id_otherwise(client, project_slug, ready):
    assert client.get(url(project_slug)).json()['last_id'] is None
    client.post(url(project_slug) + '/messages', json={'text': 'hello'})
    state = wait_idle(client, project_slug)
    assert state['last_id'] == max(r['id'] for r in state['messages'])


def test_last_id_drops_after_clear(client, project_slug, ready, ctx_for):
    client.post(url(project_slug) + '/messages', json={'text': 'hello'})
    before = wait_idle(client, project_slug)['last_id']
    assert client.delete(url(project_slug)).status_code == 204
    with ctx_for(project_slug).Session() as db:
        store.add_message(db, 'assistant', kind='note', text='fresh'); db.commit()
    assert client.get(url(project_slug)).json()['last_id'] < before


def test_post_routes_honour_after(client, project_slug, ready, monkeypatch):
    state = _pending_card(client, project_slug, ready, monkeypatch)
    last, card_id = state['last_id'], state['card']['id']
    ready.steps = iter([text('next')])
    posted = client.post(url(project_slug) + '/messages', params={'after': last}, json={'text': 'more'}).json()
    assert all(r['id'] > last or r['id'] == card_id for r in posted['messages'])
    wait_idle(client, project_slug)
    state = _pending_card(client, project_slug, ready, monkeypatch)
    last, card_id = state['last_id'], state['card']['id']
    ready.steps = iter([text('ok')])
    answered = client.post(url(project_slug) + f'/cards/{card_id}', params={'after': last}, json={'answer': 'cancel'}).json()
    assert all(r['id'] > last or r['id'] == card_id for r in answered['messages'])
    wait_idle(client, project_slug)
    stopped = client.post(url(project_slug) + '/stop', params={'after': 10**6}).json()
    assert stopped['messages'] == []


def test_message_out_has_label_for_tool_and_card_rows(client, project_slug, ready, ctx_for):
    ready.steps = iter([calls(('search_lines', {})), text('done')])
    client.post(url(project_slug) + '/messages', json={'text': 'find'})
    with ctx_for(project_slug).Session() as db:
        store.add_message(db, 'card', card={'tool': 'edit_line', 'state': 'ran'})
        store.add_message(db, 'card', card={'tool': 'gone_tool', 'state': 'ran'})
        db.commit()
    rows = wait_idle(client, project_slug)['messages']
    assert [(r['role'], r['label']) for r in rows if r['role'] != 'assistant'] == [
        ('user', None), ('tool', 'Search lines'), ('card', 'Edit line'), ('card', None)]


def test_a_tool_row_says_whether_its_tool_writes(client, project_slug, ready, ctx_for):
    with ctx_for(project_slug).Session() as db:
        for name in ('search_lines', 'add_glossary_entry', 'gone_tool'):
            store.add_message(db, 'tool', tool_name=name, ok=True)
        store.add_message(db, 'card', card={'tool': 'edit_line', 'state': 'ran'})
        db.commit()
    rows = client.get(url(project_slug)).json()['messages']
    assert [(r['tool'] or r['role'], r['writes']) for r in rows if r['role'] != 'assistant'] == [
        ('search_lines', False), ('add_glossary_entry', True), ('gone_tool', False), ('card', False)]


def test_partial_answer_shows_while_streaming_and_goes_with_the_row(client, project_slug, ready):
    streamed, release = threading.Event(), threading.Event()
    def streaming(req, on_text=None, **_):
        on_text('Hel')
        on_text('Hello')
        streamed.set(); release.wait(5)
        return text('Hello there')
    ready.chat = streaming
    try:
        client.post(url(project_slug) + '/messages', json={'text': 'hi'})
        assert streamed.wait(2)
        state = client.get(url(project_slug)).json()
        assert state['turn'] == {'running': True, 'partial': 'Hello'}
        assert [r['role'] for r in state['messages']] == ['user']
    finally:
        release.set()
    state = wait_idle(client, project_slug)
    assert state['turn'] == {'running': False, 'partial': None}
    assert state['messages'][-1]['text'] == 'Hello there'


def test_partial_answer_is_scrubbed_of_the_access_token(client, project_slug, ready, app):
    streamed, release = threading.Event(), threading.Event()
    token = app.state.settings.access_token
    def streaming(req, on_text=None, **_):
        on_text(f'token {token}')
        streamed.set(); release.wait(5)
        return text('done')
    ready.chat = streaming
    try:
        client.post(url(project_slug) + '/messages', json={'text': 'hi'})
        assert streamed.wait(2)
        assert client.get(url(project_slug)).json()['turn']['partial'] == 'token ***'
    finally:
        release.set()
        wait_idle(client, project_slug)


def test_stop_drops_the_partial_answer(client, project_slug, ready):
    streamed, release = threading.Event(), threading.Event()
    def streaming(req, on_text=None, **_):
        on_text('half')
        streamed.set(); release.wait(5)
        on_text('half and more')
        return text('late')
    ready.chat = streaming
    try:
        client.post(url(project_slug) + '/messages', json={'text': 'hi'})
        assert streamed.wait(2)
        assert client.post(url(project_slug) + '/stop').json()['turn'] == {'running': False, 'partial': None}
    finally:
        release.set()
    time.sleep(.1)
    assert client.get(url(project_slug)).json()['turn']['partial'] is None


def test_agy_missing_path_reports_error_and_never_reads_key(client, project_slug, app, monkeypatch):
    app.state.settings.assistant.runner = 'agy-low'
    app.state.settings.runners = [RunnerConfig(name='agy-low', type='agy', model='m')]
    app.state.settings.agy_path = None
    monkeypatch.setattr('app.api.assistant.get_key', lambda *args: pytest.fail('agy has no key'))
    assert client.get(url(project_slug)).json()['runner'] == {'name': 'agy-low', 'ok': True}
    assert client.post(url(project_slug) + '/messages', json={'text': 'hello'}).status_code == 202
    rows = wait_idle(client, project_slug)['messages']
    assert rows[-1]['kind'] == 'error' and rows[-1]['text'] == 'set the agy path in Settings'


def test_stop_kills_owner_outside_registry_lock(client, project_slug, app, ready, monkeypatch):
    from app.assistant.engine import turn_owner
    entered = threading.Event()
    def chat(req, **_):
        entered.set()
        handle.stop.wait(5)
        return text('late')
    ready.chat = chat
    turns = app.state.assistant_turns
    handle = None
    # Capture the handle created by the route before its worker starts.
    original = turns.start
    def start(slug):
        nonlocal handle
        handle = original(slug)
        return handle
    monkeypatch.setattr(turns, 'start', start)
    killed = []
    def kill(owner):
        acquired = threading.Event()
        def check():
            with turns.locked(): acquired.set()
        t = threading.Thread(target=check); t.start()
        assert acquired.wait(.5)
        t.join()
        killed.append(owner)
    monkeypatch.setattr('app.core.proc.kill_owned', kill)
    assert client.post(url(project_slug) + '/messages', json={'text': 'hi'}).status_code == 202
    assert entered.wait(2)
    assert client.post(url(project_slug) + '/stop').status_code == 200
    assert killed == [turn_owner(project_slug, handle)]
