import contextlib
import logging
import threading

from app.assistant import cards, events, policy, store
from app.assistant.agy_chat import AgyChatRunner
from app.assistant.prompt import SYSTEM_PROMPT, to_wire, trim_history
from app.assistant.registry import default_registry
from app.assistant.scrub import scrub, scrubbed_traceback, tool_error_text
from app.assistant.tools.base import ToolEnv, ToolError, line_snapshot, trim_result
from app.core import proc
from app.core.agy import resolve_agy
from app.core.secrets import get_key
from app.db.models import Line, Project
from app.translation.chat import ChatRequest, ToolCall
from app.translation.runners import ApiRunner, RunnerError, redact


logger = logging.getLogger(__name__)
RECORD_FAILED = 'The action ran, but could not be recorded ({kind}). Check its result before trying again.'


class AssistantRunnerError(Exception):
    pass


class TurnHandle:
    def __init__(self):
        self.stop = threading.Event()
        self.lock = threading.Lock()
        # The answer text streamed so far, scrubbed; None between answers. Guarded by `lock`.
        self.partial = None


class TurnRegistry:
    def __init__(self):
        self._lock = threading.RLock()
        self._turns = {}
        self._stopped = set()

    def start(self, slug):
        with self._lock:
            if slug in self._turns:
                return None
            handle = TurnHandle()
            self._turns[slug] = handle
            return handle

    def finish(self, slug, handle):
        with self._lock:
            self._stopped.discard((slug, handle))
            if self._turns.get(slug) is handle:
                del self._turns[slug]

    def stop(self, slug):
        with self._lock:
            handle = self._turns.get(slug)
            if handle is None:
                return None
            with handle.lock:
                handle.stop.set()
                del self._turns[slug]
                self._stopped.add((slug, handle))
            return handle

    def winding_down(self, slug):
        with self._lock:
            return any(s == slug for s, _ in self._stopped)

    def running(self, slug):
        with self._lock:
            return slug in self._turns

    def partial(self, slug):
        with self._lock:
            handle = self._turns.get(slug)
            return handle.partial if handle else None

    def busy(self):
        """Whether a turn runs or is still stopping, in any project."""
        with self._lock:
            return bool(self._turns or self._stopped)

    def running_any(self):
        with self._lock:
            return bool(self._turns)

    @contextlib.contextmanager
    def locked(self):
        """Hold the registry still while a route checks and starts a turn."""
        with self._lock:
            yield


def resolve_chat_runner(settings):
    name = settings.assistant.runner
    if not name:
        raise AssistantRunnerError('No assistant runner is set.')
    config = next((r for r in settings.runners if r.name == name), None)
    if config is None:
        raise AssistantRunnerError('Assistant runner not found.')
    if config.type == 'codex':
        raise AssistantRunnerError('A Codex runner cannot be used for the assistant.')
    if config.type == 'agy':
        return AgyChatRunner(config, resolve_agy(settings.agy_path))
    if config.batch:
        raise AssistantRunnerError('A batch runner cannot be used for the assistant.')
    return ApiRunner(config, get_key(config.name, config.base_url))


def turn_owner(slug, handle):
    return ('assistant', slug, id(handle))


def advance(app, ctx, caller, handle, *, registry=None, answer=None):
    with proc.owned_by(turn_owner(ctx.slug, handle), handle.stop):
        _advance(app, ctx, caller, handle, registry=registry, answer=answer)


def _advance(app, ctx, caller, handle, *, registry=None, answer=None):
    registry = registry if registry is not None else default_registry()
    settings = app.state.settings
    count = 0
    runner = None
    secrets = (settings.access_token, None)
    try:
        runner_error = None
        try:
            runner = resolve_chat_runner(settings)
        except (AssistantRunnerError, RunnerError) as exc:
            runner_error = exc
        secrets = (settings.access_token, getattr(runner, '_api_key', None))
        handle._assistant_key = secrets[1]
        pending_calls = []
        if answer:
            if handle.stop.is_set():
                return
            with ctx.Session() as db:
                card = store.pending_card(db)
                if not card or card.id != answer[0]:
                    return
                db.expunge(card)
            cards.answer_card(app, ctx, caller, handle, card, answer[1], registry)
            if handle.stop.is_set():
                return
            with ctx.Session() as db:
                rows = store.history(db)
                user_index = next((i for i in range(len(rows) - 1, -1, -1) if rows[i].role == 'user'), 0)
                turn = rows[user_index:]
                count = sum(1 for r in turn if r.role == 'tool')
                step = next(r for r in reversed(turn) if r.role == 'assistant' and r.tool_calls)
                answered = {r.tool_call_id for r in turn if r.role == 'tool' and r.id > step.id}
                pending_calls = [ToolCall(c['id'], c['name'], c.get('args'), c.get('raw')) for c in step.tool_calls if c['id'] not in answered]
        while not handle.stop.is_set():
            if answer and not pending_calls and count >= settings.assistant.max_tool_calls:
                _limit_note(ctx, handle, settings.assistant.max_tool_calls)
                return
            answer = None
            if pending_calls:
                calls_to_run = pending_calls
                pending_calls = []
            else:
                if runner_error is not None:
                    raise runner_error
                with ctx.Session() as db:
                    messages = trim_history(to_wire(store.history(db)))
                response = runner.chat(ChatRequest(SYSTEM_PROMPT, messages, registry.wire(settings)),
                                       on_text=lambda so_far: _show_partial(handle, scrub(so_far, secrets)))
                with handle.lock, ctx.Session() as db:
                    # Cleared before the row commits: a read sees the partial or the row, never both.
                    handle.partial = None
                    if handle.stop.is_set():
                        return
                    calls = [{'id': c.id, 'name': c.name, 'args': c.arguments, 'raw': c.raw} for c in response.tool_calls]
                    store.add_message(db, 'assistant', text=scrub(response.text, secrets), tool_calls=scrub(calls, secrets) or None,
                                      tokens_in=response.tokens_in, tokens_out=response.tokens_out,
                                      cost=response.cost, model=scrub(response.model, secrets))
                    db.commit()
                if not response.tool_calls:
                    return
                calls_to_run = response.tool_calls
            limited = False
            for call in calls_to_run:
                if count >= settings.assistant.max_tool_calls:
                    limited = True
                    result, summary, ok = {'error': 'Not run: tool-call limit reached.'}, 'Not run: tool-call limit reached.', False
                else:
                    count += 1
                    result, summary, ok = _call(app, ctx, caller, registry, call, handle, secrets)
                if ok == 'card':
                    return
                if ok is not None:
                    with handle.lock, ctx.Session() as db:
                        if handle.stop.is_set():
                            return
                        store.add_message(db, 'tool', tool_call_id=scrub(call.id, secrets), tool_name=scrub(call.name, secrets),
                                          result=result, summary=summary, ok=ok)
                        db.commit()
            if limited or count >= settings.assistant.max_tool_calls or handle.stop.is_set():
                if count >= settings.assistant.max_tool_calls:
                    _limit_note(ctx, handle, settings.assistant.max_tool_calls)
                return
    except (AssistantRunnerError, RunnerError) as exc:
        _error_row(ctx, handle, redact(scrub(str(exc), secrets), secrets[1]))
    except Exception as exc:
        # Not a runner error: a crash must show as one, or the next read would call it "server restarted".
        logger.error('assistant turn failed: %s', scrubbed_traceback(exc, secrets))
        _error_row(ctx, handle, f'The assistant turn failed ({type(exc).__name__}). Check the result of any action before asking again.')


def _show_partial(handle, text):
    with handle.lock:
        if not handle.stop.is_set():
            handle.partial = text


def _error_row(ctx, handle, message):
    with handle.lock, ctx.Session() as db:
        handle.partial = None  # a failed answer leaves only its error
        if not handle.stop.is_set():
            store.add_message(db, 'assistant', kind='error', text=message)
            db.commit()


def _limit_note(ctx, handle, limit):
    with handle.lock, ctx.Session() as db:
        if handle.stop.is_set():
            return
        store.add_message(db, 'assistant', kind='limit', text=f'Reached the limit of {limit} tool calls for one message. Say continue to go on.')
        db.commit()


def _call(app, ctx, caller, registry, call, handle, secrets):
    try:
        tool = registry.get(call.name)
        if tool is None or tool not in registry.offered(app.state.settings):
            raise ToolError('Unknown or disabled tool.')
        if call.arguments is None:
            raise ToolError('Invalid tool arguments.')
        policy.authorize(tool, caller, app.state.settings)
        policy.check_args(tool, call.arguments)
        with ctx.Session() as db:
            mode = store.effective_mode(db.get(Project, ctx.slug), app.state.settings)
            line = db.get(Line, call.arguments['line_id']) if tool.protects_person_lines and 'line_id' in call.arguments else None
            decision = policy.decide(tool, call.arguments, mode, db)
            snapshot = line_snapshot(line) if line else None
        if decision.action == 'ask':
            with handle.lock, ctx.Session() as db:
                if handle.stop.is_set():
                    return None, None, None
                card = cards.build_card(db, tool, call, call.arguments, call.arguments['reason'], decision)
                store.add_message(db, 'card', card=scrub(card, secrets))
                db.commit()
            return None, None, 'card'
        if handle.stop.is_set():
            raise ToolError('Not run: turn stopped.')
        value = tool.run(ToolEnv(app, ctx, caller, approval_snapshot=snapshot), call.arguments)
    except Exception as exc:
        message = tool_error_text(exc, secrets)
        return trim_result({'error': message}), message, False
    # From here the action has run: a failure to record it must not read as "Tool failed", or the model may retry it.
    try:
        result = trim_result(scrub(value.data, secrets), tool.result_limit)
        summary = scrub(value.summary, secrets)
        # Tool result and trace must be committed atomically. After a Stop the tool has still run, so its trace
        # is kept; its result row is marked late (prompt.to_wire pairs it with its call) and skipped if the chat was cleared.
        with handle.lock, ctx.Session() as db:
            late = handle.stop.is_set()
            if not late or store.has_call(db, call.id):
                store.add_message(db, 'tool', kind='late' if late else 'text', tool_call_id=scrub(call.id, secrets),
                                  tool_name=scrub(call.name, secrets), result=result, summary=summary, ok=True)
            if tool.writes:
                events.record_action(db, tool, scrub(call.arguments, secrets), scrub(call.arguments['reason'], secrets), value, 'yolo')
            db.commit()
        return result, summary, None
    except Exception as exc:
        logger.error('assistant could not record an action: %s', scrubbed_traceback(exc, secrets))
        message = scrub(RECORD_FAILED.format(kind=type(exc).__name__), secrets)
        return trim_result({'error': message}), message, False


def start_turn(app, ctx, caller, handle, *, answer=None):
    def worker():
        try:
            advance(app, ctx, caller, handle, answer=answer)
        finally:
            app.state.assistant_turns.finish(ctx.slug, handle)
    threading.Thread(target=worker, daemon=True).start()
