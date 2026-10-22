import signal
import sys
from types import SimpleNamespace

import pytest

from app.core import proc


@pytest.mark.skipif(sys.platform == "win32", reason="process groups")
def test_kill_tree_kills_the_process_group(monkeypatch):
    calls = []
    monkeypatch.setattr("os.killpg", lambda pid, sig: calls.append((pid, sig)))
    proc.kill_tree(SimpleNamespace(pid=42))
    assert calls == [(42, signal.SIGKILL)]


@pytest.fixture
def taskkill(monkeypatch):
    """kill_tree on Windows, with taskkill replaced: returns its result, which the test edits, and the calls."""
    calls = []
    result = SimpleNamespace(returncode=0, stdout="SUCCESS", stderr="")
    monkeypatch.setattr("sys.platform", "win32")
    monkeypatch.setattr("subprocess.run", lambda args, **kwargs: calls.append(args) or result)
    return result, calls


def test_kill_tree_runs_taskkill_on_the_tree(taskkill):
    _, calls = taskkill
    proc.kill_tree(SimpleNamespace(pid=42))
    assert calls == [["taskkill", "/T", "/F", "/PID", "42"]]


def test_kill_tree_failed_but_exited_reports_nothing(taskkill):
    result, _ = taskkill
    result.returncode, result.stderr = 1, "ERROR: Access is denied.\n"
    proc.kill_tree(SimpleNamespace(pid=42, poll=lambda: 0))  # it had already exited: nothing to report


def test_kill_tree_failed_but_running_raises(taskkill):
    result, _ = taskkill
    result.returncode, result.stderr = 1, "ERROR: Access is denied.\n"
    with pytest.raises(OSError, match="Access is denied"):  # still running: a failed kill is never silent
        proc.kill_tree(SimpleNamespace(pid=42, poll=lambda: None))


class FakeProc:
    """Hashable, as a Popen is, so it can sit in the live set."""

    def __init__(self, pid):
        self.pid = pid


@pytest.fixture
def kills(monkeypatch):
    """No real process is killed; kill_tree calls are recorded."""
    calls = []
    monkeypatch.setattr("app.core.proc.kill_tree", calls.append)
    return calls


def test_kill_live_kills_tracked_processes(kills, monkeypatch):
    first, second = FakeProc(1), FakeProc(2)
    monkeypatch.setattr("app.core.proc._live", {first, second})
    proc.kill_live()
    assert sorted(kills, key=lambda p: p.pid) == [first, second]


def test_kill_live_with_nothing_tracked_does_nothing(kills, monkeypatch):
    monkeypatch.setattr("app.core.proc._live", set())
    proc.kill_live()
    assert kills == []


def test_kill_live_one_failing_kill_does_not_stop_the_others(monkeypatch):
    first, second = FakeProc(1), FakeProc(2)
    tried = []

    def failing_kill(p):
        tried.append(p)
        raise OSError("Access is denied")

    monkeypatch.setattr("app.core.proc.kill_tree", failing_kill)
    monkeypatch.setattr("app.core.proc._live", {first, second})
    proc.kill_live()  # never raises: the interpreter is exiting
    assert sorted(tried, key=lambda p: p.pid) == [first, second]


def test_tracked_adds_and_discards(monkeypatch):
    live = set()
    monkeypatch.setattr("app.core.proc._live", live)
    fake = FakeProc(1)
    with proc.tracked(fake):
        assert live == {fake}
    assert live == set()
    with pytest.raises(RuntimeError, match="boom"), proc.tracked(fake):
        assert live == {fake}
        raise RuntimeError("boom")
    assert live == set()
