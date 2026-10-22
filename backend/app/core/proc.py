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

# Its own process group, so kill_tree reaches every tool the process started.
NEW_GROUP = (
    {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {"start_new_session": True}
)
# The processes running now. In its own group, a process never gets the server's Ctrl+C, so the server kills them as
# it exits.
# ponytail: a server crash still leaves them running; storing the PID on the job and killing it at start would cover it.
_live: set[subprocess.Popen] = set()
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
def tracked(proc: subprocess.Popen) -> Iterator[None]:
    """Keeps the process in the live set, so the server kills it as it exits, until the block ends."""
    _live.add(proc)
    try:
        yield
    finally:
        _live.discard(proc)


def kill_live() -> None:
    """Run at exit: kills every tracked process still running. Never raises, so one failure does not spare the
    others."""
    for proc in list(_live):
        try:
            kill_tree(proc)
        except Exception:
            logger.exception("could not stop the process (pid %s) as the server exits", proc.pid)


atexit.register(kill_live)
