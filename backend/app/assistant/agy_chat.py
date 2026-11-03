"""Run assistant conversations through agy without granting its own tools."""
import json
import math
import logging
import subprocess
import tempfile
import threading
import time

from app.assistant.agy_protocol import REPLY_SCHEMA, TOO_LONG_CHAT, parse_agy_reply, render_prompt
from app.core import proc
from app.core.agy import AGY_NO_TOOLS, NO_AGY
from app.core.config import RunnerConfig
from app.translation.agy_runner import KILL_GRACE_S, MAX_COMMAND_UNITS, MAX_PROMPT_CHARS, REAP_WAIT_S, _command_units, _error
from app.translation.chat import ChatRequest, ChatResult
from app.translation.runners import RunnerError

logger = logging.getLogger(__name__)

OWN_TOOL = 'agy tried to use its own tool ({name}), so the call was stopped.'


class AgyChatRunner:
    def __init__(self, config: RunnerConfig, agy_path: str | None, clock=time.monotonic, popen=subprocess.Popen):
        self._config, self._agy_path, self._clock, self._popen = config, agy_path, clock, popen
        self.name, self.model, self._api_key = config.name, config.model, None

    def command(self, prompt: str) -> list[str]:
        return [self._agy_path, '-p', prompt, '--model', self.model, '--output-format', 'stream-json',
                '--print-timeout', f'{math.ceil(self._config.timeout_s)}s', '--settings', AGY_NO_TOOLS,
                '--json-schema', REPLY_SCHEMA]

    def _fitting_command(self, req: ChatRequest) -> list[str]:
        """The command with as much of the chat as the Windows command line holds. Quotes in the prompt are escaped
        on the command line, so a prompt under MAX_PROMPT_CHARS can still be too long; older turns go first, and
        render_prompt raises TOO_LONG_CHAT when the latest turn alone does not fit."""
        budget = MAX_PROMPT_CHARS
        while True:
            prompt = render_prompt(req, budget)
            if len(prompt) > budget:
                raise RunnerError(TOO_LONG_CHAT, reason='too_long')
            argv = self.command(prompt)
            over = _command_units(argv) - MAX_COMMAND_UNITS
            if over <= 0:
                return argv
            budget = len(prompt) - over

    def chat(self, req: ChatRequest, on_retry=None, on_text=None) -> ChatResult:
        # on_text is unused: agy answers with one JSON object at the end, so there is nothing to stream.
        if self._agy_path is None:
            render_prompt(req)  # a chat too long for agy says so before the missing path does
            raise RunnerError(NO_AGY)
        argv = self._fitting_command(req)
        prompt = argv[2]  # command() puts it right after -p
        started = self._clock()
        timed_out = threading.Event()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, tempfile.TemporaryFile() as stderr:
            try:
                p = self._popen(argv, cwd=tmp, stdout=subprocess.PIPE, stderr=stderr,
                                text=True, encoding='utf-8', errors='replace', **proc.NEW_GROUP)
            except OSError as exc:
                raise RunnerError(f'could not start agy: {exc}') from exc
            def kill():
                try:
                    proc.kill_tree(p)
                except Exception:
                    logger.exception('could not stop agy (pid %s)', p.pid)

            def timeout():
                timed_out.set()
                kill()
            timer = threading.Timer(self._config.timeout_s + KILL_GRACE_S, timeout)
            with proc.tracked(p):
                timer.start()
                try:
                    result = None
                    for line in p.stdout:
                        try:
                            event = json.loads(line)
                        except (ValueError, TypeError):
                            continue
                        if not isinstance(event, dict):
                            continue
                        step = event.get('step_update')
                        if event.get('event') == 'step_update' and isinstance(step, dict) and step.get('step_type') == 'tool':
                            info = step.get('tool_info')
                            name = step.get('tool_name') or (info.get('name') if isinstance(info, dict) else None) or 'tool'
                            if name != 'finish':
                                raise RunnerError(OWN_TOOL.format(name=name))
                        if event.get('event') == 'result' and isinstance(event.get('result'), dict):
                            result = event['result']
                            break
                    try:
                        p.wait(timeout=REAP_WAIT_S)
                    except subprocess.TimeoutExpired:
                        raise RunnerError(
                            f'agy timed out after {math.ceil(self._config.timeout_s)} seconds', reason='timeout'
                        ) from None
                except BaseException:
                    kill()
                    raise
                finally:
                    timer.cancel()
            if timed_out.is_set():
                raise RunnerError(f'agy timed out after {math.ceil(self._config.timeout_s)} seconds', reason='timeout')
            if result is None:
                stderr.seek(0)
                raise _error('agy ended without an answer', stderr.read().decode('utf-8', errors='replace'), prompt)
            denied = result.get('denied_actions')
            if denied:
                first = denied[0]
                raise RunnerError(OWN_TOOL.format(name=first.get('action') if isinstance(first, dict) else first))
            if result.get('status') != 'SUCCESS':
                raise _error('agy did not succeed', f"status {result.get('status')!r}", prompt)
            text, call = _reply(result)
            usage = result.get('usage')
            usage = usage if isinstance(usage, dict) else {}
            return ChatResult(text, (call,) if call else (), usage.get('input_tokens'), usage.get('output_tokens'),
                              None, round((self._clock() - started) * 1000), self.model)


def _reply(result: dict):
    """The reply from the response text, else from the structured output; an unusable one is logged in full."""
    try:
        return parse_agy_reply(result.get('response') or '')
    except RunnerError:
        structured = result.get('structured_output')
        if isinstance(structured, dict):
            try:
                return parse_agy_reply(json.dumps(structured))
            except RunnerError:
                pass
        logger.warning('agy reply not usable: response %r, structured_output %r',
                       str(result.get('response'))[:2000], json.dumps(structured)[:2000])
        raise
