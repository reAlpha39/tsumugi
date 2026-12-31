import io
import logging
import os
import socket
import subprocess
import sys
import threading
import time
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
import uvicorn
from uvicorn.logging import AccessFormatter

from app import tray
from app.core.config import config_dir, load_settings, make_data_dir
from app.core.proc import kill_tree_by_pid
from app.core.security import SESSION_COOKIE
from app.db.models import Job
from frontend_stale import is_stale
from main import RedactTokenFilter, Server, ask_in_terminal, lan_urls, local_url, main, tsumugi_answers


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
    monkeypatch.setattr("main.serve", lambda config: ran.update(vars(config)))
    monkeypatch.setattr("webbrowser.open", lambda url: ran.update(url=url))
    main([])
    out = capsys.readouterr().out
    assert "Private networks only" in out and ran["host"] == "0.0.0.0" and ran["forwarded_allow_ips"] == "127.0.0.1" and ran["url"].startswith("http://127.0.0.1:8765/?token=")


def test_main_no_browser(monkeypatch):
    ran = {}
    monkeypatch.setattr("main.tsumugi_answers", lambda port: None)
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [])
    monkeypatch.setattr("main.serve", lambda config: ran.update(vars(config)))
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
    monkeypatch.setattr("main.serve", lambda config: calls.append("run"))
    monkeypatch.setattr("webbrowser.open", lambda url: calls.append("open"))
    load_settings()
    with tray.hold_lock(make_data_dir() / "tsumugi.lock"):
        main(argv)
    assert calls == ["open"] * opened


@pytest.mark.parametrize("argv", [[], ["--tray"]])
def test_another_copy_on_the_port_ends_the_start(monkeypatch, argv):
    """The lock is free, so what answers has other data: another folder, or an older build with the same token."""
    monkeypatch.setattr("main.log_to", lambda path: None)
    monkeypatch.setattr("main.tsumugi_answers", lambda port: True)
    monkeypatch.setattr("app.core.proc.kill_orphans", lambda: pytest.fail("killed"))
    monkeypatch.setattr("webbrowser.open", lambda url: pytest.fail("opened"))
    with pytest.raises(SystemExit, match="another copy of Tsumugi"):
        main(argv)


def test_the_old_data_is_copied_before_the_settings_are_made(monkeypatch):
    did = []
    monkeypatch.setattr("main.copy_old_data", lambda say, ask: did.append((config_dir() / "settings.json").exists()))
    monkeypatch.setattr("main.tsumugi_answers", lambda port: None)
    monkeypatch.setattr("app.core.proc.kill_orphans", lambda: None)
    monkeypatch.setattr("main.serve", lambda config: did.append("run"))
    main(["--no-browser"])
    assert did == [False, "run"]


@pytest.mark.parametrize("answer, expected", [("y", True), ("Yes", True), ("", False), ("n", False)])
def test_a_question_in_the_terminal(monkeypatch, answer, expected):
    monkeypatch.setattr("sys.stdin", io.StringIO())
    with pytest.raises(SystemExit, match="Really"):  # nobody is there to answer
        ask_in_terminal("Really?")
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda text: answer)
    assert ask_in_terminal("Really?") is expected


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
    older = _serve(b"<title>Game Translator</title>")  # a build from before the new title that still runs
    try:
        assert tsumugi_answers(ours.server_port) is True
        assert tsumugi_answers(older.server_port) is True
        assert tsumugi_answers(other.server_port) is False
    finally:
        for server in (ours, older, other):
            server.shutdown()
            server.server_close()
    assert tsumugi_answers(ours.server_port) is None


def test_a_stop_ends_an_open_job_stream(app, project_ctx):
    """A page that follows a run keeps its stream open, and uvicorn waits for every open connection."""
    with project_ctx.Session() as db:
        job = Job(status="running", stage="draft")
        db.add(job)
        db.commit()
        url = f"/api/projects/{project_ctx.slug}/jobs/{job.id}/stream"
    app.state.sessions.add("sid")
    server = Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_config=None))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    conn = HTTPConnection("127.0.0.1", server.servers[0].sockets[0].getsockname()[1], timeout=10)
    conn.request("GET", url, headers={"Cookie": f"{SESSION_COOKIE}=sid"})
    res = conn.getresponse()
    assert res.status == 200

    server.should_exit = True  # what Ctrl+C sets
    thread.join(5)

    ended = not thread.is_alive()
    server.force_exit = True  # a failed run must not leave the server behind
    assert ended
    assert b"event: job" in res.read()  # a cut stream would raise IncompleteRead


def test_the_process_ends_while_a_worker_pool_is_busy():
    """Python waits for a pool to work off its whole queue before it exits, so a run would go on unseen."""
    code = (
        "import atexit, time, main\n"
        "from concurrent.futures import ThreadPoolExecutor\n"
        "atexit.register(print, 'hook ran')\n"
        "ThreadPoolExecutor(1).submit(time.sleep, 60)\n"
        "main.end_process()\n"
    )
    done = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parents[1], capture_output=True, text=True, timeout=30)
    assert (done.returncode, done.stdout.strip()) == (0, "hook ran"), done.stderr


def _runs(pid: int) -> bool:
    if sys.platform == "win32":
        return str(pid) in subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True).stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_the_process_ends_with_no_tool_left_running(tmp_path):
    """The workers are still alive while the exit kills their tools one by one, and each would start its next one."""
    pids = tmp_path / "pids"
    code = f"""
import subprocess, sys, threading, time
import main
from app.core import proc

kill_tree = proc.kill_tree
def slow_kill(child):  # as slow as taskkill
    kill_tree(child)
    time.sleep(0.3)
proc.kill_tree = slow_kill

def work():
    with proc.owned_by(("slug", 1)):
        while True:
            child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"], **proc.NEW_GROUP)
            with open({str(pids)!r}, "a") as f:
                f.write(f"{{child.pid}}\\n")
            with proc.tracked(child):
                child.wait()

for _ in range(3):
    threading.Thread(target=work, daemon=True).start()
while len(proc._live) < 3:
    time.sleep(0.02)
main.end_process()
"""
    subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parents[1], timeout=30, check=True)
    started = [int(pid) for pid in pids.read_text().split()]
    left = [pid for pid in started if _runs(pid)]
    for pid in left:
        kill_tree_by_pid(pid)
    assert len(started) >= 3 and left == []
