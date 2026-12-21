"""The agy runner: a chunk goes through the Antigravity CLI instead of an HTTP API, and the pipeline sees the same
Runner. The agent gets no tools and no folder: a temporary one is its working directory, holding only the bare agent
file that replaces agy's own system prompt."""

import json
import logging
import math
import re
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from app.core import proc
from app.core.agy import AGY_AGENT, AGY_AGENT_NAME, AGY_NO_TOOLS, NO_AGY
from app.core.config import RunnerConfig
from app.translation.explicit import guard_error, is_explicit
from app.translation.runners import (
    ChunkRequest,
    InvalidReply,
    Reason,
    RetryHook,
    RunnerError,
    RunnerResult,
    DIAGNOSTIC_MAX,
    parse_reply,
)

MAX_PROMPT_CHARS = 30_000  # the prompt is one command-line argument; Windows allows about 32K in all
# CreateProcess takes 32,767 UTF-16 units for the whole command line, counted after quotes and backslashes are
# escaped, and a character outside the BMP is two units; so the command line is measured too, not only the prompt.
MAX_COMMAND_UNITS = 32_766
TOO_LONG = "chunk too long for the command line; lower the chunk size"
KILL_GRACE_S = 15  # the hard timeout is this much past agy's own --print-timeout, so agy normally ends first
REAP_WAIT_S = 5  # how long a killed process is waited for; it never blocks longer
BLOCKED = "the prompt could not be submitted"
NO_USABLE_ENTRY = "agy reply had no usable entry"
BLOCKED_MESSAGE = "blocked by agy's prompt filter"
REFUSAL = re.compile(r"^i(?: cannot| can't| am unable to|'m unable to) (?:assist|help|provide|fulfill|comply|translate|generate)", re.I)
QUOTA = re.compile(r"RESOURCE_EXHAUSTED|quota reached", re.I)
QUOTA_RESET = re.compile(r"resets? in\s+((?:\d+\s*[hms]\s*)+)", re.I)
UNIT_SECONDS = {"h": 3600, "m": 60, "s": 1}
DETAIL_MAX = 2_000
ERROR_TEXT_MAX = 300
logger = logging.getLogger(__name__)


def quota_reset_seconds(text: str) -> int | None:
    """Seconds from agy's `Resets in 21m26s`, or None when the text names no reset time."""
    found = QUOTA_RESET.search(text)
    if not found:
        return None
    return sum(int(n) * UNIT_SECONDS[u.lower()] for n, u in re.findall(r"(\d+)\s*([hms])", found.group(1), re.I))


def _quota_error(text: str, prompt: str) -> RunnerError | None:
    """A quota RunnerError when agy's own text says its quota is used up, else None."""
    own = text.replace(prompt, "")
    if not QUOTA.search(own):
        return None
    err = _error("agy quota reached", own, prompt, reason="quota")
    err.reset_s = quota_reset_seconds(own)
    return err


def _error(what: str, text: str, prompt: str, reason: Reason = "failed",
           diagnostic_reason: str | None = None) -> RunnerError:
    """A RunnerError carrying agy's own text: cut, and with the prompt (the chunk's source lines) hidden."""
    cleaned = text.replace(prompt, "<prompt>").strip()
    msg_text = cleaned[:ERROR_TEXT_MAX]
    msg = f"{what}: {msg_text}" if msg_text else what
    detail = cleaned[:DETAIL_MAX] or None
    return RunnerError(msg, reason=reason, detail=detail, diagnostic_response=cleaned[:DIAGNOSTIC_MAX],
                       diagnostic_reason=diagnostic_reason)


def _agy_error(stderr: str) -> str:
    """The `AGY_ERROR: {...}` line agy prints to stderr when a turn fails, or ""."""
    for line in reversed((stderr or "").splitlines()):
        if line.startswith("AGY_ERROR:"):
            return line.strip()
    return ""


def _command_units(argv: list[str]) -> int:
    """The length of the command line Windows gets for argv, in UTF-16 units; the same on every platform."""
    return len(subprocess.list2cmdline(argv).encode("utf-16-le", "surrogatepass")) // 2


def _stop(p: subprocess.Popen) -> None:
    """Kills agy's tree and reaps it. A failure here is logged and never takes the place of the error being raised."""
    try:
        proc.kill_tree(p)
        p.communicate(timeout=REAP_WAIT_S)
    except subprocess.TimeoutExpired:  # it still holds its pipes; not worth waiting longer
        pass
    except Exception:
        logger.exception("could not stop agy (pid %s)", p.pid)


def _write_agent(folder: Path) -> None:
    """Writes the bare agent where agy looks for workspace agents; without it agy fails the call itself."""
    agents = folder / ".agents" / "agents"
    try:
        agents.mkdir(parents=True, exist_ok=True)
        # text mode, as the screen wrote it: CRLF on Windows (screened there), LF on macOS (probed there)
        (agents / f"{AGY_AGENT_NAME}.md").write_text(AGY_AGENT, encoding="utf-8")
    except OSError as e:
        raise RunnerError(f"could not write the agy agent file: {e}") from e


class AgyRunner:
    prompt_cap = MAX_PROMPT_CHARS  # the prompt is one command-line argument

    def __init__(self, config: RunnerConfig, agy_path: str | None, clock: Callable[[], float] = time.monotonic,
                 *, custom_agent: bool = False, guard: bool = False):
        self._config = config
        self._custom_agent = custom_agent  # False: agy's own system prompt, no agent file and no --agent=
        self._guard = guard  # True: a prompt holding explicit text never reaches agy
        self._agy_path = agy_path
        self._clock = clock
        self.author = f"agy:{config.model}"
        self.name = config.name
        self.model = config.model
        self.max_concurrency = config.max_concurrency
        self.chunk_size = config.chunk_size

    def command(self, prompt: str) -> list[str]:
        """One argument per value and no shell, so quotes, %, newlines and Japanese reach agy as they are."""
        # one element: agy refuses `--agent <name>` as two
        agent = [f"--agent={AGY_AGENT_NAME}"] if self._custom_agent else []
        return [
            self._agy_path, "-p", prompt, "--model", self.model, "--output-format", "json", *agent,
            "--print-timeout", f"{math.ceil(self._config.timeout_s)}s", "--settings", AGY_NO_TOOLS,
        ]

    def _run(self, argv: list[str]) -> tuple[str, str, int]:
        """Runs agy in an empty folder (holding only the agent file when the switch is on) and returns its stdout, stderr and exit code; the process is in the live set
        until it has ended, so the server kills it at exit, and a timeout or any error kills its whole tree."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # on Windows a dying child may hold it
            if self._custom_agent:
                _write_agent(Path(tmp))
            try:
                p = subprocess.Popen(
                    argv, cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, encoding="utf-8", errors="replace", **proc.NEW_GROUP,
                )
            except OSError as e:
                raise RunnerError(f"could not start agy: {e}") from e
            with proc.tracked(p):
                try:
                    stdout, stderr = p.communicate(timeout=self._config.timeout_s + KILL_GRACE_S)
                except subprocess.TimeoutExpired:
                    _stop(p)
                    raise RunnerError(
                        f"agy timed out after {math.ceil(self._config.timeout_s)} seconds",
                        reason="timeout",
                    ) from None
                except BaseException:
                    _stop(p)
                    raise
        return stdout, stderr, p.returncode

    def translate(self, req: ChunkRequest, on_retry: RetryHook | None = None) -> RunnerResult:
        # agy has no retries of its own; a failed call fails the chunk, and the pipeline retries missing ids once
        prompt = f"{req.system}\n\n{req.user}"
        if self._guard and is_explicit(prompt):
            raise guard_error("agy")
        if len(prompt) > MAX_PROMPT_CHARS:
            raise RunnerError(TOO_LONG, reason="too_long")
        if self._agy_path is None:
            raise RunnerError(NO_AGY)
        argv = self.command(prompt)
        if _command_units(argv) > MAX_COMMAND_UNITS:  # escaping grows a quote-heavy prompt past what len() shows
            raise RunnerError(TOO_LONG, reason="too_long")
        started = self._clock()
        stdout, stderr, code = self._run(argv)
        finished = self._clock()
        reason: Reason = "timeout" if (finished - started) >= self._config.timeout_s else "failed"
        if code != 0:
            quota = _quota_error(f"{stderr}\n{stdout}", prompt)
            if quota:
                raise quota
            raise _error(f"agy exited with code {code}", stderr or stdout, prompt, reason=reason)
        try:
            data = json.loads(stdout)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise _error("agy printed no JSON envelope", stdout, prompt, reason=reason)
        response = data.get("response")
        if data.get("status") != "SUCCESS":
            quota = _quota_error(f"{stderr}\n{data.get('error') or ''}\n{response if isinstance(response, str) else ''}", prompt)
            if quota:
                raise quota
            own = _agy_error(stderr)  # agy's own reason, which the envelope does not carry
            text = f"status {data.get('status')!r}: {own + ' ' if own else ''}{data.get('response') or ''}"
            if isinstance(response, str) and REFUSAL.match(response.strip()):
                raise _error("agy refused the request", text, prompt, reason="blocked")
            raise _error("agy did not succeed", text, prompt, reason=reason)
        if not isinstance(response, str) or not response.strip():  # a stalled agy answers SUCCESS with nothing
            raise _error("agy returned an empty response", response if isinstance(response, str) else "", prompt, reason=reason)
        try:
            replies = parse_reply(response, req.line_ids, review=req.review, note_optional=req.note_optional, restore=req.restore)
        except InvalidReply as exc:
            replies = {}
            diagnostic_reason = str(exc)
        else:
            diagnostic_reason = None
        if not replies:
            if REFUSAL.match(response.strip()):
                raise _error("agy refused the request", response, prompt, reason="blocked")
            if BLOCKED in response.lower():
                cleaned = response.replace(prompt, "<prompt>").strip()
                raise RunnerError(BLOCKED_MESSAGE, reason="blocked", detail=cleaned[:DETAIL_MAX] or None)
            raise _error(NO_USABLE_ENTRY, response, prompt, reason="failed", diagnostic_reason=diagnostic_reason)
        usage = data.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        return RunnerResult(
            replies=replies,
            tokens_in=usage.get("input_tokens"),
            tokens_out=usage.get("output_tokens"),
            latency_ms=round((finished - started) * 1000),
            model=self.model,
            diagnostic_response=response[:DIAGNOSTIC_MAX],
            diagnostic_reason=diagnostic_reason,
        )
