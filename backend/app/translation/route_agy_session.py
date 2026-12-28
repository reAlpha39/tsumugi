"""Route review's conversation on agy: `agy acp` speaks the Agent Client Protocol (JSON-RPC, one message a line) on
stdin and stdout, so a prompt is not bound to the length of a command line and one session can hold a whole route.

ACP takes no `--settings`, so `AGY_NO_TOOLS` cannot be passed. What keeps tools off instead: the bare agent always,
the mode that asks before a tool runs, a refusal of every such question, and the end of the process at a tool call."""

import json
import logging
import math
import re
import subprocess
import tempfile
import time
from collections import Counter
from contextlib import ExitStack, suppress
from pathlib import Path
from queue import SimpleQueue
from threading import Thread, Timer

from app.core import proc
from app.core.agy import AGY_AGENT_NAME, NO_AGY
from app.translation.agy_runner import (
    BLOCKED,
    DETAIL_MAX,
    NO_USABLE_ENTRY,
    REAP_WAIT_S,
    REFUSAL,
    AgyRunner,
    _error,
    _quota_error,
    _write_agent,
)
from app.translation.explicit import guard_error, is_explicit
from app.translation.route_session import Conversation, SessionStale, StartFailed, joined
from app.translation.runners import DIAGNOSTIC_MAX, ChunkRequest, RetryHook, RunnerError, RunnerResult

MAX_PROMPT_BYTES = 150_000  # agy cuts off, without a word, what stands past about 191,500 bytes of one prompt
MORE = "(More follows. Reply with only OK.)"
ASKS_FIRST = "default"  # the mode in which a tool needs permission; "auto" and "accept-edits" run it at once
FILTERED = re.compile(r"sensitive words|prohibited use", re.I)  # Google's filter, as agy reported it in October 2026
NOT_OURS = {"code": -32601, "message": "not supported"}
logger = logging.getLogger(__name__)


def _argv(path: str) -> list[str]:
    return [path, "acp", "--agent", AGY_AGENT_NAME]


def _hidden(text: str, prompt: str) -> str:
    """`text` without the script's lines, which JSON may have escaped."""
    for form in (prompt, json.dumps(prompt)[1:-1], json.dumps(prompt, ensure_ascii=False)[1:-1]):
        text = text.replace(form, "<prompt>")
    return text


def _parts(prompt: str) -> list[str]:
    """`prompt` cut between lines into prompts agy takes whole. Only a longer single line stays longer."""
    parts: list[str] = [""]
    size = 0
    for line in prompt.splitlines(keepends=True):
        length = len(line.encode("utf-8", "replace"))
        if parts[-1] and size + length > MAX_PROMPT_BYTES:
            parts.append("")
            size = 0
        parts[-1] += line
        size += length
    return [f"{part}{MORE}" for part in parts[:-1]] + parts[-1:]


class _Acp:
    """One `agy acp` process in an empty folder of its own. Every error of a call is a RunnerError."""

    def __init__(self, path: str, timeout_s: float):
        self._timeout_s = timeout_s
        self._number = 0
        self._messages: SimpleQueue[dict | None] = SimpleQueue()  # None: agy ended
        self._is_killed = self._is_late = False
        try:
            with ExitStack() as stack:
                self.folder = Path(stack.enter_context(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
                self._stderr = stack.enter_context(tempfile.TemporaryFile())  # not a pipe, which could fill up
                _write_agent(self.folder)
                self.process = subprocess.Popen(
                    _argv(path), cwd=self.folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self._stderr,
                    text=True, encoding="utf-8", errors="replace", **proc.NEW_GROUP,
                )
                stack.enter_context(proc.tracked(self.process))
                stack.callback(self._end)
                self._cleanup = stack.pop_all()
        except OSError as e:
            raise RunnerError(f"could not start agy: {e}") from e
        Thread(target=self._read, daemon=True).start()  # always reading: agy must never wait for us in a Pause

    @property
    def is_open(self) -> bool:
        return not self._is_killed and self.process.poll() is None

    def _read(self) -> None:
        with suppress(OSError, ValueError), self.process.stdout as lines:
            for line in lines:
                with suppress(ValueError):  # agy also prints lines that are not messages
                    if isinstance(message := json.loads(line), dict):
                        self._messages.put(message)
        self._messages.put(None)

    def _send(self, message: dict) -> None:
        with suppress(OSError, ValueError):  # agy is gone, which `_read` tells
            self.process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
            self.process.stdin.flush()

    def _kill(self) -> None:
        self._is_killed = True
        proc._kill_logged(self.process)
        self._messages.put(None)  # also when the kill failed: no caller may wait for ever

    def _expire(self) -> None:
        self._is_late = True
        self._kill()

    def _end(self) -> None:
        if self.process.poll() is None:
            self._kill()
        with suppress(subprocess.TimeoutExpired):
            self.process.wait(REAP_WAIT_S)
        with suppress(OSError):
            self.process.stdin.close()

    def close(self) -> None:
        self._cleanup.close()

    def call(self, method: str, params: dict, prompt: str) -> tuple[dict, str]:
        """The result of one request and what the model wrote meanwhile. `prompt` is hidden in errors."""
        self._number += 1
        timer = Timer(self._timeout_s, self._expire)
        timer.daemon = True
        timer.start()
        try:
            self._send({"id": self._number, "method": method, "params": params})
            return self._answer(prompt)
        finally:
            timer.cancel()

    def _answer(self, prompt: str) -> tuple[dict, str]:
        text: list[str] = []
        while (message := self._messages.get()) is not None:
            if "method" in message:
                self._take(message, text)
            elif message.get("id") == self._number:
                if "error" in message:
                    raise self._refused(message["error"], prompt)
                return message.get("result") or {}, "".join(text)
        if self._is_late:
            raise RunnerError(f"agy timed out after {math.ceil(self._timeout_s)} seconds", reason="timeout")
        with suppress(subprocess.TimeoutExpired):
            self.process.wait(REAP_WAIT_S)  # it shares the place in this file with us while it runs
        self._stderr.seek(0)
        words = self._stderr.read()[-DETAIL_MAX:].decode("utf-8", "replace")
        raise _error("agy exited", _hidden(words, prompt), prompt)

    def _take(self, message: dict, text: list[str]) -> None:
        """A message agy sends on its own: a question, a piece of the answer, or news we have no use for."""
        if "id" in message:
            asks = message["method"] == "session/request_permission"
            answer = {"result": {"outcome": {"outcome": "cancelled"}}} if asks else {"error": NOT_OURS}
            self._send({"id": message["id"], **answer})
            return
        update = (message.get("params") or {}).get("update") or {}
        kind = update.get("sessionUpdate")
        if kind == "tool_call":
            self._kill()
            raise RunnerError(f"agy tried to use a tool: {update.get('title') or 'unnamed'}", reason="failed")
        if kind == "agent_message_chunk":
            text.append((update.get("content") or {}).get("text") or "")

    def _refused(self, error: dict, prompt: str) -> RunnerError:
        words = _hidden(" ".join(str(error[key]) for key in ("message", "data") if error.get(key)), prompt)
        if quota := _quota_error(words, prompt):
            return quota
        return _error("agy could not answer", words, prompt, "blocked" if FILTERED.search(words) else "failed")


class AgyRouteSession(Conversation):
    """One route's conversation. The start goes out in front of the first message. Used by one thread."""

    def __init__(self, runner: AgyRunner, start: str):
        super().__init__(runner)
        self._start = start
        self._acp: _Acp | None = None
        self._session = ""
        self._is_told = False  # agy has the start
        self._has_answered = False  # a new conversation has to be told what was read, which only the stage can do

    def check_idle(self) -> None:
        if self._has_answered and not (self._acp and self._acp.is_open):
            raise SessionStale("agy lost the conversation")

    def translate(self, req: ChunkRequest, on_retry: RetryHook | None = None) -> RunnerResult:
        """Sends the request as the next message. After a timeout, a crash or a block the conversation is over: see
        `check_idle`. Any other error leaves it usable."""
        message = joined(req)
        if self._runner._guard and is_explicit(message):
            raise guard_error("agy")
        self.check_idle()
        if not (self._acp and self._acp.is_open):
            self._open()
        prompt = message if self._is_told else f"{self._start}\n\n{message}"
        began = time.monotonic()
        used: Counter[str] = Counter()
        try:
            for part in _parts(prompt):
                result, reply = self._ask("session/prompt", {"prompt": [{"type": "text", "text": part}]}, part)
                if part.endswith(MORE):
                    self._check_part(result, reply, part)
                used.update({k: v for k, v in (result.get("usage") or {}).items() if isinstance(v, int)})
            self._is_told = True
            replies = self._replies(req, result, reply, prompt)
        except RunnerError as e:
            if e.reason == "blocked":  # what was refused would stay in the conversation
                self.close()
            raise
        self._has_answered = True
        return RunnerResult(
            replies=replies,
            tokens_in=used["inputTokens"] + used["cachedReadTokens"] if used else None,  # agy counts them apart
            tokens_out=used["outputTokens"] if used else None,
            tokens_cached=used["cachedReadTokens"] if used else None,
            latency_ms=round((time.monotonic() - began) * 1000),
            model=self.model,
            diagnostic_response=reply[:DIAGNOSTIC_MAX],
        )

    @staticmethod
    def _refusal(reply: str, prompt: str) -> RunnerError | None:
        words = _hidden(reply, prompt)
        if quota := _quota_error(words, prompt):
            return quota
        if REFUSAL.match(reply.strip()) or BLOCKED in reply.lower():
            return _error("agy refused the request", words, prompt, "blocked")
        return None

    def _check_part(self, result: dict, reply: str, prompt: str) -> None:
        """A part agy did not take must not pass: the route would be read without its rules or its story."""
        if result.get("stopReason") == "refusal":
            raise _error("agy refused the request", reply, prompt, "blocked")
        if refusal := self._refusal(reply, prompt):
            raise refusal
        if not reply.strip():
            raise RunnerError("agy gave no answer to a part of the prompt", reason="failed")

    def _replies(self, req: ChunkRequest, result: dict, reply: str, prompt: str) -> dict:
        if result.get("stopReason") == "refusal":
            raise _error("agy refused the request", reply, prompt, "blocked")
        try:
            return req.parse(reply, req.line_ids)
        except RunnerError as e:  # only then: a good answer may hold any words
            raise self._refusal(reply, prompt) or _error(NO_USABLE_ENTRY, _hidden(reply, prompt), prompt, "failed",
                                                         str(e)) from e

    def _ask(self, method: str, params: dict, prompt: str) -> tuple[dict, str]:
        return self._acp.call(method, {"sessionId": self._session, **params}, prompt)

    def _open(self) -> None:
        self.close()
        runner = self._runner
        try:
            if runner._guard and is_explicit(self._start):
                raise guard_error("agy")
            if runner._agy_path is None:
                raise RunnerError(NO_AGY)
            self._acp = _Acp(runner._agy_path, runner._config.timeout_s)
            files = {"readTextFile": False, "writeTextFile": False}
            self._acp.call("initialize", {"protocolVersion": 1, "clientCapabilities": {"fs": files, "terminal": False}},
                           self._start)
            opened, _ = self._acp.call("session/new", {"cwd": str(self._acp.folder), "mcpServers": []}, self._start)
            self._session = opened.get("sessionId") or ""
            if (opened.get("modes") or {}).get("currentModeId") != ASKS_FIRST:
                self._ask("session/set_mode", {"modeId": ASKS_FIRST}, self._start)
            self._ask("session/set_model", {"modelId": self.model}, self._start)
        except RunnerError as e:
            self.close()
            if e.reason == "quota":  # to be waited out, not a start that failed
                raise
            raise StartFailed(e) from e

    def close(self) -> None:
        acp, self._acp, self._is_told = self._acp, None, False
        if acp:
            acp.close()
