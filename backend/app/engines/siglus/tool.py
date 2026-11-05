"""The `siglus-ssu` command line: one place that builds its argv and keeps its output out of our logs.

Every call is an argument list, never a shell, and the module is run as `python -X utf8 -m siglus_ssu` so it writes
UTF-8 to the pipe (a game path holds Japanese). `PREFIX` is the seam: a test replaces it with a fake CLI.
"""

import importlib.util
import re
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

from app.core import proc as procs
from app.core.tools import TOOL_TIMEOUT_S, ToolMissing

DEFAULT_PREFIX: tuple[str, ...] = (sys.executable, "-X", "utf8", "-m", "siglus_ssu")
PREFIX: list[str] = list(DEFAULT_PREFIX)  # monkeypatchable: a test points this at its fake CLI

# `siglus-ssu` prints the game's encryption key on every call, in lines like `key source try: 00ff`; a `--gei` call also
# prints `path=... inner=暗号.dat angou=<key> exe_el=0x...`, and the rest of that key follows as lines of `0x..` bytes.
_KEY_LINE = "key source"
_ANGOU = "angou="
_KEY_BYTES = re.compile(r"(0x[0-9a-f]{1,2}[\s,]*)+", re.IGNORECASE)  # not a payload row, whose offsets have 8 digits


def command(*args: str) -> list[str]:
    return [*PREFIX, *args]


def ensure_installed() -> None:
    """Fail early, and with the fix, when the package is missing. A replaced `PREFIX` is a fake CLI, so it needs none."""
    if PREFIX == list(DEFAULT_PREFIX) and importlib.util.find_spec("siglus_ssu") is None:
        raise ToolMissing("siglus-ssu is not installed; run pip install -r backend/requirements.txt")


def scrub(lines: Iterable[str]) -> list[str]:
    """The tool's output without its key lines: no output of it reaches a log or an error message otherwise."""
    kept, in_key = [], False
    for line in lines:
        text = line.strip().lower()
        if text.startswith(_KEY_LINE):
            continue
        if _ANGOU in text:
            in_key = True
            continue
        if in_key and _KEY_BYTES.fullmatch(text):
            continue
        in_key = False
        kept.append(line)
    return kept


def run_sync(command: list[str], cwd: Path, timeout: float = TOOL_TIMEOUT_S) -> tuple[int, list[str]]:
    """A `Run` for the build, which is a synchronous route with no job to stop it: the tool is tracked anyway, so a
    server exit kills it, and a call that outlives `timeout` has its process tree killed rather than left running."""
    ensure_installed()  # the build's only way to the tool, so a missing package must not read as a refusal
    proc = subprocess.Popen(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **procs.NEW_GROUP)
    with procs.tracked(proc):
        try:
            output, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            procs.kill_tree(proc)
            proc.communicate()  # reaps it, and closes the pipe the killed tree may still hold
            return -1, [f"timed out after {timeout} s"]
    return proc.returncode, scrub(output.decode("utf-8", errors="replace").splitlines())
