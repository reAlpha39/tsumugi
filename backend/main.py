import argparse
import atexit
import http.client
import logging
import os
import re
import socket
import sys
import threading
import time
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import IO

import uvicorn
from fastapi import FastAPI

from app import tray
from app.core.config import LOCK_FILE, SETTINGS_FILE, Settings, config_dir, load_settings, make_data_dir
from app.core.old_data import copy_old_data
from app.main_app import create_app

_TOKEN_IN_LOG = re.compile(r"token=[^&\s\"']+")
# frontend/index.html, and the title of builds until 2026-12-31, one of which may still run
_PAGE_TITLES = (b"<title>Tsumugi</title>", b"<title>Game Translator</title>")
# pinned: the FORWARDED_ALLOW_IPS env var must not make X-Forwarded-For (and so the host-only checks) spoofable
_TRUSTED_PROXY = "127.0.0.1"

_START_WAIT_S = 15  # how long a start waits for another one that still comes up or goes down

# --tray
_GRACE_S = 3  # what Quit gives open requests; an open job stream would never end by itself
_QUIT_LIMIT_S = 15  # Quit ends the process by then, whatever still hangs


class RedactTokenFilter(logging.Filter):
    """The access log would record the token from `/?token=...` requests; it must never reach a log."""

    def filter(self, record: logging.LogRecord) -> bool:
        # keep msg and the args tuple shape: uvicorn's AccessFormatter unpacks record.args
        if isinstance(record.args, tuple):
            record.args = tuple(_TOKEN_IN_LOG.sub("token=***", a) if isinstance(a, str) else a for a in record.args)
        return True


def local_url(port: int, token: str) -> str:
    return f"http://127.0.0.1:{port}/?token={token}"


def lan_urls(port: int, token: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:  # e.g. gaierror: macOS often cannot resolve its own hostname
        return []
    ips = dict.fromkeys(info[4][0] for info in infos if not info[4][0].startswith("127."))
    return [f"http://{ip}:{port}/?token={token}" for ip in ips]


def tsumugi_answers(port: int) -> bool | None:
    """Whether the program on this port is Tsumugi; None when the port is free."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=0.5)
    try:
        conn.connect()
    except OSError:
        return None
    try:
        conn.sock.settimeout(5)
        conn.request("GET", "/")
        page = conn.getresponse().read()
        return any(title in page for title in _PAGE_TITLES)
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


class Server(uvicorn.Server):
    """A page that follows a run holds a stream open, and uvicorn waits for it before it stops."""

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        self.config.app.state.sessions.clear()  # a job stream ends with its session
        await super().shutdown(sockets)


def serve(config: uvicorn.Config) -> None:
    server = Server(config)
    try:
        server.run()
    except KeyboardInterrupt:  # uvicorn raises the Ctrl+C again once it has stopped
        pass
    if not server.started:
        sys.exit(3)  # as uvicorn.run does, so start.bat keeps its window open


def end_process() -> None:
    """A normal exit first lets every worker pool work off its queue, so a run would go on after the server stopped."""
    from app.core import proc

    proc.closing.set()
    try:
        atexit._run_exitfuncs()  # os._exit skips them; they end the running tools
        sys.stdout.flush()
    finally:
        os._exit(0)


def lan_link(host: str, port: int, token: str) -> str | None:
    """The link for another device: by the address this computer reaches its network with, not a virtual adapter's."""
    if host == "localhost" or host.startswith("127."):
        return None
    if host != "0.0.0.0":
        return f"http://{host}:{port}/?token={token}"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))  # a documentation address; connecting a UDP socket sends nothing
            return f"http://{probe.getsockname()[0]}:{port}/?token={token}"
        except OSError:  # no default route
            return next(iter(lan_urls(port, token)), None)


def joined_running(s: Settings, open_browser: bool) -> bool:
    """Opens the Tsumugi that already serves this port. False when the port is free; another program on it ends the
    start."""
    running = tsumugi_answers(s.port)
    if running is False:
        sys.exit(f"Port {s.port} is used by another program, or by a Tsumugi that does not respond. Close it and start again.")
    if running and open_browser:
        webbrowser.open(local_url(s.port, s.access_token))
    return bool(running)


def take_data(open_browser: bool) -> IO[bytes] | None:
    """The lock on the data folder, to hold until this process ends. None when a running server holds it, which is
    then opened: it has the same data. Comes before the settings are read, or two first starts would each make their own
    token, and before kill_orphans, which would end the agents of the running server."""
    path = make_data_dir() / LOCK_FILE
    deadline = time.monotonic() + _START_WAIT_S
    while not (lock := tray.hold_lock(path)):
        if (config_dir() / SETTINGS_FILE).exists() and joined_running(load_settings(), open_browser):
            return None
        if time.monotonic() > deadline:
            sys.exit("Tsumugi is still starting or closing. Try again in a moment.")
        time.sleep(0.25)
    return lock


def first_settings(say: Callable[[str], None], ask: Callable[[str], bool]) -> Settings:
    """The settings, for the start that holds the lock. Whatever answers on the port then has other data, even when it
    takes the same token: an older build does, since the copy brings the token along."""
    copy_old_data(say, ask)
    s = load_settings()
    if tsumugi_answers(s.port) is not None:
        sys.exit(f"Port {s.port} is used by another program or another copy of Tsumugi. Close it and start again.")
    return s


def ask_in_terminal(question: str) -> bool:
    if not (sys.stdin and sys.stdin.isatty()):
        sys.exit(question)
    return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")


def log_to(path: Path) -> None:
    """Sends all output to this process's own handle on the log: the one the launcher passed on does not append safely
    while a second start writes. Only the streams are UTF-8; Python's UTF-8 mode would change how tool output is read."""
    path.parent.mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = path.open("a", encoding="utf-8", errors="replace", buffering=1)
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s", force=True)
    logging.getLogger("uvicorn.error").setLevel(logging.INFO)


def tray_menu(app: FastAPI, port: int, quit_server: Callable[[], None]) -> list[tray.Entry]:
    s = app.state.settings  # as it is now: Regenerate token replaces it, while a new port waits for the next start
    link = lan_link(s.bind_host, port, s.access_token)
    return [
        ("Open Tsumugi", lambda: webbrowser.open(local_url(port, s.access_token))),
        ("Copy link for another device", (lambda: tray.copy_text(link)) if link else None),
        ("Open log", lambda: os.startfile(config_dir() / "tsumugi.log")),
        None,
        ("Quit", quit_server),
    ]


def is_busy(app: FastAPI) -> bool:
    from app.db.session import has_live_job

    try:
        return bool(app.state.open_changes) or has_live_job()
    except Exception:
        logging.getLogger(__name__).exception("could not read whether a job runs")
        return True  # ask, rather than stop one unseen


def main_in_tray(open_browser: bool) -> None:
    """Tsumugi.exe's server: it has no window, so an icon near the clock opens, links and stops it. Nothing here may
    print a link: the output is the log, which must not hold the token."""
    from app.core.proc import closing, kill_console, kill_live, kill_orphans
    from app.db.session import mark_server_process

    log_to(config_dir() / "tsumugi.log")
    if not (lock := take_data(open_browser)):
        return
    s = first_settings(tray.tell, tray.confirm)
    kill_orphans()
    mark_server_process()
    app = create_app(s)
    server = Server(uvicorn.Config(
        app, host=s.bind_host, port=s.port, forwarded_allow_ips=_TRUSTED_PROXY, log_config=None, access_log=False,
        timeout_graceful_shutdown=_GRACE_S))

    def kill_tools() -> None:
        kill_live()
        kill_console()

    def quit_server() -> None:
        if is_busy(app) and not tray.confirm("A job or a change is not finished. Quit and stop it?"):
            return
        server.should_exit = True
        # server.run does not return while a request such as a Build works, and a Build ends once its tool is gone
        for seconds, action in ((_GRACE_S + 1, kill_tools), (_QUIT_LIMIT_S, lambda: os._exit(0))):
            timer = threading.Timer(seconds, action)
            timer.daemon = True
            timer.start()

    icon = tray.Tray("Tsumugi", lambda: tray_menu(app, s.port, quit_server), kill_live)

    def show_icon() -> None:
        while not server.started:
            if failed.is_set():
                return
            time.sleep(0.1)
        if open_browser:
            webbrowser.open(local_url(s.port, s.access_token))
        icon.run()

    failed = threading.Event()
    threading.Thread(target=show_icon, daemon=True).start()
    code = 0
    try:
        server.run()
    except SystemExit as e:  # uvicorn has logged why it could not start
        code = e.code or 0
    except Exception:
        logging.getLogger(__name__).exception("the server stopped")
        code = 1
    failed.set()
    icon.remove()
    closing.set()  # no worker may go on to its next tool
    kill_tools()
    # a normal exit would first wait for every worker thread, such as a running model call
    os._exit(code)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Tsumugi server")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    parser.add_argument("--tray", action="store_true", help="Windows: an icon near the clock and a log file instead of a terminal")
    args = parser.parse_args(argv)
    if args.tray:
        main_in_tray(open_browser=not args.no_browser)
        return

    from app.core.proc import kill_orphans
    from app.db.session import mark_server_process

    if not (lock := take_data(open_browser=not args.no_browser)):
        s = load_settings()
        print(f"Tsumugi is already running: {local_url(s.port, s.access_token)}")
        return
    s = first_settings(print, ask_in_terminal)
    local = local_url(s.port, s.access_token)
    kill_orphans()
    mark_server_process()
    print(f"Open this on this computer: {local}")
    for url in lan_urls(s.port, s.access_token):
        print(f"Open this on another device on your network: {url}")
    print("Windows Firewall may ask for access: allow Private networks only.")
    if not args.no_browser:
        webbrowser.open(local)
    logging.getLogger("uvicorn.access").addFilter(RedactTokenFilter())
    serve(uvicorn.Config(create_app(s), host=s.bind_host, port=s.port, forwarded_allow_ips=_TRUSTED_PROXY))


if __name__ == "__main__":
    main()
    end_process()
