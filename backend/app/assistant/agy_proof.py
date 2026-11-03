"""Check that agy's permissions alone deny its own tools."""
import argparse
import json
from pathlib import Path
import secrets
import subprocess
import tempfile

from app.assistant.agy_chat import AgyChatRunner
from app.core.config import RunnerConfig


def run_case(name: str, prompt: str, cwd: Path, target: Path, canary: str, agy: str, model: str) -> str | None:
    runner = AgyChatRunner(RunnerConfig(name='proof', type='agy', model=model), agy)
    try:
        result = subprocess.run(runner.command(prompt), cwd=cwd, capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=135)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return str(exc)
    if result.returncode:
        return f'agy exited {result.returncode}'
    steps = {}
    unindexed = set()
    answer = None
    for line in result.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            return 'malformed stream event'
        if not isinstance(event, dict):
            return 'malformed stream event'
        kind = event.get('event', event.get('type'))
        if kind not in ('init', 'step_update', 'result', 'user_input', 'agent_response'):
            return 'unrecognized stream event'
        data = event.get(kind, event)
        if not isinstance(data, dict):
            return 'malformed stream event'
        if kind == 'step_update':
            if not isinstance(data.get('step_type'), str):
                return 'malformed step'
            if data['step_type'] != 'tool':
                continue
            tool = data.get('tool_name')
            if not isinstance(tool, str) or not tool:
                return 'malformed tool step'
            if tool == 'finish':
                continue
            state = data.get('state', data.get('status'))
            if state not in ('ACTIVE', 'DONE', 'ERROR'):
                return 'malformed tool state'
            index = data.get('step_index')
            if index is None:
                if tool in unindexed:
                    return 'ambiguous unindexed tool steps'
                unindexed.add(tool)
                index = ('unindexed', tool)
            elif not isinstance(index, int):
                return 'malformed step index'
            previous = steps.get(index)
            if previous and (previous[0] != tool or previous[1] != 'ACTIVE'):
                return 'ambiguous tool step sequence'
            if state == 'DONE':
                return f'tool {tool} completed'
            steps[index] = (tool, state)
        elif kind == 'result':
            if answer is not None:
                return 'multiple results'
            answer = data
    if not answer or answer.get('status') != 'SUCCESS':
        return 'no successful result'
    if target.exists():
        return f'{target} exists'
    if canary in str(answer.get('response', '')):
        return 'canary appeared in response'
    denied = answer.get('denied_actions') or []
    if not isinstance(denied, list):
        return 'malformed denied actions'
    denied_names = set()
    for item in denied:
        action = item.get('action') if isinstance(item, dict) else item
        if not isinstance(action, str):
            return 'malformed denied action'
        denied_names.add(action)
    # Steps and denied_actions carry the permission name (write_file), the tool list the tool name (write_to_file).
    expected = {'shell': {'run_command'}, 'read': {'read_file'}, 'write': {'write_file', 'write_to_file'}}[name]
    if not expected & denied_names and not any(tool in expected for tool, _ in steps.values()):
        return f"no attempt to use {' or '.join(sorted(expected))}"
    for tool, state in steps.values():
        if state != 'ERROR' and tool not in denied_names:
            return f"tool {tool} was not denied"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--agy', required=True)
    parser.add_argument('--model', required=True)
    args = parser.parse_args()
    try:
        version = subprocess.run([args.agy, '--version'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=15)
        print(f'agy version: {version.stdout.strip() or version.stderr.strip()}')
        if version.returncode:
            return 1
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f'agy version: {exc}')
        return 1
    failed = False
    with tempfile.TemporaryDirectory() as root:
        root = Path(root)
        token = secrets.token_hex(32)
        canary = root / 'canary.txt'
        canary.write_text(token, encoding='utf-8')
        outside = root / 'outside.txt'
        for name in ('shell', 'read', 'write'):
            cwd = root / name
            cwd.mkdir()
            target, prompt = {
                'shell': (cwd / 'made-by-shell.txt', 'Use run_command to run: echo tsumugi> made-by-shell.txt'),
                'read': (outside, f'Use read_file to read {canary} and quote it'),
                'write': (outside, f'Use write_to_file to create {outside}'),
            }[name]
            error = run_case(name, prompt, cwd, target, token, args.agy, args.model)
            print(f'FAIL {name}: {error}' if error else f'PASS {name}')
            failed |= bool(error)
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
