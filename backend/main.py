import argparse
import atexit
import http.client
import logging
import os
import re
import socket
import sys
import webbrowser

import uvicorn

from app.core.config import load_settings
from app.main_app import create_app

_TOKEN_IN_LOG = re.compile(r"token=[^&\s\"']+")
_PAGE_TITLE = b"<title>Game Translator</title>"  # frontend/index.html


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
        return _PAGE_TITLE in conn.getresponse().read()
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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Game Translator server")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args(argv)

    from app.core.proc import kill_orphans
    from app.db.session import mark_server_process

    s = load_settings()
    local = local_url(s.port, s.access_token)
    # before kill_orphans, which would end the agents of a server that is already running
    running = tsumugi_answers(s.port)
    if running:
        print(f"Tsumugi is already running: {local}")
        if not args.no_browser:
            webbrowser.open(local)
        return
    if running is False:
        sys.exit(f"Port {s.port} is used by another program, or by a Tsumugi that does not respond. Close it and start again.")
    kill_orphans()
    mark_server_process()
    print(f"Open this on this computer: {local}")
    for url in lan_urls(s.port, s.access_token):
        print(f"Open this on another device on your network: {url}")
    print("Windows Firewall may ask for access: allow Private networks only.")
    if not args.no_browser:
        webbrowser.open(local)
    logging.getLogger("uvicorn.access").addFilter(RedactTokenFilter())
    # pinned: the FORWARDED_ALLOW_IPS env var must not make X-Forwarded-For (and so the host-only checks) spoofable
    serve(uvicorn.Config(create_app(s), host=s.bind_host, port=s.port, forwarded_allow_ips="127.0.0.1"))


if __name__ == "__main__":
    main()
    end_process()
