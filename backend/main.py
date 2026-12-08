import argparse
import logging
import re
import socket
import webbrowser

import uvicorn

from app.core.config import load_settings
from app.main_app import create_app

_TOKEN_IN_LOG = re.compile(r"token=[^&\s\"']+")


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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Game Translator server")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args(argv)

    from app.core.proc import kill_orphans
    from app.db.session import mark_server_process

    kill_orphans()
    mark_server_process()
    s = load_settings()
    local = local_url(s.port, s.access_token)
    print(f"Open this on this computer: {local}")
    for url in lan_urls(s.port, s.access_token):
        print(f"Open this on another device on your network: {url}")
    print("Windows Firewall may ask for access: allow Private networks only.")
    if not args.no_browser:
        webbrowser.open(local)
    logging.getLogger("uvicorn.access").addFilter(RedactTokenFilter())
    # pinned: the FORWARDED_ALLOW_IPS env var must not make X-Forwarded-For (and so the host-only checks) spoofable
    uvicorn.run(create_app(s), host=s.bind_host, port=s.port, forwarded_allow_ips="127.0.0.1")


if __name__ == "__main__":
    main()
