"""Route review's conversations: what all have in common, and those of Codex. There a route opens a session with its
long start (rules, style guide, story so far) and every message resumes it, so the start is read from Codex's cache.
Routes with the same start do not share one: a fork that is saved, as a route's has to be, gets a cache of its own and
pays for the whole start again."""

import atexit
import tempfile
from collections.abc import Callable, Iterable
from pathlib import Path
from threading import Lock

from app.core import proc
from app.core.codex import NO_CODEX
from app.translation.codex_runner import (
    BASE_ENDING,
    CODEX_INSTRUCTIONS,
    INSTRUCTIONS_FILE,
    CodexRunner,
    _error,
    _less,
    _session_id,
    _unusable,
    _usage,
)
from app.translation.codex_sessions import IDLE_S, Base, delete_session
from app.translation.explicit import guard_error, is_explicit
from app.translation.runners import DIAGNOSTIC_MAX, ChunkRequest, RetryHook, Runner, RunnerError, RunnerResult


class SessionStale(Exception):
    """The conversation cannot go on, or not at its price: Codex drops a session from its cache when it sits idle, and
    agy loses one with its process. Not a RunnerError, because the message did not fail: the caller starts a new
    session. The text says why, for the log."""


class StartFailed(RunnerError):
    """The start got no answer, so there is no session to send the message in."""

    def __init__(self, cause: RunnerError):
        super().__init__(str(cause), reason=cause.reason, detail=cause.detail,
                         diagnostic_response=cause.diagnostic_response, diagnostic_reason=cause.diagnostic_reason,
                         guarded=cause.guarded)
        self.is_refused = cause.reason == "blocked"


def joined(req: ChunkRequest) -> str:
    return f"{req.system}\n\n{req.user}" if req.system else req.user


class Conversation:
    """One route's conversation. To the pipeline it is a runner, so quota, pause and failures work as for any other."""

    def __init__(self, runner: Runner):
        self._runner = runner
        self.author = runner.author
        self.name = runner.name
        self.model = runner.model
        self.max_concurrency = runner.max_concurrency
        self.chunk_size = runner.chunk_size

    def check_idle(self) -> None:
        """Raises SessionStale when the next message needs a new session."""

    def close(self) -> None:
        """Gives back what the conversation holds."""


def _check(runner: CodexRunner, text: str) -> None:
    """What `CodexRunner.translate` refuses before it starts a process."""
    if runner._guard and is_explicit(text):
        raise guard_error("codex")
    if runner._codex_path is None:
        raise RunnerError(NO_CODEX)


class RunSessions:
    """Every session Codex saved for one run, and the instructions file they all read. `close` it when the routes are
    done: that deletes them."""

    def __init__(self, delete: Callable[[Base], None] = delete_session):
        self._delete = delete
        self._lock = Lock()  # never held while a process runs
        self._saved: dict[str, Base] = {}
        self._closed = False
        self._folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        file = Path(self._folder.name).resolve() / INSTRUCTIONS_FILE
        file.write_text(CODEX_INSTRUCTIONS, encoding="utf-8")
        self.instructions = str(file)  # absolute: a resumed session reads the path of its first call again
        atexit.register(self._at_exit)

    def _at_exit(self) -> None:
        """Exit hooks run last registered first, so this one comes before the one that kills the running processes: a
        Codex still at work would write its session again after it was deleted."""
        proc.kill_live()
        self.close()

    def check_open(self) -> None:
        with self._lock:
            if self._closed:
                raise RunnerError("the run's Codex sessions are closed")

    def remember(self, session: Base) -> None:
        """A session Codex saved on disk, to be deleted by `close`; at once when that has already run."""
        with self._lock:
            if not self._closed:
                self._saved[session.session] = session
                return
        self._delete(session)

    def forget(self, sessions: Iterable[str]) -> None:
        with self._lock:
            gone = [self._saved.pop(s) for s in sessions if s in self._saved]
        for session in gone:
            self._delete(session)

    def close(self) -> None:
        """Deletes every session and the instructions file. Does not wait for a call that is still out: at server exit
        that call never comes back."""
        atexit.unregister(self._at_exit)
        with self._lock:
            self._closed = True
            sessions = list(self._saved)
        self.forget(sessions)
        self._folder.cleanup()


class RouteSession(Conversation):
    """One route's conversation with Codex. Used by one thread."""

    def __init__(self, runner: CodexRunner, start: str, saved: RunSessions):
        super().__init__(runner)
        self._start = start
        self._saved = saved
        self._session: str | None = None  # holds the start, and every message goes on in it
        self._opened: list[str] = []  # that one, and those whose start failed or waited too long
        self._is_answered = False  # a message was, not only the start
        self._total: dict = {}  # the whole session's tokens, as Codex reported them with the last message's answer
        self._last_end = 0.0

    def _is_idle(self) -> bool:
        return self._runner._clock() - self._last_end > IDLE_S

    def check_idle(self) -> None:
        if self._is_answered and self._is_idle():
            raise SessionStale(f"the session waited more than {IDLE_S // 60} minutes")

    def translate(self, req: ChunkRequest, on_retry: RetryHook | None = None) -> RunnerResult:
        """Sends the request as the next message. An error leaves the conversation usable: the next message goes on in
        the same session."""
        message = joined(req)
        _check(self._runner, message)
        self.check_idle()
        if self._session is None or self._is_idle():  # idle here: the start waited for its first message
            self._open()
        began = self._runner._clock()
        reply, stdout = self._send(message)
        ended = self._runner._clock()
        try:
            replies = req.parse(reply, req.line_ids)
        except RunnerError as e:
            raise _unusable(reply, message, str(e)) from e
        usage = _usage(stdout)
        own = _less(usage, self._total)  # with the first answer the start's tokens too, so the run's total stays whole
        self._is_answered, self._total = True, usage or self._total
        return RunnerResult(
            replies=replies,
            tokens_in=own.get("input_tokens"),
            tokens_out=own.get("output_tokens"),
            tokens_cached=own.get("cached_input_tokens"),
            latency_ms=round((ended - began) * 1000),
            model=self.model,
            diagnostic_response=reply[:DIAGNOSTIC_MAX],
        )

    def _open(self) -> None:
        """A session with the start alone: a start that fails is then told from a message that does."""
        self._session = None
        prompt = f"{self._start}{BASE_ENDING}"
        try:
            _check(self._runner, self._start)
            _, stdout = self._send(prompt)
            session = _session_id(stdout)
            if not session:
                raise _error("codex could not open a session", stdout, prompt)
        except RunnerError as e:
            if e.reason == "quota":  # to be waited out, not a start that failed
                raise
            raise StartFailed(e) from e
        self._session = session

    def _send(self, prompt: str) -> tuple[str, str]:
        """One call, in the session when there is one: the reply, and what Codex printed."""
        runner = self._runner
        self._saved.check_open()
        began = runner._clock()
        is_read = True
        try:
            stdout, stderr, code, reply = runner._run(
                prompt, resume=self._session, keep=True, instructions=self._saved.instructions)
            ended = runner._clock()
            if self._session is None and (session := _session_id(stdout)):
                self._opened.append(session)  # before anything can fail: a failed start left its file too
                self._saved.remember(Base(runner._codex_path or "", session, {}))
            return runner.checked(stdout, stderr, code, reply, prompt, ended - began), stdout
        except RunnerError as e:
            is_read = e.reason != "quota"  # refused before the model ran: the cache grew older all the same
            raise
        finally:
            if is_read:
                self._last_end = runner._clock()

    def close(self) -> None:
        self._saved.forget(self._opened)
