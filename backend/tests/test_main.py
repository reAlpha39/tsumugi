import io
import logging
import os
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from uvicorn.logging import AccessFormatter

from frontend_stale import is_stale
from main import RedactTokenFilter, lan_urls, local_url, main, tsumugi_answers


def test_urls(monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("192.168.1.9", 0)), (2, 1, 6, "", ("127.0.0.1", 0)), (2, 1, 6, "", ("192.168.1.9", 0))])
    assert lan_urls(8765, "tok") == ["http://192.168.1.9:8765/?token=tok"]
    assert local_url(8765, "tok") == "http://127.0.0.1:8765/?token=tok"


def test_lan_urls_survive_resolution_error(monkeypatch):
    def boom(*a, **k):
        raise socket.gaierror(8, "nodename nor servname provided")

    monkeypatch.setattr("socket.getaddrinfo", boom)
    assert lan_urls(8765, "tok") == []


def test_frontend_staleness(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src/main.tsx").write_text("x")
    assert is_stale(tmp_path)  # no build yet
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist/index.html").write_text("x")
    os.utime(tmp_path / "src/main.tsx", (1000, 1000))
    os.utime(tmp_path / "dist/index.html", (2000, 2000))
    assert not is_stale(tmp_path)
    os.utime(tmp_path / "src/main.tsx", (3000, 3000))
    assert is_stale(tmp_path)


def test_main_prints_and_runs(monkeypatch, capsys):
    ran = {}
    monkeypatch.setattr("main.tsumugi_answers", lambda port: None)
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [])
    monkeypatch.setattr("uvicorn.run", lambda app, host, port, **kw: ran.update(host=host, port=port, **kw))
    monkeypatch.setattr("webbrowser.open", lambda url: ran.update(url=url))
    main([])
    out = capsys.readouterr().out
    assert "Private networks only" in out and ran["host"] == "0.0.0.0" and ran["forwarded_allow_ips"] == "127.0.0.1" and ran["url"].startswith("http://127.0.0.1:8765/?token=")


def test_main_no_browser(monkeypatch):
    ran = {}
    monkeypatch.setattr("main.tsumugi_answers", lambda port: None)
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [])
    monkeypatch.setattr("uvicorn.run", lambda app, host, port, **kw: ran.update(host=host, **kw))
    monkeypatch.setattr("webbrowser.open", lambda url: ran.update(url=url))
    main(["--no-browser"])
    assert "url" not in ran and ran["host"] == "0.0.0.0"


def test_access_log_redacts_token_through_uvicorn_formatter():
    class RaisingHandler(logging.StreamHandler):
        def handleError(self, record):  # a logging error must fail the test, not print to stderr
            raise

    stream = io.StringIO()
    handler = RaisingHandler(stream)
    handler.setFormatter(AccessFormatter('%(client_addr)s - "%(request_line)s" %(status_code)s', use_colors=False))
    logger = logging.getLogger("test.access")
    logger.propagate = False
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    log_filter = RedactTokenFilter()
    logger.addFilter(log_filter)
    try:
        logger.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4", "GET", "/?token=abc123&x=1", "1.1", 200)
    finally:
        logger.removeHandler(handler)
        logger.removeFilter(log_filter)
    out = stream.getvalue()
    assert "abc123" not in out and "token=***&x=1" in out and out.strip() == '1.2.3.4 - "GET /?token=***&x=1 HTTP/1.1" 200 OK'


@pytest.mark.parametrize("argv, opened", [([], 1), (["--no-browser"], 0)])
def test_a_second_start_opens_the_running_server_and_kills_nothing(monkeypatch, argv, opened):
    """kill_orphans ends the agents of the server in the pid file, so a second double-click must stop before it."""
    calls = []
    monkeypatch.setattr("main.tsumugi_answers", lambda port: True)
    monkeypatch.setattr("app.core.proc.kill_orphans", lambda: calls.append("kill"))
    monkeypatch.setattr("uvicorn.run", lambda *a, **k: calls.append("run"))
    monkeypatch.setattr("webbrowser.open", lambda url: calls.append("open"))
    main(argv)
    assert calls == ["open"] * opened


def test_a_port_another_program_holds_stops_the_start(monkeypatch):
    monkeypatch.setattr("main.tsumugi_answers", lambda port: False)
    monkeypatch.setattr("app.core.proc.kill_orphans", lambda: pytest.fail("killed"))
    with pytest.raises(SystemExit, match="8765"):
        main([])


def _serve(body: bytes):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_tsumugi_answers_tells_our_page_from_another_and_from_nothing():
    page = (Path(__file__).resolve().parents[2] / "frontend" / "index.html").read_bytes()
    ours, other = _serve(page), _serve(b"<title>Router</title>")
    try:
        assert tsumugi_answers(ours.server_port) is True
        assert tsumugi_answers(other.server_port) is False
    finally:
        for server in (ours, other):
            server.shutdown()
            server.server_close()
    assert tsumugi_answers(ours.server_port) is None
