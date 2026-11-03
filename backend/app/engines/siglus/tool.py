"""The `siglus-ssu` command line: one place that builds its argv and keeps its output out of our logs.

Every call is an argument list, never a shell, and the module is run as `python -X utf8 -m siglus_ssu` so it writes
UTF-8 to the pipe (a game path holds Japanese). `PREFIX` is the seam: a test replaces it with a fake CLI.
"""

import importlib.util
import sys
from collections.abc import Iterable

from app.core.tools import ToolMissing

DEFAULT_PREFIX: tuple[str, ...] = (sys.executable, "-X", "utf8", "-m", "siglus_ssu")
PREFIX: list[str] = list(DEFAULT_PREFIX)  # monkeypatchable: a test points this at its fake CLI

# `siglus-ssu` prints the game's encryption key on every call, in lines like `key source try: 00ff`.
_KEY_LINE = "key source"


def command(*args: str) -> list[str]:
    return [*PREFIX, *args]


def ensure_installed() -> None:
    """Fail early, and with the fix, when the package is missing. A replaced `PREFIX` is a fake CLI, so it needs none."""
    if PREFIX == list(DEFAULT_PREFIX) and importlib.util.find_spec("siglus_ssu") is None:
        raise ToolMissing("siglus-ssu is not installed; run pip install -r backend/requirements.txt")


def scrub(lines: Iterable[str]) -> list[str]:
    """The tool's output without its key lines: no output of it reaches a log or an error message otherwise."""
    return [line for line in lines if not line.strip().lower().startswith(_KEY_LINE)]
