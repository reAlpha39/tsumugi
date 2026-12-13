import errno
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.db.models import Job, Project
from app.dumping import (
    DumpLocked,
    DumpRefused,
    count_scripts,
    dump_dir,
    dump_status,
    finish_dump,
    seed_dump_from,
    start_dump,
)
from app.engines.base import InstallConflict
from app.engines.kirikiri.adapter import DUMP_TRIGGER
from app.projects import create_project


@pytest.fixture
def launched(monkeypatch):
    calls = []
    monkeypatch.setattr("app.patching.subprocess.Popen", lambda args, cwd: calls.append(args))
    return calls


@pytest.fixture
def ctx(sample_game, fake_tools):
    return create_project(load_settings(), title="Dump", game_path=sample_game, extracted_dir=None, game_exe="game.exe")


def _project(ctx) -> Project:
    with ctx.Session() as db:
        return db.get_one(Project, ctx.slug)


def _write(folder: Path, files: dict[str, bytes]) -> None:
    for rel, data in files.items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_bytes(data)


def _tree(folder: Path) -> list[str]:
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*"))


def test_start_dump(ctx, sample_game, launched):
    _write(sample_game / "unencrypted", {"old.ks.scn": b"old"})
    status = start_dump(ctx, load_settings())
    project = _project(ctx)
    assert (sample_game / "version.dll").read_bytes() == b"bundled dll" and project.installed_dll is True
    assert (sample_game / DUMP_TRIGGER).is_file() and len(launched) == 1
    assert project.dump_state["preexisting"] == ["old.ks.scn"] and project.dump_state["folder_existed"] is True
    assert project.dump_state["game_path"] == str(sample_game)
    assert status == {"running": True, "started_at": project.dump_state["started_at"], "scripts_seen": 0}
    _write(sample_game / "unencrypted", {"a.ks.scn": b"a", "sub/B.KS": b"b", "bg.tlg": b"bg"})
    assert dump_status(ctx)["scripts_seen"] == 2  # suffixes match in any case; old.ks.scn was there before


def test_start_dump_launches_the_game_exe_for_a_krkrpatch_project(ctx, sample_game, launched):
    with ctx.Session() as db:  # a dump runs on version.dll, so it needs no loader and starts the exe
        db.get_one(Project, ctx.slug).install_method = "krkrpatch"
        db.commit()
    start_dump(ctx, load_settings())
    assert launched == [[str(sample_game / "game.exe")]]


def _nothing_written(ctx, sample_game, launched) -> None:
    assert not (sample_game / DUMP_TRIGGER).exists() and not (sample_game / "version.dll").exists()
    assert launched == []


def test_start_refuses_while_patch_installed(ctx, sample_game, launched):
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).installed_patch_name = "unencrypted.xp3"
        db.commit()
    with pytest.raises(DumpRefused):
        start_dump(ctx, load_settings())
    _nothing_written(ctx, sample_game, launched)
    assert _project(ctx).dump_state is None


def test_start_refuses_when_running(ctx, sample_game, launched):
    state = {"started_at": "2026-10-22T00:00:00+00:00", "preexisting": [], "folder_existed": False}
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).dump_state = state
        db.commit()
    with pytest.raises(DumpRefused):
        start_dump(ctx, load_settings())
    _nothing_written(ctx, sample_game, launched)
    assert _project(ctx).dump_state == state


def test_start_refuses_while_an_agent_extracts(ctx, sample_game, launched, make_job_ctx):
    job_id = make_job_ctx(ctx, stage="extract", options={"extract": True}, status="running")
    with pytest.raises(DumpRefused, match="an extract is running; stop it or let it finish first"):
        start_dump(ctx, load_settings())
    _nothing_written(ctx, sample_game, launched)
    assert _project(ctx).dump_state is None
    with ctx.Session() as db:  # once the agent has ended, a dump may start
        db.get_one(Job, job_id).status = "done"
        db.commit()
    assert start_dump(ctx, load_settings())["running"] is True


def test_start_with_foreign_dll(ctx, sample_game, launched):
    (sample_game / "version.dll").write_bytes(b"someone else's dll")
    with pytest.raises(InstallConflict):
        start_dump(ctx, load_settings())
    assert (sample_game / "version.dll").read_bytes() == b"someone else's dll"
    assert not (sample_game / DUMP_TRIGGER).exists() and launched == []
    assert _project(ctx).dump_state is None and _project(ctx).installed_dll is False


@pytest.mark.parametrize("dll_there", [False, True])
def test_start_undoes_when_launch_fails(sample_game, fake_tools, launched, dll_there):
    ctx = create_project(load_settings(), title="No exe", game_path=sample_game, extracted_dir=None, game_exe=None)
    if dll_there:  # identical bytes, but not ours: it stays
        (sample_game / "version.dll").write_bytes(b"bundled dll")
    with pytest.raises(ValueError):
        start_dump(ctx, load_settings())
    assert not (sample_game / DUMP_TRIGGER).exists() and (sample_game / "version.dll").exists() is dll_there
    assert _project(ctx).dump_state is None and _project(ctx).installed_dll is False


def test_finish_collects_and_cleans(ctx, sample_game, launched):
    over = sample_game / "unencrypted"
    _write(over, {"old.ks.scn": b"old", "mine.png": b"mine"})
    start_dump(ctx, load_settings())
    _write(over, {"a.ks.scn": b"a", "b.ks": b"b", "bg.tlg": b"bg", "sub/c.ks.scn": b"c"})
    assert finish_dump(ctx, load_settings()) == {"moved": 3, "copied": 1, "deleted": 1}
    assert not (sample_game / DUMP_TRIGGER).exists()
    assert _tree(dump_dir(ctx)) == ["a.ks.scn", "b.ks", "c.ks.scn", "old.ks.scn"]
    assert (dump_dir(ctx) / "c.ks.scn").read_bytes() == b"c"
    assert _tree(over) == ["mine.png", "old.ks.scn"]  # sub/ is gone too
    assert (over / "old.ks.scn").read_bytes() == b"old" and (over / "mine.png").read_bytes() == b"mine"
    project = _project(ctx)
    assert project.dump_state is None and project.extracted_dir == str(dump_dir(ctx))
    assert dump_status(ctx) == {"running": False, "started_at": None, "scripts_seen": 0}


def test_finish_removes_folder_it_created(ctx, sample_game, launched):
    start_dump(ctx, load_settings())
    _write(sample_game / "unencrypted", {"x.ks.scn": b"x", "voice/v.ogg": b"v"})
    assert finish_dump(ctx, load_settings()) == {"moved": 1, "copied": 0, "deleted": 1}
    assert not (sample_game / "unencrypted").exists() and _tree(dump_dir(ctx)) == ["x.ks.scn"]


def test_finish_moves_across_devices(ctx, sample_game, launched, monkeypatch):  # game on E:, workspace on C:
    start_dump(ctx, load_settings())
    _write(sample_game / "unencrypted", {"a.ks.scn": b"a", "sub/b.ks": b"b"})

    def cross_device(*args, **kwargs):
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    monkeypatch.setattr("os.rename", cross_device)
    monkeypatch.setattr("os.replace", cross_device)
    assert finish_dump(ctx, load_settings())["moved"] == 2
    assert _tree(dump_dir(ctx)) == ["a.ks.scn", "b.ks"] and not (sample_game / "unencrypted").exists()


def test_finish_works_on_the_folder_the_dump_started_in(ctx, sample_game, launched, tmp_path):
    start_dump(ctx, load_settings())
    other = tmp_path / "other copy"  # the project row drifted to another copy of the game
    _write(other / "unencrypted", {"fan.ks.scn": b"fan", "fan2.ks": b"fan2", "fan.png": b"fan"})
    (other / DUMP_TRIGGER).write_bytes(b"")
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).game_path = str(other)
        db.commit()
    _write(sample_game / "unencrypted", {"a.ks.scn": b"a"})
    assert dump_status(ctx)["scripts_seen"] == 1
    assert finish_dump(ctx, load_settings()) == {"moved": 1, "copied": 0, "deleted": 0}
    assert not (sample_game / DUMP_TRIGGER).exists() and _tree(dump_dir(ctx)) == ["a.ks.scn"]
    assert _tree(other / "unencrypted") == ["fan.ks.scn", "fan.png", "fan2.ks"] and (other / DUMP_TRIGGER).exists()


def test_finish_when_the_game_folder_is_gone(ctx, sample_game, launched):  # deleted, or on an unplugged drive
    start_dump(ctx, load_settings())
    sample_game.rename(sample_game.with_name("unplugged"))
    assert finish_dump(ctx, load_settings()) == {"moved": 0, "copied": 0, "deleted": 0}
    project = _project(ctx)
    assert project.dump_state is None and project.extracted_dir == str(dump_dir(ctx)) and dump_dir(ctx).is_dir()
    with pytest.raises(DumpRefused):  # done, not stuck: a new dump can start once the folder is back
        finish_dump(ctx, load_settings())


def test_finish_with_locked_file_can_be_retried(ctx, sample_game, launched, monkeypatch):
    start_dump(ctx, load_settings())
    _write(sample_game / "unencrypted", {"a.ks.scn": b"a", "bg.tlg": b"bg", "sub/c.ks.scn": b"c"})
    real_unlink, locked = Path.unlink, {"bg.tlg"}

    def unlink(self, missing_ok=False):
        if self.name in locked:  # the running game still has it open, once
            locked.discard(self.name)
            raise PermissionError(errno.EACCES, "in use", str(self))
        real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)
    with pytest.raises(DumpLocked):
        finish_dump(ctx, load_settings())
    assert _project(ctx).dump_state is not None and _project(ctx).extracted_dir is None
    finish_dump(ctx, load_settings())
    assert _tree(dump_dir(ctx)) == ["a.ks.scn", "c.ks.scn"] and not (sample_game / "unencrypted").exists()
    assert _project(ctx).dump_state is None


def test_seed_dump_copies_only_the_script_names_it_lacks(tmp_path):
    previous, target = tmp_path / "garbro", tmp_path / "dump"
    _write(previous, {"a/x.ks.scn": b"old x", "b/Y.KS": b"y", "c/z.ks.scn": b"old z", "bg.png": b"bg"})
    _write(target, {"X.ks.scn": b"dumped x", "sub/z.ks.scn": b"dumped z"})  # what the dump or agent made is newer
    assert seed_dump_from(previous, target) == 1
    assert _tree(target) == ["X.ks.scn", "Y.KS", "sub", "sub/z.ks.scn"]  # flattened to the basename, as a dump is
    assert (target / "X.ks.scn").read_bytes() == b"dumped x" and (target / "Y.KS").read_bytes() == b"y"
    assert _tree(previous) == ["a", "a/x.ks.scn", "b", "b/Y.KS", "bg.png", "c", "c/z.ks.scn"]  # read only


def test_a_bgi_script_counts_as_a_script_but_its_json_does_not(tmp_path):
    _write(tmp_path, {"a.bgi": b"a", "a.bgi.json": b"[]", "b.BGI": b"b", "c.txt": b"c"})
    assert count_scripts(tmp_path) == 2


def test_seed_dump_copies_a_bgi_script_with_its_json_when_it_has_one(tmp_path):
    previous, target = tmp_path / "old", tmp_path / "dump"
    _write(previous, {"a.bgi": b"a", "a.bgi.json": b"[1]", "b.bgi": b"b"})  # b has no JSON: none is invented
    target.mkdir()
    assert seed_dump_from(previous, target) == 2
    assert _tree(target) == ["a.bgi", "a.bgi.json", "b.bgi"]
    assert (target / "a.bgi.json").read_bytes() == b"[1]"


def test_a_yuris_script_counts_as_a_script_but_its_json_does_not(tmp_path):
    _write(tmp_path, {"ysbin/a.ybn": b"a", "ysbin/a.ybn.json": b"[]", "ysbin/B.YBN": b"b", "archives.json": b"{}"})
    assert count_scripts(tmp_path) == 2


def test_an_artemis_lua_counts_as_a_script_but_its_json_does_not(tmp_path):
    # the Artemis extraction job imports dump/ only when `count_scripts` finds something there
    _write(tmp_path, {"scenario/01/a.lua": b"a", "scenario/01/a.lua.json": b"[]", "scenario/01/B.LUA": b"b"})
    assert count_scripts(tmp_path) == 2


def test_seed_dump_copies_an_artemis_lua_with_its_json(tmp_path):
    previous, target = tmp_path / "old", tmp_path / "dump"
    _write(previous, {"scenario/a.lua": b"a", "scenario/a.lua.json": b"[1]", "scenario/b.lua": b"b"})
    target.mkdir()
    assert seed_dump_from(previous, target) == 2
    assert sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()) == [
        "scenario/a.lua", "scenario/a.lua.json", "scenario/b.lua"
    ]  # keeps `scenario/`


def test_seed_dump_keeps_a_lua_scripts_path(tmp_path):
    # a `.lua` is a scenario only under `scenario/`, so a flattened `dump/a.lua` would be refused and its lines orphaned
    previous, target = tmp_path / "old", tmp_path / "dump"
    _write(previous, {"scenario/01/a.lua": b"a", "scenario/01/a.lua.json": b"[1]", "scenario/b.lua": b"b"})
    target.mkdir()
    assert seed_dump_from(previous, target) == 2
    assert [p for p in _tree(target) if p.endswith(".lua") or p.endswith(".json")] == [
        "scenario/01/a.lua", "scenario/01/a.lua.json", "scenario/b.lua"
    ]
    assert (target / "scenario/01/a.lua.json").read_bytes() == b"[1]"


def test_seed_dump_copies_a_yuris_script_with_its_json_when_it_has_one(tmp_path):
    previous, target = tmp_path / "old", tmp_path / "dump"
    _write(previous, {"a.ybn": b"a", "a.ybn.json": b"[1]", "b.ybn": b"b"})  # b has no JSON: none is invented
    target.mkdir()
    assert seed_dump_from(previous, target) == 2
    assert _tree(target) == ["a.ybn", "a.ybn.json", "b.ybn"]
    assert (target / "a.ybn.json").read_bytes() == b"[1]"


def test_a_siglus_scene_counts_as_a_script_but_its_csv_does_not(tmp_path):
    _write(tmp_path, {"a.ss": b"a", "a.dat.csv": b"csv", "a.dat": b"dat", "Gameexe.ini": b"ini"})
    assert count_scripts(tmp_path) == 1


def test_seed_dump_copies_a_siglus_scene_with_its_csv(tmp_path):
    previous, target = tmp_path / "old", tmp_path / "dump"
    _write(previous, {"a.ss": b"a", "a.dat.csv": b"csv", "b.ss": b"b"})  # b has no csv: none is invented
    target.mkdir()
    assert seed_dump_from(previous, target) == 2
    assert _tree(target) == ["a.dat.csv", "a.ss", "b.ss"]
    assert (target / "a.dat.csv").read_bytes() == b"csv"


def test_seed_dump_skips_without_another_folder(tmp_path):
    target = tmp_path / "dump"
    _write(target, {"a.ks.scn": b"a"})
    _write(tmp_path, {"file.ks": b"f"})
    for previous in (None, tmp_path / "missing", tmp_path / "file.ks", target, tmp_path / "dump" / ".." / "dump"):
        assert seed_dump_from(previous, target) == 0
    assert _tree(target) == ["a.ks.scn"]


def test_finish_seeds_the_dump_from_the_previous_extracted_folder(ctx, sample_game, launched, tmp_path):
    _write(tmp_path / "garbro", {"scenario/b.ks.scn": b"b"})  # a partial extraction the user had set
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).extracted_dir = str(tmp_path / "garbro")
        db.commit()
    start_dump(ctx, load_settings())
    _write(sample_game / "unencrypted", {"a.ks.scn": b"a"})
    assert finish_dump(ctx, load_settings()) == {"moved": 1, "copied": 0, "deleted": 0}
    assert _tree(dump_dir(ctx)) == ["a.ks.scn", "b.ks.scn"] and _project(ctx).extracted_dir == str(dump_dir(ctx))
