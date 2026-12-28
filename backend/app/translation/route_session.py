"""Route review's conversations: what all have in common, and those of Codex. There a base session holds the start that
routes share (rules, style guide, story so far), each route forks it once, and every further message resumes that fork,
so the long start is read from Codex's cache."""

import atexit
import tempfile
from collections.abc import Callable, Iterable
from concurrent.futures import Future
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
    _turn_error,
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
    """The start got no answer, so there is no session to send the message in. Only the caller whose call it was gets
    the reason: a run counts its failures by it, and those who waited for that call saw the same one."""

    def __init__(self, cause: RunnerError, *, is_mine: bool = True):
        super().__init__(str(cause), reason=cause.reason if is_mine else None, detail=cause.detail,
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


class RouteBases:
    """The base sessions of one run, one per start text, and every session Codex saved for the run. `close` it when the
    routes are done: that deletes them all."""

    def __init__(self, delete: Callable[[Base], None] = delete_session):
        self._delete = delete
        self._lock = Lock()  # never held while a process runs
        self._bases: dict[str, Future[Base]] = {}
        self._used: dict[str, float] = {}  # by start text, like `_bases`: when a call last read it
        self._uncounted: set[str] = set()  # bases whose own tokens no answer has carried yet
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

    def open(self, runner: CodexRunner, start: str) -> Base:
        """The base holding `start`, opened when there is none or it sat idle too long. A second caller waits for the
        first one's base, or gets its error; the next call after an error tries again."""
        try:
            _check(runner, start)
        except RunnerError as e:
            raise StartFailed(e) from e
        with self._lock:
            if self._closed:
                raise RunnerError("the run's Codex sessions are closed")
            opening = self._bases.get(start)
            is_mine = opening is None or (opening.done() and runner._clock() - self._used[start] > IDLE_S)
            if is_mine:  # an idle base is deleted by `close`, not here: a fork of it may still be going on
                opening = self._bases[start] = Future()
        if not is_mine:
            return opening.result()
        try:
            base = self._open(runner, start)
        except BaseException as e:
            with self._lock:
                self._bases.pop(start, None)
            if not isinstance(e, RunnerError) or e.reason == "quota":  # every caller has to wait a quota out
                opening.set_exception(e)
                raise
            opening.set_exception(StartFailed(e, is_mine=False))
            raise StartFailed(e) from e
        with self._lock:
            self._used[start] = runner._clock()
            self._uncounted.add(base.session)
        opening.set_result(base)
        return base

    def was_read(self, start: str, at: float) -> None:
        """A fork read the base at `at`, so Codex keeps it in its cache from then on."""
        with self._lock:
            self._used[start] = max(at, self._used.get(start, at))

    def _open(self, runner: CodexRunner, start: str) -> Base:
        prompt = f"{start}{BASE_ENDING}"
        began = runner._clock()
        stdout, stderr, code, reply = runner._run(prompt, keep=True, instructions=self.instructions)
        base = Base(runner._codex_path, _session_id(stdout) or "", _usage(stdout))
        if base.session:  # before anything can fail: a failed opening may leave its file too
            self.remember(base)
        runner.checked(stdout, stderr, code, reply, prompt, runner._clock() - began)
        if not base.session or not base.usage:
            raise _error("codex could not open a base session", _turn_error(stdout) or stderr or stdout, prompt)
        return base

    def counted(self, base: Base) -> dict:
        """The tokens to take off a first answer's total: the base's, or none for the first answer of all, which so
        carries the base's own tokens and keeps the run's total whole."""
        with self._lock:
            if base.session in self._uncounted:
                self._uncounted.discard(base.session)
                return {}
        return base.usage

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
            self._bases.clear()
            sessions = list(self._saved)
        self.forget(sessions)
        self._folder.cleanup()


class RouteSession(Conversation):
    """One route's conversation with Codex. Used by one thread."""

    def __init__(self, runner: CodexRunner, start: str, bases: RouteBases):
        super().__init__(runner)
        self._start = start
        self._bases = bases
        self._session: str | None = None  # the fork every further message resumes
        self._forks: list[str] = []  # that one, and those whose first message failed
        self._total: dict = {}  # the whole session's tokens, as Codex reported them with the last answer
        self._last_end = 0.0

    def check_idle(self) -> None:
        if self._session and self._runner._clock() - self._last_end > IDLE_S:
            raise SessionStale(f"the session waited more than {IDLE_S // 60} minutes")

    def translate(self, req: ChunkRequest, on_retry: RetryHook | None = None) -> RunnerResult:
        """Sends the request as the next message. An error leaves the conversation usable: the next message goes on in
        the same session, or forks the base again when no first message was answered yet."""
        runner = self._runner
        message = joined(req)
        _check(runner, message)
        self.check_idle()
        base = None if self._session else self._bases.open(runner, self._start)
        began = runner._clock()
        is_read = True
        try:
            stdout, stderr, code, reply = runner._run(
                message, fork=base.session if base else None, resume=self._session, keep=True,
                instructions=self._bases.instructions,
            )
            ended = runner._clock()
            session = self._session or _session_id(stdout)
            if base and session:  # before anything can fail: a failed fork left its file too
                self._forks.append(session)
                self._bases.remember(Base(base.codex_path, session, {}))
            reply = runner.checked(stdout, stderr, code, reply, message, ended - began)
        except RunnerError as e:
            is_read = e.reason != "quota"  # refused before the model ran: the cache grew older all the same
            raise
        finally:
            if is_read:
                self._last_end = runner._clock()
                if base:
                    self._bases.was_read(self._start, began)
        try:
            replies = req.parse(reply, req.line_ids)
        except RunnerError as e:
            raise _unusable(reply, message, str(e)) from e
        usage = _usage(stdout)
        before = self._bases.counted(base) if base else self._total
        own = _less(usage, before)
        self._session, self._total = session, usage or before
        return RunnerResult(
            replies=replies,
            tokens_in=own.get("input_tokens"),
            tokens_out=own.get("output_tokens"),
            tokens_cached=own.get("cached_input_tokens"),
            latency_ms=round((ended - began) * 1000),
            model=self.model,
            diagnostic_response=reply[:DIAGNOSTIC_MAX],
        )

    def close(self) -> None:
        """Deletes the route's own sessions; its base may still serve another route."""
        self._bases.forget(self._forks)
