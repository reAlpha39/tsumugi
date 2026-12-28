"""The Codex runner: a chunk goes through `codex exec` on the machine's Codex login instead of an HTTP API, and the
pipeline sees the same Runner. The prompt goes in on stdin, so there is no command-line limit; Codex runs read-only in
an empty temporary folder with its own tools, the machine's config and its rules files off."""

import json
import logging
import math
import subprocess
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from app.agy_usage import UsageGroup, UsageReadError
from app.codex_usage import read_codex_usage
from app.core import proc
from app.core.codex import NO_CODEX
from app.core.config import RunnerConfig
from app.translation.agy_runner import KILL_GRACE_S, REFUSAL, _error, _stop
from app.translation.codex_sessions import SESSIONS, Base, BaseSessions
from app.translation.explicit import guard_error, is_explicit
from app.translation.runners import (
    DIAGNOSTIC_MAX,
    ChunkRequest,
    InvalidReply,
    Reason,
    RetryHook,
    RunnerError,
    RunnerResult,
    parse_reply,
)

logger = logging.getLogger(__name__)

REPLY_FILE = "reply.txt"
INSTRUCTIONS_FILE = "instructions.md"  # relative: Codex reads it from its working folder, so no path needs quoting
# The custom agent: replaces Codex's own system prompt (about 3.5k input tokens per call, measured 2026-12-16).
CODEX_INSTRUCTIONS = "Follow the user's instructions exactly and reply with only what they ask for.\n"
QUOTA_TEXT = "hit your usage limit"
NO_USABLE_ENTRY = "codex reply had no usable entry"
# Measured on codex-cli 0.172.0 (2026-12-15): with these off a one-line call costs 9,713 input tokens instead of 16,883.
DISABLED_FEATURES = (
    "shell_tool", "apps", "plugins", "browser_use", "browser_use_external", "computer_use",
    "image_generation", "in_app_browser", "view_image", "skill_search", "tool_suggest", "sleep_tool", "hooks",
)
# Left out of the prompt: the environment context (cwd, shell, date) and the sandbox text; a one-line call fell from
# 4,341 to 4,135 input tokens with these and hooks off (codex-cli 0.178.0, 2026-12-18).
TRIM_CONTEXT = ("include_environment_context=false", "include_permissions_instructions=false")
# A base session is opened only for a shared start this long; a shorter one saves too little to pay for the extra call.
MIN_SHARED_CHARS = 4000
BASE_ENDING = "\n\nThe rest of the request comes in the next message. Reply now with only: OK"
EFFORT = {"off": "minimal", "low": "low", "medium": "medium", "high": "high", "xhigh": "xhigh", "max": "max"}  # "default" sends none


def _events(stdout: str) -> list[dict]:
    """The JSON events Codex printed with --json; other lines are skipped."""
    events = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def _usage(stdout: str) -> dict:
    """The usage of the last `turn.completed` event, or {}."""
    usage: dict = {}
    for event in _events(stdout):
        if event.get("type") == "turn.completed" and isinstance(event.get("usage"), dict):
            usage = event["usage"]
    return usage


def _session_id(stdout: str) -> str | None:
    return next((e.get("thread_id") for e in _events(stdout) if e.get("type") == "thread.started"), None)


def _less(usage: dict, base: dict) -> dict:
    """A fork's own tokens: Codex reports the whole session's, the base call's included."""
    return {k: max(0, v - (base.get(k) or 0)) if isinstance(v, int) else v for k, v in usage.items()}


def _turn_error(stdout: str) -> str | None:
    """Codex's own reason for a failed turn (the last `turn.failed` or `error` event), which stderr does not carry."""
    reason = None
    for event in _events(stdout):
        error = event.get("error")
        if event.get("type") == "turn.failed" and isinstance(error, dict) and isinstance(error.get("message"), str):
            reason = error["message"]
        elif event.get("type") == "error" and isinstance(event.get("message"), str):
            reason = event["message"]
    return reason


def _unusable(reply: str, prompt: str, why: str | None = None) -> RunnerError:
    """The error for a reply nothing could be read from: a refusal, else a failure that may be worth another try."""
    if REFUSAL.match(reply.strip()):
        return _error("codex refused the request", reply, prompt, reason="blocked")
    return _error(NO_USABLE_ENTRY, reply, prompt, reason="failed", diagnostic_reason=why)


class CodexRunner:
    def __init__(self, config: RunnerConfig, codex_path: str | None, clock: Callable[[], float] = time.monotonic,
                 *, custom_agent: bool = False, guard: bool = False,
                 usage: Callable[[str], list[UsageGroup]] = read_codex_usage, sessions: BaseSessions = SESSIONS):
        self._config = config
        self._usage = usage  # Codex's plan usage (no model call): where a quota hit learns its reset time
        self._codex_path = codex_path
        self._sessions = sessions
        self._clock = clock
        self._custom_agent = custom_agent  # False: Codex's own system prompt, no instructions file
        self._guard = guard  # True: a prompt holding explicit text never reaches Codex
        self.author = f"codex:{config.model}"
        self.name = config.name
        self.model = config.model
        self.max_concurrency = config.max_concurrency
        self.chunk_size = config.chunk_size

    def command(self, reply_path: str, *, fork: str | None = None, resume: str | None = None, keep: bool = False,
                instructions: str | None = None) -> list[str]:
        """One argument per value, no shell and no quoted value: the prompt itself goes to stdin (`-`). `keep` saves
        the session so later calls can `fork` it or `resume` it; those two have no `-s`, so their sandbox is set as
        config. `instructions` is the absolute path of an instructions file, sent whatever the Custom agent setting."""
        effort = EFFORT.get(self._config.reasoning)
        session = fork or resume
        agent = instructions or (INSTRUCTIONS_FILE if self._custom_agent else None)
        return [
            self._codex_path, "exec", *(["fork"] if fork else ["resume"] if resume else []), "--json",
            *(["-c", "sandbox_mode=read-only"] if session else ["-s", "read-only"]),
            *([] if keep else ["--ephemeral"]), "--ignore-user-config",
            "--ignore-rules", "--skip-git-repo-check", "-o", reply_path, "-m", self.model,
            *(["-c", f"model_reasoning_effort={effort}"] if effort else []),
            "-c", "web_search=disabled", "-c", "approval_policy=never",
            *(["-c", f"model_instructions_file={agent}"] if agent else []),
            *[arg for key in TRIM_CONTEXT for arg in ("-c", key)],
            *[arg for feature in DISABLED_FEATURES for arg in ("--disable", feature)],
            *([session] if session else []),
            "-",
        ]

    def _run(self, prompt: str, *, fork: str | None = None, resume: str | None = None, keep: bool = False,
             instructions: str | None = None) -> tuple[str, str, int, str | None]:
        """Runs Codex in an empty folder; returns stdout, stderr, exit code and the reply file's text (None if absent).
        The process is tracked until it ends, and a timeout or any error kills its whole tree."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # on Windows a dying child may hold it
            reply_path = Path(tmp) / REPLY_FILE
            if self._custom_agent and not instructions:
                (Path(tmp) / INSTRUCTIONS_FILE).write_text(CODEX_INSTRUCTIONS, encoding="utf-8")
            command = self.command(str(reply_path), fork=fork, resume=resume, keep=keep, instructions=instructions)
            try:
                p = subprocess.Popen(
                    command, cwd=tmp, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", **proc.NEW_GROUP,
                )
            except OSError as e:
                raise RunnerError(f"could not start codex: {e}") from e
            with proc.tracked(p):
                try:
                    stdout, stderr = p.communicate(input=prompt, timeout=self._config.timeout_s + KILL_GRACE_S)
                except subprocess.TimeoutExpired:
                    _stop(p)
                    raise RunnerError(
                        f"codex timed out after {math.ceil(self._config.timeout_s)} seconds", reason="timeout",
                    ) from None
                except BaseException:
                    _stop(p)
                    raise
            reply = reply_path.read_text(encoding="utf-8", errors="replace") if reply_path.exists() else None
        return stdout, stderr, p.returncode, reply

    def _reset_s(self) -> int | None:
        """Seconds until Codex can be called again: the latest reset among the used-up limits (a used-up weekly limit
        outlasts the five-hour one), read from Codex's usage. None when that read fails or no limit is used up,
        so the quota gate falls back to its own wait limit as before."""
        # ponytail: "used up" is 0% left as Codex reports it; a hit just under 100% used reads as unknown.
        try:
            groups = self._usage(self._codex_path or "")
        except UsageReadError:
            return None
        now = datetime.now(UTC)
        # a reset already past is stale usage: waiting 0 s would only meet the quota again
        resets = [l.resets_at for g in groups for l in g.limits
                  if l.remaining_percent == 0 and l.resets_at and l.resets_at > now]
        return math.ceil((max(resets) - now).total_seconds()) if resets else None

    def _open_base(self, prompt: str) -> Base:
        stdout, stderr, code, _ = self._run(prompt, keep=True)
        session, usage = _session_id(stdout), _usage(stdout)
        if code != 0 or not session or not usage:
            raise _error("codex could not open a base session", _turn_error(stdout) or stderr or stdout, prompt)
        return Base(self._codex_path or "", session, usage)

    def _ask(self, req: ChunkRequest, prompt: str) -> tuple[str, str, int, str | None, dict]:
        """One call: forked from a base session holding the shared start of the prompt when there is one, else (and
        when the fork fails) the whole prompt in one message."""
        if req.stable_chars >= MIN_SHARED_CHARS:
            shared = f"{req.system}\n\n{req.user[:req.stable_chars]}{BASE_ENDING}"
            key = (self._codex_path, self.model, self._config.reasoning, self._custom_agent, shared)
            try:
                base, opened = self._sessions.lease(key, lambda: self._open_base(shared), self._clock())
            except RunnerError as e:
                if proc.is_cancelled():
                    raise
                logger.warning("codex calls go out whole: %s", e)
                base = None
            if base is not None:
                stdout, stderr, code, reply = self._run(req.user[req.stable_chars:].lstrip(), fork=base.session)
                if code == 0 or proc.is_cancelled() or QUOTA_TEXT in f"{stderr}\n{stdout}".lower():
                    usage = _usage(stdout)
                    # the call that opened the base carries its tokens, so run totals stay whole
                    return stdout, stderr, code, reply, usage if opened else _less(usage, base.usage)
                logger.warning("%s", _error("codex fork failed, calls go out whole", _turn_error(stdout) or stderr or stdout, prompt))
                self._sessions.close(key, self._clock())
        stdout, stderr, code, reply = self._run(prompt)
        return stdout, stderr, code, reply, _usage(stdout)

    def checked(self, stdout: str, stderr: str, code: int, reply: str | None, prompt: str, elapsed: float) -> str:
        """The reply of a finished call, or the error it ended in. A refusal that holds a `{` is left to the caller's
        parser, because the model may have answered some of the lines."""
        reason: Reason = "timeout" if elapsed >= self._config.timeout_s else "failed"
        if QUOTA_TEXT in f"{stderr}\n{stdout}".lower():
            error = _error("codex quota reached", stderr or stdout, prompt, reason="quota")
            error.reset_s = self._reset_s()
            raise error
        if code != 0:
            raise _error(f"codex exited with code {code}", _turn_error(stdout) or stderr or stdout, prompt, reason=reason)
        if reply is None or not reply.strip():
            raise _error("codex returned an empty response", stderr, prompt, reason=reason)
        if "{" not in reply and REFUSAL.match(reply.strip()):
            raise _unusable(reply, prompt)
        return reply

    def translate(self, req: ChunkRequest, on_retry: RetryHook | None = None) -> RunnerResult:
        prompt = f"{req.system}\n\n{req.user}"
        if self._guard and is_explicit(prompt):
            raise guard_error("codex")
        if self._codex_path is None:
            raise RunnerError(NO_CODEX)
        started = self._clock()
        stdout, stderr, code, reply, usage = self._ask(req, prompt)
        finished = self._clock()
        reply = self.checked(stdout, stderr, code, reply, prompt, finished - started)
        try:
            replies = parse_reply(reply, req.line_ids, review=req.review, note_optional=req.note_optional, restore=req.restore)
        except InvalidReply as exc:
            replies, diagnostic_reason = {}, str(exc)
        else:
            diagnostic_reason = None
        if not replies:
            raise _unusable(reply, prompt, diagnostic_reason)
        return RunnerResult(
            replies=replies,
            tokens_in=usage.get("input_tokens"),
            tokens_out=usage.get("output_tokens"),
            tokens_cached=usage.get("cached_input_tokens"),
            latency_ms=round((finished - started) * 1000),
            model=self.model,
            diagnostic_response=reply[:DIAGNOSTIC_MAX],
            diagnostic_reason=diagnostic_reason,
        )
