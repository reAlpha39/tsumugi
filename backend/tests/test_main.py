import io
import logging
import os
import socket

from uvicorn.logging import AccessFormatter

from frontend_stale import is_stale
from main import RedactTokenFilter, lan_urls, local_url, main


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
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [])
    monkeypatch.setattr("uvicorn.run", lambda app, host, port, **kw: ran.update(host=host, port=port, **kw))
    monkeypatch.setattr("webbrowser.open", lambda url: ran.update(url=url))
    main([])
    out = capsys.readouterr().out
    assert "Private networks only" in out and ran["host"] == "0.0.0.0" and ran["forwarded_allow_ips"] == "127.0.0.1" and ran["url"].startswith("http://127.0.0.1:8765/?token=")


def test_main_no_browser(monkeypatch):
    ran = {}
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
