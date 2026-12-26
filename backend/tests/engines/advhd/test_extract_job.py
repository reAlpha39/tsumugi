"""The AdvHD extraction job: our reader unpacks the script archives into a staged tree that moves into dump/, and
the shared import follows. The tool folder is empty throughout: GARbro and msg-tool are missing here."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import advhd_extract, siglus_extract
from app.advhd_extract import run_advhd_extract, start_advhd_extract
from app.core.config import Settings
from app.db.models import Job, JobEvent, Line, Project, ScriptFile
from app.dumping import dump_dir
from app.engines import archive_swap
from app.projects import create_project
from tests.engines.advhd.helpers import advhd_game, build_arc, build_ws2, message, name

SCENE_A = build_ws2(name("少女"), message("「おはよう」"), message("朝だ。"))
SCENE_B = build_ws2(message("「こんばんは」"))
WIDE = build_ws2(message("「おはよう」"), reader="utf16-3")
DAMAGED = SCENE_A[:-9]  # cut short
NOT_AN_ARC = b"\x89PNG" + bytes(20)
BROKEN_INDEX = build_arc({"01_00.ws2": SCENE_A})[:-5]
STORY = {"Rio1.arc": {"01_00.ws2": SCENE_A}, "Chip0.arc": {"a.png": b"png"}}


@pytest.fixture
def tools(tmp_path):
    (tmp_path / "tools").mkdir()
    return SimpleNamespace(settings=Settings(tool_dir=tmp_path / "tools"))


@pytest.fixture
def make(tmp_path, tools):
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


def reader_of(ctx) -> str | None:
    with ctx.Session() as db:
        return db.get_one(Project, ctx.slug).parser_config.get("advhd_reader")


def messages(events) -> str:
    return "\n".join(e.message for e in events)


def test_a_run_writes_the_tree_sets_extracted_dir_and_imports(make, run_job):
    ctx, game = make(STORY)
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert files_under(dump_dir(ctx)) == ["Rio1.arc", "Rio1/01_00.ws2", "archives.json"]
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
        assert db.query(Line).count() == 2
    assert "Rio1.arc: 1 scripts" in messages(events)
    assert "The game's script reader is cp932-3." in messages(events)  # the import's note
    assert reader_of(ctx) == "cp932-3"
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


def test_every_script_reaches_dump_and_no_json_does(make, run_job):
    """A damaged script too: the import judges it."""
    ctx, _ = make({"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": DAMAGED, "CG_PAGE.ws2": build_ws2()}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert files_under(dump_dir(ctx)) == [
        "Rio1.arc", "Rio1/01_00.ws2", "Rio1/02_00.ws2", "Rio1/CG_PAGE.ws2", "archives.json"]
    assert (dump_dir(ctx) / "Rio1/02_00.ws2").read_bytes() == DAMAGED
    assert imported(events).data["unreadable"] == ["Rio1/02_00.ws2"]


def test_it_runs_without_vntextpatch(make, run_job, tools):
    ctx, _ = make(STORY)
    assert not list(tools.settings.tool_dir.iterdir())
    assert job_of(ctx, run_job(ctx))[0].status == "done"


def test_a_broken_index_fails_and_writes_nothing(make, queue_job, run_job, tools):
    ctx, game = make(STORY)
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    before = snapshot(dump_dir(ctx))
    job_id = queue_job(ctx)
    (game / "Rio1.arc").write_bytes(BROKEN_INDEX)  # after the request's own check
    run_advhd_extract(ctx, tools.settings, job_id)
    job, events = job_of(ctx, job_id)
    assert job.status == "done_with_errors"
    failed = [e for e in events if e.kind == "failed"][-1].message
    assert failed.startswith("Rio1.arc: ") and "runs past the end" in failed
    assert snapshot(dump_dir(ctx)) == before


def test_a_known_archive_with_a_broken_header_fails(make, queue_job, run_job, tools):
    ctx, game = make({"Rio.arc": {"CG.ws2": SCENE_B}, "Rio1.arc": {"01_00.ws2": SCENE_A}})
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    before = snapshot(dump_dir(ctx))
    job_id = queue_job(ctx)
    (game / "Rio.arc").write_bytes(NOT_AN_ARC)
    run_advhd_extract(ctx, tools.settings, job_id)
    job, events = job_of(ctx, job_id)
    assert job.status == "done_with_errors"
    assert [e for e in events if e.kind == "failed"][-1].message.startswith("Rio.arc: ")
    assert snapshot(dump_dir(ctx)) == before


def test_an_arc_of_another_kind_is_ignored(make, run_job):
    ctx, game = make(STORY)
    (game / "junk.arc").write_bytes(NOT_AN_ARC)
    assert job_of(ctx, run_job(ctx))[0].status == "done"


def test_an_archive_that_is_gone_does_not_fail(make, run_job):
    """The game changed. The import reads every .ws2 under dump/, so the gone archive's folder must go too."""
    ctx, game = make({"Rio.arc": {"CG.ws2": SCENE_B}, "Rio1.arc": {"01_00.ws2": SCENE_A}})
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    (game / "Rio.arc").unlink()
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    assert files_under(dump_dir(ctx)) == ["Rio1.arc", "Rio1/01_00.ws2", "archives.json"]


def test_start_answers_409_naming_an_archive_that_lost_its_header(make, queue_job, run_job):
    """One with a broken index is the job's to report, after GARbro and msg-tool (`test_unpack_engines.py`)."""
    ctx, game = make(STORY)
    assert job_of(ctx, run_job(ctx))[0].status == "done"  # the import records Rio1.arc as known
    (game / "Rio1.arc").write_bytes(NOT_AN_ARC)
    with pytest.raises(HTTPException) as refused:
        queue_job(ctx)
    assert refused.value.status_code == 409 and refused.value.detail.startswith("Rio1.arc: ")


@pytest.mark.parametrize("record", [None, b"junk", b"[]", b'{"archives": 3}', b'{"archives": [{"folder": "a"}]}',
                                    b'{"archives": [{"rel": 3}]}', b'\xff'],
                         ids=["none", "junk", "list", "number", "no-rel", "rel-not-text", "not-utf8"])
def test_a_missing_or_odd_archive_record_knows_no_archive(tmp_path, record):
    (tmp_path / "source").mkdir()
    if record is not None:
        (tmp_path / "source/archives.json").write_bytes(record)
    assert advhd_extract._known_archives(tmp_path) == frozenset()


@pytest.mark.parametrize("when", ["reading", "publishing"])
def test_a_stop_leaves_dump_and_the_stored_reader(make, run_job, monkeypatch, when):
    ctx, game = make(STORY)
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    before, lines = snapshot(dump_dir(ctx)), lines_of(ctx)
    advhd_game(game.parent, {"Rio1.arc": {"01_00.ws2": WIDE}, "Rio2.arc": {"02_00.ws2": WIDE}})
    reached = []  # what ran when the Stop came

    def stop() -> None:
        with ctx.Session() as db:
            db.query(Job).filter(Job.status == "running").update({"status": "cancelled"})
            db.commit()

    original_read, original_copy = archive_swap.original_for_read, siglus_extract._copy_tree

    def stop_while_reading(target, *args):
        reached.append(target.name)
        stop()
        return original_read(target, *args)

    def stop_after_the_copy(stage, fresh):  # the real publish: its own check comes between the copy and the swap
        original_copy(stage, fresh)
        reached.append(fresh.name)
        stop()

    if when == "reading":
        monkeypatch.setattr(archive_swap, "original_for_read", stop_while_reading)
    else:
        monkeypatch.setattr(siglus_extract, "_copy_tree", stop_after_the_copy)
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "cancelled"
    # The Stop came while the one archive was read, or after the whole tree was copied for publishing.
    assert reached == (["Rio1.arc"] if when == "reading" else ["dump.new"])
    assert lines_of(ctx) == lines and not dump_dir(ctx).with_name("dump.new").exists()
    assert not [e for e in events if "Internal error" in e.message]  # a Stop is not an error
    assert snapshot(dump_dir(ctx)) == before and reader_of(ctx) == "cp932-3"
    assert not (ctx.dir / advhd_extract.WORK).exists()


def test_the_game_folder_is_unchanged(make, run_job):
    ctx, game = make({"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": DAMAGED}, "Chip0.arc": {"a.png": b"png"}})
    before = snapshot(game)
    assert run_job(ctx)
    assert snapshot(game) == before


def test_start_needs_a_script_archive(make, queue_job):
    ctx, game = make(STORY)
    (game / "Rio1.arc").unlink()  # Chip0.arc is left: an AdvHD game whose archives are all media
    with pytest.raises(HTTPException) as refused:
        queue_job(ctx)
    assert (refused.value.status_code, refused.value.detail) == (409, "no .ws2 script in any .arc archive")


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


def translate_first_line(ctx) -> None:
    with ctx.Session() as db:
        line = db.query(Line).filter_by(ordinal=0).one()
        line.translation, line.status = "Good morning.", "accepted"
        db.commit()


def lines_of(ctx) -> list:
    with ctx.Session() as db:
        return [(x.id, x.status, x.translation, x.source_raw) for x in db.query(Line).order_by(Line.id)]


def test_a_re_extraction_keeps_translations(make, run_job):
    """Through the import that follows."""
    ctx, game = make(STORY)
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    translate_first_line(ctx)
    before = lines_of(ctx)
    advhd_game(game.parent, {"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": SCENE_B}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert imported(events).data["orphaned"] == 0
    assert lines_of(ctx)[:2] == before


def test_a_refused_import_leaves_the_stored_reader(make, run_job):
    """The new scripts ask for utf16-3, but the script holding lines is damaged, so nothing is taken."""
    ctx, game = make(STORY)
    assert job_of(ctx, run_job(ctx))[0].status == "done"
    translate_first_line(ctx)
    before, staged = lines_of(ctx), snapshot(ctx.dir / "source")
    advhd_game(game.parent, {"Rio1.arc": {"01_00.ws2": DAMAGED, "02_00.ws2": WIDE, "03_00.ws2": WIDE}})
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    assert "Rio1/01_00.ws2" in [e for e in events if e.kind == "failed"][-1].message
    assert reader_of(ctx) == "cp932-3" and lines_of(ctx) == before
    assert staged and snapshot(ctx.dir / "source") == staged and not (ctx.dir / "source.new").exists()
