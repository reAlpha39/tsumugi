import threading

from fastapi import HTTPException

from app.assistant import events, policy, store
from app.assistant.prompt import SYSTEM_PROMPT, to_wire, trim_history
from app.assistant.registry import default_registry
from app.assistant.tools.base import ToolEnv, ToolError, trim_result
from app.core.secrets import get_key
from app.db.models import Project
from app.translation.chat import ChatRequest
from app.translation.runners import ApiRunner, RunnerError, redact


class AssistantRunnerError(Exception):
    pass


class TurnHandle:
    def __init__(self):
        self.stop = threading.Event()


class TurnRegistry:
    def __init__(self):
        self._lock = threading.Lock()
        self._turns = {}

    def start(self, slug):
        with self._lock:
            if slug in self._turns:
                return None
            handle = TurnHandle()
            self._turns[slug] = handle
            return handle

    def finish(self, slug, handle):
        with self._lock:
            if self._turns.get(slug) is handle:
                del self._turns[slug]

    def stop(self, slug):
        with self._lock:
            handle = self._turns.get(slug)
            if handle is None:
                return False
            handle.stop.set()
            return True

    def running(self, slug):
        with self._lock:
            return slug in self._turns


def resolve_chat_runner(settings):
    name = settings.assistant.runner
    if not name:
        raise AssistantRunnerError('No assistant runner is set.')
    config = next((r for r in settings.runners if r.name == name), None)
    if config is None:
        raise AssistantRunnerError('Assistant runner not found.')
    if config.type == 'agy':
        raise AssistantRunnerError('agy comes in A1c')
    if config.batch:
        raise AssistantRunnerError('A batch runner cannot be used for the assistant.')
    return ApiRunner(config, get_key(config.name, config.base_url))


def _scrub(value, secrets):
    if isinstance(value, str):
        for secret in secrets:
            if secret:
                value = value.replace(secret, '***')
        return value
    if isinstance(value, dict):
        return {_scrub(k, secrets): _scrub(v, secrets) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub(v, secrets) for v in value]
    return value


def advance(app, ctx, caller, handle, *, registry=None, answer=None):
    registry = registry if registry is not None else default_registry()
    settings = app.state.settings
    count = 0
    try:
        runner = resolve_chat_runner(settings)
        secrets = (settings.access_token, getattr(runner, '_api_key', None))
        while not handle.stop.is_set():
            with ctx.Session() as db:
                messages = trim_history(to_wire(store.history(db)))
            offered = registry.offered(settings)
            response = runner.chat(ChatRequest(SYSTEM_PROMPT, messages, registry.wire(settings)))
            if handle.stop.is_set():
                return
            with ctx.Session() as db:
                calls = [{'id': c.id, 'name': c.name, 'args': c.arguments, 'raw': c.raw} for c in response.tool_calls]
                store.add_message(db, 'assistant', text=_scrub(response.text, secrets), tool_calls=_scrub(calls, secrets) or None,
                                  tokens_in=response.tokens_in, tokens_out=response.tokens_out,
                                  cost=response.cost, model=_scrub(response.model, secrets))
                db.commit()
            if not response.tool_calls:
                return
            limited = False
            for call in response.tool_calls:
                if count >= settings.assistant.max_tool_calls:
                    limited = True
                    result, summary, ok = {'error': 'Not run: tool-call limit reached.'}, 'Not run: tool-call limit reached.', False
                else:
                    count += 1
                    result, summary, ok = _call(app, ctx, caller, registry, offered, call, handle, secrets)
                if ok is not None:
                    with ctx.Session() as db:
                        store.add_message(db, 'tool', tool_call_id=_scrub(call.id, secrets), tool_name=_scrub(call.name, secrets),
                                          result=result, summary=summary, ok=ok)
                        db.commit()
            if limited or count >= settings.assistant.max_tool_calls or handle.stop.is_set():
                if count >= settings.assistant.max_tool_calls:
                    with ctx.Session() as db:
                        store.add_message(db, 'assistant', kind='limit', text=f'Reached the limit of {settings.assistant.max_tool_calls} tool calls for one message. Say continue to go on.')
                        db.commit()
                return
    except (AssistantRunnerError, RunnerError) as exc:
        if not handle.stop.is_set():
            with ctx.Session() as db:
                key = getattr(locals().get('runner'), '_api_key', None)
                message = redact(_scrub(str(exc), (settings.access_token, key)), key)
                store.add_message(db, 'assistant', kind='error', text=message)
                db.commit()


def _call(app, ctx, caller, registry, offered, call, handle, secrets):
    try:
        tool = registry.get(call.name)
        if tool is None or tool not in offered:
            raise ToolError('Unknown or disabled tool.')
        if call.arguments is None:
            raise ToolError('Invalid tool arguments.')
        policy.authorize(tool, caller, app.state.settings)
        policy.check_args(tool, call.arguments)
        with ctx.Session() as db:
            mode = store.effective_mode(db.get(Project, ctx.slug), app.state.settings)
            decision = policy.decide(tool, call.arguments, mode, db)
        if decision.action == 'ask':
            raise ToolError('This action requires approval.')
        if handle.stop.is_set():
            raise ToolError('Not run: turn stopped.')
        value = tool.run(ToolEnv(app, ctx, caller), call.arguments)
        result = trim_result(_scrub(value.data, secrets))
        summary = _scrub(value.summary, secrets)
        # Tool result and trace must be committed atomically.
        with ctx.Session() as db:
            store.add_message(db, 'tool', tool_call_id=_scrub(call.id, secrets), tool_name=_scrub(call.name, secrets),
                              result=result, summary=summary, ok=True)
            if tool.writes:
                events.record_action(db, tool, _scrub(call.arguments, secrets), _scrub(call.arguments['reason'], secrets), value, 'yolo')
            db.commit()
        return result, summary, None
    except (ToolError, HTTPException) as exc:
        message = str(exc.detail) if isinstance(exc, HTTPException) else str(exc)
        message = _scrub(message, secrets)
        return trim_result({'error': message}), message, False


def start_turn(app, ctx, caller, handle, *, answer=None):
    def worker():
        try:
            advance(app, ctx, caller, handle, answer=answer)
        finally:
            app.state.assistant_turns.finish(ctx.slug, handle)
    threading.Thread(target=worker, daemon=True).start()
