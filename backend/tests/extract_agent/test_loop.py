import json
from pathlib import Path
import pytest
from app.db.models import Job, JobEvent
from app.extract_agent import loop
from app.extract_agent.paths import Roots
from app.extract_agent.run_tool import Prepared
from app.extract_agent.tools import ToolContext
from app.translation.chat import EmptyAnswer
from app.translation.runners import RunnerError
from tests.assistant.fakes import ScriptedChat, calls, text

@pytest.fixture
def env(project_ctx, make_job_ctx, tmp_path):
    job = make_job_ctx(project_ctx, stage='extract', options={'extract': True}, status='running')
    roots = Roots(*(tmp_path / n for n in ('work', 'dump', 'game', 'tools')), None)
    for path in roots.readable: path.mkdir()
    return project_ctx, job, ToolContext(roots, {}, lambda *args: None)

def run(env, runner, mode='yolo', secrets=()):
    return loop.run_api_agent(*env[:2], runner, 'system', env[2], mode=mode, secrets=secrets, timeout_s=60)

def events(env):
    with env[0].Session() as db:
        return [(e.kind, e.message, e.data) for e in db.query(JobEvent).filter_by(job_id=env[1]).all()]

def test_model_ending_without_a_tool_call_returns_none(env):
    assert run(env, ScriptedChat([text('done')])) is None
    assert events(env)[0][1].startswith('Agent turn, ') and events(env)[0][1].endswith(': 10 tokens in, 20 out')
    assert events(env)[1][:2] == ('extracted', 'done')

def test_tool_calls_are_logged_and_results_sent_back(env):
    runner = ScriptedChat([calls(('list_dir', {'path': '.'})), text('done')])
    assert run(env, runner) is None
    messages = runner.requests[1].messages
    assert messages[-2]['role'] == 'assistant' and messages[-1]['tool_call_id'] == 'call-1'
    assert json.loads(messages[-1]['content'])['entries'] == []
    rows = events(env)
    assert [e[0] for e in rows] == ['output', 'tool', 'output', 'output', 'extracted']
    assert rows[1][1] == 'list_dir: .'
    assert rows[2][1].startswith('list_dir done in ') and rows[2][1].endswith(': 0 entries')

def test_unknown_tool_returns_an_error_and_counts(env):
    runner = ScriptedChat([calls(('bad', {})), text('done')])
    assert run(env, runner) is None
    assert 'error' in json.loads(runner.requests[1].messages[-1]['content'])

def test_call_limit_ends_failed(env, monkeypatch):
    monkeypatch.setattr(loop, 'MAX_CALLS', 3)
    assert run(env, ScriptedChat([calls(('bad', {})) for _ in range(4)])) == 'failed'
    assert 'limit' in events(env)[-1][1].lower()

def test_runner_error_ends_failed_with_its_message(env):
    assert run(env, ScriptedChat([RunnerError('broken')])) == 'failed'
    assert 'broken' in events(env)[-1][1]

def test_an_empty_answer_is_asked_again_with_a_nudge(env):
    runner = ScriptedChat([calls(('list_dir', {'path': '.'})), EmptyAnswer('the model sent no answer'), text('done')])
    assert run(env, runner) is None
    nudge = runner.requests[2].messages[-1]
    assert nudge['role'] == 'user' and 'empty' in nudge['content']
    assert runner.requests[1].messages == runner.requests[2].messages[:-1]
    assert any(kind == 'info' and 'empty reply' in message for kind, message, _ in events(env))

def test_empty_answers_in_a_row_end_failed_after_the_retries(env):
    runner = ScriptedChat([EmptyAnswer('the model sent no answer')] * (loop.EMPTY_RETRIES + 1))
    assert run(env, runner) == 'failed'
    assert len(runner.requests) == loop.EMPTY_RETRIES + 1
    assert 'no answer' in events(env)[-1][1]

def test_a_good_answer_resets_the_empty_count(env):
    empty = EmptyAnswer('the model sent no answer')
    steps = [empty] * loop.EMPTY_RETRIES + [calls(('list_dir', {'path': '.'}))] + [empty] * loop.EMPTY_RETRIES + [text('done')]
    assert run(env, ScriptedChat(steps)) is None

def test_old_tool_results_are_trimmed(env, monkeypatch):
    monkeypatch.setattr(loop, 'KEEP_WHOLE', 1)
    monkeypatch.setattr(loop, 'TRIMMED_CHARS', 5)
    runner = ScriptedChat([calls(('list_dir', {'path': '.'})), calls(('list_dir', {'path': '.'})), text('done')])
    assert run(env, runner) is None
    results = [m['content'] for m in runner.requests[-1].messages if m['role'] == 'tool']
    assert results[0].endswith(' [trimmed]') and not results[1].endswith(' [trimmed]')

def prepared():
    return Prepared(['tool'], Path('.'), 10, Path('tool'), 'hash', True, None, 'reason')

def test_approval_mode_asks_once_per_sha_and_yolo_never_asks(env, monkeypatch):
    asked = []
    monkeypatch.setattr(loop, 'prepare_run', lambda *a: prepared())
    monkeypatch.setattr(loop, 'execute_run', lambda *a: {'ok': True})
    monkeypatch.setattr(loop, 'wait_for_answer', lambda *a: (asked.append(1) or 'allow', 0))
    steps = lambda: [calls(('run', {})), calls(('run', {})), text('done')]
    assert run(env, ScriptedChat(steps()), 'approval') is None
    assert len(asked) == 1
    assert run(env, ScriptedChat(steps())) is None and len(asked) == 1

def test_deny_sends_the_declined_error(env, monkeypatch):
    monkeypatch.setattr(loop, 'prepare_run', lambda *a: prepared())
    monkeypatch.setattr(loop, 'wait_for_answer', lambda *a: ('deny', 0))
    runner = ScriptedChat([calls(('run', {})), text('done')])
    assert run(env, runner, 'approval') is None
    assert json.loads(runner.requests[1].messages[-1]['content']) == {'error': 'The owner declined this program.'}

def test_waiting_moves_the_deadline_out(env, monkeypatch):
    monkeypatch.setattr(loop, 'prepare_run', lambda *a: prepared())
    monkeypatch.setattr(loop, 'wait_for_answer', lambda *a: ('allow', 100))
    deadlines = []
    monkeypatch.setattr(loop, 'execute_run', lambda p, s, d: deadlines.append(d) or {})
    before = loop.time.monotonic()
    assert run(env, ScriptedChat([calls(('run', {})), text('done')]), 'approval') is None
    assert deadlines[0] >= before + 159

def test_secrets_are_scrubbed_from_events_and_messages(env):
    runner = ScriptedChat([calls(('bad', {'secret': 'private'})), text('private')])
    assert run(env, runner, secrets=('private',)) is None
    assert 'private' not in str(events(env)) + str(runner.requests[1].messages)

def test_stop_racing_allow_does_not_launch(env, monkeypatch):
    monkeypatch.setattr(loop, 'prepare_run', lambda *a: prepared())
    def allow(*args):
        with env[0].Session() as db:
            db.get(Job, env[1]).status = 'cancelled'
            db.commit()
        return 'allow', 0
    monkeypatch.setattr(loop, 'wait_for_answer', allow)
    monkeypatch.setattr(loop, 'execute_run', lambda *a: pytest.fail('launched after stop'))
    assert run(env, ScriptedChat([calls(('run', {}))]), 'approval') == 'cancelled'

def test_final_answer_after_last_allowed_tool(env, monkeypatch):
    monkeypatch.setattr(loop, 'MAX_CALLS', 1)
    assert run(env, ScriptedChat([calls(('bad', {})), text('done')])) is None


def test_escaped_secrets_are_scrubbed_before_json_encoding(env):
    secret = 'line\n"secret\\end'
    runner = ScriptedChat([calls(('bad', {'nested': [secret]})), text('done')])
    assert run(env, runner, secrets=(secret,)) is None
    assistant = runner.requests[1].messages[-2]
    assert json.loads(assistant['tool_calls'][0]['function']['arguments']) == {'nested': ['***']}
    assert json.dumps(secret)[1:-1] not in str(events(env))


@pytest.mark.parametrize('error', [OSError('gone'), RuntimeError('failure')])
def test_run_execution_errors_return_tool_error(env, monkeypatch, error):
    monkeypatch.setattr(loop, 'prepare_run', lambda *a: prepared())
    def fail(*args): raise error
    monkeypatch.setattr(loop, 'execute_run', fail)
    runner = ScriptedChat([calls(('run', {})), text('done')])
    assert run(env, runner) is None
    assert 'error' in json.loads(runner.requests[-1].messages[-1]['content'])


def test_stop_serializes_with_program_launch(env):
    import threading
    from app.api.jobs import stop
    from app.extract_agent.launch_lock import launch_lock
    started = threading.Event()
    finished = threading.Event()
    def do_stop():
        started.set()
        stop(env[1], env[0])
        finished.set()
    with launch_lock:
        thread = threading.Thread(target=do_stop)
        thread.start()
        assert started.wait(1)
        assert not finished.wait(.1)
        with env[0].Session() as db:
            assert db.get(Job, env[1]).status == 'running'
    thread.join(2)
    assert finished.is_set()
    with env[0].Session() as db:
        assert db.get(Job, env[1]).status == 'cancelled'


def test_malformed_json_with_unicode_escaped_secret_is_not_echoed(env):
    runner = ScriptedChat([calls(('bad', '{"x":"\\u0061bc')), text('done')])
    assert run(env, runner, secrets=('abc',)) is None
    assistant = runner.requests[1].messages[-2]
    raw = assistant['tool_calls'][0]['function']['arguments']
    assert '\\u0061bc' not in raw
    assert '\\u0061bc' not in str(events(env))


def test_process_wait_timeout_returns_tool_error(env, monkeypatch):
    import subprocess
    monkeypatch.setattr(loop, 'prepare_run', lambda *a: prepared())
    def fail(*args):
        raise subprocess.TimeoutExpired('tool', 10)
    monkeypatch.setattr(loop, 'execute_run', fail)
    runner = ScriptedChat([calls(('run', {})), text('done')])
    assert run(env, runner) is None
    assert 'error' in json.loads(runner.requests[-1].messages[-1]['content'])


@pytest.mark.parametrize('stop', [False, True])
def test_inflight_chat_stop_or_deadline_returns_without_late_events(env, stop):
    import threading
    import time
    entered, release = threading.Event(), threading.Event()
    class HangingChat:
        def chat(self, request):
            entered.set()
            release.wait(5)
            return text('late answer')
    result = []
    def go():
        result.append(loop.run_api_agent(*env[:2], HangingChat(), 'system', env[2], mode='yolo', secrets=(), timeout_s=.2 if not stop else 10))
    thread = threading.Thread(target=go)
    thread.start()
    try:
        assert entered.wait(2)
        if stop:
            with env[0].Session() as db:
                db.get(Job, env[1]).status = 'cancelled'
                db.commit()
        thread.join(2)
        assert not thread.is_alive()
        assert result == (['cancelled'] if stop else ['failed'])
        before = events(env)
        release.set()
        time.sleep(.1)
        assert events(env) == before
        assert not any(e[1] == 'late answer' for e in before)
    finally:
        release.set()
        thread.join(2)
