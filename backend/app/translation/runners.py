"""Runners send one rendered chunk prompt to a model and return per-line translations."""

import json
import math
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING, Literal, Protocol
from urllib.parse import urlsplit

import httpx

from app.core import proc
from app.core.config import RunnerConfig

if TYPE_CHECKING:
    from app.translation.chat import ChatRequest, ChatResult

MAX_ATTEMPTS = 5
MAX_RETRY_AFTER_S = 60
USER_AGENT = "Tsumugi/1.0"  # bilibili's Index-Translate WAF answers 412 to httpx's python-httpx default
DIAGNOSTIC_MAX = 2_000

Reason = Literal["failed", "timeout", "too_long", "blocked", "quota"]


@dataclass(frozen=True)
class ChunkRequest:
    system: str
    user: str
    line_ids: tuple[int, ...]
    review: bool = False  # the reply is a review (keep, rewrite or flag per line), not a translation
    note_optional: bool = False  # a flag with no note is let through to the stage's save step, not dropped
    window: tuple[int, int] | None = None  # context lines sent (before, after) when the stage sizes its own window
    restore: bool = False
    stable_chars: int = 0  # how much of the start of `user` is the same in every chunk of the run (the style guide)
    response_schema: str | None = None  # the reply shape as JSON text; sent by an API runner with Structured output on
    parse: Callable[[str, tuple[int, ...]], dict[int, "Reply"]] | None = None  # read by RouteSession only

    @property
    def prompt_chars(self) -> int:
        return len(self.system) + 2 + len(self.user)

    @property
    def estimated_prompt_tokens(self) -> int:
        """Rough display estimate: four ASCII characters or one non-ASCII character per token.

        Excludes runner wrappers; actual usage depends on the model's tokenizer.
        """
        return math.ceil(sum(1 if c.isascii() else 4 for c in f"{self.system}\n\n{self.user}") / 4)


@dataclass(frozen=True)
class Reply:
    text: str
    note: str | None
    extra: dict = field(default_factory=dict)
    answered_with: str | None = None  # set by the pipeline for a blocked-ladder step or a fallback, never read from the model
    answered_by: str | None = None  # the author of the fallback runner that answered; None for the stage's own runner


@dataclass(frozen=True)
class RunnerResult:
    replies: dict[int, Reply]
    tokens_in: int | None
    tokens_out: int | None
    latency_ms: int | None
    model: str
    cost: float | None = None  # USD, as OpenRouter reports it in usage.cost
    tokens_cached: int | None = None  # the part of tokens_in read from the provider's prompt cache; None: not reported
    batch: bool = False  # answered by an OpenRouter batch: no latency of its own
    fallback: Literal["blocked", "failed", "quota"] | None = None  # set by the pipeline when the fallback runner answered
    diagnostic_response: str | None = None
    diagnostic_reason: str | None = None


def with_answered(note: str | None, reply: Reply) -> str | None:
    """`note` with the reply's "(Answered ...)" sentence after it; the sentence alone when there is no note."""
    if reply.answered_with is None:
        return note
    return f"{note} {reply.answered_with}" if note else reply.answered_with


class RunnerError(Exception):
    def __init__(self, message: str = "", *, reason: Reason | None = None, detail: str | None = None,
                 diagnostic_response: str | None = None, diagnostic_reason: str | None = None,
                 reset_s: int | None = None, guarded: bool = False) -> None:
        super().__init__(message)
        self.reason = reason
        self.detail = detail
        self.diagnostic_response = diagnostic_response
        self.diagnostic_reason = diagnostic_reason
        self.reset_s = reset_s  # seconds until a quota resets; set only for reason="quota"
        self.guarded = guarded  # the content guard kept the prompt from the CLI; no call was made



class InvalidReply(RunnerError):
    pass


# (attempt, wait_seconds, reason), called before the wait; what it returns is called after it, right before the next try
RetryHook = Callable[[int, float, str], Callable[[], object] | None]


class Runner(Protocol):
    author: str
    name: str
    model: str
    max_concurrency: int
    chunk_size: int

    def translate(self, req: ChunkRequest, on_retry: RetryHook | None = None) -> RunnerResult: ...


_SKIP = re.compile(r"[\s,]*")
_COLON = re.compile(r"\s*:\s*")


def _walk(content: str, start: int) -> tuple[dict, int, bool]:
    """The complete key/value pairs of a map that never closes (a reply cut off at the model's output limit), read
    until the first key or value that does not decode. Also where it stopped, and whether a value failed to decode."""
    decoder = json.JSONDecoder()
    pairs: dict = {}
    pos = start + 1
    while True:
        pos = _SKIP.match(content, pos).end()
        if content[pos : pos + 1] != '"':
            return pairs, pos, False
        try:
            key, after_key = decoder.raw_decode(content, pos)
        except ValueError:
            return pairs, pos, False
        colon = _COLON.match(content, after_key)
        if colon is None:
            return pairs, after_key, False
        try:
            value, pos = decoder.raw_decode(content, colon.end())
        except ValueError:
            return pairs, colon.end(), True
        pairs[key] = value


def _objects(content: str) -> list[dict]:
    """Every top-level JSON object in the reply, in order; fences, prose, list brackets and commas around them are
    ignored. A map that never closes yields its complete pairs. Once a walk stops at a value that fails to decode
    (a cut, or a stray fragment) only objects that decode whole are taken after it, so a cut entry is never read as a
    line of its own."""
    decoder = json.JSONDecoder()
    found: list[dict] = []
    can_walk = True
    start = content.find("{")
    while start != -1:
        try:
            obj, end = decoder.raw_decode(content, start)
        except ValueError:
            if not can_walk:
                start = content.find("{", start + 1)
                continue
            pairs, end, cut = _walk(content, start)
            if pairs:
                found.append(pairs)
            if cut:
                can_walk = False
                start = content.find("{", end + 1)
            else:
                start = content.find("{", end if pairs else start + 1)
            continue
        found.append(obj)
        start = content.find("{", end)
    if not found:
        raise InvalidReply("reply is not JSON")
    return found


def _line_id(key: object) -> int | None:
    try:
        return int(key)
    except (TypeError, ValueError):
        return None


def _entries(obj: dict, wanted: set[int]) -> Iterable[tuple[object, object]]:
    """An object is one line's entry when its "id" is a wanted line (models that mirror the request's list shape),
    else the asked-for map of line id to entry."""
    if _line_id(obj.get("id")) in wanted:
        return [(obj["id"], {k: v for k, v in obj.items() if k != "id"})]
    return obj.items()


REVIEW_ACTIONS = ("keep", "rewrite", "flag")


def _reply(value: object) -> Reply | None:
    note = None
    extra: dict = {}
    if isinstance(value, dict):
        raw_note = value.get("note")
        note = raw_note.strip() or None if isinstance(raw_note, str) else None
        extra = {k: v for k, v in value.items() if k not in ("text", "note")}
        value = value.get("text")
    if isinstance(value, str) and value.strip():
        return Reply(value, note, extra)
    return None


def _review_reply(value: object, *, note_optional: bool = False, restore: bool = False) -> Reply | None:
    """A review entry counts only with a valid action: rewrite needs text, flag needs a note (unless note_optional
    leaves that to the stage's save step), keep needs nothing. restore is valid only when the request allows it
    (restore=True); it needs a note (unless note_optional) and its text is ignored."""
    if not isinstance(value, dict) or not isinstance(value.get("action"), str):
        return None
    action = value["action"].strip().lower()
    if action not in REVIEW_ACTIONS and not (restore and action == "restore"):
        return None
    raw_note, raw_text = value.get("note"), value.get("text")
    note = raw_note.strip() or None if isinstance(raw_note, str) else None
    text = raw_text if isinstance(raw_text, str) and action in ("rewrite", "flag") else ""
    if (action == "rewrite" and not text.strip()) or (action in ("flag", "restore") and not note and not note_optional):
        return None
    extra = {k: v for k, v in value.items() if k not in ("text", "note")}
    return Reply(text, note, {**extra, "action": action})


def parse_reply(
    content: str, line_ids: Iterable[int], *, review: bool = False, note_optional: bool = False, restore: bool = False
) -> dict[int, Reply]:
    wanted = set(line_ids)
    parse = partial(_review_reply, note_optional=note_optional, restore=restore) if review else _reply
    replies: dict[int, Reply] = {}
    for obj in _objects(content):
        for key, value in _entries(obj, wanted):
            line_id = _line_id(key)
            if line_id in wanted and line_id not in replies and (reply := parse(value)) is not None:
                replies[line_id] = reply
    return replies


STRUCTURED_HINT = " (structured output is on for this runner; turn it off if the provider refuses the schema)"
SCHEMA_REFUSALS = (400, 404)  # 404: OpenRouter found no provider that honours every parameter (require_parameters)


def _sends_schema(body: dict) -> bool:
    return (body.get("response_format") or {}).get("type") == "json_schema"


def is_openrouter(base_url: str | None) -> bool:
    host = (urlsplit(base_url).hostname or "") if base_url else ""
    return host == "openrouter.ai" or host.endswith(".openrouter.ai")


def reasoning_fields(config: RunnerConfig) -> dict:
    if config.reasoning == "default":
        return {}
    effort = "none" if config.reasoning == "off" else config.reasoning
    if is_openrouter(config.base_url):
        return {"reasoning": {"effort": effort}}
    return {"reasoning_effort": effort}


def _valid_cost(value: object) -> float | None:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0
    return float(value) if ok else None


def result_from_completion(
    data: dict, req: ChunkRequest, *, model: str, latency_ms: int | None, openrouter: bool,
    api_key: str | None = None,
) -> RunnerResult:
    """The parse half of an OpenAI-style chat completion: replies, token counts and (OpenRouter only) cost."""
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        data, content = {}, ""
    try:
        replies = parse_reply(
            content if isinstance(content, str) else "",
            req.line_ids,
            review=req.review,
            note_optional=req.note_optional,
            restore=req.restore,
        )
    except InvalidReply as exc:  # the pipeline treats every id as missing and retries once
        replies = {}
        diagnostic_reason = str(exc)
    else:
        diagnostic_reason = None
    usage = data.get("usage") if isinstance(data, dict) else None
    usage = usage if isinstance(usage, dict) else {}
    details = usage.get("prompt_tokens_details")
    cached = details.get("cached_tokens") if isinstance(details, dict) else None
    return RunnerResult(
        replies=replies,
        tokens_in=usage.get("prompt_tokens"),
        tokens_out=usage.get("completion_tokens"),
        latency_ms=latency_ms,
        model=model,
        cost=_valid_cost(usage.get("cost")) if openrouter else None,
        tokens_cached=cached if isinstance(cached, int) else None,
        diagnostic_response=redact(content if isinstance(content, str) else "", api_key, DIAGNOSTIC_MAX),
        diagnostic_reason=diagnostic_reason,
    )


def _retry_after(response: httpx.Response) -> float | None:
    try:
        wait = float(response.headers["retry-after"])
    except (KeyError, ValueError):  # absent, or an HTTP date: fall back to backoff
        return None
    if not math.isfinite(wait) or wait < 0:  # inf/nan/negative would crash or hang time.sleep
        return None
    return min(wait, MAX_RETRY_AFTER_S)  # a long wait would keep a worker from seeing pause/stop


def redact(text: str, api_key: str | None, limit: int = 300) -> str:
    if api_key:  # redact before truncating, so a key cut at the boundary leaves no prefix
        text = text.replace(api_key, "***")
    return text[:limit]


ERROR_DETAIL_CHARS = 200


def _error_detail(response: httpx.Response, api_key: str | None) -> str:
    """The provider's own words for a failed call, one line, key removed: OpenRouter's error JSON names the
    upstream provider and its raw message; any other body is taken as text."""
    try:
        error = response.json().get("error") or {}
    except (ValueError, AttributeError):
        error = {}
    if isinstance(error, dict) and error:
        meta = error.get("metadata") if isinstance(error.get("metadata"), dict) else {}
        text = str(meta.get("raw") or error.get("message") or "")
        if provider := meta.get("provider_name"):
            text = f"{provider}: {text}"
    else:
        text = response.text
    text = " ".join(redact(text, api_key, limit=len(text)).split())
    return text if len(text) <= ERROR_DETAIL_CHARS else text[:ERROR_DETAIL_CHARS] + "..."


def send_with_retry(
    client: httpx.Client,
    method: str,
    path: str,
    body: dict | None,
    *,
    api_key: str | None,
    on_retry: RetryHook | None,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
    make_error: Callable[[str, int | None], RunnerError],
    stream: bool = False,
) -> tuple[httpx.Response, float, float]:
    """Send with retries on timeout, network error, 429 and 5xx; returns the successful response and the clock
    before/after it. Any other failure goes through make_error(message, http_status or None). With stream, the
    successful response is returned unread and the caller closes it."""
    reason = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        if proc.is_cancelled():
            raise make_error("run stopped by user", None)
        wait = (10, 30, 60, 120)[min(attempt - 1, 3)]
        started = clock()
        try:
            if stream:
                response = client.send(client.build_request(method, path, json=body), stream=True)
            else:
                response = client.request(method, path, json=body)
        except httpx.TimeoutException:
            reason = "timeout"
        except (httpx.TransportError, RuntimeError):
            reason = "cancelled" if proc.is_cancelled() else "network"
        else:
            finished = clock()
            status = response.status_code
            if 200 <= status < 300:
                return response, started, finished
            if stream:
                try:
                    response.read()
                except httpx.TransportError:
                    pass  # the status is enough to go on; the body only adds detail to the error
                finally:
                    response.close()
            if status != 429 and not 500 <= status <= 599:
                raise make_error(f"HTTP {status}: {redact(response.text, api_key)}", status)
            detail = _error_detail(response, api_key)
            reason = f"{status} ({detail})" if detail else str(status)
            if (header_wait := _retry_after(response)) is not None:
                wait = header_wait
        if proc.is_cancelled():
            raise make_error("run stopped by user", None)
        if attempt == MAX_ATTEMPTS:
            break
        hold = on_retry(attempt, wait, reason) if on_retry else None
        with proc.between_tries():
            if sleep is time.sleep:
                end_wait = clock() + wait
                while clock() < end_wait:
                    if proc.is_cancelled():
                        raise make_error("run stopped by user", None)
                    slice_wait = min(0.1, end_wait - clock())
                    if slice_wait > 0:
                        sleep(slice_wait)
            else:
                if proc.is_cancelled():
                    raise make_error("run stopped by user", None)
                sleep(wait)
            if hold:
                hold()
    if proc.is_cancelled():
        raise make_error("run stopped by user", None)
    raise make_error(f"gave up after {MAX_ATTEMPTS} attempts: {reason}", None)


def _read_streamed(response: httpx.Response, on_text: Callable[[str], None]) -> dict:
    """The answer of a streamed chat call: SSE chunks folded into one completion, or the JSON a server sent instead."""
    from app.translation.chat import read_stream  # that module imports this one

    try:
        if "text/event-stream" in response.headers.get("content-type", ""):
            return read_stream(response.iter_lines(), on_text)
        response.read()
    except httpx.TimeoutException:
        raise RunnerError("timeout while streaming the answer") from None
    except httpx.TransportError:
        raise RunnerError("network error while streaming the answer") from None
    try:
        return response.json()
    except ValueError:
        return {}


class ApiRunner:
    def __init__(
        self,
        config: RunnerConfig,
        api_key: str | None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._config = config
        self._api_key = api_key
        self._transport = transport
        self._sleep = sleep
        self._clock = clock
        self.author = f"api:{config.model}"
        self.name = config.name
        self.model = config.model
        self.max_concurrency = config.max_concurrency
        self.chunk_size = config.chunk_size

    @property
    def config(self) -> RunnerConfig:
        return self._config

    def batch_client(self):
        """The batch endpoints of this runner's OpenRouter account: same config, key, transport and clock."""
        from app.translation.openrouter_batch import BatchClient  # that module imports this one

        return BatchClient(self._config, self._api_key, self._transport, self._sleep, self._clock)

    def _payload(self, req: ChunkRequest) -> dict:
        body: dict = {
            "model": self.model.removesuffix(":batch"),  # the suffix is for /batches only; BatchClient adds it back
            "messages": [{"role": "system", "content": req.system}, {"role": "user", "content": req.user}],
        }
        if self._config.json_mode:
            schema = self._schema(req)
            body["response_format"] = (
                {"type": "json_schema", "json_schema": {"name": "reply", "schema": schema}}
                if schema is not None
                else {"type": "json_object"}
            )
        body.update(reasoning_fields(self._config))
        return body

    def _direct_payload(self, req: ChunkRequest) -> dict:
        """The body of a direct call. With a schema, OpenRouter is told to route only to providers that honour every
        parameter, so a provider that would ignore the schema is skipped. A batch body (`_payload`) leaves this out:
        /batches has not been seen to accept it."""
        body = self._payload(req)
        if _sends_schema(body) and is_openrouter(self._config.base_url):
            return {**body, "provider": {"require_parameters": True}}
        return body

    def _schema(self, req: ChunkRequest) -> dict | None:
        """The request's reply schema when this runner sends one. A schema not keyed by exactly the request's line ids
        is a builder bug: refused before any call, so it can never make a model answer lines it was not shown."""
        if not (self._config.structured_output and req.response_schema):
            return None
        schema = json.loads(req.response_schema)
        if list(schema.get("properties", {})) != [str(line_id) for line_id in req.line_ids]:
            raise RunnerError("reply schema does not match the request's lines", reason="failed")
        return schema

    def _post(self, client: httpx.Client, body: dict, on_retry: RetryHook | None,
              stream: bool = False) -> tuple[httpx.Response, float, float]:
        """POST with retries; returns the successful response and the clock before/after it."""
        hint = STRUCTURED_HINT if _sends_schema(body) else ""
        return send_with_retry(
            client,
            "POST",
            "/chat/completions",
            body,
            api_key=self._api_key,
            on_retry=on_retry,
            sleep=self._sleep,
            clock=self._clock,
            make_error=lambda message, status: RunnerError(message + hint if status in SCHEMA_REFUSALS else message),
            stream=stream,
        )

    def _complete(self, body: dict, req: ChunkRequest, on_retry: RetryHook | None) -> tuple[dict, RunnerResult]:
        headers = {"User-Agent": USER_AGENT}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        with httpx.Client(
            base_url=self._config.base_url.rstrip("/"),
            headers=headers,
            timeout=self._config.timeout_s,
            transport=self._transport,
        ) as client, proc.on_cancelled(client.close):
            response, started, finished = self._post(client, body, on_retry)
        try:
            data = response.json()
        except ValueError:
            data = {}
        return data, result_from_completion(
            data,
            req,
            model=self.model,
            latency_ms=round((finished - started) * 1000),
            openrouter=is_openrouter(self._config.base_url),
            api_key=self._api_key,
        )

    def translate(self, req: ChunkRequest, on_retry: RetryHook | None = None) -> RunnerResult:
        return self._complete(self._direct_payload(req), req, on_retry)[1]

    def converse(self, messages: list[dict], req: ChunkRequest, conversation: str,
                 on_retry: RetryHook | None = None) -> tuple[str, RunnerResult]:
        """The answer to the last of `messages` as it came, and its tokens and cost: the caller reads the answer, so the
        replies of the result mean nothing. `conversation` names it to OpenRouter, which then stays with one provider
        and its prompt cache."""
        body = {**self._payload(req), "messages": messages}
        if is_openrouter(self._config.base_url):
            body["session_id"] = conversation
        data, result = self._complete(body, req, on_retry)
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            content = None
        return content if isinstance(content, str) else "", result

    def chat(self, req: "ChatRequest", on_retry: RetryHook | None = None,
             on_text: Callable[[str], None] | None = None) -> "ChatResult":
        """One chat step. With on_text the answer is streamed and on_text gets the text so far; a server that
        answers with plain JSON instead still works."""
        from app.translation.chat import chat_payload, parse_chat

        headers = {"User-Agent": USER_AGENT}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        body = chat_payload(self._config, req)
        if on_text:
            body = {**body, "stream": True, "stream_options": {"include_usage": True}}
        with httpx.Client(
            base_url=self._config.base_url.rstrip("/"),
            headers=headers,
            timeout=self._config.timeout_s,
            transport=self._transport,
        ) as client, proc.on_cancelled(client.close):
            response, started, finished = self._post(client, body, on_retry, stream=bool(on_text))
            if on_text:
                try:
                    data = _read_streamed(response, on_text)
                finally:
                    response.close()
                finished = self._clock()
        if not on_text:
            try:
                data = response.json()
            except ValueError:
                data = {}
        return parse_chat(data, model=self.model, latency_ms=round((finished - started) * 1000),
                          openrouter=is_openrouter(self._config.base_url))
