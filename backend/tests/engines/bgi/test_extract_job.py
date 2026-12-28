"""The BGI extraction job: GARbro runs as stop-aware tool calls, the scripts are read, the pairs are staged
and moved into dump/ only at the end, and the shared import follows. GARbro is a fake run through the real
`_run_tool`."""

import hashlib
import json
import math
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import bgi_extract, cxdec_extract as cx, cxdec_process
from app.bgi_extract import Stopped, job_runner, run_bgi_extract, start_bgi_extract
from app.core.tools import ToolMissing
from app.db.models import Job, JobEvent, Line, Project
from app.dumping import dump_dir
from app.engines.bgi import extract as bgi_read
from app.projects import create_project
from tests.fake_msg_tool import script_for
from tests.engines.bgi.helpers import (
    BROKEN_SCRIPT,
    EMPTY_SCRIPT,
    FAKE_GARBRO,
    SCENE_A,
    SCENE_B,
    bgi_game,
)

ARCHIVE = "data01000.arc"


@pytest.fixture
def faked_tools(tools, monkeypatch):
    """`cx._run_tool` wrapped so the fake GARbro runs through the real function. `kwargs` holds every call's keyword
    arguments; `before(command)` runs at the start of each call."""
    monkeypatch.setattr(cx, "POLL_S", 0.02)
    spy = SimpleNamespace(kwargs=[], before=None)
    real = cx._run_tool

    def wrapper(ctx, job_id, command, **kw):
        spy.kwargs.append(kw)
        if spy.before:
            spy.before(command)
        return real(ctx, job_id, [sys.executable, str(script_for(command, FAKE_GARBRO)), *command[1:]], **kw)

    monkeypatch.setattr(cx, "_run_tool", wrapper)
    return spy


@pytest.fixture
def make(tmp_path, tools, faked_tools):
    def make(archives):
        game = bgi_game(tmp_path, tools, archives)
        return create_project(tools.settings, title="bgi", game_path=game, extracted_dir=None, game_exe="game.exe"), game

    return make


@pytest.fixture
def queue_job(tools, monkeypatch):
    """start_bgi_extract without its thread: the test runs the job itself."""

    def queue(ctx) -> int:
        with monkeypatch.context() as m:
            m.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: None))
            return start_bgi_extract(ctx, tools.settings)

    return queue


@pytest.fixture
def run_job(tools, queue_job):
    def run(ctx) -> int:
        job_id = queue_job(ctx)
        run_bgi_extract(ctx, tools.settings, job_id)
        return job_id

    return run


def job_of(ctx, job_id) -> tuple[Job, list[JobEvent]]:
    with ctx.Session() as db:
        events = db.query(JobEvent).filter(JobEvent.job_id == job_id).order_by(JobEvent.id).all()
        return db.get_one(Job, job_id), events


def extracted_dir(ctx) -> str | None:
    with ctx.Session() as db:
        return db.get_one(Project, ctx.slug).extracted_dir


def imported(events) -> JobEvent:
    [event] = [e for e in events if e.kind == "info" and "kept" in e.data]
    return event


def set_status(ctx, job_id, status) -> None:
    with ctx.Session() as db:
        db.get_one(Job, job_id).status = status
        db.commit()


def set_plan(tools, **changes) -> None:
    plan = json.loads(tools.plan.read_text())
    plan[ARCHIVE].update(changes)
    tools.plan.write_text(json.dumps(plan))


def snapshot(folder: Path) -> dict:
    return {
        p.relative_to(folder).as_posix(): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_size, p.stat().st_mtime_ns)
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def test_a_run_writes_the_pairs_sets_extracted_dir_and_imports(make, run_job):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A}})
    job_id = run_job(ctx)
    job, events = job_of(ctx, job_id)
    assert job.status == "done"
    assert sorted(p.name for p in dump_dir(ctx).iterdir()) == ["scene_a.bgi", "scene_a.bgi.json"]
    assert extracted_dir(ctx) == str(dump_dir(ctx))
    with ctx.Session() as db:
        assert db.query(Line).count() == 35
    assert imported(events).data["new"] == 35
    assert not (ctx.dir / bgi_extract.WORK).exists()


def test_tool_output_is_not_logged(make, run_job):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A}})
    _, events = job_of(ctx, run_job(ctx))
    assert not [e for e in events if e.kind == "output"]


def test_an_unreadable_script_is_warned_about_and_reported_by_the_import(make, run_job):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A, "broken": BROKEN_SCRIPT, "lost": {"missing": True}}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    [warning] = [e for e in events if e.kind == "guard"]
    assert "broken" in warning.message and "lost" in warning.message
    assert warning.data == {"unreadable": ["broken", "lost"]}
    assert imported(events).data["unreadable"] == ["broken", "lost"]


def test_nothing_readable_ends_done_with_errors_without_importing(make, run_job):
    ctx, _ = make({ARCHIVE: {"broken": BROKEN_SCRIPT}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    assert "broken" in [e for e in events if e.kind == "failed"][-1].message
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None
    assert not [e for e in events if e.data and "kept" in e.data]


def test_a_script_with_no_text_is_kept_apart_from_the_scripts_to_import(make, run_job):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A, "root_common": EMPTY_SCRIPT}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert sorted(p.name for p in dump_dir(ctx).iterdir()) == ["flow", "scene_a.bgi", "scene_a.bgi.json"]
    assert (dump_dir(ctx) / "flow/root_common.bgi").read_bytes() == EMPTY_SCRIPT
    assert imported(events).data["unreadable"] == []


@pytest.mark.parametrize("name", ["sub/scene_a", "sub\\scene_a"])
def test_an_entry_with_a_folder_part_is_unread_and_not_written(make, run_job, name):
    ctx, _ = make({ARCHIVE: {"scene_b": SCENE_B, name: SCENE_A}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert sorted(p.name for p in dump_dir(ctx).iterdir()) == ["scene_b.bgi", "scene_b.bgi.json"]
    assert imported(events).data["unreadable"] == [name]


def test_case_colliding_entries_fail_the_job_naming_both_and_write_nothing(make, run_job):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A, "SCENE_A": SCENE_B}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "failed"
    message = [e for e in events if e.kind == "failed"][-1].message
    assert "scene_a.bgi" in message and "SCENE_A.bgi" in message
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None


def test_stop_kills_the_tool_and_leaves_dump_and_extracted_dir(make, queue_job, tools, faked_tools, monkeypatch):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A}})
    set_plan(tools, sleep=30)
    killed, original = [], cxdec_process.kill

    def kill(proc, job):
        killed.append(proc)
        original(proc, job)

    monkeypatch.setattr(cxdec_process, "kill", kill)
    started = threading.Event()
    faked_tools.before = lambda command: started.set()
    job_id = queue_job(ctx)
    thread = threading.Thread(target=run_bgi_extract, args=(ctx, tools.settings, job_id))
    thread.start()
    assert started.wait(10)
    set_status(ctx, job_id, "cancelled")
    thread.join(10)
    assert not thread.is_alive() and killed and killed[0].poll() is not None
    job, events = job_of(ctx, job_id)
    assert job.status == "cancelled"
    assert not [e for e in events if "Internal error" in e.message]  # a Stop is not an error
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None
    assert not (ctx.dir / bgi_extract.WORK).exists()


def test_stop_during_msg_tool(make, queue_job, tools, faked_tools):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A, "scene_b": {"missing": True}}})
    tools.msg_tool({ARCHIVE: {"entries": {"scene_b": SCENE_B}, "sleep": 30}})
    started = threading.Event()
    faked_tools.before = lambda command: "msg_tool" in command[0] and started.set()
    job_id = queue_job(ctx)
    thread = threading.Thread(target=run_bgi_extract, args=(ctx, tools.settings, job_id))
    thread.start()
    assert started.wait(10)
    set_status(ctx, job_id, "cancelled")
    thread.join(10)
    assert not thread.is_alive()
    job, events = job_of(ctx, job_id)
    assert job.status == "cancelled" and not [e for e in events if "Internal error" in e.message]
    assert not dump_dir(ctx).exists() and not (ctx.dir / bgi_extract.WORK).exists()


def test_a_timeout_in_msg_tool_keeps_the_other_archives(make, run_job, tools, monkeypatch):
    monkeypatch.setattr(bgi_extract, "TOOL_TIMEOUT_S", 3)
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A, "gone": {"missing": True}}, "data02000.arc": {"scene_b": SCENE_B}})
    tools.msg_tool({ARCHIVE: {"entries": {"gone": SCENE_B}, "sleep": 60}})
    job, events = job_of(ctx, run_job(ctx))
    assert [e for e in events if e.message.startswith("msg_tool timed out")]
    assert sorted(p.name for p in dump_dir(ctx).glob("*.bgi")) == ["scene_a.bgi", "scene_b.bgi"]
    assert "1 could not be read: gone" in [e.message for e in events]


def test_a_cancelled_job_spawns_no_further_tool(make, queue_job, faked_tools, tmp_path):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A}})
    job_id = queue_job(ctx)
    set_status(ctx, job_id, "cancelled")
    with pytest.raises(Stopped):
        job_runner(ctx, job_id)(["tool.exe"], tmp_path)
    assert faked_tools.kwargs == []


def test_stop_while_the_scripts_are_read_leaves_dump_alone(make, queue_job, tools, monkeypatch):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A}})
    job_id = queue_job(ctx)
    real = bgi_read.read_one

    def stopping(data):
        set_status(ctx, job_id, "cancelled")
        return real(data)

    monkeypatch.setattr(bgi_read, "read_one", stopping)
    run_bgi_extract(ctx, tools.settings, job_id)
    job, _ = job_of(ctx, job_id)
    assert job.status == "cancelled"
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None


def test_the_game_folder_is_unchanged(make, run_job):
    ctx, game = make({ARCHIVE: {"scene_a": SCENE_A, "broken": BROKEN_SCRIPT}})
    before = snapshot(game)
    assert run_job(ctx)
    assert snapshot(game) == before


def test_each_call_has_the_600_s_timeout_and_no_job_deadline(make, run_job, faked_tools):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A}})
    run_job(ctx)
    assert faked_tools.kwargs
    for kw in faked_tools.kwargs:
        assert kw["timeout_s"] == 600 and kw["deadline"] == math.inf
        assert kw["quiet"] is True and kw["listing"] is True
        assert kw["decode"] is bgi_read._decode  # the tools print cp932 on a Japanese Windows
        assert kw["fails"](1, [], None) is False  # the exit code is read by extract_scripts, not the runner


def test_a_failed_kill_keeps_the_work_folder(make, queue_job, tools, monkeypatch):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A}})
    set_plan(tools, sleep=30)
    processes = []

    def fail(proc, job):
        processes.append(proc)
        raise OSError("kill failed")

    monkeypatch.setattr(cxdec_process, "kill", fail)
    monkeypatch.setattr(bgi_extract, "TOOL_TIMEOUT_S", 0.1)
    job_id = queue_job(ctx)
    try:
        with pytest.raises(OSError, match="kill failed"):
            run_bgi_extract(ctx, tools.settings, job_id)
        assert processes
        assert (ctx.dir / bgi_extract.WORK).exists()
    finally:
        from app.core import proc

        if processes:
            if processes[0].poll() is None:
                proc.kill_tree(processes[0])
            processes[0].wait()


def test_a_second_run_keeps_the_pair_of_a_script_that_vanished(make, run_job, tools):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A, "scene_b": SCENE_B}})
    run_job(ctx)
    tools.plan.write_text(json.dumps({ARCHIVE: {"entries": {"scene_a": list(SCENE_A)}}}))
    job, _ = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert sorted(p.name for p in dump_dir(ctx).iterdir()) == [
        "scene_a.bgi", "scene_a.bgi.json", "scene_b.bgi", "scene_b.bgi.json",
    ]


def test_start_refuses_while_a_run_is_active(make, queue_job):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A}})
    queue_job(ctx)
    with pytest.raises(HTTPException) as refused:
        queue_job(ctx)
    assert (refused.value.status_code, refused.value.detail) == (409, "a run is already active")


def test_start_needs_a_bgi_archive(make, queue_job):
    ctx, game = make({ARCHIVE: {"scene_a": SCENE_A}})
    (game / ARCHIVE).unlink()
    with pytest.raises(HTTPException) as refused:
        queue_job(ctx)
    assert (refused.value.status_code, refused.value.detail) == (409, "no BGI archive in the game folder")


def test_start_needs_garbro(make, queue_job, tools):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A}})
    (tools.settings.tool_dir / "GARbro/GARbro.Console.exe").unlink()
    with pytest.raises(ToolMissing):
        queue_job(ctx)


def test_start_creates_an_extract_job_and_its_thread(make, tools, monkeypatch):
    ctx, _ = make({ARCHIVE: {"scene_a": SCENE_A}})
    started = []
    monkeypatch.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: started.append(kw)))
    job_id = start_bgi_extract(ctx, tools.settings)
    assert started[0]["target"] is run_bgi_extract and started[0]["daemon"] is True
    assert started[0]["args"] == (ctx, tools.settings, job_id)
    job, _ = job_of(ctx, job_id)
    assert (job.stage, job.status, job.options) == ("extract", "queued", {"extract": True, "method": "cxdec"})
