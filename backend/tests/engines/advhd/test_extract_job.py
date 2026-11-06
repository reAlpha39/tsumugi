"""The AdvHD extraction job: our own archive reader and VNTextPatch (a fake, run through the real `_run_tool`) feed a
staged tree that moves into dump/ after the last call, and the shared import follows."""

import hashlib
import json
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import advhd_extract, cxdec_extract as cx, cxdec_process
from app.advhd_extract import run_advhd_extract, start_advhd_extract
from app.bgi_extract import Stopped
from app.core.config import Settings
from app.core.tools import ToolMissing
from app.db.models import Job, JobEvent, Line, Project, ScriptFile
from app.dumping import dump_dir
from app.projects import create_project
from tests.engines.advhd.helpers import FIXTURES, UNPINNED_CONFIG, advhd_game, build_arc

FAKE_VNTEXTPATCH = Path(__file__).parents[2] / "fake_advhd_vntextpatch.py"
SCENE_A = (FIXTURES / "scene_a.ws2").read_bytes()
SCENE_B = (FIXTURES / "scene_b.ws2").read_bytes()
ENTRIES_A = json.loads((FIXTURES / "scene_a.json").read_text(encoding="utf-8"))
SCENE_C = (FIXTURES / "scene_c.ws2").read_bytes()  # accepted by cp932-1 and cp932-3, which disagree
SCENE_D = (FIXTURES / "scene_d.ws2").read_bytes()  # utf16-2 only
SCENE_J = (FIXTURES / "scene_j.ws2").read_bytes()  # cp932-1 and cp932-3; the later reader finds a message in the middle
EMPTY = b"\x16\x00\x00\x64EMPTY"
BROKEN = b"\x00\x01not a script"
STORY = {"Rio1.arc": {"01_00.ws2": SCENE_A}, "Chip0.arc": {"a.png": b"png"}}


@pytest.fixture
def tools(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_VNTEXTPATCH_KNOWN", str(FIXTURES))
    tool_dir = tmp_path / "tools"
    (tool_dir / "VNTextPatch").mkdir(parents=True)
    (tool_dir / "VNTextPatch" / "VNTextPatch.exe").write_bytes(b"")
    (tool_dir / "VNTextPatch" / "VNTextPatch.exe.config").write_text(UNPINNED_CONFIG, encoding="utf-8")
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
        monkeypatch.setenv("FAKE_VNTEXTPATCH_CONFIG", str(Path(command[0]).with_name("VNTextPatch.exe.config")))
        return real(ctx, job_id, [sys.executable, str(FAKE_VNTEXTPATCH), *command[1:]], **kw)

    monkeypatch.setattr(cx, "_run_tool", wrapper)
    return spy


@pytest.fixture
def make(tmp_path, tools, faked_tools):
    def make(archives):
        game = advhd_game(tmp_path, archives)
        ctx = create_project(tools.settings, title="advhd", game_path=game, extracted_dir=None, game_exe="AdvHD.exe")
        return ctx, game

    return make


@pytest.fixture
def queue_job(tools, monkeypatch):
    """start_advhd_extract without its thread: the test runs the job itself."""

    def queue(ctx) -> int:
        with monkeypatch.context() as m:
            m.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: None))
            return start_advhd_extract(ctx, tools.settings)

    return queue


@pytest.fixture
def run_job(tools, queue_job):
    def run(ctx) -> int:
        job_id = queue_job(ctx)
        run_advhd_extract(ctx, tools.settings, job_id)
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


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert files_under(dump_dir(ctx)) == ["Rio1.arc", "Rio1/01_00.ws2", "Rio1/01_00.ws2.json", "archives.json"]
    assert json.loads((dump_dir(ctx) / "archives.json").read_text()) == {
        "archives": [{
            "path": str((game / "Rio1.arc").resolve()),
            "folder": "Rio1",
            "rel": "Rio1.arc",
            "sha256": sha((game / "Rio1.arc").read_bytes()),
        }]
    }
    assert extracted_dir(ctx) == str(dump_dir(ctx))
    with ctx.Session() as db:
        assert {f.relative_path for f in db.query(ScriptFile).all()} == {"Rio1/01_00.ws2"}
        assert db.query(Line).count() == len(ENTRIES_A)
    assert not (ctx.dir / advhd_extract.WORK).exists()


def test_dump_keeps_each_original_archive_and_its_hash(make, run_job):
    """The build repacks from a byte copy of the archive it was extracted from, so dump/ keeps it and its hash. A media
    archive is not copied: no script of it is ever repacked."""
    ctx, game = make({"Rio1.arc": {"01_00.ws2": SCENE_A}, "Chip0.arc": {"a.png": b"png"}})
    job, _ = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert (dump_dir(ctx) / "Rio1.arc").read_bytes() == (game / "Rio1.arc").read_bytes()
    assert not (dump_dir(ctx) / "Chip0.arc").exists()
    [entry] = json.loads((dump_dir(ctx) / "archives.json").read_text())["archives"]
    assert (entry["folder"], entry["rel"]) == ("Rio1", "Rio1.arc")
    assert entry["sha256"] == sha((dump_dir(ctx) / "Rio1.arc").read_bytes())


def test_an_installed_patch_is_not_read(make, run_job):
    """While our patch is in place the game's archive holds English, so the run reads the backup beside it and the
    copy it keeps is the original's."""
    ctx, game = make({"Rio1.arc": {"01_00.ws2": SCENE_B}})
    original = build_arc({"01_00.ws2": SCENE_A})
    patched = (game / "Rio1.arc").read_bytes()
    (game / "Rio1.arc.tsumugi-orig").write_bytes(original)
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        project.installed_files = {"Rio1.arc": sha(patched), "Rio1.arc.tsumugi-orig": sha(original)}
        db.commit()
    job, _ = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert (dump_dir(ctx) / "Rio1/01_00.ws2").read_bytes() == SCENE_A
    assert (dump_dir(ctx) / "Rio1.arc").read_bytes() == original


def test_an_unexplained_backup_fails_the_run(make, run_job):
    """A backup beside a file the record does not explain means the folder holds a patch this project knows nothing
    of; reading either copy would orphan every line, so the run refuses and leaves dump/ as it was."""
    ctx, game = make(STORY)
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    before = snapshot(dump_dir(ctx))
    (game / "Rio1.arc.tsumugi-orig").write_bytes(build_arc({"01_00.ws2": SCENE_B}))
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    failed = [e for e in events if e.kind == "failed"][-1].message
    assert "Rio1.arc" in failed and "no record" in failed
    assert snapshot(dump_dir(ctx)) == before


def test_an_archive_folder_may_not_be_another_archives_copy(make, run_job):
    """`Rio.arc`'s copy is `dump/Rio.arc`, which is exactly the folder `Rio.arc.arc`'s scripts need: one of the two
    would be lost, and Windows compares the two names case-insensitively."""
    ctx, _ = make({"Rio.arc": {"CG.ws2": SCENE_B}, "Rio.arc.arc": {"01_00.ws2": SCENE_A}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    assert "Rio.arc" in [e for e in events if e.kind == "failed"][-1].message
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None


def test_the_same_name_in_two_archives_lands_in_both_folders(make, run_job):
    ctx, _ = make({"Rio.arc": {"CG.ws2": SCENE_A}, "Rio1.arc": {"CG.ws2": SCENE_B}})
    job, _ = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert (dump_dir(ctx) / "Rio/CG.ws2").read_bytes() == SCENE_A
    assert (dump_dir(ctx) / "Rio1/CG.ws2").read_bytes() == SCENE_B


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
    thread = threading.Thread(target=run_advhd_extract, args=(ctx, tools.settings, job_id))
    thread.start()
    assert started.wait(10)
    set_status(ctx, job_id, "cancelled")
    thread.join(10)
    assert not thread.is_alive() and killed and killed[0].poll() is not None
    job, events = job_of(ctx, job_id)
    assert job.status == "cancelled"
    assert not [e for e in events if "Internal error" in e.message]  # a Stop is not an error
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None
    assert not (ctx.dir / advhd_extract.WORK).exists()


def test_the_game_folder_is_unchanged(make, run_job):
    ctx, game = make({"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": BROKEN}, "Chip0.arc": {"a.png": b"png"}})
    before = snapshot(game)
    assert run_job(ctx)
    assert snapshot(game) == before


def test_a_re_extraction_replaces_dump_and_keeps_no_old_archive_folder(make, run_job):
    """The import reads every .ws2 under dump/, so a folder of an archive that is gone would import a stale script."""
    ctx, game = make({"Rio.arc": {"CG.ws2": SCENE_B}, "Rio1.arc": {"01_00.ws2": SCENE_A}})
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    (game / "Rio.arc").unlink()
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    assert files_under(dump_dir(ctx)) == ["Rio1.arc", "Rio1/01_00.ws2", "Rio1/01_00.ws2.json", "archives.json"]


def test_start_needs_a_script_archive(make, queue_job):
    ctx, game = make(STORY)
    (game / "Rio1.arc").unlink()  # Chip0.arc is left: an AdvHD game whose archives are all media
    with pytest.raises(HTTPException) as refused:
        queue_job(ctx)
    assert (refused.value.status_code, refused.value.detail) == (409, "no .ws2 script in any .arc archive")


def test_a_script_with_no_text_keeps_an_empty_sidecar(make, run_job):
    ctx, _ = make({"Rio1.arc": {"01_00.ws2": SCENE_A, "CG_PAGE.ws2": EMPTY}})
    job, _ = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert json.loads((dump_dir(ctx) / "Rio1/CG_PAGE.ws2.json").read_text()) == []


def test_an_unreadable_script_is_logged_and_reported_by_the_import_and_not_written(make, run_job):
    ctx, _ = make({"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": BROKEN}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    [warning] = [e for e in events if e.kind == "guard"]
    assert "02_00" in warning.message and warning.data == {"unreadable": ["Rio1/02_00.ws2"]}
    assert imported(events).data["unreadable"] == ["Rio1/02_00.ws2"]
    assert not (dump_dir(ctx) / "Rio1/02_00.ws2").exists()


def test_nothing_readable_ends_done_with_errors_without_importing(make, run_job):
    ctx, _ = make({"Rio1.arc": {"01_00.ws2": BROKEN}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    assert "01_00" in [e for e in events if e.kind == "failed"][-1].message
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None
    assert not [e for e in events if e.data and "kept" in e.data]


def test_a_cancelled_job_spawns_no_further_tool(make, queue_job, faked_tools, tmp_path):
    from app.bgi_extract import job_runner

    ctx, _ = make(STORY)
    job_id = queue_job(ctx)
    set_status(ctx, job_id, "cancelled")
    with pytest.raises(Stopped):
        job_runner(ctx, job_id)(["tool.exe"], tmp_path)
    assert faked_tools.kwargs == []


def test_start_needs_the_bundled_vntextpatch(make, queue_job, tools):
    ctx, _ = make(STORY)
    (tools.settings.tool_dir / "VNTextPatch/VNTextPatch.exe").unlink()
    with pytest.raises(ToolMissing):
        queue_job(ctx)


def test_start_refuses_while_a_run_is_active(make, queue_job):
    ctx, _ = make(STORY)
    queue_job(ctx)
    with pytest.raises(HTTPException) as refused:
        queue_job(ctx)
    assert (refused.value.status_code, refused.value.detail) == (409, "a run is already active")


def test_start_creates_an_extract_job_and_its_thread(make, tools, monkeypatch):
    ctx, _ = make(STORY)
    started = []
    monkeypatch.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: started.append(kw)))
    job_id = start_advhd_extract(ctx, tools.settings)
    assert started[0]["target"] is run_advhd_extract and started[0]["daemon"] is True
    assert started[0]["args"] == (ctx, tools.settings, job_id)
    job, _ = job_of(ctx, job_id)
    assert (job.stage, job.status, job.options) == ("extract", "queued", {"extract": True, "method": "cxdec"})


def test_a_key_that_is_also_another_keys_folder_fails_the_run(make, run_job):
    """`Rio/a.ws2` is written as a file, then `Rio/a.ws2/b.ws2` needs it as a folder: one would be lost."""
    ctx, _ = make({"Rio.arc": {"a.ws2": SCENE_A, "a.ws2/b.ws2": SCENE_B}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    failed = [e for e in events if e.kind == "failed"][-1].message
    assert "a.ws2" in failed and "b.ws2" in failed
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None


def test_an_archive_whose_stem_is_archives_json_fails_the_run(make, run_job):
    """`archives.json` is the manifest, so an archive of that stem would have its folder written over it."""
    ctx, _ = make({"archives.json.arc": {"01_00.ws2": SCENE_A}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    assert "archives.json" in [e for e in events if e.kind == "failed"][-1].message
    assert not dump_dir(ctx).exists() and extracted_dir(ctx) is None


def reader_of(ctx) -> str | None:
    with ctx.Session() as db:
        return db.get_one(Project, ctx.slug).parser_config.get("advhd_reader")


def messages(events) -> str:
    return "\n".join(e.message for e in events)


def test_a_run_stores_the_games_reader(make, run_job):
    ctx, _ = make(STORY)
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    assert reader_of(ctx) == "cp932-3"


def test_the_job_log_names_the_reader_and_the_scripts_read_again(make, run_job):
    ctx, _ = make({"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": SCENE_C}})
    _, events = job_of(ctx, run_job(ctx))
    infos = [e.message for e in events if e.kind == "info"]
    assert any("cp932-3" in m and "script reader" in m for m in infos)
    assert any("Read again" in m and "Rio1/02_00.ws2" in m for m in infos)


def test_a_game_whose_scripts_disagree_ends_done_with_errors_and_stores_nothing(make, run_job):
    ctx, _ = make({"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": SCENE_D}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    failed = [e for e in events if e.kind == "failed"][-1].message
    assert "cp932-3" in failed and "utf16-2" in failed
    assert not dump_dir(ctx).exists() and reader_of(ctx) is None


def test_a_re_extraction_replaces_the_reader_and_keeps_other_config_keys(make, run_job):
    ctx, _ = make(STORY)
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        project.parser_config = {**project.parser_config, "chars_per_line": 33, "advhd_reader": "utf16-2"}
        db.commit()
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    with ctx.Session() as db:
        config = db.get_one(Project, ctx.slug).parser_config
    assert config["advhd_reader"] == "cp932-3" and config["chars_per_line"] == 33


def test_a_failed_run_keeps_the_old_reader(make, run_job):
    ctx, game = make(STORY)
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    advhd_game(game.parent, {"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": SCENE_D}})
    assert job_of(ctx, run_job(ctx))[0].status == "done_with_errors"
    assert reader_of(ctx) == "cp932-3"


def test_a_stop_before_the_publish_stores_no_reader(make, run_job, monkeypatch):
    ctx, _ = make(STORY)
    monkeypatch.setattr(advhd_extract, "_publish", lambda *a: False)  # the Stop the publish's own check sees
    job, _ = job_of(ctx, run_job(ctx))
    assert job.status == "cancelled"
    assert reader_of(ctx) is None


def test_a_re_extraction_keeps_translations_and_adds_the_lines_a_better_reader_finds(make, run_job, tmp_path):
    """Pass 1 first reads `scene_j` alone with `cp932-1` (two messages). A game that also holds `scene_a` has the
    reader `cp932-3`, which finds a third message in the middle: the translated line moves, the new one is untranslated."""
    ctx, game = make({"Rio1.arc": {"03_00.ws2": SCENE_J}})
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    with ctx.Session() as db:
        old = db.query(Line).order_by(Line.ordinal).all()
        assert len(old) == 2 and old[1].source_raw == "「ゆっくり見ていってね」"
        old[1].translation, old[1].status = "Take your time.", "accepted"
        translated_id = old[1].id
        db.commit()
    advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "03_00.ws2": SCENE_J}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done" and reader_of(ctx) == "cp932-3"
    result = imported(events).data
    assert result["orphaned"] == 0 and result["new"] == len(ENTRIES_A) + 1
    with ctx.Session() as db:
        file = db.query(ScriptFile).filter_by(relative_path="Rio1/03_00.ws2").one()
        lines = db.query(Line).filter_by(file_id=file.id).order_by(Line.ordinal).all()
        assert [(l.source_raw, l.translation) for l in lines] == [
            ("「いらっしゃい」", None), ("店先に荷が積まれていた。", None), ("「ゆっくり見ていってね」", "Take your time.")]
        assert lines[2].id == translated_id
