import errno
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.db.models import Project
from app.dumping import DumpLocked, DumpRefused, dump_dir, dump_status, finish_dump, start_dump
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
    assert status == {"running": True, "started_at": project.dump_state["started_at"], "scripts_seen": 0}
    _write(sample_game / "unencrypted", {"a.ks.scn": b"a", "sub/B.KS": b"b", "bg.tlg": b"bg"})
    assert dump_status(ctx)["scripts_seen"] == 2  # suffixes match in any case; old.ks.scn was there before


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
