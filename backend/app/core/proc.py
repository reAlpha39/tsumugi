"""Child processes that must not outlive the server or a Stop: started in their own process group, killed with
everything they started, and killed at exit when still running."""

import atexit
import hashlib
import json
import logging
import os
import signal
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from pathlib import Path
from threading import Event, Lock
from time import sleep

# Its own process group, so kill_tree reaches every tool the process started.
NEW_GROUP = (
    {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {"start_new_session": True}
)
Owner = tuple[str, int]


class ToolStillRunning(OSError):
    """A process could not be killed: cleanup must not remove the files it holds."""


current_owner: ContextVar[Owner | None] = ContextVar("current_owner", default=None)
_cancelled: ContextVar[Event | None] = ContextVar("owner_cancelled", default=None)
_live_lock = Lock()
_cancel_lock = Lock()
_cancel_events: dict[Owner, Event] = {}
_cancel_callbacks: dict[Owner, list[Callable[[], None]]] = {}
_call_lock = Lock()
_calls: Counter[Owner] = Counter()  # runner calls in flight per job
closing = Event()  # the server is exiting: no worker may go on to its next tool

# The processes running now. In its own group, a process never gets the server's Ctrl+C, so the server kills them as
# it exits. Live PIDs are saved to a file so a server crash or console close can be cleaned on next start.
_live: dict[subprocess.Popen, Owner | None] = {}
logger = logging.getLogger(__name__)


def _pid_file() -> Path:
    from app.core.config import config_dir

    # not in the data folder: after a move to another computer these numbers belong to other programs
    name = hashlib.sha1(str(config_dir().absolute()).encode()).hexdigest()[:12]
    return Path(tempfile.gettempdir()) / f"tsumugi-{name}-pids.json"


def _sync_pids_locked() -> None:
    try:
        pids = [proc.pid for proc in _live if getattr(proc, "pid", None) is not None and proc.poll() is None]
        path = _pid_file()
        if pids:
            path.write_text(json.dumps(pids), encoding="utf-8")
        elif path.exists():
            path.unlink(missing_ok=True)
    except Exception:
        pass


def kill_tree_by_pid(pid: int) -> None:
    """Kills a process tree by PID (used when cleaning up orphaned processes)."""
    if sys.platform == "win32":
        args = ["taskkill", "/T", "/F", "/PID", str(pid)]
        subprocess.run(args, capture_output=True, text=True, errors="replace")
    else:
        with suppress(ProcessLookupError):
            os.killpg(pid, signal.SIGKILL)


def kill_tree(proc: subprocess.Popen) -> None:
    """Kills the process and every tool it started, which would otherwise outlive a Stop or the timeout."""
    if sys.platform == "win32":
        args = ["taskkill", "/T", "/F", "/PID", str(proc.pid)]
        done = subprocess.run(args, capture_output=True, text=True, errors="replace")
        if done.returncode and proc.poll() is None:  # a failure other than "it already exited"
            raise OSError(f"taskkill failed: {(done.stderr or done.stdout).strip()}")
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)  # start_new_session made the process its group's leader
        except ProcessLookupError:  # the whole group already ended
            pass
        except PermissionError:  # macOS says this of a group whose last process ended but was not waited for yet
            if proc.poll() is None:
                raise


@contextmanager
def owned_by(owner: Owner, cancelled: Event | None = None) -> Iterator[None]:
    """Sets the job that owns processes and network clients started in this block, for kill_owned."""
    if cancelled is None:
        with _cancel_lock:
            cancelled = _cancel_events.setdefault(owner, Event())
    token = current_owner.set(owner)
    cancel_token = _cancelled.set(cancelled)
    try:
        yield
    finally:
        _cancelled.reset(cancel_token)
        current_owner.reset(token)


def is_cancelled() -> bool:
    """True if the current owner block was signalled to cancel."""
    evt = _cancelled.get()
    return evt is not None and evt.is_set()


@contextmanager
def on_cancelled(callback: Callable[[], None]) -> Iterator[None]:
    """Registers a callback (e.g. closing an HTTP client) to fire if the current owner is stopped."""
    owner = current_owner.get()
    if owner is None:
        yield
        return
    with _cancel_lock:
        evt = _cancelled.get()
        already = evt is not None and evt.is_set()
        if not already:
            _cancel_callbacks.setdefault(owner, []).append(callback)
    if already:
        try:
            callback()
        except Exception:
            pass
    try:
        yield
    finally:
        with _cancel_lock:
            cbs = _cancel_callbacks.get(owner)
            if cbs and callback in cbs:
                cbs.remove(callback)


@contextmanager
def _counted(step: int) -> Iterator[None]:
    owner = current_owner.get()
    if owner is None:
        yield
        return
    with _call_lock:
        _calls[owner] += step
    try:
        yield
    finally:
        with _call_lock:
            _calls[owner] -= step
            if not _calls[owner]:
                del _calls[owner]


def calling():
    """Counts a runner call of the current owner as in flight until the block ends."""
    return _counted(1)


def between_tries():
    """Inside `calling`: nothing is out while the call waits for its next try."""
    return _counted(-1)


def in_flight(owner: Owner | None) -> bool:
    """Whether a runner call of this job is out, so a paused job still has work running."""
    with _call_lock:
        return _calls[owner] > 0


def drop_owner(owner: Owner) -> None:
    """Discards memory of an owner after a run finishes."""
    with _cancel_lock:
        _cancel_events.pop(owner, None)
        _cancel_callbacks.pop(owner, None)


def drop_all_owners() -> None:
    """For a changed workspace, whose projects may reuse the old one's names and job ids. Nothing may be running."""
    with _cancel_lock:
        _cancel_events.clear()
        _cancel_callbacks.clear()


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
        doomed = closing.is_set() or (cancelled is not None and cancelled.is_set())
        _sync_pids_locked()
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
            _sync_pids_locked()
        if closing.is_set():
            Event().wait()  # for ever: the process ends at any moment


def kill_owned(owner: Owner) -> None:
    """Kills every running process and aborts in-flight clients started by this job."""
    with _cancel_lock:
        if (evt := _cancel_events.get(owner)) is not None:
            evt.set()
        callbacks = list(_cancel_callbacks.get(owner, []))
    for cb in callbacks:
        try:
            cb()
        except Exception:
            pass
    with _live_lock:
        doomed = [proc for proc, proc_owner in _live.items() if proc_owner == owner and proc.poll() is None]
    for proc in doomed:
        _kill_logged(proc)


def kill_live() -> None:
    """Run at exit: kills every tracked process still running. Never raises, so one failure does not spare the
    others."""
    with _live_lock:
        procs = list(_live)
    for proc in procs:
        if proc.poll() is not None:
            continue
        try:
            kill_tree(proc)
        except Exception:
            logger.exception("could not stop the process (pid %s) as the server exits", getattr(proc, "pid", None))
    with _live_lock:
        _sync_pids_locked()


def kill_orphans() -> None:
    """Kills any child processes left behind by a previous dead server instance."""
    try:
        path = _pid_file()
        if not path.is_file():
            return
        try:
            pids = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pids = []
        path.unlink(missing_ok=True)
        for pid in pids:
            if isinstance(pid, int):
                try:
                    kill_tree_by_pid(pid)
                except Exception:
                    pass
    except Exception:
        logger.exception("could not reap orphaned processes")


def _console_ctrl_handler(ctrl_type: int) -> bool:
    # 0: CTRL_C_EVENT, 1: CTRL_BREAK_EVENT, 2: CTRL_CLOSE_EVENT
    # 5: CTRL_LOGOFF_EVENT, 6: CTRL_SHUTDOWN_EVENT
    if ctrl_type in (2, 5, 6):
        kill_live()
    return False


def kill_console() -> None:
    """Kills every other process on this server's hidden console. That includes the tools started outside `tracked`,
    which end with a terminal when it is closed. A game has no console, so it keeps running."""
    if sys.platform != "win32":
        return
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32")
    if kernel32.GetConsoleWindow():  # a real terminal, which holds the user's own programs
        return
    pids = (ctypes.c_ulong * 1024)()
    for _ in range(100):  # a worker thread may start one more tool meanwhile
        others = [pid for pid in pids[:kernel32.GetConsoleProcessList(pids, len(pids))] if pid != os.getpid()]
        if not others:
            return
        for pid in others:
            with suppress(OSError):  # it has just ended
                os.kill(pid, signal.SIGTERM)
        sleep(0.05)


def _install_console_ctrl_handler() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        handler_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_uint)
        global _ctrl_handler_ref
        _ctrl_handler_ref = handler_type(_console_ctrl_handler)
        ctypes.windll.kernel32.SetConsoleCtrlHandler(_ctrl_handler_ref, True)
    except Exception:
        logger.exception("could not install console ctrl handler")


_ctrl_handler_ref = None
_install_console_ctrl_handler()

atexit.register(kill_live)
