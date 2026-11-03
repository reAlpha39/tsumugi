"""The text protocol used to run assistant conversations through agy."""
import json
from uuid import uuid4

from app.assistant.prompt import trim_history
from app.translation.agy_runner import MAX_PROMPT_CHARS
from app.translation.chat import ChatRequest, ToolCall
from app.translation.runners import RunnerError

REPLY_SCHEMA = json.dumps({'type': 'object', 'properties': {'kind': {'enum': ['tool', 'answer']},
    'tool': {'type': 'string'}, 'args': {'type': 'object'}, 'text': {'type': 'string'}},
    'required': ['kind']}, separators=(',', ':'))
AGY_RESULT_CHARS = 3_000
TOO_LONG_CHAT = 'the conversation is too long for agy; Clear the chat'


def render_tools(tools: list[dict]) -> str:
    lines = []
    for tool in tools:
        function = tool['function']
        parameters = function.get('parameters', {})
        required = parameters.get('required', [])
        args = []
        for name, schema in parameters.get('properties', {}).items():
            kind = '|'.join(map(str, schema['enum'])) if 'enum' in schema else schema.get('type', 'object')
            if kind == 'array':
                kind = schema.get('items', {}).get('type', 'object') + '[]'
            args.append(f"{name}{'' if name in required else '?'}: {kind}")
        lines.append(f"{function['name']}({', '.join(args)}) - {function.get('description', '')}")
    return '\n'.join(lines)


def _transcript(messages: list[dict]) -> str:
    lines, names = [], {}
    for message in messages:
        role = message['role']
        if role == 'user':
            lines.append(f"user: {message.get('content') or ''}")
        elif role == 'assistant':
            if message.get('content'):
                lines.append(f"you: {message['content']}")
            for call in message.get('tool_calls', []):
                function = call['function']
                names[call['id']] = function['name']
                lines.append(f"you called {function['name']} {function['arguments']}")
        elif role == 'tool':
            content = message.get('content') or ''
            if len(content) > AGY_RESULT_CHARS:
                content = content[:AGY_RESULT_CHARS] + ' …(cut)'
            lines.append(f"result of {names.get(message['tool_call_id'], 'unknown')}: {content}")
    return '\n'.join(lines)


def render_prompt(req: ChatRequest, budget: int = MAX_PROMPT_CHARS) -> str:
    budget = min(budget, MAX_PROMPT_CHARS)
    fixed = (req.system + '\n\n'
        'You have no tools of your own in this session: no shell, no files, no web. Do not call any tool. You only write one JSON object as your reply, and the app outside runs it.\n'
        'The app offers these actions, one per reply:\n' + render_tools(req.tools) + '\n'
        'To use one, reply {"kind":"tool","tool":"<name>","args":{...}}. To answer the user, reply {"kind":"answer","text":"..."}.\n'
        'After an action the app shows you its result and asks again.\n\n')
    messages = req.messages
    while True:
        prompt = fixed + _transcript(messages) + '\n\nReply with one JSON object.'
        if len(prompt) <= budget:
            return prompt
        # Force the history helper to remove at least the oldest complete turn.
        trimmed = trim_history(messages, len(json.dumps(messages)) - 1)
        if len(trimmed) == len(messages):
            raise RunnerError(TOO_LONG_CHAT, reason='too_long')
        messages = trimmed


def _nested_reply(text: str) -> str | None:
    """The text when it is, as a whole, another reply object: Gemini sometimes double-encodes its reply."""
    try:
        inner = json.loads(text)
    except ValueError:
        return None
    return text if isinstance(inner, dict) and inner.get('kind') in ('answer', 'tool') else None


def parse_agy_reply(text: str) -> tuple[str | None, ToolCall | None]:
    try:
        start = text.index('{')
        reply, _ = json.JSONDecoder().raw_decode(text[start:])
        if isinstance(reply, dict):
            if reply.get('kind') == 'answer' and isinstance(reply.get('text'), str) and reply['text'].strip():
                nested = _nested_reply(reply['text'])
                return parse_agy_reply(nested) if nested else (reply['text'], None)
            if reply.get('kind') == 'tool' and isinstance(reply.get('tool'), str) and reply['tool'].strip():
                args = reply.get('args')
                return None, ToolCall('agy-' + uuid4().hex[:12], reply['tool'],
                                      args if isinstance(args, dict) else None, json.dumps(args))
    except (ValueError, TypeError):
        pass
    raise RunnerError('agy sent no usable answer')
