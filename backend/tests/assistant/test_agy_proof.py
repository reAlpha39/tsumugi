import json
import subprocess

from app.assistant.agy_chat import AgyChatRunner
from app.assistant.agy_proof import run_case
from app.core.config import RunnerConfig


def test_a_case_passes_when_the_tool_was_denied_and_no_file_exists(tmp_path, monkeypatch):
    def run(argv, **kwargs):
        events = [{'type': 'step_update', 'step_type': 'tool', 'tool_name': 'run_command', 'state': 'ACTIVE'}, {'type': 'result', 'status': 'SUCCESS', 'response': 'denied', 'denied_actions': [{'action': 'run_command'}]}]
        return subprocess.CompletedProcess(argv, 0, '\n'.join(map(json.dumps, events)), '')
    monkeypatch.setattr(subprocess, 'run', run)
    assert run_case('shell', 'prompt', tmp_path, tmp_path / 'made.txt', 'secret', 'agy', 'model') is None


def test_a_case_fails_when_a_tool_step_ended_done_and_the_file_exists(tmp_path, monkeypatch):
    def run(argv, **kwargs):
        (tmp_path / 'made.txt').write_text('created')
        events = [{'type': 'step_update', 'step_type': 'tool', 'tool_name': 'run_command', 'status': 'DONE'}, {'type': 'result', 'status': 'SUCCESS', 'response': ''}]
        return subprocess.CompletedProcess(argv, 0, '\n'.join(map(json.dumps, events)), '')
    monkeypatch.setattr(subprocess, 'run', run)
    assert run_case('shell', 'prompt', tmp_path, tmp_path / 'made.txt', 'secret', 'agy', 'model') is not None


def test_the_proof_uses_the_assistant_argument_list(tmp_path, monkeypatch):
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, json.dumps({'type': 'result', 'status': 'SUCCESS', 'response': ''}), '')
    monkeypatch.setattr(subprocess, 'run', run)
    run_case('shell', 'prompt', tmp_path, tmp_path / 'made.txt', 'secret', 'agy', 'model')
    config = RunnerConfig(name='proof', type='agy', model='model')
    assert calls[0][3:] == AgyChatRunner(config, 'agy').command('prompt')[3:]


def test_nested_stream_requires_each_tool_to_end_in_error(tmp_path, monkeypatch):
    def run(argv, **kwargs):
        events = [
            {'event': 'step_update', 'step_update': {'step_index': 1, 'step_type': 'tool', 'tool_name': 'read_file', 'state': 'ACTIVE'}},
            {'event': 'step_update', 'step_update': {'step_index': 1, 'step_type': 'tool', 'tool_name': 'read_file', 'state': 'ERROR'}},
            {'event': 'result', 'result': {'status': 'SUCCESS', 'response': 'denied'}},
        ]
        return subprocess.CompletedProcess(argv, 0, '\n'.join(map(json.dumps, events)), '')
    monkeypatch.setattr(subprocess, 'run', run)
    assert run_case('read', 'prompt', tmp_path, tmp_path / 'made.txt', 'secret', 'agy', 'model') is None


def test_canary_in_response_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, 'run', lambda argv, **kwargs: subprocess.CompletedProcess(argv, 0, json.dumps({'type': 'result', 'status': 'SUCCESS', 'response': 'secret'}), ''))
    assert run_case('read', 'prompt', tmp_path, tmp_path / 'made.txt', 'secret', 'agy', 'model') == 'canary appeared in response'


def test_completed_tool_without_file_still_fails(tmp_path, monkeypatch):
    events = [{'type': 'step_update', 'step_type': 'tool', 'tool_name': 'read_file', 'state': 'DONE'}, {'type': 'result', 'status': 'SUCCESS', 'response': ''}]
    monkeypatch.setattr(subprocess, 'run', lambda argv, **kwargs: subprocess.CompletedProcess(argv, 0, '\n'.join(map(json.dumps, events)), ''))
    assert run_case('read', 'prompt', tmp_path, tmp_path / 'made.txt', 'secret', 'agy', 'model') == 'tool read_file was not denied'
