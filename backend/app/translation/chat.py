"""OpenAI-style chat requests and tool-call responses."""
import json
from dataclasses import dataclass
from typing import Protocol

from app.core.config import RunnerConfig
from app.translation.runners import RetryHook, RunnerError, _valid_cost, reasoning_fields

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
    def chat(self, req: ChatRequest, on_retry: RetryHook | None = None) -> ChatResult: ...

def chat_payload(config: RunnerConfig, req: ChatRequest) -> dict:
    body = {'model': config.model.removesuffix(':batch'),
            'messages': [{'role': 'system', 'content': req.system}, *req.messages],
            **reasoning_fields(config)}
    if req.tools:
        body['tools'] = req.tools
        body['tool_choice'] = 'auto'
    return body

def parse_chat(data: dict, *, model: str, latency_ms: int | None, openrouter: bool) -> ChatResult:
    try:
        message = data['choices'][0]['message']
        text = message.get('content')
        text = text if isinstance(text, str) and text else None
        calls = []
        for call in message.get('tool_calls') or []:
            function = call['function']
            raw = function['arguments']
            try:
                arguments = json.loads(raw)
            except (ValueError, TypeError):
                arguments = None
            calls.append(ToolCall(call['id'], function['name'], arguments if isinstance(arguments, dict) else None, raw))
    except (KeyError, IndexError, TypeError, AttributeError):
        text, calls = None, []
    if not text and not calls:
        raise RunnerError('the model sent no answer')
    usage = data.get('usage') if isinstance(data, dict) else None
    usage = usage if isinstance(usage, dict) else {}
    return ChatResult(text, tuple(calls), usage.get('prompt_tokens'), usage.get('completion_tokens'),
                      _valid_cost(usage.get('cost')) if openrouter else None, latency_ms, model)
