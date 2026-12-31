"""Tsumugi.exe's own script: release.sh puts it in app\\python\\, and Tsumugi.exe (host.rs) runs it.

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
    from app.core.config import make_data_dir  # app\\backend\\app, on sys.path through python313._pth

    app = Path(sys.executable).parent / "app"
    # a program of its own: Windows gives a hidden console only to one that is not windowless like Tsumugi.exe
    python = app / "python" / "TsumugiServer.exe"
    if not python.exists():
        show_error(f"{python} is missing. An antivirus may have removed it: allow the Tsumugi folder there, then replace the app folder with the zip's.")
        return 1
    try:
        data = make_data_dir()
    except SystemExit as e:
        show_error(str(e))
        return 1
    command = [str(python), str(app / "backend" / "main.py"), "--tray", *sys.argv[1:]]
    return run(command, data / "tsumugi.log", show_error)


if __name__ == "__main__":
    try:
        code = start()
    except Exception:
        show_error(traceback.format_exc()[-SHOWN_CHARS:])
        code = 1
    sys.exit(code)
