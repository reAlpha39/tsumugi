import hashlib
import json
import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import OperationalError

from app.api.projects import run_import
from app.core import proc as procs
from app.core.config import load_settings
from app.db.models import Job, JobEvent, Project
from app.dumping import dump_dir
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.extracting import (
    KNOWN_TOOLS,
    agy_command,
    diff_snapshots,
    run_extract,
    snapshot,
    start_extract,
    write_instructions,
)
from app.projects import create_project
from app.queries import active_extract_job_id, latest_pipeline_job
from tests.fakes import fake_scn
from tests.helpers.xp3 import write_xp3

NEW_GROUP = (
    {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {"start_new_session": True}
)


class FakeAgy:
    """Stands in for subprocess.Popen: prints `lines`, does the agent's work (`act`) when started and, with `hang`,
    runs until it is killed."""

    pid = 4242

    def __init__(self, lines=(), act=None, hang=False):
        self.lines, self.act, self.hang = lines, act, hang
        self.killed, self.running = threading.Event(), threading.Event()  # running: its output is being read
        self.args = self.kwargs = None

    def __call__(self, args, **kwargs):
        self.args, self.kwargs = args, kwargs
        if self.act:
            self.act()
        self.stdout = self._output()
        return self

    def _output(self):
        self.running.set()
        for line in self.lines:
            yield line + "\n"
        if self.hang:
            self.killed.wait(5)

    def kill(self):
        self.killed.set()

    def poll(self):
        return None if self.hang and not self.killed.is_set() else self.wait()

    def wait(self, timeout=None):
        return -9 if self.killed.is_set() else 0


@pytest.fixture(autouse=True)
def kills(monkeypatch):
    """No test starts a real program or kills a real process; kill_tree calls are recorded."""
    calls = []

    def refuse(*args, **kwargs):
        raise AssertionError("a real program was started")

    def kill(proc):
        calls.append(proc)
        proc.kill()

    monkeypatch.setattr("app.extracting.subprocess.Popen", refuse)
    monkeypatch.setattr("app.core.proc.kill_tree", kill)
    monkeypatch.setattr("app.extracting.POLL_S", 0.01)
    monkeypatch.setattr("app.core.proc._live", {})
    return calls


@pytest.fixture
def agy(monkeypatch):
    def install(**script) -> FakeAgy:
        fake = FakeAgy(**script)
        monkeypatch.setattr("app.extracting.subprocess.Popen", fake)
        return fake

    return install


@pytest.fixture
def settings(tmp_path):
    agy_path = tmp_path / "agy.exe"
    agy_path.write_bytes(b"MZ")
    agy_path.chmod(0o755)  # resolve_agy is shutil.which, which needs the exec bit on POSIX
    return load_settings().model_copy(update={"agy_path": str(agy_path)})


@pytest.fixture
def ctx(sample_game):
    return create_project(load_settings(), title="Extract", game_path=sample_game, extracted_dir=None, game_exe="game.exe")


@pytest.fixture
def start(monkeypatch):
    """start_extract without its thread: the test runs run_extract itself."""

    def start(ctx, settings) -> int:
        with monkeypatch.context() as m:
            m.setattr("app.extracting.threading.Thread", lambda **kw: SimpleNamespace(start=lambda: None))
            return start_extract(ctx, settings)

    return start


def _job(ctx, job_id) -> tuple[Job, list[JobEvent]]:
    with ctx.Session() as db:
        events = db.query(JobEvent).filter(JobEvent.job_id == job_id).order_by(JobEvent.id).all()
        return db.get_one(Job, job_id), events


def _extracted_dir(ctx) -> str | None:
    with ctx.Session() as db:
        return db.get_one(Project, ctx.slug).extracted_dir


def test_agy_command(ctx, settings, sample_game):
    expected = [
        settings.agy_path,
        "-p",
        "Follow INSTRUCTIONS.md in the current folder.",
        "--output-format",
        "stream-json",
        "--dangerously-skip-permissions",
        "--add-dir",
        str(sample_game),
        "--add-dir",
        str(settings.tool_dir),
        "--add-dir",
        str(dump_dir(ctx)),
    ]
    assert agy_command(settings, ctx, sample_game) == expected
    assert "ゲーム フォルダ" in expected[7]  # the space and the Japanese stay inside one argument
    with_tools = settings.model_copy(update={"user_tools_dir": "C:/my tools"})
    assert agy_command(with_tools, ctx, sample_game) == [*expected, "--add-dir", "C:/my tools"]


def test_a_missing_agy_is_refused(ctx, settings, sample_game):
    gone = settings.model_copy(update={"agy_path": None})
    with pytest.raises(ValueError, match="set the agy path in Settings"):
        start_extract(ctx, gone)
    with pytest.raises(ValueError, match="set the agy path in Settings"):  # it was there when the job was queued
        agy_command(gone, ctx, sample_game)


def test_instructions_content(ctx, settings, sample_game):
    write_xp3(sample_game / "hidden.xp3", {chr(0x5000 + i): b"x" for i in range(3)})  # D.C.5's counter names
    (sample_game / "broken.xp3").write_bytes(b"not an archive")
    lines = KirikiriAdapter(settings).describe_archives(sample_game)
    assert lines == ["data.xp3: 1 entry", "broken.xp3: index unreadable", "hidden.xp3: 3 entries, names hidden"]
    with ctx.Session() as db:
        path = write_instructions(ctx, settings, db.get_one(Project, ctx.slug))
    assert path == ctx.dir / "agent-extract" / "INSTRUCTIONS.md"
    text = path.read_text(encoding="utf-8")
    rules = [
        "The game folder is read-only.",
        "Record every download in extract-notes.md: URL, file name, SHA-256 and why.",
        # the importer takes one script per name, as the game does: the later archive's
        f"- Put the scripts directly in {dump_dir(ctx)}, one file per name; when archives share a name, keep the one "
        "from the later archive in the list above.",
    ]
    for expected in [str(dump_dir(ctx)), str(sample_game), *lines, *rules, KNOWN_TOOLS]:
        assert expected in text
    # Two rows of the verbatim table break the rules above; the app's own Dump by playing does their job.
    runtime_dumps = (
        "The `version.dll` dump mode and KrkrDump need files written into the game folder and the game played, which "
        "the rules forbid. This app's Dump by playing does that, so do not use those two tools here; say in "
        "extract-notes.md that they exist."
    )
    assert f"{KNOWN_TOOLS}\n\n{runtime_dumps}\n" in text
    cxdec = settings.tool_dir / "Cxdec_Tools" / "cxdec-tools.exe"
    agent_dir = ctx.dir / "agent-extract"
    assert "## Start here" in text and text.index("## Start here") < text.index("## Known tools")
    assert f'"{cxdec}" recover xp3hnp "{agent_dir / "cxdec-in"}" "{agent_dir / "cxdec-out"}"' in text
    assert "restored_files=" in text and "PSB" in text and "mdf" in text
    assert "Leave `cxdec-in`, `cxdec-out` and `msgtool-out` in place" in text
    assert "dump <input_dir> <output_dir>" in text
    assert "## Bundled tools: how to use" in text
    assert "KirikiriDescrambler.exe" in text and "Xp3Pack.exe" in text
    assert "VNTextPatch" not in text  # not bundled any more
    assert "the importer reads `.scn` itself" in text and "Used by the importer itself" not in text
    assert KNOWN_TOOLS.splitlines()[2].startswith("| Cxdec_Tools")
    assert (ctx.dir / "agent-extract" / "downloads").is_dir() and dump_dir(ctx).is_dir()
    # The app later runs what is in these folders, so the agent must not change them.
    write_only = f"Write only in {ctx.dir / 'agent-extract'} and {dump_dir(ctx)}."
    assert f"- Do not change {settings.tool_dir}; copy what you need into your working folder. {write_only}" in text
    with_tools = settings.model_copy(update={"user_tools_dir": "D:/my tools"})
    with ctx.Session() as db:
        text = write_instructions(ctx, with_tools, db.get_one(Project, ctx.slug)).read_text(encoding="utf-8")
    assert f"- Do not change {settings.tool_dir} or D:/my tools; copy what you need into your working folder." in text


def test_snapshot_diff(sample_game):
    (sample_game / "unencrypted").mkdir()
    before = snapshot(sample_game)
    (sample_game / "unencrypted" / "x.scn").write_bytes(b"x")
    with (sample_game / "data.xp3").open("ab") as f:
        f.write(b"more")
    assert diff_snapshots(before, snapshot(sample_game)) == ["added unencrypted/x.scn", "changed data.xp3"]
    (sample_game / "game.exe").unlink()
    (sample_game / "out").mkdir()  # a new folder is listed, not what it holds
    (sample_game / "out" / "a.ks").write_bytes(b"a")
    assert diff_snapshots(before, snapshot(sample_game)) == [
        "added out/",
        "added unencrypted/x.scn",
        "changed data.xp3",
        "removed game.exe",
    ]


def test_run_extract_success(ctx, settings, sample_game, agy, start):
    def work():
        scn = fake_scn([{"message": "あ"}, {"name": "少女", "message": "「え？」"}])
        (dump_dir(ctx) / "a.ks.scn").write_bytes(scn)
        (ctx.dir / "agent-extract" / "extract-notes.md").write_text("Used KrkrExtractForCxdecV2.", encoding="utf-8")

    long_output = "Command exited with code 0.\n" + "y" * 3000  # whole, the line is over the 2,000 cut
    info = {"name": "run_command", "parameters": {"CommandLine": "dir"}, "output": long_output}
    step = {"state": "DONE", "step_type": "tool", "tool_name": "run_command", "tool_info": info}
    call = {**step, "state": "ACTIVE", "tool_info": {"name": "run_command", "parameters": {"CommandLine": "dir"}}}
    lines = [
        '{"type": "init"}',
        "x" * 3000,
        '{"event": "init"}',
        json.dumps({"event": "step_update", "step_update": call}),
        json.dumps({"event": "step_update", "step_update": step}),
    ]
    fake = agy(lines=lines, act=work)
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    assert fake.args == agy_command(settings, ctx, sample_game)
    common = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "text": True, "encoding": "utf-8"}
    assert fake.kwargs == {"cwd": ctx.dir / "agent-extract", **common, "errors": "replace", **NEW_GROUP}
    job, events = _job(ctx, job_id)
    assert job.status == "done" and job.started_at is not None and job.finished_at is not None
    output = [e for e in events if e.kind == "output"]
    assert [e.message for e in output] == ['{"type": "init"}', "x" * 2000, "run_command: Command exited with code 0."]
    assert output[2].data == {"detail": long_output} and not output[2].decision
    [call_event] = [e for e in events if e.kind == "tool"]
    assert call_event.message == "run_command: dir" and call_event.decision
    [notes] = [e for e in events if e.kind == "extracted"]
    assert notes.decision and notes.data["note"] == "Used KrkrExtractForCxdecV2."
    assert [e.data["new"] for e in events if e.kind == "info" and "new" in e.data] == [2]
    assert _extracted_dir(ctx) == str(dump_dir(ctx))
    assert not any(e.kind in ("guard", "failed") for e in events)


def test_run_extract_imports_a_game_whose_archive_index_is_unreadable(ctx, settings, sample_game, agy, start):
    (sample_game / "broken.xp3").write_bytes(b"junk" * 20)  # scripts from an agent mean the game is protected
    agy(act=lambda: (dump_dir(ctx) / "a.ks.scn").write_bytes(fake_scn([{"message": "あ"}])))
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    job, events = _job(ctx, job_id)
    assert job.status == "done", [e.message for e in events if e.kind == "failed"]
    with ctx.Session() as db:
        assert db.get_one(Project, ctx.slug).needs_unencrypted_dll is True


def test_run_extract_keeps_the_scripts_only_in_the_previous_extracted_folder(ctx, settings, tmp_path, agy, start):
    (tmp_path / "garbro").mkdir()  # a partial extraction the user set before letting the agent extract
    (tmp_path / "garbro/b.ks.scn").write_bytes(fake_scn([{"message": "い"}]))
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).extracted_dir = str(tmp_path / "garbro")
        db.commit()
    assert run_import(ctx, settings, None)["new"] == 1
    agy(act=lambda: (dump_dir(ctx) / "a.ks.scn").write_bytes(fake_scn([{"message": "あ"}])))
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    _, events = _job(ctx, job_id)
    [summary] = [e.data for e in events if e.kind == "info" and "new" in e.data]
    assert (summary["new"], summary["kept"], summary["orphaned"]) == (1, 1, 0)
    assert sorted(p.name for p in dump_dir(ctx).iterdir()) == ["a.ks.scn", "b.ks.scn"]


def test_run_extract_no_scripts(ctx, settings, agy, start):
    agy(lines=["nothing here"])
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    job, events = _job(ctx, job_id)
    assert job.status == "done_with_errors"
    assert "No raw scripts were found." in [e.message for e in events]
    assert _extracted_dir(ctx) is None


def test_import_dump_merges_the_unreadable_names_into_the_summary(ctx, settings, monkeypatch):
    from app.extracting import _import_dump

    folder = dump_dir(ctx)
    folder.mkdir()
    (folder / "a.ks.scn").write_bytes(b"x")
    summary = {"new": 0, "kept": 0, "moved": 0, "orphaned": 0, "unreadable": ["b", "a"]}
    monkeypatch.setattr("app.extracting.run_import", lambda *a, **k: dict(summary))
    with ctx.Session() as db:
        job = Job(stage="extract", runner={}, scope={}, options={"extract": True}, log=[])
        db.add(job)
        db.commit()
        job_id = job.id
    assert _import_dump(ctx, settings, job_id, unreadable=["a", "c"]) == "done"
    _, events = _job(ctx, job_id)
    [imported] = [e for e in events if e.message.startswith("Imported:")]
    assert imported.data["unreadable"] == ["b", "a", "c"]  # de-duplicated, order kept


def test_the_import_log_line_names_the_scripts_it_could_not_read(ctx, settings, agy, start, monkeypatch):
    """A headless run has no page to show the skipped scripts on, so the log line carries the count."""
    summary = {"kept": 1, "moved": 0, "new": 5, "orphaned": 0, "needs_unencrypted_dll": False,
               "unreadable": ["ysbin/yst00193.ybn"]}
    monkeypatch.setattr("app.extracting.run_import", lambda *a, **kw: dict(summary))
    agy(act=lambda: (dump_dir(ctx) / "a.ks.scn").write_bytes(fake_scn([{"message": "あ"}])))
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    _, events = _job(ctx, job_id)
    [imported] = [e for e in events if e.kind == "info" and e.message.startswith("Imported:")]
    assert imported.message.endswith("1 script could not be read")
    assert imported.data["unreadable"] == ["ysbin/yst00193.ybn"]
    job, _ = _job(ctx, job_id)
    assert job.summary["import"] == {"new": 5, "kept": 1, "moved": 0, "orphaned": 0,
                                     "unreadable": ["ysbin/yst00193.ybn"]}


def test_the_import_log_line_says_nothing_about_unreadable_scripts_when_there_are_none(
        ctx, settings, agy, start, monkeypatch):
    monkeypatch.setattr("app.extracting.run_import", lambda *a, **kw: {
        "kept": 1, "moved": 0, "new": 5, "orphaned": 0, "needs_unencrypted_dll": False})
    agy(act=lambda: (dump_dir(ctx) / "a.ks.scn").write_bytes(fake_scn([{"message": "あ"}])))
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    _, events = _job(ctx, job_id)
    [imported] = [e for e in events if e.kind == "info" and e.message.startswith("Imported:")]
    assert imported.message == "Imported: 5 new, 1 kept, 0 moved, 0 orphaned lines"


def test_run_extract_reports_game_folder_changes_and_downloads(ctx, settings, sample_game, agy, start):
    def work():
        (sample_game / "foo.txt").write_text("x", encoding="utf-8")
        (ctx.dir / "agent-extract" / "downloads" / "t.exe").write_bytes(b"tool")

    agy(act=work)
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    _, events = _job(ctx, job_id)
    [guard] = [e for e in events if e.kind == "guard"]
    assert guard.decision and "added foo.txt" in guard.message
    sha = hashlib.sha256(b"tool").hexdigest()
    assert any("t.exe" in e.message and sha in e.message for e in events)


def test_run_extract_logs_only_this_runs_downloads(ctx, settings, sample_game, agy, start):
    downloads = ctx.dir / "agent-extract" / "downloads"
    downloads.mkdir(parents=True)
    (downloads / "old.rar").write_bytes(b"from an earlier run")
    (downloads / "again.zip").write_bytes(b"v1")

    def work():
        (downloads / "again.zip").write_bytes(b"v2")  # downloaded again with new content
        (downloads / "new.exe").write_bytes(b"new")

    agy(act=work)
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    _, events = _job(ctx, job_id)
    [listed] = [e for e in events if e.message.startswith("Downloaded: ")]
    assert set(listed.data["downloads"]) == {"again.zip", "new.exe"}
    assert "old.rar" not in listed.message


def test_run_extract_with_only_earlier_downloads_logs_none(ctx, settings, sample_game, agy, start):
    downloads = ctx.dir / "agent-extract" / "downloads"
    downloads.mkdir(parents=True)
    (downloads / "old.rar").write_bytes(b"from an earlier run")
    agy()
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    _, events = _job(ctx, job_id)
    assert not [e for e in events if e.message.startswith("Downloaded: ")]


@pytest.mark.parametrize("case", ["timeout", "stop"])
def test_run_extract_timeout_and_stop(case, ctx, settings, agy, start, kills, monkeypatch):
    job_id = start(ctx, settings)

    def work():
        (dump_dir(ctx) / "a.ks").write_bytes(b"half")  # a killed agent's leftovers are not imported
        if case == "stop":  # what the stop route writes while the run is going
            with ctx.Session() as db:
                db.get_one(Job, job_id).status = "cancelled"
                db.commit()

    if case == "timeout":
        monkeypatch.setattr("app.extracting.EXTRACT_TIMEOUT_S", 0)
    fake = agy(lines=["working"], act=work, hang=True)
    run_extract(ctx, settings, job_id)
    job, events = _job(ctx, job_id)
    assert kills == [fake] and job.finished_at is not None and _extracted_dir(ctx) is None
    assert procs._live == {}
    assert [e.message for e in events if e.kind == "output"] == ["working"]
    if case == "timeout":
        assert job.status == "failed"
        assert any("timed out after 30 minutes" in e.message for e in events if e.kind == "failed")
    else:
        assert job.status == "cancelled"


@pytest.mark.parametrize("kill_fails", [False, True])
def test_run_extract_error_stops_the_agent(kill_fails, ctx, settings, agy, start, kills, monkeypatch):
    """An error mid-run (here a locked database) must not leave agy running with no deadline, and a kill that fails
    is logged without hiding the error."""
    fake = agy(lines=["working"], hang=True)
    job_id = start(ctx, settings)
    locked = OperationalError("INSERT INTO job_event", {}, Exception("database is locked"))

    def flush(*args):
        raise locked

    def failing_kill(proc):
        kills.append(proc)
        raise OSError("Access is denied")

    monkeypatch.setattr("app.extracting._flush", flush)
    if kill_fails:
        monkeypatch.setattr("app.core.proc.kill_tree", failing_kill)
    with pytest.raises(OperationalError) as raised:
        run_extract(ctx, settings, job_id)
    fake.kill()  # ends the fake's output when the kill above failed
    assert raised.value is locked and kills == [fake] and procs._live == ({fake: None} if kill_fails else {})
    job, events = _job(ctx, job_id)
    assert job.status == "failed" and job.finished_at is not None
    not_stopped = [e.message for e in events if e.message.startswith("Could not stop the agent")]
    assert not_stopped == (["Could not stop the agent: OSError: Access is denied"] if kill_fails else [])


def test_server_exit_kills_a_running_agent(ctx, settings, agy, start, kills):
    fake = agy(lines=["working"], hang=True)
    job_id = start(ctx, settings)
    run = threading.Thread(target=run_extract, args=(ctx, settings, job_id), daemon=True)
    run.start()
    try:
        assert fake.running.wait(5) and procs._live == {fake: None}
        procs.kill_live()  # what atexit runs when the server exits
        run.join(5)
    finally:  # a failure above must not leave the run waiting out its 30 minutes
        fake.kill()
        run.join(5)
    assert kills == [fake] and procs._live == {}


def test_start_extract_refuses_while_a_job_is_active(ctx, settings, make_job_ctx):
    make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="paused")
    with pytest.raises(HTTPException) as e:
        start_extract(ctx, settings)
    assert e.value.status_code == 409
    with ctx.Session() as db:
        assert db.query(Job).count() == 1


def test_start_extract_refuses_while_a_dump_is_running(ctx, settings):
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).dump_state = {"started_at": "2026-10-22T00:00:00+00:00", "preexisting": []}
        db.commit()
    with pytest.raises(HTTPException) as e:
        start_extract(ctx, settings)
    assert (e.value.status_code, e.value.detail) == (409, "finish the dump before letting an agent extract")
    with ctx.Session() as db:
        assert db.query(Job).count() == 0


def test_active_extract_job_id(ctx, make_job_ctx):
    with ctx.Session() as db:
        assert active_extract_job_id(db) is None
    make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="running")  # not an extract job
    make_job_ctx(ctx, stage="extract", options={"extract": True}, status="done")
    with ctx.Session() as db:
        assert active_extract_job_id(db) is None
    ids = [make_job_ctx(ctx, stage="extract", options={"extract": True}, status=s) for s in ("paused", "running")]
    with ctx.Session() as db:
        assert active_extract_job_id(db) == ids[-1]


def test_active_extract_follows_a_cancelled_job_until_it_finishes(ctx):
    from datetime import UTC, datetime
    from app.queries import active_extract
    with ctx.Session() as db:
        job = Job(stage="extract", status="cancelled", runner={}, scope={}, options={"extract": True, "method": "cxdec"}, log=[])
        db.add(job)
        db.commit()
        assert active_extract(db) == (job.id, "cxdec")
        job.finished_at = datetime.now(UTC)
        db.commit()
        assert active_extract(db) == (None, None)


def test_start_extract_creates_the_job_and_its_thread(ctx, settings, monkeypatch):
    started = []
    monkeypatch.setattr("app.extracting.threading.Thread", lambda **kw: SimpleNamespace(start=lambda: started.append(kw)))
    job_id = start_extract(ctx, settings)
    assert started == [{"target": run_extract, "args": (ctx, settings, job_id), "daemon": True}]
    with ctx.Session() as db:
        job = db.get_one(Job, job_id)
        assert (job.stage, job.status, job.runner, job.options) == ("extract", "queued", {"name": "agy", "type": "agy"}, {"extract": True, "runner_config": None, "mode": "approval"})
        assert latest_pipeline_job(db) is None  # not a pipeline run: the project's last run stays as it was


def test_checks_run_after_a_run_and_remove_the_leftovers(ctx, settings, agy, start):
    def work():
        (dump_dir(ctx) / "a.ks.scn").write_bytes(fake_scn([{"message": "あ"}]))
        output = ctx.dir / "agent-extract" / "cxdec-out" / "data.xp3"
        output.mkdir(parents=True)
        (output / "unnamed").write_bytes(b"PSB\0")
        incoming = ctx.dir / "agent-extract" / "cxdec-in"
        incoming.mkdir()
        (incoming / "x").write_bytes(b"x")

    agy(act=work)
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    job, events = _job(ctx, job_id)
    assert job.status == "done"
    assert ("info", "dump\\ holds 1 script files") in [(e.kind, e.message) for e in events]
    assert any(e.kind == "guard" and "1 possible scenes" in e.message for e in events)
    assert len([e for e in events if e.kind == "info" and e.message.startswith("The app removed ")]) == 2
    assert not (ctx.dir / "agent-extract" / "cxdec-in").exists()
    assert not (ctx.dir / "agent-extract" / "cxdec-out").exists()
    assert _extracted_dir(ctx) == str(dump_dir(ctx))


@pytest.mark.parametrize("case", ["stop", "timeout"])
def test_checks_run_on_a_stopped_run(case, ctx, settings, agy, start, kills, monkeypatch):
    job_id = start(ctx, settings)

    def work():
        (dump_dir(ctx) / "a.ks").write_bytes(b"half")
        (ctx.dir / "agent-extract" / "cxdec-out").mkdir()
        if case == "stop":
            with ctx.Session() as db:
                db.get_one(Job, job_id).status = "cancelled"
                db.commit()

    if case == "timeout":
        monkeypatch.setattr("app.extracting.EXTRACT_TIMEOUT_S", 0)
    fake = agy(act=work, hang=True)
    run_extract(ctx, settings, job_id)
    job, events = _job(ctx, job_id)
    assert kills == [fake] and job.status == ("cancelled" if case == "stop" else "failed")
    assert any(e.message == "dump\\ holds 1 script files; not imported: the run did not end on its own" for e in events)
    assert not (ctx.dir / "agent-extract" / "cxdec-out").exists()
    assert _extracted_dir(ctx) is None


@pytest.mark.parametrize("case", ["normal", "stop", "timeout"])
def test_checks_failure_preserves_outcome_and_import(case, ctx, settings, agy, start, monkeypatch, caplog):
    job_id = start(ctx, settings)

    def work():
        (dump_dir(ctx) / "a.ks.scn").write_bytes(fake_scn([{"message": "あ"}]))
        if case == "stop":
            with ctx.Session() as db:
                db.get_one(Job, job_id).status = "cancelled"
                db.commit()

    def fail(*args, **kwargs):
        raise RuntimeError("check broke")

    monkeypatch.setattr("app.extracting.after_run_events", fail, raising=False)
    if case == "timeout":
        monkeypatch.setattr("app.extracting.EXTRACT_TIMEOUT_S", 0)
    agy(act=work, hang=case != "normal")
    run_extract(ctx, settings, job_id)
    job, events = _job(ctx, job_id)
    assert job.status == {"normal": "done", "stop": "cancelled", "timeout": "failed"}[case]
    assert (_extracted_dir(ctx) is not None) == (case == "normal")
    assert len([e for e in events if e.kind == "failed" and "check broke" in e.message]) == 1
    assert "check broke" in caplog.text


def test_checks_failure_event_is_best_effort(ctx, settings, agy, start, monkeypatch):
    agy(act=lambda: (dump_dir(ctx) / "a.ks.scn").write_bytes(fake_scn([{"message": "あ"}])))
    job_id = start(ctx, settings)

    def fail(*args, **kwargs):
        raise RuntimeError("check broke")

    from app import extracting
    original_log = extracting._log

    def fail_error_log(ctx, job_id, kind, message, data=None):
        if "check broke" in message:
            raise RuntimeError("log broke")
        return original_log(ctx, job_id, kind, message, data)

    monkeypatch.setattr(extracting, "after_run_events", fail, raising=False)
    monkeypatch.setattr(extracting, "_log", fail_error_log)
    run_extract(ctx, settings, job_id)
    assert _job(ctx, job_id)[0].status == "done"
    assert _extracted_dir(ctx) == str(dump_dir(ctx))


def _extract_runner(ctx, settings, *, kind='api', batch=False):
    from app.core.config import RunnerConfig
    runner = RunnerConfig(name='extractor', type=kind, model='model-x', base_url='https://example.com', batch=batch)
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).stage_runners = {'extract': runner.name}
        db.commit()
    return settings.model_copy(update={'runners': [runner]})


def test_agy_command_adds_the_runner_model(ctx, settings, sample_game):
    assert agy_command(settings, ctx, sample_game, 'model-x') == agy_command(settings, ctx, sample_game) + ['--model', 'model-x']


def test_unset_extract_runner_runs_agy_as_before(ctx, settings, sample_game, agy, start):
    fake = agy()
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    assert fake.args == agy_command(settings, ctx, sample_game)
    assert _job(ctx, job_id)[0].runner == {'name': 'agy', 'type': 'agy'}


def test_missing_extract_runner_is_409_and_makes_no_job(ctx, settings):
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).stage_runners = {'extract': 'missing'}
        db.commit()
    with pytest.raises(HTTPException) as error:
        start_extract(ctx, settings)
    assert (error.value.status_code, error.value.detail) == (409, 'the extract runner is not in Settings')
    with ctx.Session() as db:
        assert db.query(Job).count() == 0


def test_batch_runner_is_409(ctx, settings):
    settings = _extract_runner(ctx, settings, batch=True)
    with pytest.raises(HTTPException) as error:
        start_extract(ctx, settings)
    assert (error.value.status_code, error.value.detail) == (409, 'a batch runner cannot extract')


def test_api_runner_does_not_need_agy(ctx, settings, start):
    settings = _extract_runner(ctx, settings).model_copy(update={'agy_path': '/missing/agy'})
    job_id = start(ctx, settings)
    assert _job(ctx, job_id)[0].runner == {'name': 'extractor', 'type': 'api'}


def test_api_run_reports_imports_and_keeps_the_guard(ctx, settings, sample_game, start, monkeypatch):
    from tests.assistant.fakes import ScriptedChat, calls, text
    settings = _extract_runner(ctx, settings)
    (sample_game / 'a.ks.scn').write_bytes(fake_scn([{'message': 'あ'}]))
    chat = ScriptedChat([calls(('copy_files', {'src_dir': str(sample_game), 'dest_dir': str(dump_dir(ctx)), 'pattern': '*.scn'})), text('done')])
    monkeypatch.setattr('app.extracting.ApiRunner', lambda *args: chat)
    monkeypatch.setattr('app.extracting.get_key', lambda *args: None)
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    job, events = _job(ctx, job_id)
    assert job.status == 'done'
    assert _extracted_dir(ctx) == str(dump_dir(ctx))
    assert any('left no extract-notes.md' in e.message for e in events)
    assert not any(e.kind == 'guard' for e in events)


@pytest.mark.parametrize('outcome', ['cancelled', 'failed'])
def test_api_run_stopped_is_not_imported(outcome, ctx, settings, start, monkeypatch):
    settings = _extract_runner(ctx, settings)
    monkeypatch.setattr('app.extracting.get_key', lambda *args: None)
    def stopped(*args, **kwargs):
        (dump_dir(ctx) / 'a.ks').write_bytes(b'partial')
        return outcome
    monkeypatch.setattr('app.extracting.run_api_agent', stopped)
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    job, events = _job(ctx, job_id)
    assert job.status == outcome and _extracted_dir(ctx) is None
    assert any('not imported' in e.message for e in events)
    assert any('left no extract-notes.md' in e.message for e in events)


def test_instructions_for_api_name_the_tools(ctx, settings):
    with ctx.Session() as db:
        text = write_instructions(ctx, settings, db.get_one(Project, ctx.slug), api=True).read_text(encoding='utf-8')
    assert 'copy_files' in text and 'write_file' in text and 'run(program=' in text
    assert str(settings.tool_dir / 'Cxdec_Tools' / 'cxdec-tools.exe') in text


def test_api_unexpected_failure_still_reports_and_checks(ctx, settings, start, monkeypatch):
    settings = _extract_runner(ctx, settings)
    monkeypatch.setattr('app.extracting.get_key', lambda *args: None)
    def fail(*args, **kwargs):
        (dump_dir(ctx) / 'partial.ks').write_bytes(b'partial')
        raise RuntimeError('provider failed')
    monkeypatch.setattr('app.extracting.run_api_agent', fail)
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    job, events = _job(ctx, job_id)
    assert job.status == 'failed' and _extracted_dir(ctx) is None
    assert any('not imported' in e.message for e in events)
    assert any('left no extract-notes.md' in e.message for e in events)


def test_runner_and_mode_are_frozen_when_queued(ctx, settings, start, monkeypatch):
    settings = _extract_runner(ctx, settings)
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).extract_mode = 'yolo'
        db.commit()
    monkeypatch.setattr('app.extracting.get_key', lambda *args: None)
    seen = []
    monkeypatch.setattr('app.extracting.run_api_agent', lambda *args, **kwargs: seen.append((args[2].name, kwargs['mode'])) or 'failed')
    job_id = start(ctx, settings)
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        project.stage_runners = {}
        project.extract_mode = 'approval'
        db.commit()
    settings.runners.clear()
    run_extract(ctx, settings, job_id)
    assert seen == [('extractor', 'yolo')]


def test_api_reports_scrub_notes_downloads_and_checks(ctx, settings, start, monkeypatch):
    settings = _extract_runner(ctx, settings).model_copy(update={'access_token': 'token-secret'})
    monkeypatch.setattr('app.extracting.get_key', lambda *args: 'key-secret')
    def work(*args, **kwargs):
        workdir = ctx.dir / 'agent-extract'
        (workdir / 'extract-notes.md').write_text('token-secret key-secret')
        (workdir / 'downloads' / 'key-secret.txt').write_text('x')
        return 'failed'
    monkeypatch.setattr('app.extracting.run_api_agent', work)
    monkeypatch.setattr('app.extracting.after_run_events', lambda *a, **kw: [('guard', 'token-secret', {'key-secret': 'token-secret'})])
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    _, events = _job(ctx, job_id)
    assert 'token-secret' not in str([(e.message, e.data) for e in events])
    assert 'key-secret' not in str([(e.message, e.data) for e in events])
    assert any('***' in str(e.data) for e in events)


def test_key_lookup_failure_still_reports_and_checks(ctx, settings, start, monkeypatch):
    settings = _extract_runner(ctx, settings)
    def fail(*args):
        raise RuntimeError('keyring unavailable')
    monkeypatch.setattr('app.extracting.get_key', fail)
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    job, events = _job(ctx, job_id)
    assert job.status == 'failed' and _extracted_dir(ctx) is None
    assert any('left no extract-notes.md' in e.message for e in events)
    assert any('dump\\ holds' in e.message for e in events)


def test_stop_during_checks_prevents_import(ctx, settings, start, monkeypatch):
    settings = _extract_runner(ctx, settings)
    monkeypatch.setattr('app.extracting.get_key', lambda *args: None)
    monkeypatch.setattr('app.extracting.run_api_agent', lambda *args, **kwargs: None)
    def checks(*args, **kwargs):
        (dump_dir(ctx) / 'partial.ks').write_bytes(b'partial')
        with ctx.Session() as db:
            db.get_one(Job, job_id).status = 'cancelled'
            db.commit()
        return []
    monkeypatch.setattr('app.extracting.after_run_events', checks)
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    assert _job(ctx, job_id)[0].status == 'cancelled' and _extracted_dir(ctx) is None


def test_api_unexpected_report_error_does_not_leak_secrets(ctx, settings, start, monkeypatch):
    settings = _extract_runner(ctx, settings).model_copy(update={'access_token': 'token-secret'})
    monkeypatch.setattr('app.extracting.get_key', lambda *args: 'key-secret')
    monkeypatch.setattr('app.extracting.run_api_agent', lambda *args, **kwargs: 'failed')
    def fail(*args):
        raise RuntimeError('token-secret key-secret')
    monkeypatch.setattr('app.extracting._report', fail)
    job_id = start(ctx, settings)
    with pytest.raises(RuntimeError):
        run_extract(ctx, settings, job_id)
    job, events = _job(ctx, job_id)
    assert 'token-secret' not in str(job.log) + str([(e.message, e.data) for e in events])
    assert 'key-secret' not in str(job.log) + str([(e.message, e.data) for e in events])


@pytest.mark.parametrize("api", [False, True])
def test_instructions_name_the_bundled_garbro_in_both_texts(ctx, settings, api):
    with ctx.Session() as db:
        text = write_instructions(ctx, settings, db.get_one(Project, ctx.slug), api=api).read_text(encoding="utf-8")
    assert str(settings.tool_dir / "GARbro" / "GARbro.Console.exe") in text
    assert "unknown format" in text and "Extract with bundled tools" in text


def test_instructions_order_garbro_before_cxdec_and_check_before_dump(ctx, settings):
    with ctx.Session() as db:
        text = write_instructions(ctx, settings, db.get_one(Project, ctx.slug)).read_text(encoding="utf-8")
    assert text.index("try GARbro first") < text.index("recover xp3hnp")
    check = text[text.index("Whichever tool extracted"):]
    check = check[: check.index("\n\n")]
    assert "PSB" in check and "FE FE" in check
    assert "C4. After the check in step 3 passes, copy story scripts" in text


def test_known_tools_lists_garbro_as_bundled():
    assert "GARbro console (bundled)" in KNOWN_TOOLS and "Probably can't recover" not in KNOWN_TOOLS
    assert KNOWN_TOOLS.splitlines()[3].startswith("| GARbro console (bundled)")


def test_instructions_for_api_say_only_bundled_and_downloaded_programs_run(ctx, settings):
    with ctx.Session() as db:
        text = write_instructions(ctx, settings, db.get_one(Project, ctx.slug), api=True).read_text(encoding='utf-8')
    api = text[text.index('## API tools'):]
    assert 'only programs under' in api and 'python, node, cmd.exe, powershell' in api
    assert str(settings.tool_dir) in api and 'downloads' in api


@pytest.mark.parametrize("api", [False, True])
def test_instructions_say_when_to_stop_early(ctx, settings, api):
    with ctx.Session() as db:
        text = write_instructions(ctx, settings, db.get_one(Project, ctx.slug), api=api).read_text(encoding="utf-8")
    stop = text[text.index("## When to stop early"):]
    stop = stop[: stop.index("\n## ")]
    assert "salt pointer pattern not found" in stop and "unknown format" in stop
    assert "do not write your own archive reader or decryptor" in stop and "Dump by playing" in stop
    assert text.index("## When to stop early") < text.index("## Known tools")


def test_extract_import_logs_parser_note(ctx, settings, agy, start):
    from app.engines.kirikiri.adapter import PARSER_NOTE

    def write_scripts():
        for i in range(10):
            (dump_dir(ctx) / f'{i}.ks').write_text('one\n\ntwo\n', encoding='utf-8')
    agy(act=write_scripts)
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    job, events = _job(ctx, job_id)
    assert job.status == 'done'
    assert any(e.kind == 'info' and e.message == PARSER_NOTE for e in events)


@pytest.mark.parametrize("api", [False, True])
def test_xp3brute_agent_instructions(ctx, settings, api):
    with ctx.Session() as db:
        text = write_instructions(ctx, settings, db.get_one(Project, ctx.slug), api=api).read_text(encoding="utf-8")
    tool = settings.tool_dir / "xp3-brute" / "xp3brute.exe"
    incoming = ctx.dir / "agent-extract" / "xp3brute-in"
    output = ctx.dir / "agent-extract" / "xp3brute-out"
    assert f'"{tool}" unpack "<copied archive>" "{output}\\<archive name>" --exe "<copied exe>" --filter-exe "{incoming}" --no-hx-name-bootstrap --no-progress' in text
    assert "every `*.dll` and `*.tpm`" in text and "keep the `plugin` folder" in text
    assert text.index("C6.") < text.index("4. If GARbro and Cxdec_Tools both fail") < text.index("## Known tools")
    stop = text.split("## When to stop early")[1].split("## Known tools")[0]
    assert "xp3-brute" in stop
    assert "xp3-brute (optional)" in KNOWN_TOOLS and "If that file does not exist, skip this step" in text
    if api:
        assert f"run(program={tool}," in text.split("## API tools")[1]


def test_xp3brute_leftovers_are_removed(ctx, settings, agy, start):
    def work():
        for name in ("xp3brute-in", "xp3brute-out"):
            folder = ctx.dir / "agent-extract" / name
            folder.mkdir()
            (folder / "file").write_bytes(b"x")
    agy(act=work)
    job_id = start(ctx, settings)
    run_extract(ctx, settings, job_id)
    for name in ("xp3brute-in", "xp3brute-out"):
        assert not (ctx.dir / "agent-extract" / name).exists()


def test_codex_runner_is_409(ctx, settings):
    settings = _extract_runner(ctx, settings, kind='codex')
    with pytest.raises(HTTPException) as error:
        start_extract(ctx, settings)
    assert (error.value.status_code, error.value.detail) == (409, 'a Codex runner cannot extract')


@pytest.mark.parametrize("api", [False, True])
def test_instructions_name_msg_tool_for_visible_archives(ctx, settings, api):
    """Its last line is the only sign of a failure, and without the two flags a script differs from its original."""
    with ctx.Session() as db:
        text = write_instructions(ctx, settings, db.get_one(Project, ctx.slug), api=api).read_text(encoding="utf-8")
    exe, out = settings.tool_dir / "msg-tool" / "msg_tool.exe", ctx.dir / "agent-extract" / "msgtool-out"
    step = text[text.index("1. For an archive whose names are visible"):text.index("2. For an archive marked")]
    assert f'"{exe}" unpack --xp3-no-mdf-decompress --xp3-no-simple-crypt "<archive>" "{out}\\<archive name>.x"' in step
    assert "`Error:` is not 0" in step and "--xp3-game-title" in step and "does not exist" in step
    assert text.index("try GARbro first") < text.index(str(exe)) < text.index("recover xp3hnp")
    stop = text[text.index("## When to stop early"):text.index("## Known tools")]
    assert "msg-tool" in stop
    assert "| msg-tool (bundled)" in KNOWN_TOOLS and "`msg_tool.exe`" in text[text.index("## Bundled tools"):]


def test_api_instructions_name_msg_tool(ctx, settings):
    with ctx.Session() as db:
        text = write_instructions(ctx, settings, db.get_one(Project, ctx.slug), api=True).read_text(encoding="utf-8")
    assert f"run(program={settings.tool_dir / 'msg-tool' / 'msg_tool.exe'}, args=[" in text[text.index("## API tools"):]


def test_what_the_agent_unpacked_with_msg_tool_is_removed():
    from app.extract_checks import LEFTOVERS
    assert "msgtool-out" in LEFTOVERS


def test_the_instructions_say_that_msg_tool_needs_an_output_folder():
    from app import extracting
    assert "without one it writes beside the archive, into the game folder" in " ".join(extracting._INSTRUCTIONS.split())
