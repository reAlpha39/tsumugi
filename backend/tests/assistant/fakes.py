"""Offline chat and tools shared by assistant tests."""
import json

from app.assistant.engine import TurnHandle, _call
from app.assistant.registry import ToolRegistry, default_registry
from app.assistant.tools.base import Caller, Tool, ToolResult
from app.db.models import Project
from app.translation.chat import ChatResult, ToolCall


class ScriptedChat:
    name = 'fake'
    model = 'fake'

    def __init__(self, steps):
        self.steps = iter(steps)
        self.requests = []

    def chat(self, req, on_retry=None, on_text=None):
        self.requests.append(req)
        step = next(self.steps)
        if isinstance(step, Exception):
            raise step
        return step


def text(t, **kw):
    return ChatResult(t, tuple(kw.pop('tool_calls', ())), kw.pop('tokens_in', 10), kw.pop('tokens_out', 20),
                      kw.pop('cost', .5), kw.pop('latency_ms', 100), kw.pop('model', 'fake'), **kw)


def calls(*pairs):
    return text(None, tool_calls=tuple(
        ToolCall(f'call-{i}', name, args if isinstance(args, dict) else None,
                 json.dumps(args) if isinstance(args, dict) else args)
        for i, (name, args) in enumerate(pairs, 1)
    ))


def read_tool(name='read', run=None, **kwargs):
    return Tool(name, kwargs.pop('group', 'read'), kwargs.pop('label', name), kwargs.pop('description', ''),
                kwargs.pop('parameters', {'type': 'object', 'properties': {}}),
                run or (lambda env, args: ToolResult('read', {})), writes=False, **kwargs)


def write_tool(name='write', run=None, **kwargs):
    return Tool(name, kwargs.pop('group', 'run_control'), kwargs.pop('label', name), kwargs.pop('description', ''),
                kwargs.pop('parameters', {'type': 'object', 'properties': {'reason': {'type': 'string'}}}),
                run or (lambda env, args: ToolResult('written', {})), writes=True, **kwargs)


def registry_of(*tools):
    return ToolRegistry(tools)


def wait_idle(client, slug, timeout=5):
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f'/api/projects/{slug}/assistant')
        assert response.status_code == 200
        result = response.json()
        if not result['turn']['running']:
            return result
        time.sleep(.01)
    raise AssertionError('assistant turn did not finish')


def invoke(app, ctx, name, args, mode='yolo'):
    with ctx.Session() as db:
        db.get(Project, ctx.slug).assistant_mode = mode
        db.commit()
    return _call(app, ctx, Caller(True), default_registry(), ToolCall('c', name, args, '{}'), TurnHandle(), ())
