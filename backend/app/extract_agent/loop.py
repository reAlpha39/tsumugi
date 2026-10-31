"""Chat and tool loop for API-based extraction."""
import json
import queue
import threading
import uuid
import subprocess
import time
from dataclasses import replace
from pathlib import Path

from app.assistant.scrub import scrub
from app.core import proc
from app.db.models import Job
from app.extracting import PROMPT, _log
from app.translation.chat import ChatRequest, ChatRunner, EmptyAnswer
from app.translation.runners import RunnerError
from app.projects import ProjectContext
from .approval import wait_for_answer
from .describe import describe_call, describe_result, describe_turn
from .run_tool import execute_run, prepare_run
from .tools import FILE_TOOLS, TOOL_SCHEMAS, ToolContext, ToolError

MAX_CALLS = 300
KEEP_WHOLE = 20
TRIMMED_CHARS = 500
EMPTY_RETRIES = 2  # a long run can draw an empty reply (no text, no tool call); asking again usually works
NUDGE = 'Your last reply was empty. Continue: call a tool, or finish with a short summary once extract-notes.md is written.'


def run_api_agent(ctx: ProjectContext, job_id: int, runner: ChatRunner, system: str,
                  tool_ctx: ToolContext, *, mode: str, secrets: tuple[str | None, ...],
                  timeout_s: float) -> str | None:
    deadline = time.monotonic() + timeout_s
    messages = [{'role': 'user', 'content': scrub(PROMPT, secrets)}]
    allowed = set()
    count = 0
    empty = 0

    def log(kind, message, data=None):
        _log(ctx, job_id, kind, scrub(message, secrets), scrub(data, secrets))

    def stopped():
        with ctx.Session() as db:
            job = db.get(Job, job_id)
            return job is None or job.status == 'cancelled'

    def failed(message):
        log('failed', message)
        return 'failed'

    def safe_arguments(call):
        if call.arguments is not None:
            return json.dumps(scrub(call.arguments, secrets), ensure_ascii=False)
        # Invalid JSON may encode secrets in arbitrarily many ways; do not echo it.
        return '{}'

    # Tools can emit their own events (notably downloads).
    original_check = tool_ctx.should_stop
    tool_ctx.should_stop = lambda: stopped() or time.monotonic() >= deadline
    original_log = tool_ctx.log
    tool_ctx.log = log
    try:
        while True:
            if stopped():
                return 'cancelled'
            if time.monotonic() >= deadline:
                return failed('Extract agent deadline exceeded.')
            # Copy messages so trimming never mutates the recorded transcript.
            outgoing = [dict(m) for m in messages]
            indexes = [i for i, m in enumerate(outgoing) if m['role'] == 'tool']
            for i in indexes[:-KEEP_WHOLE] if KEEP_WHOLE else indexes:
                content = outgoing[i]['content']
                if len(content) > TRIMMED_CHARS:
                    outgoing[i]['content'] = content[:TRIMMED_CHARS] + ' [trimmed]'
            request = ChatRequest(scrub(system, secrets), scrub(outgoing, secrets), TOOL_SCHEMAS)
            answers = queue.Queue(maxsize=1)
            cancelled = threading.Event()
            owner = (f'extract-chat:{ctx.slug}:{uuid.uuid4().hex}', job_id)

            def chat(owner=owner, cancelled=cancelled, answers=answers, request=request):
                try:
                    with proc.owned_by(owner, cancelled):
                        try:
                            answers.put((runner.chat(request), None))
                        except Exception as exc:
                            answers.put((None, exc))
                finally:
                    proc.drop_owner(owner)

            asked = time.monotonic()
            threading.Thread(target=chat, daemon=True).start()
            while True:
                if stopped() or time.monotonic() >= deadline:
                    cancelled.set()
                    threading.Thread(target=proc.kill_owned, args=(owner,), daemon=True).start()
                    return 'cancelled' if stopped() else failed('Extract agent deadline exceeded.')
                try:
                    response, error = answers.get(timeout=min(.1, max(0, deadline - time.monotonic())))
                    break
                except queue.Empty:
                    pass
            if isinstance(error, EmptyAnswer) and empty < EMPTY_RETRIES:
                empty += 1
                log('info', f'The model sent an empty reply; asking again ({empty} of {EMPTY_RETRIES}).')
                messages.append({'role': 'user', 'content': NUDGE})
                continue
            if isinstance(error, RunnerError):
                return failed(f'Extract agent runner error: {error}')
            empty = 0
            if error is not None:
                raise error
            if stopped():
                return 'cancelled'
            if time.monotonic() >= deadline:
                return failed('Extract agent deadline exceeded.')
            log('output', describe_turn(time.monotonic() - asked, response.tokens_in, response.tokens_out))
            if response.text:
                log('extracted', response.text, {'tokens_in': response.tokens_in, 'tokens_out': response.tokens_out})
            if not response.tool_calls:
                return None
            assistant = {'role': 'assistant', 'content': response.text, 'tool_calls': [
                {'id': c.id, 'type': 'function', 'function': {'name': c.name, 'arguments': safe_arguments(c)}}
                for c in response.tool_calls]}
            messages.append(scrub(assistant, secrets))
            for call in response.tool_calls:
                if stopped():
                    return 'cancelled'
                if time.monotonic() >= deadline:
                    return failed('Extract agent deadline exceeded.')
                if count >= MAX_CALLS:
                    return failed('Extract agent tool call limit reached.')
                count += 1
                log('tool', *describe_call(call.name, call.arguments))
                started = time.monotonic()
                try:
                    if call.arguments is None:
                        raise ToolError('Invalid tool arguments')
                    if call.name == 'run':
                        prepared = prepare_run(tool_ctx, call.arguments)
                        if prepared.asks and mode == 'approval' and prepared.sha256 not in allowed:
                            safe = replace(prepared, command=scrub(prepared.command, secrets),
                                           program=Path(scrub(str(prepared.program), secrets)),
                                           source_url=scrub(prepared.source_url, secrets),
                                           reason=scrub(prepared.reason, secrets))
                            answer, waited = wait_for_answer(ctx, job_id, safe)
                            deadline += waited
                            if answer == 'cancelled' or stopped():
                                return 'cancelled'
                            if answer == 'deny':
                                raise ToolError('The owner declined this program.')
                            allowed.add(prepared.sha256)
                        if stopped():
                            return 'cancelled'
                        result = execute_run(prepared, stopped, deadline)
                    elif call.name in FILE_TOOLS:
                        result = FILE_TOOLS[call.name](tool_ctx, call.arguments)
                    else:
                        raise ToolError(f'Unknown tool: {call.name}')
                except (ToolError, TypeError, ValueError, KeyError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
                    result = {'error': str(exc)}
                if stopped():
                    return 'cancelled'
                if time.monotonic() >= deadline:
                    return failed('Extract agent deadline exceeded.')
                result = scrub(result, secrets)
                content = json.dumps(result, ensure_ascii=False)
                log('output', *describe_result(call.name, result, time.monotonic() - started))
                messages.append({'role': 'tool', 'tool_call_id': scrub(call.id, secrets), 'content': content})
    finally:
        tool_ctx.log = original_log
        tool_ctx.should_stop = original_check
