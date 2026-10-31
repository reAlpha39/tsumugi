"""OpenAI-style chat requests and tool-call responses."""
import json
from dataclasses import dataclass
from typing import Callable, Iterable, Protocol

from app.core.config import RunnerConfig
from app.translation.runners import RetryHook, RunnerError, _valid_cost, reasoning_fields

class EmptyAnswer(RunnerError):
    """The reply held neither text nor a tool call; asking again usually gets one."""


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict | None
    raw: str

@dataclass(frozen=True)
class ChatRequest:
    system: str
    messages: list[dict]
    tools: list[dict]

@dataclass(frozen=True)
class ChatResult:
    text: str | None
    tool_calls: tuple[ToolCall, ...]
    tokens_in: int | None
    tokens_out: int | None
    cost: float | None
    latency_ms: int | None
    model: str

class ChatRunner(Protocol):
    name: str
    model: str
    def chat(self, req: ChatRequest, on_retry: RetryHook | None = None,
             on_text: Callable[[str], None] | None = None) -> ChatResult: ...

def chat_payload(config: RunnerConfig, req: ChatRequest) -> dict:
    body = {'model': config.model.removesuffix(':batch'),
            'messages': [{'role': 'system', 'content': req.system}, *req.messages],
            **reasoning_fields(config)}
    if req.tools:
        body['tools'] = req.tools
        body['tool_choice'] = 'auto'
    return body

def read_stream(lines: Iterable[str], on_text: Callable[[str], None]) -> dict:
    """Fold OpenAI-style stream chunks into one completion, in the shape parse_chat reads. on_text gets the text so far."""
    text, calls, usage = '', {}, {}
    for line in lines:
        if not line.startswith('data:'):
            continue
        payload = line[5:].strip()
        if payload == '[DONE]':
            break
        try:
            chunk = json.loads(payload)
        except ValueError:
            continue
        if not isinstance(chunk, dict):
            continue
        if chunk.get('error'):
            raise RunnerError(f'stream error: {json.dumps(chunk["error"])[:300]}')
        if isinstance(chunk.get('usage'), dict):
            usage = chunk['usage']
        choices = chunk.get('choices')
        delta = choices[0].get('delta') if isinstance(choices, list) and choices and isinstance(choices[0], dict) else None
        if not isinstance(delta, dict):
            continue
        if isinstance(delta.get('content'), str) and delta['content']:
            text += delta['content']
            on_text(text)
        for part in delta.get('tool_calls') or []:
            if not isinstance(part, dict):
                continue
            index = part['index'] if isinstance(part.get('index'), int) else len(calls)
            slot = calls.setdefault(index, {'id': None, 'type': 'function', 'function': {'name': '', 'arguments': ''}})
            if isinstance(part.get('id'), str):
                slot['id'] = part['id']
            function = part.get('function') if isinstance(part.get('function'), dict) else {}
            for key in ('name', 'arguments'):
                if isinstance(function.get(key), str):
                    slot['function'][key] += function[key]
    message = {'content': text or None, 'tool_calls': [calls[i] for i in sorted(calls)]}
    return {'choices': [{'message': message}], 'usage': usage}

def parse_chat(data: dict, *, model: str, latency_ms: int | None, openrouter: bool) -> ChatResult:
    try:
        message = data['choices'][0]['message']
    except (KeyError, IndexError, TypeError):
        message = {}
    message = message if isinstance(message, dict) else {}
    text = message.get('content')
    text = text if isinstance(text, str) and text else None
    raw_calls = message.get('tool_calls')
    calls = []
    for call in raw_calls if isinstance(raw_calls, list) else []:
        if not isinstance(call, dict) or not isinstance(call.get('function'), dict):
            continue
        function = call['function']
        call_id, name, raw = call.get('id'), function.get('name'), function.get('arguments')
        if not all(isinstance(value, str) for value in (call_id, name, raw)):
            continue
        try:
            arguments = json.loads(raw)
        except ValueError:
            arguments = None
        calls.append(ToolCall(call_id, name, arguments if isinstance(arguments, dict) else None, raw))
    if not text and not calls:
        raise EmptyAnswer('the model sent no answer')
    usage = data.get('usage') if isinstance(data, dict) else None
    usage = usage if isinstance(usage, dict) else {}
    return ChatResult(text, tuple(calls), usage.get('prompt_tokens'), usage.get('completion_tokens'),
                      _valid_cost(usage.get('cost')) if openrouter else None, latency_ms, model)
