"""The Siglus extraction job: three `siglus-ssu` calls feed a tree that moves into dump/ after the last Stop check,
with the game's own `Scene.pck` beside it, and the shared import follows.

The game folder is only read, so the tests hash it before and after.
"""

import hashlib
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import cxdec_extract as cx, cxdec_process, siglus_extract
from app.core.config import Settings
from app.db.models import Job, JobEvent, Line, Project, ScriptFile
from app.dumping import dump_dir
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.siglus.adapter import BACKUP_SUFFIX, ORIGINAL_PCK
from app.engines.siglus.gameexe import GAMEEXE, GAMEEXE_ORIGINAL
from app.engines.siglus.vocabulary import TAGS_FILE
from app.projects import create_project, parser_config
from app.siglus_extract import run_siglus_extract, start_siglus_extract
from tests.engines.siglus.helpers import siglus_game

SANA = 'KOE(000100020,001)@T("【サナ】「さむっ…」")R'
NARRATION = '@T("地の文")R'
SCENES = {
    "a": {"ss": f"{SANA}\n", "csv": [(0, 3, "_00ef_ny", ""), (1, 3, "【サナ】「さむっ…」", ""), (2, 3, "地の文", "")]},
    "b": {"ss": f"{NARRATION}\n", "csv": [(0, 3, "地の文", "")]},
}
# One `kind 1` row no message claims: the scene is refused whole, the rest import.
BAD_SCENE = {"ss": f"{SANA}\n", "csv": [(0, 3, "【サナ】「さむっ…」", ""), (1, 1, "どこにも無い行", "")]}
# What the import stages: every `.dat`, its text map and every `.inc` (part 2 repacks from them, and needs a map
# beside each `.dat`), the game's own archive, and not `Gameexe.ini`, which is the game's config.
STAGED = [ORIGINAL_PCK, "a.dat", "a.dat.csv", "a.ss", "b.dat", "b.dat.csv", "b.ss", "x.inc", "暗号.dat"]
# A second run's plan: other text and another profile, so a publish that overwrote the previous tree instead of
# swapping it would be visible.
NEW_SCENES = {"a": {"ss": '@T("別の場面")R\n', "csv": [(0, 3, "別の場面", "")]}}
NEW_STAGED = [ORIGINAL_PCK, "a.dat", "a.dat.csv", "a.ss", "x.inc", "暗号.dat"]


@pytest.fixture
def settings(tmp_path):
    return Settings(workspace_root=tmp_path / "ws")


@pytest.fixture
def make(settings):
    def make(folder="game", sub=""):
        game = siglus_game(settings.workspace_root.parent / folder, sub=sub)
        ctx = create_project(settings, title=f"siglus-{folder}", game_path=game, extracted_dir=None,
                             game_exe="SiglusEngine.exe")
        return ctx, game

    return make


@pytest.fixture
def queue_job(settings, monkeypatch):
    """start_siglus_extract without its thread: the test runs the job itself."""

    def queue(ctx) -> int:
        with monkeypatch.context() as m:
            m.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: None))
            return start_siglus_extract(ctx, settings)

    return queue


@pytest.fixture
def run_job(settings, queue_job, siglus_fake):
    def run(ctx, **plan) -> int:
        siglus_fake.plan(**{"profile": 2, "scenes": SCENES, **plan})
        job_id = queue_job(ctx)
        run_siglus_extract(ctx, settings, job_id)
        return job_id

    return run


def job_of(ctx, job_id) -> tuple[Job, list[JobEvent]]:
    with ctx.Session() as db:
        events = db.query(JobEvent).filter(JobEvent.job_id == job_id).order_by(JobEvent.id).all()
        return db.get_one(Job, job_id), events


def project_of(ctx) -> Project:
    with ctx.Session() as db:
        return db.get_one(Project, ctx.slug)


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
        p.relative_to(folder).as_posix(): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_size,
                                           p.stat().st_mtime_ns)
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def contents(folder: Path) -> dict:
    return {rel: sha for rel, (sha, _, _) in snapshot(folder).items()}


def wait_for_calls(siglus_fake, timeout=30) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if siglus_fake.calls():
            return True
        time.sleep(0.02)
    return False


def test_a_run_writes_the_tree_sets_extracted_dir_stores_the_profile_and_imports(make, run_job):
    ctx, game = make()
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert files_under(dump_dir(ctx)) == sorted(["Gameexe.ini", *STAGED])
    assert (dump_dir(ctx) / ORIGINAL_PCK).read_bytes() == (game / "Scene.pck").read_bytes()
    assert files_under(ctx.dir / "source") == sorted([*STAGED, TAGS_FILE])  # the build's inputs and the import's tag record, not the game's own config
    project = project_of(ctx)
    assert project.extracted_dir == str(dump_dir(ctx))
    assert ParserConfig.from_dict(project.parser_config).siglus_const_profile == 2
    assert parser_config(project).siglus_const_profile == 2  # every route that reads the config still works
    with ctx.Session() as db:
        assert {f.relative_path for f in db.query(ScriptFile).all()} == {"a.ss", "b.ss"}
        assert db.query(Line).count() == 2
    assert imported(events).data["new"] == 2
    assert not (ctx.dir / siglus_extract.WORK).exists()


def test_profile_zero_is_stored(make, run_job):
    ctx, _ = make()
    assert run_job(ctx, profile=0)
    assert project_of(ctx).parser_config["siglus_const_profile"] == 0  # `0` is a profile, not "unset"


def test_not_payload_same_ends_done_with_errors_without_importing(make, run_job):
    ctx, _ = make()
    job, events = job_of(ctx, run_job(ctx, status="PAYLOAD_DIFF",
                                      detail="profile=2 same=0 text_only=0 real_diff=79"))
    assert job.status == "done_with_errors"
    [failed] = [e for e in events if e.kind == "failed"]
    assert "PAYLOAD_DIFF" in failed.message
    assert not dump_dir(ctx).exists() and project_of(ctx).extracted_dir is None
    assert "siglus_const_profile" not in project_of(ctx).parser_config
    assert not (ctx.dir / siglus_extract.WORK).exists()


def test_a_timed_out_call_keeps_the_key_out_of_the_job_log(make, queue_job, settings, siglus_fake, monkeypatch):
    """A `-x` that hangs is logged with its last output lines, and those hold the key the tool prints first."""
    ctx, _ = make()
    siglus_fake.plan(profile=2, scenes=SCENES, hang=30)
    monkeypatch.setattr("app.bgi_extract.TOOL_TIMEOUT_S", 0.5)  # the per-call timeout every job call takes
    job_id = queue_job(ctx)
    run_siglus_extract(ctx, settings, job_id)
    job, events = job_of(ctx, job_id)
    assert job.status == "done_with_errors"
    assert any(e.kind == "failed" and "timed out" in e.message for e in events)
    logged = "\n".join([e.message for e in events] + [str(e.data) for e in events])
    assert "00112233" not in logged and "key source" not in logged.lower()
    assert not dump_dir(ctx).exists() and project_of(ctx).extracted_dir is None


def test_a_failed_text_map_call_keeps_the_key_out_of_the_job_log(make, run_job):
    """The same for a plain failure: the `-m` tail reaches no event either."""
    ctx, _ = make()
    job, events = job_of(ctx, run_job(ctx, fail="m"))
    assert job.status == "done_with_errors"
    logged = "\n".join([e.message for e in events] + [str(e.data) for e in events])
    assert "00112233" not in logged and "key source" not in logged.lower()
    assert any(e.kind == "failed" and "siglus-ssu -m failed" in e.message for e in events)


def test_a_bad_scene_is_in_the_summary_and_the_rest_import(make, run_job):
    ctx, _ = make()
    job, events = job_of(ctx, run_job(ctx, scenes={**SCENES, "c": BAD_SCENE}))
    assert job.status == "done"
    assert imported(events).data["unreadable"] == ["c.ss"]
    assert files_under(ctx.dir / "source") == sorted([*STAGED, TAGS_FILE, "c.dat", "c.dat.csv"])  # the refused scene's build
    # inputs, since `-m --apply` needs a map beside every `.dat`; not its `.ss`, which would import its lines


def test_stop_kills_the_tool_and_leaves_everything_as_it_was(make, queue_job, settings, siglus_fake, monkeypatch):
    ctx, _ = make()
    siglus_fake.plan(profile=2, scenes=SCENES, sleep=30)
    killed, original = [], cxdec_process.kill

    def kill(proc, job):
        killed.append(proc)
        original(proc, job)

    monkeypatch.setattr(cxdec_process, "kill", kill)
    job_id = queue_job(ctx)
    thread = threading.Thread(target=run_siglus_extract, args=(ctx, settings, job_id))
    thread.start()
    assert wait_for_calls(siglus_fake)
    set_status(ctx, job_id, "cancelled")
    thread.join(30)
    assert not thread.is_alive() and killed and killed[0].poll() is not None
    job, events = job_of(ctx, job_id)
    assert job.status == "cancelled"
    assert not [e for e in events if "Internal error" in e.message]  # a Stop is not an error
    assert not dump_dir(ctx).exists() and project_of(ctx).extracted_dir is None
    assert "siglus_const_profile" not in project_of(ctx).parser_config
    assert not (ctx.dir / siglus_extract.WORK).exists()


def test_a_cancelled_job_spawns_no_further_tool(make, queue_job, settings, siglus_fake):
    ctx, _ = make()
    siglus_fake.plan(profile=2, scenes=SCENES)
    job_id = queue_job(ctx)
    set_status(ctx, job_id, "cancelled")
    run_siglus_extract(ctx, settings, job_id)
    assert siglus_fake.calls() == []
    assert job_of(ctx, job_id)[0].status == "cancelled"


def test_the_game_folder_is_unchanged(make, run_job):
    ctx, game = make()
    before = snapshot(game)
    assert run_job(ctx)
    assert snapshot(game) == before


PATCH = b"our translated Scene.pck, 4.8 MB of it"
BACKUP = f"Scene.pck{BACKUP_SUFFIX}"


def at(sub: str, name: str) -> str:
    return f"{sub}/{name}" if sub else name


# `Scene.pck` at the game root (Sana-chan, anemoi) relates to the game folder as `.`, one level down as a path
both_layouts = pytest.mark.parametrize("sub", ["", "StartData/GameData"], ids=["game-root", "subfolder"])


def install_our_patch(ctx, game, sub="") -> None:
    """The game's `Scene.pck` replaced by our patch, its own archive beside it as the backup, as install leaves it."""
    home = game / sub
    shutil.copyfile(home / "Scene.pck", home / BACKUP)
    (home / "Scene.pck").write_bytes(PATCH)
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        project.installed_patch_name = at(sub, "Scene.pck")
        project.installed_patch_sha256 = hashlib.sha256(PATCH).hexdigest()
        project.installed_files = {at(sub, "Scene.pck"): project.installed_patch_sha256,
                                   at(sub, BACKUP): hashlib.sha256((home / BACKUP).read_bytes()).hexdigest()}
        db.commit()


def verified(siglus_fake) -> list[str]:
    """The archive each `test` call was given, in call order: the file the job chose to read."""
    return [call[-1] for call in siglus_fake.calls() if call[:1] == ["test"]]


def test_an_installed_patch_is_not_read(make, run_job, siglus_fake):
    """With our patch in place the game's `Scene.pck` is English: reading it would extract our own text."""
    ctx, game = make()
    install_our_patch(ctx, game)
    original = (game / BACKUP).read_bytes()
    job, _ = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert verified(siglus_fake) == [str(game / BACKUP)]
    assert (dump_dir(ctx) / ORIGINAL_PCK).read_bytes() == original  # the baseline is the original, not our patch


def test_an_installed_patch_without_its_backup_fails(make, run_job, siglus_fake):
    ctx, game = make()
    install_our_patch(ctx, game)
    (game / BACKUP).unlink()
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    [failed] = [e for e in events if e.kind == "failed"]
    assert failed.message == ("the game's Scene.pck is our patch and its backup is missing; "
                             "uninstall or restore the original first")
    assert siglus_fake.calls() == []  # our patch is never read
    assert not dump_dir(ctx).exists() and project_of(ctx).extracted_dir is None
    assert "siglus_const_profile" not in project_of(ctx).parser_config
    assert not (ctx.dir / siglus_extract.WORK).exists()


def test_a_stale_record_with_a_backup_is_refused(make, run_job, siglus_fake):
    """A project whose record is gone (a second project on one game folder, a restored `project.db`) would read our
    English as the game's own. The backup beside the file says the folder holds a patch, so refuse instead."""
    ctx, game = make()
    install_our_patch(ctx, game)
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        project.installed_patch_name = project.installed_patch_sha256 = project.installed_files = None
        db.commit()
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    [failed] = [e for e in events if e.kind == "failed"]
    # Every way out is named: a leftover backup can sit beside a legitimately different Scene.pck, so restoring it
    # is not always the right advice.
    assert BACKUP in failed.message
    assert "uninstall the patch" in failed.message
    assert "restore the original Scene.pck" in failed.message
    assert "delete the backup" in failed.message
    assert siglus_fake.calls() == []  # neither archive is read
    assert not dump_dir(ctx).exists() and project_of(ctx).extracted_dir is None
    assert "siglus_const_profile" not in project_of(ctx).parser_config


def test_a_hand_restored_original_is_read_even_with_a_backup_beside_it(make, run_job, siglus_fake):
    """The record still names our patch while the file in place is the game's own: that is not a stale record."""
    ctx, game = make()
    original = (game / "Scene.pck").read_bytes()
    install_our_patch(ctx, game)
    (game / "Scene.pck").write_bytes(original)  # the owner put the game's own archive back, record untouched
    assert run_job(ctx)
    assert verified(siglus_fake) == [str(game / "Scene.pck")]
    assert (dump_dir(ctx) / ORIGINAL_PCK).read_bytes() == original


def test_a_game_folder_changed_during_extraction_fails_the_job(make, run_job, monkeypatch):
    """An install or uninstall landing mid-job: the tools read one archive and the baseline would be another."""
    ctx, game = make()
    real = siglus_extract.extract.extract_scenes

    def changed(pck, work, log, run):
        got = real(pck, work, log, run)
        pck.write_bytes(b"another archive, installed mid-run")
        return got

    monkeypatch.setattr(siglus_extract.extract, "extract_scenes", changed)
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    [failed] = [e for e in events if e.kind == "failed"]
    assert failed.message == "the game folder changed during extraction; run it again"
    assert not dump_dir(ctx).exists() and project_of(ctx).extracted_dir is None


def test_a_project_with_nothing_installed_reads_the_scene_pck(make, run_job, siglus_fake):
    """The rule is "unless it hashes to the recorded patch": nothing recorded, or the original put back by hand."""
    ctx, game = make()
    assert run_job(ctx)
    assert verified(siglus_fake) == [str(game / "Scene.pck")]
    with ctx.Session() as db:  # a record the file no longer matches: the owner restored the original by hand
        db.get_one(Project, ctx.slug).installed_patch_sha256 = hashlib.sha256(b"our old patch").hexdigest()
        db.commit()
    assert run_job(ctx)
    assert verified(siglus_fake) == [str(game / "Scene.pck")] * 2


def test_a_path_with_a_space_and_japanese_reaches_the_tool(make, run_job, siglus_fake):
    ctx, game = make("ゲーム フォルダ")
    assert run_job(ctx)
    pck = game / "Scene.pck"
    assert "ゲーム フォルダ" in str(pck)  # the fixture really did put the game there
    assert siglus_fake.calls()[0][-1] == str(pck)


def test_re_extraction_keeps_a_translation(make, run_job):
    ctx, _ = make()
    run_job(ctx)
    with ctx.Session() as db:
        line = db.query(Line).join(ScriptFile).filter(ScriptFile.relative_path == "a.ss", Line.ordinal == 0).one()
        line.translation, line.status = "Brr...", "accepted"
        line_id = line.id
        db.commit()
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert imported(events).data["kept"] == 2 and imported(events).data["orphaned"] == 0
    with ctx.Session() as db:
        assert db.get_one(Line, line_id).translation == "Brr..."


def test_a_link_at_the_original_archive_is_replaced_not_written_through(make, tmp_path):
    """The staged copy of `Scene.pck` may not follow a link planted in the tree the tool wrote."""
    ctx, game = make()
    victim = tmp_path / "victim.bin"
    victim.write_bytes(b"keep")
    stage = tmp_path / "stage"
    stage.mkdir()
    try:
        (stage / ORIGINAL_PCK).symlink_to(victim)
    except OSError:
        pytest.skip("no symlinks here")
    siglus_extract._copy_original(game / "Scene.pck", stage, hashlib.sha256((game / "Scene.pck").read_bytes()).hexdigest())
    assert victim.read_bytes() == b"keep"
    assert not (stage / ORIGINAL_PCK).is_symlink()
    assert (stage / ORIGINAL_PCK).read_bytes() == (game / "Scene.pck").read_bytes()


def test_a_failed_copy_ends_done_with_errors(make, run_job, monkeypatch):
    ctx, _ = make()

    def full(pck, dump, expected):
        raise OSError("the disk is full")

    monkeypatch.setattr(siglus_extract, "_copy_original", full)
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    assert "The bundled tools could not run: the disk is full" in [e.message for e in events if e.kind == "failed"]
    assert project_of(ctx).extracted_dir is None  # nothing was imported
    assert "siglus_const_profile" not in project_of(ctx).parser_config
    assert not (ctx.dir / siglus_extract.WORK).exists()


def test_a_stop_during_the_publish_leaves_the_previous_dump_complete(make, run_job, queue_job, settings, siglus_fake,
                                                                  monkeypatch):
    """Re-extraction: a Stop landing inside the publish must not touch what the previous run left in dump/."""
    ctx, _ = make()
    run_job(ctx)
    before, extracted = contents(dump_dir(ctx)), project_of(ctx).extracted_dir
    assert len(before) == len(STAGED) + 1
    siglus_fake.plan(profile=3, scenes=NEW_SCENES)  # different bytes: an overwrite would show
    job_id = queue_job(ctx)
    copy = siglus_extract._copy_tree

    def stop_midway(stage, dump):  # the real copy, then a Stop that arrived while it ran
        copy(stage, dump)
        set_status(ctx, job_id, "cancelled")

    monkeypatch.setattr(siglus_extract, "_copy_tree", stop_midway)
    run_siglus_extract(ctx, settings, job_id)
    assert job_of(ctx, job_id)[0].status == "cancelled"
    assert contents(dump_dir(ctx)) == before  # every file the previous run wrote, byte for byte
    assert project_of(ctx).extracted_dir == extracted
    assert project_of(ctx).parser_config["siglus_const_profile"] == 2  # the tree in dump/ is still profile 2
    assert not (ctx.dir / "dump.new").exists() and not (ctx.dir / "dump.old").exists()
    assert not (ctx.dir / siglus_extract.WORK).exists()


def test_a_re_extraction_swaps_the_new_tree_in(make, run_job):
    """The swap itself, not only its cancel path: the second run's tree replaces the first one whole."""
    ctx, _ = make()
    run_job(ctx)
    job, _ = job_of(ctx, run_job(ctx, profile=3, scenes=NEW_SCENES))
    assert job.status == "done"
    assert files_under(dump_dir(ctx)) == sorted(["Gameexe.ini", *NEW_STAGED])  # b.* is gone with the old tree
    assert (dump_dir(ctx) / "a.ss").read_bytes() == NEW_SCENES["a"]["ss"].encode("cp932")
    assert project_of(ctx).parser_config["siglus_const_profile"] == 3
    assert not (ctx.dir / "dump.new").exists() and not (ctx.dir / "dump.old").exists()


def test_a_dump_new_that_is_a_link_is_refused_and_nothing_is_written_outside(make, run_job, tmp_path):
    """A junction or symlink at dump.new would survive the rmtree and send the tree outside the project."""
    ctx, _ = make()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    fresh = ctx.dir / "dump.new"
    if os.name == "nt":
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(fresh), str(elsewhere)], capture_output=True)
        if made.returncode != 0:
            pytest.skip("no junctions here")
    else:
        try:
            fresh.symlink_to(elsewhere, target_is_directory=True)
        except OSError:
            pytest.skip("no symlinks here")
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    [failed] = [e for e in events if e.kind == "failed"]
    assert "is a link; remove it so the scenes can be written there" in failed.message
    assert list(elsewhere.iterdir()) == []  # nothing landed in the folder it pointed at
    assert not dump_dir(ctx).exists() and project_of(ctx).extracted_dir is None
    assert "siglus_const_profile" not in project_of(ctx).parser_config


def test_a_first_extraction_cancelled_during_the_publish_leaves_no_dump(make, queue_job, settings, siglus_fake,
                                                                      monkeypatch):
    ctx, _ = make()
    siglus_fake.plan(profile=2, scenes=SCENES)
    job_id = queue_job(ctx)
    copy = siglus_extract._copy_tree

    def stop_midway(stage, dump):
        copy(stage, dump)
        set_status(ctx, job_id, "cancelled")

    monkeypatch.setattr(siglus_extract, "_copy_tree", stop_midway)
    run_siglus_extract(ctx, settings, job_id)
    assert job_of(ctx, job_id)[0].status == "cancelled"
    assert not dump_dir(ctx).exists()
    assert project_of(ctx).extracted_dir is None
    assert not (ctx.dir / siglus_extract.WORK).exists()


def test_a_cancelled_job_stores_no_profile(make, queue_job, settings, siglus_fake, monkeypatch):
    ctx, _ = make()
    siglus_fake.plan(profile=2, scenes=SCENES)
    job_id = queue_job(ctx)
    copy = siglus_extract._copy_original

    def copied(pck, stage, expected):  # the Stop that reaches the last check before the publish
        copy(pck, stage, expected)
        set_status(ctx, job_id, "cancelled")

    monkeypatch.setattr(siglus_extract, "_copy_original", copied)
    run_siglus_extract(ctx, settings, job_id)
    assert job_of(ctx, job_id)[0].status == "cancelled"
    assert "siglus_const_profile" not in project_of(ctx).parser_config
    assert not dump_dir(ctx).exists()


def test_a_dump_that_is_a_link_is_refused_and_nothing_is_written_outside(make, run_job, tmp_path):
    ctx, _ = make()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    try:
        dump_dir(ctx).symlink_to(elsewhere, target_is_directory=True)
    except OSError:
        pytest.skip("no symlinks here")
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    assert any(e.kind == "failed" and "The bundled tools could not run" in e.message for e in events)
    assert list(elsewhere.iterdir()) == []  # nothing landed in the folder it pointed at
    assert project_of(ctx).extracted_dir is None
    assert "siglus_const_profile" not in project_of(ctx).parser_config
    assert not (ctx.dir / siglus_extract.WORK).exists()


def test_a_failed_replace_leaves_no_part_file(make, run_job, monkeypatch):
    ctx, _ = make()

    def broken(src, dst):
        raise OSError("the disk is full")

    monkeypatch.setattr(siglus_extract.os, "replace", broken)
    job, _ = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    assert list(ctx.dir.rglob("*.part")) == []  # no half copy left anywhere, the staged tree included
    assert not dump_dir(ctx).exists()


def test_a_leftover_work_folder_ends_failed_without_running_a_tool(make, queue_job, settings, siglus_fake, monkeypatch):
    ctx, _ = make()
    siglus_fake.plan(profile=2, scenes=SCENES)
    monkeypatch.setattr(cx, "remove_leftover",
                        lambda parent, name: ("guard", "could not remove the work folder", {"left": str(parent / name)}))
    job_id = queue_job(ctx)
    run_siglus_extract(ctx, settings, job_id)
    job, events = job_of(ctx, job_id)
    assert (job.status, siglus_fake.calls()) == ("failed", [])  # a stale tree is never read as this run's
    assert "could not remove the work folder" in [e.message for e in events]
    assert not dump_dir(ctx).exists() and project_of(ctx).extracted_dir is None


def test_start_refuses_while_a_run_is_active(make, queue_job):
    ctx, _ = make()
    queue_job(ctx)
    with pytest.raises(HTTPException) as refused:
        queue_job(ctx)
    assert (refused.value.status_code, refused.value.detail) == (409, "a run is already active")


def test_start_needs_the_exe_and_the_scene_pck(make, queue_job):
    ctx, game = make()
    (game / "Scene.pck").unlink()
    with pytest.raises(HTTPException) as refused:
        queue_job(ctx)
    assert (refused.value.status_code, refused.value.detail) == (
        409, "no SiglusEngine.exe and Scene.pck in the game folder")


def test_start_needs_siglus_ssu_installed(make, queue_job, monkeypatch):
    from app.core.tools import ToolMissing
    from app.engines.siglus import tool

    ctx, _ = make()
    monkeypatch.setattr(tool, "PREFIX", list(tool.DEFAULT_PREFIX))
    monkeypatch.setattr(tool.importlib.util, "find_spec", lambda name: None)
    with pytest.raises(ToolMissing):
        queue_job(ctx)


def test_start_creates_an_extract_job_and_its_thread(make, settings, monkeypatch):
    ctx, _ = make()
    started = []
    monkeypatch.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: started.append(kw)))
    job_id = start_siglus_extract(ctx, settings)
    assert started[0]["target"] is run_siglus_extract and started[0]["daemon"] is True
    assert started[0]["args"] == (ctx, settings, job_id)
    job, _ = job_of(ctx, job_id)
    assert (job.stage, job.status, job.options) == ("extract", "queued", {"extract": True, "method": "cxdec"})


FONT = "Noto Sans CJK JP DemiLight"


def gameexe_bytes(font=FONT) -> bytes:
    ini = f'#CAPTION = "x"\r\n#CONFIG.FONT.NAME = "{font}"\r\n'
    return json.dumps({"ini": ini, "encrypted": True}, ensure_ascii=False).encode("utf-8")


@both_layouts
def test_the_games_gameexe_is_staged_and_its_font_stored(make, run_job, siglus_fake, sub):
    ctx, game = make(sub=sub)
    (game / sub / GAMEEXE).write_bytes(gameexe_bytes())
    before = contents(game)
    job, _ = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert (dump_dir(ctx) / GAMEEXE_ORIGINAL).read_bytes() == (game / sub / GAMEEXE).read_bytes()
    assert (ctx.dir / "source" / GAMEEXE_ORIGINAL).read_bytes() == (game / sub / GAMEEXE).read_bytes()
    assert project_of(ctx).parser_config["siglus_game_font"] == FONT
    assert ParserConfig.from_dict(project_of(ctx).parser_config).siglus_game_font == FONT
    assert contents(game) == before  # the game folder is only read
    gei = [call for call in siglus_fake.calls() if "--gei" in call]
    assert gei and all("--angou" in call for call in gei)
    assert not (ctx.dir / siglus_extract.WORK).exists()


@both_layouts
def test_a_gameexe_under_the_engines_own_key_is_read_with_the_exe(make, run_job, siglus_fake, sub):
    ctx, game = make(sub=sub)
    (game / sub / GAMEEXE).write_bytes(gameexe_bytes())
    job, _ = job_of(ctx, run_job(ctx, gei_exe_key=True))
    assert job.status == "done"
    assert project_of(ctx).parser_config["siglus_game_font"] == FONT
    angou = [call[call.index("--angou") + 1] for call in siglus_fake.calls() if "--gei" in call]
    assert angou[0].endswith("Scene.pck") and angou[-1].endswith("SiglusEngine.exe")  # the archive key first


def test_a_game_without_a_gameexe_extracts_as_before(make, run_job):
    ctx, _ = make()
    job, _ = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert not (dump_dir(ctx) / GAMEEXE_ORIGINAL).exists()
    assert "siglus_game_font" not in project_of(ctx).parser_config


def test_a_gameexe_whose_font_cannot_be_read_is_still_staged_and_never_fails_the_job(make, run_job):
    ctx, game = make()
    (game / GAMEEXE).write_bytes(gameexe_bytes())
    job, events = job_of(ctx, run_job(ctx, fail="gei"))
    assert job.status == "done"
    assert (dump_dir(ctx) / GAMEEXE_ORIGINAL).read_bytes() == (game / GAMEEXE).read_bytes()
    assert "siglus_game_font" not in project_of(ctx).parser_config
    assert [e for e in events if e.kind == "info" and GAMEEXE in e.message]  # one line says why
    assert not [e for e in events if e.kind == "failed"]


def test_a_gameexe_with_no_single_font_line_stores_no_font(make, run_job):
    ctx, game = make()
    (game / GAMEEXE).write_bytes(json.dumps({"ini": "#CAPTION = \"x\"\r\n", "encrypted": True}).encode())
    job, _ = job_of(ctx, run_job(ctx))
    assert job.status == "done" and (dump_dir(ctx) / GAMEEXE_ORIGINAL).is_file()
    assert "siglus_game_font" not in project_of(ctx).parser_config


@both_layouts
def test_an_installed_gameexe_is_not_read_its_backup_is(make, run_job, sub):
    ctx, game = make(sub=sub)
    install_our_patch(ctx, game, sub)
    ours = gameexe_bytes("Our English Font")
    original = gameexe_bytes()
    (game / sub / GAMEEXE).write_bytes(ours)
    (game / sub / (GAMEEXE + BACKUP_SUFFIX)).write_bytes(original)
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        project.installed_files = {
            **project.installed_files,
            at(sub, GAMEEXE): hashlib.sha256(ours).hexdigest(),
            at(sub, GAMEEXE + BACKUP_SUFFIX): hashlib.sha256(original).hexdigest(),
        }
        db.commit()
    job, _ = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert (dump_dir(ctx) / GAMEEXE_ORIGINAL).read_bytes() == original
    assert project_of(ctx).parser_config["siglus_game_font"] == FONT


@both_layouts
def test_an_installed_gameexe_with_its_backup_missing_logs_why_no_font_is_read(make, run_job, sub):
    ctx, game = make(sub=sub)
    install_our_patch(ctx, game, sub)
    ours = gameexe_bytes("Our English Font")
    (game / sub / GAMEEXE).write_bytes(ours)
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        project.installed_files = {
            **project.installed_files,
            at(sub, GAMEEXE): hashlib.sha256(ours).hexdigest(),
            at(sub, GAMEEXE + BACKUP_SUFFIX): hashlib.sha256(gameexe_bytes()).hexdigest(),
        }
        db.commit()
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert not (dump_dir(ctx) / GAMEEXE_ORIGINAL).exists()
    assert "siglus_game_font" not in project_of(ctx).parser_config
    lines = [e.message for e in events if e.kind == "info" and "backup is missing" in e.message]
    assert len(lines) == 1 and GAMEEXE in lines[0]


def test_a_gameexe_changing_during_extraction_refuses_to_publish(make, run_job, monkeypatch):
    ctx, game = make()
    (game / GAMEEXE).write_bytes(gameexe_bytes())
    copy = siglus_extract._copy_original

    def swapped(pck, stage, expected, **kw):
        if kw.get("name") == GAMEEXE_ORIGINAL:
            (game / GAMEEXE).write_bytes(gameexe_bytes("Other"))
        return copy(pck, stage, expected, **kw)

    monkeypatch.setattr(siglus_extract, "_copy_original", swapped)
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done_with_errors"
    assert [e for e in events if e.kind == "failed"][0].message == "the game folder changed during extraction; run it again"
    assert not dump_dir(ctx).exists()


def test_a_rerun_forgets_a_font_the_game_no_longer_names(make, run_job):
    ctx, game = make()
    (game / GAMEEXE).write_bytes(gameexe_bytes())
    run_job(ctx)
    assert project_of(ctx).parser_config["siglus_game_font"] == FONT
    (game / GAMEEXE).unlink()
    run_job(ctx)
    assert "siglus_game_font" not in project_of(ctx).parser_config


@pytest.mark.parametrize("font", ["", "   "])
def test_a_blank_game_font_is_not_stored_and_the_project_stays_readable(make, run_job, font):
    ctx, game = make()
    (game / GAMEEXE).write_bytes(gameexe_bytes(font))
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done" and (dump_dir(ctx) / GAMEEXE_ORIGINAL).is_file()
    assert "siglus_game_font" not in project_of(ctx).parser_config
    parser_config(project_of(ctx))  # would raise ValueError with the blank font stored
    assert [e for e in events if e.kind == "info" and GAMEEXE in e.message]


@pytest.mark.parametrize("error", [UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad"), OSError("disk")])
def test_a_font_read_that_raises_never_fails_the_job(make, run_job, monkeypatch, error):
    ctx, game = make()
    (game / GAMEEXE).write_bytes(gameexe_bytes())

    def broken(*args, **kw):
        raise error

    monkeypatch.setattr(siglus_extract, "restore_ini", broken)
    job, events = job_of(ctx, run_job(ctx))
    assert job.status == "done"
    assert (dump_dir(ctx) / GAMEEXE_ORIGINAL).read_bytes() == (game / GAMEEXE).read_bytes()
    assert "siglus_game_font" not in project_of(ctx).parser_config
    assert [e for e in events if e.kind == "info" and GAMEEXE in e.message]


def test_the_font_is_read_from_the_staged_copy_not_the_game_folder(make, run_job, monkeypatch):
    ctx, game = make()
    (game / GAMEEXE).write_bytes(gameexe_bytes())
    restore, read = siglus_extract.restore_ini, []

    def changed_then_read(dat, *args, **kw):
        read.append(dat)
        (game / GAMEEXE).write_bytes(gameexe_bytes("Other"))  # the game folder changes after the copy was made
        return restore(dat, *args, **kw)

    monkeypatch.setattr(siglus_extract, "restore_ini", changed_then_read)
    run_job(ctx)
    assert project_of(ctx).parser_config["siglus_game_font"] == FONT  # the staged file's font, not "Other"
    assert game not in read[0].parents
