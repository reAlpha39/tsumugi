"""The Artemis extraction job: GARbro and VNTextPatch (fakes, run through the real `_run_tool`) feed a staged tree that
moves into dump/ after the last call, and the shared import follows. Nothing is written to the game folder."""

import hashlib
import json
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import artemis_extract, cxdec_extract as cx, cxdec_process
from app.api.projects import run_import
from app.artemis_extract import run_artemis_extract, start_artemis_extract
from app.core.tools import ToolMissing
from app.db.models import Job, JobEvent, Line, Project, ScriptFile
from app.dumping import dump_dir
from app.engines.artemis.extract import Extracted
from app.projects import create_project
from tests.engines.artemis.helpers import FAKE_GARBRO, FAKE_VNTEXTPATCH, SCENE_A, SCENE_B, artemis_game, render

ARCHIVE = "game.pfs"
BROKEN = b"garbage"
STORY = {r"script\scene_a.ast": render(SCENE_A), r"script\stub.ast": render([])}


@pytest.fixture
def faked_tools(tools, monkeypatch):
    """`cx._run_tool` wrapped so the fake GARbro and fake VNTextPatch run through the real function. `before(command)`
    runs at the start of each call with the command the job built."""
    monkeypatch.setattr(cx, "POLL_S", 0.02)
    spy = SimpleNamespace(kwargs=[], before=None)
    real = cx._run_tool

    def wrapper(ctx, job_id, command, **kw):
        spy.kwargs.append(kw)
        if spy.before:
            spy.before(command)
        fake = FAKE_GARBRO if command[0].endswith("GARbro.Console.exe") else FAKE_VNTEXTPATCH
        return real(ctx, job_id, [sys.executable, str(fake), *command[1:]], **kw)

    monkeypatch.setattr(cx, "_run_tool", wrapper)
    return spy


@pytest.fixture
def make(tmp_path, tools, faked_tools):
    """A game holding one `.pfs` archive with these entries; extra keywords join the fake GARbro's plan for it."""

    def make(entries, **plan):
        game = artemis_game(tmp_path / "game", archives={ARCHIVE: entries}, plan=tools.plan)
        if plan:
            planned = json.loads(tools.plan.read_text())
            planned[ARCHIVE].update(plan)
            tools.plan.write_text(json.dumps(planned))
        return create_project(
            tools.settings, title="artemis", game_path=game, extracted_dir=None, game_exe="game.exe"
        ), game

    return make


@pytest.fixture
def queue_job(tools, monkeypatch):
    """start_artemis_extract without its thread: the test runs the job itself."""

    def queue(ctx) -> int:
        with monkeypatch.context() as m:
            m.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: None))
            return start_artemis_extract(ctx, tools.settings)

    return queue


@pytest.fixture
def run_job(tools, queue_job):
    def run(ctx) -> int:
        job_id = queue_job(ctx)
        run_artemis_extract(ctx, tools.settings, job_id)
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


def files_under(folder: Path) -> list[str]:
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def snapshot(folder: Path) -> dict:
    return {
        p.relative_to(folder).as_posix(): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_size, p.stat().st_mtime_ns)
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def test_extracts_into_dump_and_imports(make, run_job):
    ctx, _ = make(STORY)
    job_id = run_job(ctx)
    job, events = job_of(ctx, job_id)
    assert job.status == "done"
    assert files_under(dump_dir(ctx)) == [
        "script/scene_a.ast",
        "script/scene_a.ast.json",
        "script/stub.ast",
        "script/stub.ast.json",
    ]
    assert json.loads((dump_dir(ctx) / "script/scene_a.ast.json").read_text(encoding="utf-8")) == SCENE_A
    assert json.loads((dump_dir(ctx) / "script/stub.ast.json").read_text(encoding="utf-8")) == []  # a stub keeps []
    assert extracted_dir(ctx) == str(dump_dir(ctx))
    with ctx.Session() as db:
        assert {f.relative_path for f in db.query(ScriptFile).all()} == {"script/scene_a.ast"}
        assert db.query(Line).count() == 4
    assert imported(events).data["new"] == 4
    # the stub is a script that was read, so it counts in the total
    assert [e.message for e in events if e.message.startswith("Read ")] == ["Read 4 messages from 2 scripts"]
    assert not (ctx.dir / artemis_extract.WORK).exists()


def test_a_run_keeps_the_translation_of_a_script_it_does_not_produce(make, run_job, tools, tmp_path):
    ctx, _ = make(STORY)
    old = tmp_path / "garbro"  # a previous extraction the owner had set as the extracted folder
    (old / "script").mkdir(parents=True)
    (old / "script/old.ast").write_bytes(render(SCENE_B))
    (old / "script/old.ast.json").write_text(json.dumps(SCENE_B, ensure_ascii=False), encoding="utf-8")
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).extracted_dir = str(old)
        db.commit()
    run_import(ctx, tools.settings, True)
    with ctx.Session() as db:
        line = db.query(Line).order_by(Line.id).first()
        line.translation, line.status = "Hello", "accepted"
        line_id = line.id
        db.commit()
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert imported(events).data["orphaned"] == 0
    with ctx.Session() as db:
        assert db.get_one(Line, line_id).translation == "Hello"
    assert (dump_dir(ctx) / "old.ast.json").exists()  # a bare .ast would be unreadable and orphan its lines


def test_unreadable_is_reported_and_the_rest_imports(make, run_job):
    ctx, _ = make({**STORY, r"script\broken.ast": BROKEN})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    [warning] = [e for e in events if e.kind == "guard"]
    assert "script/broken.ast" in warning.message
    assert warning.data == {"unreadable": ["script/broken.ast"]}
    assert imported(events).data["unreadable"] == ["script/broken.ast"]
    assert not (dump_dir(ctx) / "script/broken.ast").exists()  # a script with no JSON beside it could not be imported
    assert (dump_dir(ctx) / "script/scene_a.ast").exists()


def stop_checks(thread, killed, events):
    assert not thread.is_alive() and killed and killed[0].poll() is not None  # the tool is really gone
    assert not [e for e in events if "Internal error" in e.message]  # a Stop is not an error


def test_stop_during_garbro(make, queue_job, tools, faked_tools, monkeypatch, client):
    ctx, _ = make(STORY, sleep=30)  # the plan's sleep is per archive, so the listing call sleeps too
    killed, original = [], cxdec_process.kill

    def kill(proc, job):
        killed.append(proc)
        original(proc, job)

    monkeypatch.setattr(cxdec_process, "kill", kill)
    started = threading.Event()
    faked_tools.before = lambda command: started.set() if command[0].endswith("GARbro.Console.exe") else None
    job_id = queue_job(ctx)
    thread = threading.Thread(target=run_artemis_extract, args=(ctx, tools.settings, job_id))
    thread.start()
    assert started.wait(10)
    assert client.post(f"/api/projects/{ctx.slug}/jobs/{job_id}/stop").status_code == 200
    thread.join(10)
    job, events = job_of(ctx, job_id)
    stop_checks(thread, killed, events)
    assert job.status == "cancelled"
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None
    assert not (ctx.dir / artemis_extract.WORK).exists()


def test_stop_during_vntextpatch(make, queue_job, tools, faked_tools, monkeypatch, client):
    ctx, _ = make(STORY)
    monkeypatch.setenv("FAKE_VNTEXTPATCH_SLEEP", "30")
    killed, original = [], cxdec_process.kill

    def kill(proc, job):
        killed.append(proc)
        original(proc, job)

    monkeypatch.setattr(cxdec_process, "kill", kill)
    started = threading.Event()
    faked_tools.before = lambda command: started.set() if "extractlocal" in command else None
    job_id = queue_job(ctx)
    thread = threading.Thread(target=run_artemis_extract, args=(ctx, tools.settings, job_id))
    thread.start()
    assert started.wait(10)
    assert client.post(f"/api/projects/{ctx.slug}/jobs/{job_id}/stop").status_code == 200
    thread.join(10)
    job, events = job_of(ctx, job_id)
    stop_checks(thread, killed, events)
    assert job.status == "cancelled"
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None
    assert not (ctx.dir / artemis_extract.WORK).exists()


def test_a_stop_after_the_tools_copies_nothing(make, queue_job, tools, monkeypatch):
    ctx, _ = make(STORY)
    job_id = queue_job(ctx)

    def extract_scripts(settings, game_path, work, log, run):  # a Stop that lands after the last tool call
        with ctx.Session() as db:
            db.get_one(Job, job_id).status = "cancelled"
            db.commit()
        return Extracted({"script/scene_a.ast": render(SCENE_A)}, {"script/scene_a.ast": SCENE_A}, [])

    monkeypatch.setattr(artemis_extract, "extract_scripts", extract_scripts)
    run_artemis_extract(ctx, tools.settings, job_id)
    job, _ = job_of(ctx, job_id)
    assert job.status == "cancelled"
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None


def test_no_ast_fails_the_job(make, run_job):
    ctx, _ = make({r"system\ui.asb": b"\x00asb"})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    assert "no story scripts" in [e for e in events if e.kind == "failed"][-1].message
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None


def test_the_game_folder_is_unchanged(make, run_job):
    ctx, game = make({**STORY, r"script\broken.ast": BROKEN})
    before = snapshot(game)
    assert run_job(ctx)
    assert snapshot(game) == before


def test_refuses_without_a_pfs(make, queue_job):
    ctx, game = make(STORY)
    (game / ARCHIVE).unlink()
    with pytest.raises(HTTPException) as refused:
        queue_job(ctx)
    assert (refused.value.status_code, refused.value.detail) == (409, "no .pfs archive in the game folder")


def test_refuses_while_a_run_is_active(make, queue_job):
    ctx, _ = make(STORY)
    queue_job(ctx)
    with pytest.raises(HTTPException) as refused:
        queue_job(ctx)
    assert (refused.value.status_code, refused.value.detail) == (409, "a run is already active")


@pytest.mark.parametrize("name", ["GARbro/GARbro.Console.exe", "VNTextPatch/VNTextPatch.exe"])
def test_missing_tool_is_reported_before_a_job_exists(make, queue_job, tools, name):
    ctx, _ = make(STORY)
    (tools.settings.tool_dir / name).unlink()
    with pytest.raises(ToolMissing):
        queue_job(ctx)
    with ctx.Session() as db:
        assert db.query(Job).count() == 0
