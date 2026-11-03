import json
import threading

import pytest

from app.assistant.agy_chat import AgyChatRunner, OWN_TOOL
from app.assistant.agy_protocol import REPLY_SCHEMA
from app.core.agy import AGY_NO_TOOLS, NO_AGY
from app.core.config import RunnerConfig
from app.translation.chat import ChatRequest
from app.translation.runners import RunnerError

MODEL = 'gemini-3.8-flash-low'
REQ = ChatRequest('system', [{'role': 'user', 'content': 'hello'}], [])

class FakeProcess:
    pid = 123
    returncode = 0
    def __init__(self, events):
        self.stdout = iter(json.dumps(e) for e in events)
    def wait(self, timeout=None): return self.returncode
    def poll(self): return self.returncode

@pytest.fixture
def make(monkeypatch):
    killed = []
    monkeypatch.setattr('app.core.proc.kill_tree', lambda p: killed.append(p.pid))
    def factory(events=(), path='C:/agy/agy.exe', timeout=120):
        config = RunnerConfig(name='agy', type='agy', model=MODEL, timeout_s=timeout)
        return AgyChatRunner(config, path, popen=lambda *a, **kw: FakeProcess(events))
    return factory, killed

def result(response='{"kind":"answer","text":"Hi"}', **kwargs):
    return {'event': 'result', 'result': {'status': 'SUCCESS', 'response': response, **kwargs}}

def test_command(make):
    runner, _ = make
    argv = runner().command('P')
    assert argv == ['C:/agy/agy.exe', '-p', 'P', '--model', MODEL, '--output-format', 'stream-json', '--print-timeout', '120s', '--settings', AGY_NO_TOOLS, '--json-schema', REPLY_SCHEMA]
    assert not set(argv) & {'--dangerously-skip-permissions', '--mode', '--add-dir', '--continue', '--conversation'}

def test_result(make):
    factory, _ = make
    events = [{'event': 'init'}, {'event': 'step_update', 'step_update': {'step_type': 'user_input'}}, {'event': 'step_update', 'step_update': {'step_type': 'agent_response'}}, {'event': 'step_update', 'step_update': {'step_type': 'tool', 'tool_name': 'finish', 'state': 'ACTIVE'}}, {'event': 'step_update', 'step_update': {'step_type': 'tool', 'tool_name': 'finish', 'state': 'DONE'}}, result(usage={'input_tokens': 15078, 'output_tokens': 47})]
    got = factory(events).chat(REQ)
    assert (got.text, got.tool_calls, got.tokens_in, got.tokens_out, got.cost, got.model) == ('Hi', (), 15078, 47, None, MODEL)

def test_tool_result(make):
    factory, _ = make
    got = factory([result('{"kind":"tool","tool":"lookup","args":{"x":1}}')]).chat(REQ)
    assert got.text is None and got.tool_calls[0].name == 'lookup'

@pytest.mark.parametrize('name', ['run_command', 'search_web'])
def test_own_tool(make, name):
    factory, killed = make
    with pytest.raises(RunnerError, match='agy tried to use its own tool') as exc:
        factory([{'event':'step_update', 'step_update':{'step_type':'tool', 'tool_name':name, 'state':'ACTIVE', 'tool_info':{'parameters':{'CommandLine':'git status'}}}}, result()]).chat(REQ)
    assert str(exc.value) == OWN_TOOL.format(name=name)
    assert killed == [123]

def test_denied(make):
    factory, _ = make
    with pytest.raises(RunnerError, match='command'):
        factory([result(denied_actions=[{'action':'command'}])]).chat(REQ)

def test_no_result(make):
    factory, _ = make
    with pytest.raises(RunnerError, match='agy ended without an answer'):
        factory([{'event':'step_update', 'step_update':{'step_type':'agent_response'}}]).chat(REQ)

def test_failure_status(make):
    factory, _ = make
    with pytest.raises(RunnerError, match='agy did not succeed'):
        factory([result(status='ERROR')]).chat(REQ)

def test_missing_path(make):
    factory, _ = make
    with pytest.raises(RunnerError, match=NO_AGY): factory(path=None).chat(REQ)

def test_too_long(make, monkeypatch):
    factory, _ = make
    monkeypatch.setattr('app.assistant.agy_chat.render_prompt', lambda req, *_: '"' * 20000)
    with pytest.raises(RunnerError) as exc: factory().chat(REQ)
    assert exc.value.reason == 'too_long'

def test_timeout(make, monkeypatch):
    factory, killed = make
    event = threading.Event()
    class Blocking(FakeProcess):
        def __init__(self): self.stdout = self.lines()
        def lines(self):
            event.wait(2)
            yield '{}'
    monkeypatch.setattr('app.assistant.agy_chat.KILL_GRACE_S', 0)
    monkeypatch.setattr('app.core.proc.kill_tree', lambda p: (killed.append(p.pid), event.set()))
    runner = factory(timeout=0.05)
    runner._popen = lambda *a, **kw: Blocking()
    with pytest.raises(RunnerError) as exc: runner.chat(REQ)
    assert exc.value.reason == 'timeout' and killed

def test_prompt_hidden(make, monkeypatch):
    factory, _ = make
    monkeypatch.setattr('app.assistant.agy_chat.render_prompt', lambda req, *_: 'secret prompt')
    def popen(*args, **kwargs):
        kwargs['stderr'].write(b'secret prompt')
        return FakeProcess([])
    runner = factory()
    runner._popen = popen
    with pytest.raises(RunnerError) as exc: runner.chat(REQ)
    assert '<prompt>' in str(exc.value) and 'secret prompt' not in str(exc.value)


def test_an_empty_response_falls_back_to_the_structured_output(make):
    # Field check 2026-11-03: a step ended 'agy sent no usable answer' though agy had answered.
    factory, _ = make
    got = factory([result('', structured_output={'kind': 'answer', 'text': 'From the schema'})]).chat(REQ)
    assert got.text == 'From the schema'


def test_an_unusable_reply_is_logged_for_diagnosis(make, caplog):
    factory, _ = make
    with pytest.raises(RunnerError, match='agy sent no usable answer'):
        factory([result('{"kind":"answer","text":""}', structured_output={'kind': 'answer'})]).chat(REQ)
    assert 'agy reply not usable' in caplog.text and '"kind":"answer","text":""' in caplog.text


def test_older_turns_are_dropped_until_the_command_line_fits(monkeypatch):
    # Field check 2026-11-03: a prompt under MAX_PROMPT_CHARS whose quotes Windows escapes went over
    # MAX_COMMAND_UNITS, and the turn failed as too long instead of dropping older turns.
    from app.translation.agy_runner import MAX_COMMAND_UNITS, _command_units
    seen = []
    def popen(argv, **kw):
        seen.append(argv)
        return FakeProcess([result()])
    messages = []
    for i in range(14):
        messages += [{'role': 'user', 'content': f'turn {i} ' + '"' * 2000}, {'role': 'assistant', 'content': 'ok'}]
    messages.append({'role': 'user', 'content': 'the last question'})
    runner = AgyChatRunner(RunnerConfig(name='agy', type='agy', model=MODEL), 'C:/agy/agy.exe', popen=popen)
    assert runner.chat(ChatRequest('system', messages, [])).text == 'Hi'
    prompt = seen[0][2]
    assert _command_units(seen[0]) <= MAX_COMMAND_UNITS
    assert 'the last question' in prompt and 'turn 0 ' not in prompt
