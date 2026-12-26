"""main.py --tray: the server behind Tsumugi.exe's icon. The icon itself (app/tray.py) needs Windows."""
import logging
import socket
import sys

import pytest

import main as entry
from app import tray
from app.core import proc
from app.core.config import config_dir, load_settings


class _Ended(BaseException):
    """Stands in for os._exit, which ends the process at once."""


@pytest.fixture
def world(monkeypatch):
    """A start with a free port and lock; `did` holds what happened, in order."""
    did = []

    class Icon:
        def __init__(self, tip, menu, on_end):
            self.menu, self.on_end = menu, on_end
            world.icon = self

        def run(self):
            did.append("icon")

        def remove(self):
            did.append("remove")

    class Server:
        ends_with = None

        def __init__(self, config):
            self.config, self.started, self.should_exit = config, False, False
            world.server = self

        def run(self):
            did.append("run")
            if Server.ends_with:
                raise Server.ends_with
            self.started = True
            world.thread.join(5)

    class Thread(entry.threading.Thread):
        def start(self):
            world.thread = self
            super().start()

    def world():
        with pytest.raises(_Ended) as ended:
            entry.main(["--tray"])
        return ended.value.args[0]

    def end(code):
        raise _Ended(code)

    world.did, world.Server = did, Server
    monkeypatch.setattr(tray, "Tray", Icon)
    monkeypatch.setattr(tray, "hold_lock", lambda path: did.append(f"lock {path.name}") or object())
    monkeypatch.setattr("main.Server", Server)
    monkeypatch.setattr("app.core.proc.closing", entry.threading.Event())  # set by a Quit, and the next test needs it clear
    monkeypatch.setattr("main.threading.Thread", Thread)
    monkeypatch.setattr("main.os._exit", end)
    monkeypatch.setattr("main.time.sleep", lambda s: None)
    monkeypatch.setattr("main.tsumugi_answers", lambda port: None)
    monkeypatch.setattr("webbrowser.open", lambda url: did.append("browser"))
    monkeypatch.setattr("app.core.proc.kill_orphans", lambda: did.append("orphans"))
    monkeypatch.setattr("app.core.proc.kill_live", lambda: did.append("kill, closing" if proc.closing.is_set() else "kill"))
    monkeypatch.setattr("app.core.proc.kill_console", lambda: did.append("kill console"))
    monkeypatch.setattr("app.db.session.mark_server_process", lambda: None)
    # another test's uvicorn.Config sets up logging for the whole process, which the tray's own start never does
    monkeypatch.setattr(logging.getLogger("uvicorn"), "propagate", True)
    streams, root = (sys.stdout, sys.stderr), logging.getLogger()
    handlers = root.handlers[:]
    yield world
    sys.stdout, sys.stderr = streams
    root.handlers[:] = handlers


def test_the_order_of_a_start_and_a_quit(world):
    assert world() == 0
    assert world.did == ["lock tsumugi.lock", "orphans", "run", "browser", "icon", "remove", "kill, closing", "kill console"]
    config = world.server.config
    assert (config.forwarded_allow_ips, config.access_log, config.timeout_graceful_shutdown) == ("127.0.0.1", False, 3)


def test_the_log_never_holds_the_token(world):
    world()
    logging.getLogger("uvicorn.error").info("Application startup complete.")
    said = (config_dir() / "tsumugi.log").read_text(encoding="utf-8")
    assert "startup complete" in said and load_settings().access_token not in said


def test_a_failed_bind_shows_no_icon_and_ends_with_an_error(world):
    world.Server.ends_with = SystemExit(1)
    assert world() == 1
    assert "icon" not in world.did and "browser" not in world.did


def test_a_crash_is_logged_and_ends_with_an_error(world):
    world.Server.ends_with = RuntimeError("the loop broke")
    assert world() == 1
    assert "the loop broke" in (config_dir() / "tsumugi.log").read_text(encoding="utf-8")


def test_a_second_start_opens_the_running_one(world, monkeypatch):
    load_settings()
    monkeypatch.setattr(tray, "hold_lock", lambda path: None)
    monkeypatch.setattr("main.tsumugi_answers", lambda port: True)
    entry.main(["--tray"])
    assert world.did == ["browser"]


def test_a_start_waits_for_a_quit_that_still_goes_down(world, monkeypatch):
    held = iter([None, None, object()])
    monkeypatch.setattr(tray, "hold_lock", lambda path: next(held))
    assert world() == 0 and "run" in world.did


def test_a_start_gives_up_on_one_that_never_ends(world, monkeypatch):
    clock = iter(range(0, 1000, 5))
    monkeypatch.setattr(tray, "hold_lock", lambda path: None)
    monkeypatch.setattr("main.time.monotonic", lambda: next(clock))
    with pytest.raises(SystemExit, match="still starting or closing"):
        entry.main(["--tray"])
    assert world.did == []


def test_a_port_another_program_holds_stops_the_start(world, monkeypatch):
    monkeypatch.setattr("main.tsumugi_answers", lambda port: False)
    with pytest.raises(SystemExit, match="8765"):
        entry.main(["--tray"])
    assert "orphans" not in world.did


def _choose(world, label):
    dict(item for item in world.icon.menu() if item)[label]()


@pytest.mark.parametrize("job, change, answer, asked, quits", [
    (False, False, None, 0, True),
    (True, False, False, 1, False),
    (True, False, True, 1, True),
    (False, True, False, 1, False),
])
def test_quit_asks_only_when_something_is_not_finished(world, monkeypatch, job, change, answer, asked, quits):
    questions, timers = [], []

    class Timer:
        def __init__(self, seconds, action):
            timers.append((seconds, action))

        def start(self):
            pass

    world()
    monkeypatch.setattr("main.threading.Timer", Timer)
    monkeypatch.setattr("app.db.session.has_live_job", lambda: job)
    monkeypatch.setattr(tray, "confirm", lambda text: questions.append(text) or answer)
    if change:
        world.server.config.app.state.open_changes.add(object())
    _choose(world, "Quit")
    assert (len(questions), world.server.should_exit) == (asked, quits)
    assert [seconds for seconds, _ in timers] == ([4, 15] if quits else [])
    if quits:  # a Build that blocks the way out loses its tool first, and the process ends whatever still hangs
        world.did.clear()
        proc.closing.clear()
        timers[0][1]()
        assert world.did == ["kill", "kill console"]
        with pytest.raises(_Ended) as ended:
            timers[1][1]()
        assert ended.value.args == (0,)


def test_quit_asks_when_the_jobs_cannot_be_read(world, monkeypatch):
    def broken():
        raise OSError("database is locked")

    world()
    monkeypatch.setattr("app.db.session.has_live_job", broken)
    monkeypatch.setattr(tray, "confirm", lambda text: False)
    _choose(world, "Quit")
    assert not world.server.should_exit


def test_the_menu_uses_the_token_of_the_moment(world, monkeypatch):
    copied, opened = [], []
    monkeypatch.setattr(tray, "copy_text", copied.append)
    monkeypatch.setattr("main.lan_link", lambda host, port, token: f"{host}:{port}?{token}")
    world()
    monkeypatch.setattr("webbrowser.open", opened.append)
    app = world.server.config.app
    app.state.settings = app.state.settings.model_copy(update={"access_token": "new", "port": 1})
    _choose(world, "Copy link for another device")
    _choose(world, "Open Tsumugi")
    assert copied == ["0.0.0.0:8765?new"] and opened == ["http://127.0.0.1:8765/?token=new"]
    assert [item and item[0] for item in world.icon.menu()] == [
        "Open Tsumugi", "Copy link for another device", "Open log", None, "Quit"]


def test_the_link_is_off_without_a_network_address(world, monkeypatch):
    monkeypatch.setattr("main.lan_link", lambda *a: None)
    world()
    assert dict(item for item in world.icon.menu() if item)["Copy link for another device"] is None


class _Probe:
    address = "192.168.1.9"

    def __init__(self, *a):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def connect(self, target):
        if not self.address:
            raise OSError("network is unreachable")

    def getsockname(self):
        return self.address, 5


@pytest.mark.parametrize("host, address, link", [
    ("0.0.0.0", "192.168.1.9", "http://192.168.1.9:8765/?token=t"),
    ("192.168.1.2", "10.0.0.1", "http://192.168.1.2:8765/?token=t"),
    ("0.0.0.0", None, "http://172.16.0.3:8765/?token=t"),
    ("127.0.0.1", "192.168.1.9", None),
    ("localhost", "192.168.1.9", None),
])
def test_the_link_for_another_device(monkeypatch, host, address, link):
    monkeypatch.setattr(_Probe, "address", address)
    monkeypatch.setattr("main.socket.socket", _Probe)
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(socket.AF_INET, 1, 6, "", ("172.16.0.3", 0))])
    assert entry.lan_link(host, 8765, "t") == link
