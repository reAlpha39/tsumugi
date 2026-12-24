"""Tsumugi.exe's own script: release.sh puts it in the exe as __main__.py, and the bundled pythonw.exe runs it.

It starts the server with a console nobody sees. The tools the server starts share that console, so none of them opens
a window. Then it waits for the server, to show why one failed.
"""
import ctypes
import subprocess
import sys
import traceback
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

LOG_LIMIT = 1_000_000
SHOWN_CHARS = 1500
CREATE_NO_WINDOW = 0x08000000


def run(command: list[str], log: Path, show: Callable[[str], None]) -> int:
    """Runs the server until it ends and returns its exit code; `show` gets the end of what a failed one wrote."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with suppress(OSError):  # no log yet, or a running Tsumugi still writes to it
        if log.stat().st_size > LOG_LIMIT:
            log.replace(log.with_name("tsumugi.old.log"))
    with log.open("ab") as out:
        start = out.tell()
        code = subprocess.call(command, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                               creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    if code:
        said = log.read_bytes()[start:].decode("utf-8", "replace").strip()
        show(f"Tsumugi could not run.\n\n{said[-SHOWN_CHARS:]}\n\nLog: {log}")
    return code


def show_error(text: str) -> None:
    user32 = ctypes.windll.user32
    if not user32.GetSystemMetrics(0x2000):  # SM_SHUTTINGDOWN: Windows ended the server, not a failure
        user32.MessageBoxW(None, text, "Tsumugi", 0x10 | 0x10000)  # MB_ICONERROR | MB_SETFOREGROUND


def start() -> int:
    from app.core.config import config_dir  # backend/app, on sys.path through python313._pth

    python = Path(sys.executable).with_name("python.exe")
    server = python.parents[1] / "backend" / "main.py"
    return run([str(python), str(server), "--tray", *sys.argv[1:]], config_dir() / "tsumugi.log", show_error)


if __name__ == "__main__":
    try:
        code = start()
    except Exception:
        show_error(traceback.format_exc()[-SHOWN_CHARS:])
        code = 1
    sys.exit(code)
