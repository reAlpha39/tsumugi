"""open_db is the first call of every request on a fresh project database. FastAPI runs a project list and a
project create in its threadpool at once, and two server processes can start on one workspace."""

import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from app.db import session as session_module
from app.db.models import PromptTemplate
from app.db.session import CREATE_ATTEMPTS, WAL_DEADLINE_SECONDS, WAL_RETRY_SECONDS, open_db
from sqlalchemy import MetaData
from sqlalchemy.exc import OperationalError

BACKEND_DIR = Path(__file__).resolve().parents[1]
THREADS = 8
PROCESSES = 4
TRIALS = 10

# Each process imports first, says it is ready, and opens the database only when the parent says go.
OPEN_IN_A_PROCESS = """
import sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from app.db.session import open_db
print("ready", flush=True)
sys.stdin.readline()
open_db(Path(sys.argv[2]))
"""


def _ddl_error(message: str) -> OperationalError:
    return OperationalError("CREATE TABLE project (...)", {}, Exception(message))


def _fail_create_all(monkeypatch, *messages: str) -> list[int]:
    """create_all raises an OperationalError for each message in turn, then works. Returns one item per call."""
    real = MetaData.create_all
    calls: list[int] = []

    def create_all(self, bind, *args, **kwargs):
        calls.append(1)
        if len(calls) <= len(messages):
            raise _ddl_error(messages[len(calls) - 1])
        real(self, bind, *args, **kwargs)

    monkeypatch.setattr(MetaData, "create_all", create_all)
    return calls


def test_open_db_runs_create_all_again_when_a_concurrent_process_made_a_table_first(tmp_path, monkeypatch):
    calls = _fail_create_all(monkeypatch, "table project already exists")
    open_db.cache_clear()

    maker = open_db(tmp_path / "again.db")

    assert len(calls) == 2
    with maker() as db:
        assert db.query(PromptTemplate).filter_by(stage="autofix", is_active=True).count() == 1


def test_open_db_tolerates_a_concurrent_index_too(tmp_path, monkeypatch):
    calls = _fail_create_all(monkeypatch, "index ix_line_file_id already exists")
    open_db.cache_clear()

    open_db(tmp_path / "index.db")

    assert len(calls) == 2


def test_open_db_does_not_hide_another_operational_error(tmp_path, monkeypatch):
    calls = _fail_create_all(monkeypatch, "database is locked")
    open_db.cache_clear()

    with pytest.raises(OperationalError, match="database is locked"):
        open_db(tmp_path / "locked.db")

    assert len(calls) == 1


def test_open_db_keeps_retrying_while_other_processes_keep_creating_tables(tmp_path, monkeypatch):
    tables = ("project", "line", "job")
    calls = _fail_create_all(monkeypatch, *[f"table {t} already exists" for t in tables])
    open_db.cache_clear()

    open_db(tmp_path / "keeps.db")

    assert len(calls) == 4


def test_open_db_gives_up_after_create_attempts(tmp_path, monkeypatch):
    calls = _fail_create_all(monkeypatch, *[f"table t{i} already exists" for i in range(CREATE_ATTEMPTS)])
    open_db.cache_clear()

    with pytest.raises(OperationalError, match=f"table t{CREATE_ATTEMPTS - 1} already exists"):
        open_db(tmp_path / "gives_up.db")

    assert len(calls) == CREATE_ATTEMPTS


class _LockedCursor:
    """A cursor whose PRAGMA journal_mode fails with the given messages in turn, then works."""

    def __init__(self, *messages: str):
        self.messages = list(messages)
        self.executed: list[str] = []

    def execute(self, sql: str) -> None:
        self.executed.append(sql)
        if self.messages:
            raise sqlite3.OperationalError(self.messages.pop(0))


class _FakeClock:
    """Time that only moves when a test says so: sleeping advances it, nothing really waits."""

    def __init__(self):
        self.now = 1000.0

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class _BusyCursor:
    """PRAGMA journal_mode fails with "database is locked" until the fake clock reaches `locked_until`.
    Each attempt takes `attempt_seconds`, as one does against SQLite's busy timeout."""

    def __init__(self, clock: _FakeClock, locked_until: float, attempt_seconds: float = 0.0):
        self.clock = clock
        self.locked_until = locked_until
        self.attempt_seconds = attempt_seconds
        self.executed: list[str] = []

    def execute(self, sql: str) -> None:
        self.executed.append(sql)
        if len(self.executed) > 10_000:  # a retry loop with no deadline would never end
            raise AssertionError("retried without giving up")
        self.clock.now += self.attempt_seconds
        if self.clock.now < self.locked_until:
            raise sqlite3.OperationalError("database is locked")


def _fake_time(monkeypatch) -> _FakeClock:
    clock = _FakeClock()
    monkeypatch.setattr(session_module, "monotonic", lambda: clock.now)
    monkeypatch.setattr(session_module, "sleep", clock.sleep)
    return clock


def test_wal_is_retried_until_the_lock_is_released(monkeypatch):
    clock = _fake_time(monkeypatch)
    cur = _BusyCursor(clock, locked_until=clock.now + 2)

    session_module._enable_wal(cur)

    assert clock.now - 1000.0 == pytest.approx(2, abs=WAL_RETRY_SECONDS)
    assert len(cur.executed) > 2


def test_wal_does_not_retry_another_error(monkeypatch):
    _fake_time(monkeypatch)
    cur = _LockedCursor("disk I/O error")

    with pytest.raises(sqlite3.OperationalError, match="disk I/O error"):
        session_module._enable_wal(cur)

    assert len(cur.executed) == 1


def test_wal_gives_up_at_the_deadline(monkeypatch):
    clock = _fake_time(monkeypatch)
    cur = _BusyCursor(clock, locked_until=float("inf"))

    with pytest.raises(sqlite3.OperationalError, match="database is locked"):
        session_module._enable_wal(cur)

    assert clock.now - 1000.0 == pytest.approx(WAL_DEADLINE_SECONDS, abs=WAL_RETRY_SECONDS)


def test_wal_gives_up_at_the_deadline_even_when_each_attempt_takes_long(monkeypatch):
    busy_timeout = 5.25  # what an attempt waits against a SHARED or EXCLUSIVE holder
    clock = _fake_time(monkeypatch)
    cur = _BusyCursor(clock, locked_until=float("inf"), attempt_seconds=busy_timeout)

    with pytest.raises(sqlite3.OperationalError, match="database is locked"):
        session_module._enable_wal(cur)

    assert clock.now - 1000.0 < WAL_DEADLINE_SECONDS + busy_timeout + WAL_RETRY_SECONDS
    assert len(cur.executed) == 2


def test_wal_makes_one_attempt_even_when_the_deadline_has_passed(monkeypatch):
    clock = _fake_time(monkeypatch)
    cur = _BusyCursor(clock, locked_until=0.0, attempt_seconds=WAL_DEADLINE_SECONDS * 2)

    session_module._enable_wal(cur)  # not locked: the one attempt works, however long it took

    assert len(cur.executed) == 1


def test_a_failed_open_is_not_cached_and_does_not_keep_the_lock(tmp_path, monkeypatch):
    calls = _fail_create_all(monkeypatch, "database is locked")
    open_db.cache_clear()
    path = tmp_path / "retry.db"
    with pytest.raises(OperationalError):
        open_db(path)

    maker = open_db(path)  # would hang on a lock the failed open still held

    assert len(calls) == 2
    assert open_db(path) is maker


def test_threads_opening_one_fresh_path_run_the_open_once(tmp_path, monkeypatch):
    real = MetaData.create_all
    calls: list[int] = []

    def slow_create_all(self, bind, *args, **kwargs):
        calls.append(1)
        time.sleep(0.01)  # widens the window between a thread's check for a table and its CREATE
        real(self, bind, *args, **kwargs)

    monkeypatch.setattr(MetaData, "create_all", slow_create_all)

    for trial in range(TRIALS):
        open_db.cache_clear()
        calls.clear()
        path = tmp_path / f"threads{trial}.db"
        barrier = threading.Barrier(THREADS)
        makers: list = []
        errors: list[BaseException] = []

        def open_it():
            barrier.wait()
            try:
                makers.append(open_db(path))
            except BaseException as e:  # noqa: BLE001 - reported below
                errors.append(e)

        threads = [threading.Thread(target=open_it) for _ in range(THREADS)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []
        assert len(calls) == 1
        assert len({id(m) for m in makers}) == 1


def test_opens_of_different_paths_do_not_wait_for_each_other(tmp_path, monkeypatch):
    real = MetaData.create_all
    inside, release = threading.Event(), threading.Event()

    def create_all(self, bind, *args, **kwargs):
        if bind.url.database.endswith("slow.db"):
            inside.set()
            release.wait(5)
        real(self, bind, *args, **kwargs)

    monkeypatch.setattr(MetaData, "create_all", create_all)
    open_db.cache_clear()
    slow = threading.Thread(target=open_db, args=(tmp_path / "slow.db",))
    fast = threading.Thread(target=open_db, args=(tmp_path / "fast.db",))
    slow.start()
    try:
        assert inside.wait(5)
        fast.start()
        fast.join(2)
        assert not fast.is_alive()
    finally:
        release.set()
        slow.join()
        fast.join()


def _spawn_openers(path: Path) -> list[subprocess.Popen]:
    args = [sys.executable, "-I", "-c", OPEN_IN_A_PROCESS, str(BACKEND_DIR), str(path)]
    return [
        subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        for _ in range(PROCESSES)
    ]


def test_processes_opening_one_fresh_database_all_succeed(tmp_path):
    for trial in range(TRIALS):
        procs = _spawn_openers(tmp_path / f"process{trial}.db")
        try:
            for p in procs:
                assert p.stdout.readline().strip() == "ready"
            for p in procs:  # go, as close together as the parent can manage
                p.stdin.write("\n")
                p.stdin.flush()
            outputs = [p.communicate(timeout=60) for p in procs]
        finally:
            for p in procs:
                p.kill()
        failures = [err for p, (_, err) in zip(procs, outputs, strict=True) if p.returncode != 0]
        assert failures == [], f"trial {trial}: {len(failures)} of {PROCESSES} processes failed\n{failures[0]}"


def test_a_connection_waits_out_a_long_write_lock(tmp_path):
    """A write waits for another writer up to BUSY_TIMEOUT_MS, not sqlite3's default 5 s: a box save re-checks every
    translated line under the write lock, and a running pipeline's write must outlast it."""
    open_db.cache_clear()
    maker = open_db(tmp_path / "busy.db")

    with maker() as db:
        timeout = db.connection().exec_driver_sql("PRAGMA busy_timeout").scalar()

    assert timeout == session_module.BUSY_TIMEOUT_MS
