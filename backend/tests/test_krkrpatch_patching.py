"""Install, uninstall and launch of a Kirikiri project that uses the KrkrPatch loader."""

import logging
from pathlib import Path

import pytest

from app import patching
from app.core.config import load_settings
from app.db.models import Project
from app.engines.kirikiri import krkrpatch
from app.patching import install, launch, uninstall, uses_krkrpatch
from app.projects import create_project

FOUR = {"KrkrPatchLoader.exe", "KrkrPatch.dll", "KrkrPatch.json", "patch.xp3"}


@pytest.fixture
def game(tmp_path):
    folder = tmp_path / "game"
    folder.mkdir()
    (folder / "game.exe").write_bytes(b"MZ game")
    return folder


@pytest.fixture
def ctx(game, fake_tools):
    ctx = create_project(load_settings(), title="KP", game_path=game, extracted_dir=None, game_exe="game.exe",
                         engine="kirikiri")
    (ctx.dir / "build").mkdir()
    (ctx.dir / "build" / "patch.xp3").write_bytes(b"XP3 patch")
    return ctx


def _set(ctx, **fields):
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        for key, value in fields.items():
            setattr(project, key, value)
        db.commit()


def _row(ctx):
    with ctx.Session() as db:
        return db.get_one(Project, ctx.slug)


def test_install_with_krkrpatch_records_the_four_files(ctx, game):
    _set(ctx, install_method="krkrpatch", needs_unencrypted_dll=True)
    install(ctx, load_settings())
    project = _row(ctx)
    assert project.installed_patch_name == "krkrpatch" and project.installed_dll is False
    assert set(project.installed_files) == FOUR
    assert not (game / "version.dll").exists() and not (game / "unencrypted.xp3").exists()


def test_install_with_version_dll_is_unchanged(ctx, game):
    _set(ctx, needs_unencrypted_dll=True)
    install(ctx, load_settings())
    assert (game / "version.dll").exists() and (game / "unencrypted.xp3").exists()
    assert not (game / "KrkrPatchLoader.exe").exists()
    assert _row(ctx).installed_patch_name == "unencrypted.xp3"


@pytest.mark.parametrize("record, method", [("unencrypted.xp3", "krkrpatch"), ("krkrpatch", "version_dll")])
def test_install_refuses_when_the_record_names_the_other_method(ctx, record, method):
    _set(ctx, install_method=method, installed_patch_name=record)
    with pytest.raises(ValueError, match="uninstall the patch first"):
        install(ctx, load_settings())


def test_uninstall_follows_the_record_not_the_method(ctx, game):
    _set(ctx, install_method="krkrpatch")
    install(ctx, load_settings())
    _set(ctx, install_method="version_dll")
    uninstall(ctx, load_settings())
    assert not any((game / name).exists() for name in FOUR)
    project = _row(ctx)
    assert project.installed_patch_name is None and project.installed_files == {} and project.installed_dll is False


def test_uninstall_logs_a_file_a_person_changed(ctx, game, caplog):
    _set(ctx, install_method="krkrpatch")
    install(ctx, load_settings())
    (game / "KrkrPatch.json").write_text("{}", encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="app.patching"):
        uninstall(ctx, load_settings())
    assert (game / "KrkrPatch.json").exists()
    assert any("KrkrPatch.json" in r.getMessage() and r.levelno == logging.WARNING for r in caplog.records)
    assert _row(ctx).installed_patch_name is None


def _spy_popen(monkeypatch):
    calls = []
    monkeypatch.setattr("app.patching.subprocess.Popen", lambda args, cwd: calls.append((args, cwd)))
    return calls


def test_launch_with_krkrpatch_runs_the_loader(ctx, game, monkeypatch):
    _set(ctx, install_method="krkrpatch")
    install(ctx, load_settings())
    calls = _spy_popen(monkeypatch)
    launch(ctx, load_settings())
    assert calls == [([str(game / "KrkrPatchLoader.exe")], game)]


def test_launch_with_krkrpatch_wraps_the_loader_in_locale_emulator(ctx, game, monkeypatch):
    _set(ctx, install_method="krkrpatch")
    install(ctx, load_settings())
    calls = _spy_popen(monkeypatch)
    settings = load_settings().model_copy(update={"locale_emulator_path": "C:/LE/LEProc.exe"})
    launch(ctx, settings)
    assert calls == [(["C:/LE/LEProc.exe", "-run", str(game / "KrkrPatchLoader.exe")], game)]


def test_launch_with_krkrpatch_needs_the_loader_installed(ctx, monkeypatch):
    _set(ctx, install_method="krkrpatch")
    calls = _spy_popen(monkeypatch)
    with pytest.raises(ValueError, match="install the patch first: KrkrPatchLoader.exe is not in the game folder"):
        launch(ctx, load_settings())
    assert calls == []


def test_launch_with_version_dll_runs_the_game_exe(ctx, game, monkeypatch):
    calls = _spy_popen(monkeypatch)
    launch(ctx, load_settings())
    assert calls == [([str(game / "game.exe")], game)]


def test_krkrpatch_on_another_engine_is_ignored(ctx):
    _set(ctx, engine="bgi", install_method="krkrpatch")
    assert uses_krkrpatch(_row(ctx)) is False
    _set(ctx, engine="kirikiri")
    assert uses_krkrpatch(_row(ctx)) is True
