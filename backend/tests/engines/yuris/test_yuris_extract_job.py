"""The Yu-ris extraction job: our own archive reader and VNTextPatch (a fake, run through the real `_run_tool`) feed a
staged tree that moves into dump/ after the last call, and the shared import follows."""

import hashlib
import json
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import cxdec_extract as cx, cxdec_process, yuris_extract
from app.bgi_extract import Stopped
from app.core.config import Settings
from app.core.tools import ToolMissing
from app.db.models import Job, JobEvent, Line, Project, ScriptFile
from app.dumping import dump_dir
from app.projects import create_project
from app.yuris_extract import run_yuris_extract, start_yuris_extract
from tests.fakes import fake_ybn
from tests.helpers.ypf import build_ypf

FAKE_VNTEXTPATCH = Path(__file__).parents[2] / "fake_yuris_vntextpatch.py"
YSC = b"YSCM" + b"\x00" * 8  # the command list every scenario needs beside it
ENTRIES = [{"message": "こんにちは"}, {"name": "少女", "message": "「え？」"}]
OTHER = [{"message": "二"}]
BROKEN = b"not a scenario"


@pytest.fixture
def tools(tmp_path):
    tool_dir = tmp_path / "tools"
    (tool_dir / "VNTextPatch").mkdir(parents=True)
    (tool_dir / "VNTextPatch" / "VNTextPatch.exe").write_bytes(b"")
    return SimpleNamespace(settings=Settings(tool_dir=tool_dir))


@pytest.fixture
def faked_tools(tools, monkeypatch):
    """`cx._run_tool` wrapped so the fake VNTextPatch runs through the real function. `kwargs` holds every call's
    keyword arguments and `before(command)` runs at the start of each call."""
    monkeypatch.setattr(cx, "POLL_S", 0.02)
    spy = SimpleNamespace(kwargs=[], before=None)
    real = cx._run_tool

    def wrapper(ctx, job_id, command, **kw):
        spy.kwargs.append(kw)
        if spy.before:
            spy.before(command)
        return real(ctx, job_id, [sys.executable, str(FAKE_VNTEXTPATCH), *command[1:]], **kw)

    monkeypatch.setattr(cx, "_run_tool", wrapper)
    return spy


def yuris_game(tmp_path: Path, files: dict[str, bytes]) -> Path:
    game = tmp_path / "game"
    (game / "pac").mkdir(parents=True)
    (game / "game.exe").write_bytes(b"MZ")
    build_ypf(game / "pac" / "data.ypf", files)
    return game


@pytest.fixture
def make(tmp_path, tools, faked_tools):
    def make(files):
        game = yuris_game(tmp_path, files)
        ctx = create_project(tools.settings, title="yuris", game_path=game, extracted_dir=None, game_exe="game.exe")
        return ctx, game

    return make


@pytest.fixture
def queue_job(tools, monkeypatch):
    """start_yuris_extract without its thread: the test runs the job itself."""

    def queue(ctx) -> int:
        with monkeypatch.context() as m:
            m.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: None))
            return start_yuris_extract(ctx, tools.settings)

    return queue


@pytest.fixture
def run_job(tools, queue_job):
    def run(ctx) -> int:
        job_id = queue_job(ctx)
        run_yuris_extract(ctx, tools.settings, job_id)
        return job_id

    return run


STORY = {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": fake_ybn(ENTRIES)}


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


def files_under(folder: Path) -> list[str]:
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def snapshot(folder: Path) -> dict:
    return {
        p.relative_to(folder).as_posix(): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_size, p.stat().st_mtime_ns)
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def test_a_run_writes_the_tree_sets_extracted_dir_and_imports(make, run_job):
    ctx, game = make(STORY)
    job_id = run_job(ctx)
    job, events = job_of(ctx, job_id)
    assert job.status == "done"
    assert files_under(dump_dir(ctx)) == [
        "archives.json", "ysbin/ysc.ybn", "ysbin/yst00001.ybn", "ysbin/yst00001.ybn.json",
    ]
    assert json.loads((dump_dir(ctx) / "archives.json").read_text()) == {"archives": [str(game / "pac" / "data.ypf")]}
    assert json.loads((dump_dir(ctx) / "ysbin/yst00001.ybn.json").read_text(encoding="utf-8")) == ENTRIES
    assert extracted_dir(ctx) == str(dump_dir(ctx))
    with ctx.Session() as db:
        assert {f.relative_path for f in db.query(ScriptFile).all()} == {"ysbin/yst00001.ybn"}
        assert db.query(Line).count() == 2
    assert imported(events).data["new"] == 2
    assert [e.message for e in events if e.message.startswith("Read 2 messages")] == ["Read 2 messages from 1 scripts"]
    assert not (ctx.dir / yuris_extract.WORK).exists()


def test_a_script_with_no_text_keeps_an_empty_sidecar(make, run_job):
    ctx, _ = make({**STORY, "ysbin/yst00002.ybn": fake_ybn([])})
    job, _ = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert json.loads((dump_dir(ctx) / "ysbin/yst00002.ybn.json").read_text()) == []


def test_an_unreadable_script_is_logged_and_reported_by_the_import_and_not_written(make, run_job):
    ctx, _ = make({**STORY, "ysbin/yst00002.ybn": BROKEN})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    [warning] = [e for e in events if e.kind == "guard"]
    assert "yst00002" in warning.message and warning.data == {"unreadable": ["ysbin/yst00002.ybn"]}
    assert imported(events).data["unreadable"] == ["ysbin/yst00002.ybn"]
    assert not (dump_dir(ctx) / "ysbin/yst00002.ybn").exists()


def test_nothing_readable_ends_done_with_errors_without_importing(make, run_job):
    ctx, _ = make({"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": BROKEN})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    assert "yst00001" in [e for e in events if e.kind == "failed"][-1].message
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None
    assert not [e for e in events if e.data and "kept" in e.data]


def test_an_archive_without_scripts_ends_done_with_errors(make, run_job):
    ctx, _ = make({"readme.txt": b"hi"})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    assert "no .ybn scripts found" in [e for e in events if e.kind == "failed"][-1].message
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None


def test_each_script_is_one_stop_aware_call_with_the_600_s_timeout(make, run_job, faked_tools):
    import math

    ctx, _ = make({**STORY, "ysbin/yst00002.ybn": fake_ybn(OTHER)})
    run_job(ctx)
    assert len(faked_tools.kwargs) == 2
    for kw in faked_tools.kwargs:
        assert kw["timeout_s"] == 600 and kw["deadline"] == math.inf
        assert kw["quiet"] is True and kw["listing"] is True
        assert kw["fails"](1, [], None) is False


def test_stop_kills_the_tool_and_leaves_dump_and_extracted_dir(make, queue_job, tools, faked_tools, monkeypatch):
    ctx, _ = make(STORY)
    monkeypatch.setenv("FAKE_VNTEXTPATCH_SLEEP", "30")
    killed, original = [], cxdec_process.kill

    def kill(proc, job):
        killed.append(proc)
        original(proc, job)

    monkeypatch.setattr(cxdec_process, "kill", kill)
    started = threading.Event()
    faked_tools.before = lambda command: started.set()
    job_id = queue_job(ctx)
    thread = threading.Thread(target=run_yuris_extract, args=(ctx, tools.settings, job_id))
    thread.start()
    assert started.wait(10)
    set_status(ctx, job_id, "cancelled")
    thread.join(10)
    assert not thread.is_alive() and killed and killed[0].poll() is not None
    job, events = job_of(ctx, job_id)
    assert job.status == "cancelled"
    assert not [e for e in events if "Internal error" in e.message]  # a Stop is not an error
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None
    assert not (ctx.dir / yuris_extract.WORK).exists()


def test_a_cancelled_job_spawns_no_further_tool(make, queue_job, faked_tools, tmp_path):
    from app.bgi_extract import job_runner

    ctx, _ = make(STORY)
    job_id = queue_job(ctx)
    set_status(ctx, job_id, "cancelled")
    with pytest.raises(Stopped):
        job_runner(ctx, job_id)(["tool.exe"], tmp_path)
    assert faked_tools.kwargs == []


def test_the_game_folder_is_unchanged(make, run_job):
    ctx, game = make({**STORY, "ysbin/yst00002.ybn": BROKEN})
    before = snapshot(game)
    assert run_job(ctx)
    assert snapshot(game) == before


def install_update(ctx, game, files, *, ours: bool):
    """An `update1.ypf` in pac/, recorded as this project's installed patch (or not ours)."""
    path = build_ypf(game / "pac" / "update1.ypf", files)
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        project.installed_patch_name = "pac/update1.ypf"
        project.installed_patch_sha256 = hashlib.sha256(path.read_bytes()).hexdigest() if ours else "0" * 64
        db.commit()


def test_our_installed_slot_is_not_read(make, run_job):
    ctx, game = make(STORY)
    install_update(ctx, game, {"ysbin/yst00001.ybn": fake_ybn(OTHER)}, ours=True)
    run_job(ctx)
    assert json.loads((dump_dir(ctx) / "ysbin/yst00001.ybn.json").read_text(encoding="utf-8")) == ENTRIES
    assert json.loads((dump_dir(ctx) / "archives.json").read_text())["archives"] == [str(game / "pac" / "data.ypf")]


def test_a_slot_that_is_not_ours_is_read(make, run_job):
    ctx, game = make(STORY)
    install_update(ctx, game, {"ysbin/yst00001.ybn": fake_ybn(OTHER)}, ours=False)
    run_job(ctx)
    assert json.loads((dump_dir(ctx) / "ysbin/yst00001.ybn.json").read_text(encoding="utf-8")) == OTHER


def test_a_second_run_keeps_a_translation(make, run_job):
    ctx, _ = make(STORY)
    run_job(ctx)
    with ctx.Session() as db:
        line = db.query(Line).order_by(Line.id).first()
        line.translation, line.status = "Hello", "accepted"
        line_id = line.id
        db.commit()
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert imported(events).data["kept"] == 2 and imported(events).data["orphaned"] == 0
    with ctx.Session() as db:
        assert db.get_one(Line, line_id).translation == "Hello"


def test_a_symlink_in_dump_is_replaced_not_followed(make, run_job, tmp_path):
    ctx, _ = make(STORY)
    victim = tmp_path / "victim.txt"
    victim.write_text("keep")
    (dump_dir(ctx) / "ysbin").mkdir(parents=True)
    try:
        (dump_dir(ctx) / "ysbin" / "yst00001.ybn").symlink_to(victim)
    except OSError:
        pytest.skip("no symlinks here")
    run_job(ctx)
    assert victim.read_text() == "keep"
    assert not (dump_dir(ctx) / "ysbin" / "yst00001.ybn").is_symlink()


def test_start_refuses_while_a_run_is_active(make, queue_job):
    ctx, _ = make(STORY)
    queue_job(ctx)
    with pytest.raises(HTTPException) as refused:
        queue_job(ctx)
    assert (refused.value.status_code, refused.value.detail) == (409, "a run is already active")


def test_start_needs_a_ypf_archive(make, queue_job):
    ctx, game = make(STORY)
    (game / "pac" / "data.ypf").unlink()
    with pytest.raises(HTTPException) as refused:
        queue_job(ctx)
    assert (refused.value.status_code, refused.value.detail) == (409, "no .ypf archive in the game folder")


def test_start_needs_a_real_ypf_not_a_file_with_the_name(make, queue_job):
    ctx, game = make(STORY)
    (game / "pac" / "data.ypf").write_bytes(b"not an archive")
    with pytest.raises(HTTPException) as refused:
        queue_job(ctx)
    assert refused.value.status_code == 409


def test_start_needs_the_bundled_vntextpatch(make, queue_job, tools):
    ctx, _ = make(STORY)
    (tools.settings.tool_dir / "VNTextPatch/VNTextPatch.exe").unlink()
    with pytest.raises(ToolMissing):
        queue_job(ctx)


def test_start_creates_an_extract_job_and_its_thread(make, tools, monkeypatch):
    ctx, _ = make(STORY)
    started = []
    monkeypatch.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: started.append(kw)))
    job_id = start_yuris_extract(ctx, tools.settings)
    assert started[0]["target"] is run_yuris_extract and started[0]["daemon"] is True
    assert started[0]["args"] == (ctx, tools.settings, job_id)
    job, _ = job_of(ctx, job_id)
    assert (job.stage, job.status, job.options) == ("extract", "queued", {"extract": True, "method": "cxdec"})
