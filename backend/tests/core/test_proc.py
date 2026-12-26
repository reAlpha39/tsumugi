import os
import signal
import subprocess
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
    """Hashable, as a Popen is, so it can sit in the live set/dict."""

    def __init__(self, pid, ended=False):
        self.pid = pid
        self.ended = ended

    def poll(self):
        return 0 if self.ended else None


@pytest.fixture
def kills(monkeypatch):
    """No real process is killed; kill_tree calls are recorded."""
    calls = []
    monkeypatch.setattr("app.core.proc.kill_tree", calls.append)
    return calls


def test_kill_live_kills_tracked_processes(kills, monkeypatch):
    first, second = FakeProc(1), FakeProc(2)
    monkeypatch.setattr("app.core.proc._live", {first: None, second: None})
    proc.kill_live()
    assert sorted(kills, key=lambda p: p.pid) == [first, second]


def test_kill_live_with_nothing_tracked_does_nothing(kills, monkeypatch):
    monkeypatch.setattr("app.core.proc._live", {})
    proc.kill_live()
    assert kills == []


def test_kill_live_one_failing_kill_does_not_stop_the_others(monkeypatch):
    first, second = FakeProc(1), FakeProc(2)
    tried = []

    def failing_kill(p):
        tried.append(p)
        raise OSError("Access is denied")

    monkeypatch.setattr("app.core.proc.kill_tree", failing_kill)
    monkeypatch.setattr("app.core.proc._live", {first: None, second: None})
    proc.kill_live()  # never raises: the interpreter is exiting
    assert sorted(tried, key=lambda p: p.pid) == [first, second]


def test_tracked_adds_and_discards(monkeypatch):
    live = {}
    monkeypatch.setattr("app.core.proc._live", live)
    fake = FakeProc(1, ended=True)
    with proc.tracked(fake):
        assert live == {fake: None}
    assert live == {}


def test_tracked_keeps_a_process_that_is_still_running_after_the_block(monkeypatch):
    live = {}
    monkeypatch.setattr("app.core.proc._live", live)
    fake = FakeProc(1, ended=False)
    with proc.tracked(fake):
        assert live == {fake: None}
    assert live == {fake: None}


def test_tracked_drops_an_ended_process_even_when_the_block_raised(monkeypatch):
    live = {}
    monkeypatch.setattr("app.core.proc._live", live)
    fake = FakeProc(1, ended=True)
    with pytest.raises(RuntimeError, match="boom"), proc.tracked(fake):
        assert live == {fake: None}
        raise RuntimeError("boom")
    assert live == {}


def test_owned_by_tags_tracked_processes_and_resets(monkeypatch):
    live = {}
    monkeypatch.setattr("app.core.proc._live", live)
    fake1 = FakeProc(1, ended=True)
    fake2 = FakeProc(2, ended=True)
    with proc.owned_by(("p", 3)):
        with proc.tracked(fake1):
            assert live[fake1] == ("p", 3)
    with proc.tracked(fake2):
        assert live[fake2] is None


def test_kill_owned_kills_only_the_running_processes_of_that_job(kills, monkeypatch):
    p1 = FakeProc(1, ended=False)  # ("a", 1) running
    p2 = FakeProc(2, ended=True)   # ("a", 1) ended
    p3 = FakeProc(3, ended=False)  # ("a", 2) running
    p4 = FakeProc(4, ended=False)  # ("b", 1) running
    live = {p1: ("a", 1), p2: ("a", 1), p3: ("a", 2), p4: ("b", 1)}
    monkeypatch.setattr("app.core.proc._live", live)

    proc.kill_owned(("a", 1))
    assert kills == [p1]


def test_kill_owned_failure_is_logged_and_spares_nobody_and_keeps_the_process(caplog, monkeypatch):
    p1 = FakeProc(1, ended=False)
    p2 = FakeProc(2, ended=False)
    live = {p1: ("a", 1), p2: ("a", 1)}
    monkeypatch.setattr("app.core.proc._live", live)

    tried = []

    def failing_first_kill(p):
        tried.append(p)
        if p == p1:
            raise OSError("Access is denied")

    monkeypatch.setattr("app.core.proc.kill_tree", failing_first_kill)

    proc.kill_owned(("a", 1))

    assert tried == [p1, p2]
    assert "could not stop" in caplog.text
    assert live == {p1: ("a", 1), p2: ("a", 1)}


def test_kill_owned_remembers_nothing(kills, monkeypatch):
    live = {}
    monkeypatch.setattr("app.core.proc._live", live)
    proc.kill_owned(("p", 1))
    assert kills == []

    fake = FakeProc(1, ended=True)
    with proc.owned_by(("p", 1)), proc.tracked(fake):
        assert live == {fake: ("p", 1)}
    assert kills == []


def test_kill_live_skips_an_ended_process(kills, monkeypatch):
    running = FakeProc(1, ended=False)
    ended = FakeProc(2, ended=True)
    monkeypatch.setattr("app.core.proc._live", {running: None, ended: None})
    proc.kill_live()
    assert kills == [running]


def test_kill_owned_ends_a_real_process():
    import subprocess
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], **proc.NEW_GROUP)
    try:
        with proc.owned_by(("test_proj", 42)), proc.tracked(p):
            assert p.poll() is None
            proc.kill_owned(("test_proj", 42))
            assert p.wait(10) is not None
    finally:
        if p.poll() is None:
            proc.kill_tree(p)
            p.wait(5)


def test_cancelled_owner_kills_process_registered_after_stop(monkeypatch):
    from threading import Event
    cancelled = Event()
    fake = FakeProc(999)
    killed = []
    monkeypatch.setattr(proc, '_live', {})
    monkeypatch.setattr(proc, 'kill_tree', killed.append)
    with proc.owned_by(('try:p', 1), cancelled):
        cancelled.set()
        proc.kill_owned(('try:p', 1))
        with proc.tracked(fake):
            assert killed == [fake]


def test_late_registered_real_process_does_not_survive():
    import subprocess
    from threading import Event
    cancelled = Event()
    with proc.owned_by(('try:late', 1), cancelled):
        cancelled.set()
        proc.kill_owned(('try:late', 1))
        p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], **proc.NEW_GROUP)
        try:
            with proc.tracked(p):
                assert p.wait(10) is not None
        finally:
            if p.poll() is None:
                proc.kill_tree(p)
                p.wait(5)


def _hanging_kill(monkeypatch):
    """kill_tree that hangs until released, as a stuck taskkill would; returns (entered, release)."""
    from threading import Event
    entered, release = Event(), Event()

    def hang(p):
        entered.set()
        release.wait(10)

    monkeypatch.setattr(proc, "kill_tree", hang)
    return entered, release


def _registers_without_waiting(fake):
    """True when tracked() for another owner enters its block within two seconds."""
    from threading import Event, Thread
    entered = Event()

    def enter():
        with proc.owned_by(("other", 1)), proc.tracked(fake):
            entered.set()

    thread = Thread(target=enter, daemon=True)
    thread.start()
    result = entered.wait(2)
    thread.join(2)
    return result


def test_a_hung_kill_owned_does_not_block_another_owner(monkeypatch):
    from threading import Thread
    victim = FakeProc(1)
    monkeypatch.setattr(proc, "_live", {victim: ("a", 1)})
    entered, release = _hanging_kill(monkeypatch)
    killer = Thread(target=proc.kill_owned, args=(("a", 1),), daemon=True)
    killer.start()
    try:
        assert entered.wait(2)
        assert _registers_without_waiting(FakeProc(2, ended=True))
    finally:
        release.set()
        killer.join(2)


def test_a_hung_cancelled_kill_does_not_block_another_owner(monkeypatch):
    from threading import Event, Thread
    monkeypatch.setattr(proc, "_live", {})
    entered, release = _hanging_kill(monkeypatch)
    cancelled = Event()
    cancelled.set()

    def late():
        with proc.owned_by(("try:p", 1), cancelled), proc.tracked(FakeProc(1)):
            pass

    thread = Thread(target=late, daemon=True)
    thread.start()
    try:
        assert entered.wait(2)
        assert _registers_without_waiting(FakeProc(2, ended=True))
    finally:
        release.set()
        thread.join(2)


def test_tracked_persists_live_pids(tmp_path, monkeypatch):
    pid_file = tmp_path / 'live_pids.json'
    monkeypatch.setattr(proc, '_pid_file', lambda: pid_file)
    monkeypatch.setattr(proc, '_live', {})
    fake = FakeProc(1234, ended=False)
    with proc.tracked(fake):
        assert pid_file.is_file()
        import json
        assert json.loads(pid_file.read_text(encoding='utf-8')) == [1234]

    fake.ended = True
    with proc._live_lock:
        proc._live.pop(fake, None)
        proc._sync_pids_locked()
    assert not pid_file.exists()


def test_kill_orphans_kills_recorded_pids(tmp_path, monkeypatch):
    pid_file = tmp_path / 'live_pids.json'
    import json
    pid_file.write_text(json.dumps([4321, 5678]), encoding='utf-8')
    monkeypatch.setattr(proc, '_pid_file', lambda: pid_file)

    killed = []
    monkeypatch.setattr(proc, 'kill_tree_by_pid', killed.append)
    proc.kill_orphans()
    assert killed == [4321, 5678]
    assert not pid_file.exists()


def test_kill_orphans_handles_missing_and_corrupt(tmp_path, monkeypatch):
    pid_file = tmp_path / 'live_pids.json'
    monkeypatch.setattr(proc, '_pid_file', lambda: pid_file)
    proc.kill_orphans()

    pid_file.write_text('not json', encoding='utf-8')
    proc.kill_orphans()
    assert not pid_file.exists()


def test_console_ctrl_handler_triggers_kill_live(kills, monkeypatch):
    first = FakeProc(99)
    monkeypatch.setattr(proc, '_live', {first: None})
    proc._console_ctrl_handler(2)
    assert kills == [first]


def test_kill_owned_fires_cancel_callbacks_and_sets_event():
    owner = ("proj", 100)
    cancelled = []
    with proc.owned_by(owner):
        assert not proc.is_cancelled()
        with proc.on_cancelled(lambda: cancelled.append(True)):
            proc.kill_owned(owner)
            assert cancelled == [True]
            assert proc.is_cancelled()
    proc.drop_owner(owner)
    assert owner not in proc._cancel_events
    assert owner not in proc._cancel_callbacks


def test_on_cancelled_runs_immediately_if_already_cancelled():
    owner = ("proj", 101)
    called = []
    with proc.owned_by(owner):
        proc.kill_owned(owner)
        with proc.on_cancelled(lambda: called.append(True)):
            pass
    assert called == [True]
    proc.drop_owner(owner)


def test_calls_are_counted_per_owner_until_they_end():
    job, other = ("s", 1), ("s", 2)
    with proc.owned_by(job):
        with proc.calling(), proc.calling():
            assert proc.in_flight(job) and not proc.in_flight(other)
            with proc.between_tries():
                assert proc.in_flight(job)  # the other call still runs
        with pytest.raises(ValueError), proc.calling():
            with proc.between_tries():
                assert not proc.in_flight(job)
            raise ValueError
    assert not proc.in_flight(job)


def test_a_call_without_an_owner_is_not_counted():
    with proc.calling():
        assert not proc.in_flight(None)


@pytest.mark.skipif(sys.platform == "win32", reason="process groups")
def test_kill_tree_accepts_a_process_that_just_ended():
    """macOS answers "Operation not permitted" for a group whose only process ended and was not waited for yet."""
    ended = subprocess.Popen([sys.executable, "-c", ""], **proc.NEW_GROUP)
    os.waitid(os.P_PID, ended.pid, os.WEXITED | os.WNOWAIT)  # it ended, and nobody has collected it
    proc.kill_tree(ended)
    assert ended.wait(5) == 0


@pytest.mark.skipif(sys.platform == "win32", reason="process groups")
def test_kill_tree_still_reports_a_live_process_it_may_not_kill(monkeypatch):
    live = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], **proc.NEW_GROUP)
    try:
        def refuse(*args):
            raise PermissionError(1, "Operation not permitted")
        with monkeypatch.context() as patched:
            patched.setattr(proc.os, "killpg", refuse)
            with pytest.raises(PermissionError):
                proc.kill_tree(live)
    finally:
        live.kill()
        live.wait(5)
