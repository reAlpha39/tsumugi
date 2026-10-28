"""Child processes that must not outlive the server or a Stop: started in their own process group, killed with
everything they started, and killed at exit when still running."""

import atexit
import logging
import os
import signal
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from threading import Event, Lock

# Its own process group, so kill_tree reaches every tool the process started.
NEW_GROUP = (
    {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {"start_new_session": True}
)
Owner = tuple[str, int]
current_owner: ContextVar[Owner | None] = ContextVar("current_owner", default=None)
_cancelled: ContextVar[Event | None] = ContextVar("owner_cancelled", default=None)
_live_lock = Lock()

# The processes running now. In its own group, a process never gets the server's Ctrl+C, so the server kills them as
# it exits.
# ponytail: a server crash still leaves them running; storing the PID on the job and killing it at start would cover it.
_live: dict[subprocess.Popen, Owner | None] = {}
logger = logging.getLogger(__name__)


def kill_tree(proc: subprocess.Popen) -> None:
    """Kills the process and every tool it started, which would otherwise outlive a Stop or the timeout."""
    if sys.platform == "win32":
        args = ["taskkill", "/T", "/F", "/PID", str(proc.pid)]
        done = subprocess.run(args, capture_output=True, text=True, errors="replace")
        if done.returncode and proc.poll() is None:  # a failure other than "it already exited"
            raise OSError(f"taskkill failed: {(done.stderr or done.stdout).strip()}")
    else:
        with suppress(ProcessLookupError):  # the whole group already ended
            os.killpg(proc.pid, signal.SIGKILL)  # start_new_session made the process its group's leader


@contextmanager
def owned_by(owner: Owner, cancelled: Event | None = None) -> Iterator[None]:
    """Sets the job that owns processes started in this block, for kill_owned."""
    token = current_owner.set(owner)
    cancel_token = _cancelled.set(cancelled)
    try:
        yield
    finally:
        _cancelled.reset(cancel_token)
        current_owner.reset(token)


def _kill_logged(proc: subprocess.Popen) -> None:
    """Never raises: one failed kill is logged and does not spare the others."""
    try:
        kill_tree(proc)
    except Exception:
        logger.exception("could not stop the process (pid %s)", getattr(proc, "pid", None))


@contextmanager
def tracked(proc: subprocess.Popen) -> Iterator[None]:
    """Keeps the process in the live dict, so the server kills it as it exits, until the block ends."""
    with _live_lock:
        _live[proc] = current_owner.get()
        cancelled = _cancelled.get()
        doomed = cancelled is not None and cancelled.is_set()
    # A kill can hang (taskkill has no timeout), so it never runs under the lock. The owner's Stop sets its Event
    # before kill_owned looks, so a process registered after that look finds the Event set here.
    if doomed and proc.poll() is None:
        _kill_logged(proc)
    try:
        yield
    finally:
        with _live_lock:
            if proc.poll() is not None:
                _live.pop(proc, None)


def kill_owned(owner: Owner) -> None:
    """Kills every running process started by this job. Keeps no memory of the owner."""
    with _live_lock:
        doomed = [proc for proc, proc_owner in _live.items() if proc_owner == owner and proc.poll() is None]
    for proc in doomed:
        _kill_logged(proc)


def kill_live() -> None:
    """Run at exit: kills every tracked process still running. Never raises, so one failure does not spare the
    others."""
    for proc in list(_live):
        if proc.poll() is not None:
            continue
        try:
            kill_tree(proc)
        except Exception:
            logger.exception("could not stop the process (pid %s) as the server exits", proc.pid)


atexit.register(kill_live)
