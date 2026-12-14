"""`app.engines.kirikiri.krkrpatch`: the loader's four files in the game folder, and how the game is launched."""

import hashlib
import json
import shutil

import pytest

from app.core.config import load_settings
from app.engines.base import InstallConflict
from app.engines.kirikiri.krkrpatch import FILES, config_json, install, launch_args, our_archives, uninstall

PATCH_BYTES = b"patch xp3 bytes"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def game(tmp_path):
    folder = tmp_path / "ゲーム フォルダ"
    folder.mkdir()
    (folder / "Game.exe").write_bytes(b"MZ")
    (folder / "data.xp3").write_bytes(b"XP3")
    return folder


@pytest.fixture
def build(tmp_path):
    folder = tmp_path / "build"
    folder.mkdir()
    return folder


@pytest.fixture
def patch(build):
    path = build / "patch.xp3"
    path.write_bytes(PATCH_BYTES)
    return path


@pytest.fixture
def settings(fake_tools):
    return load_settings()


def test_config_json_holds_the_specs_fields():
    assert json.loads(config_json("DC5t4LM.exe")) == {
        "gameExecutableFile": "DC5t4LM.exe",
        "gameCommandLine": "",
        "logLevel": 0,
        "patchProtocols": ["arc://", "archive://"],
        "patchArchives": ["patch.xp3"],
        "patchNoProtocol": True,
    }


def test_config_json_escapes_a_japanese_exe_name():
    assert "\\u" in config_json("ゲーム.exe")
    assert json.loads(config_json("ゲーム.exe"))["gameExecutableFile"] == "ゲーム.exe"


def test_install_places_the_four_files_and_records_their_hashes(settings, patch, game, build):
    result = install(settings, patch, game, "Game.exe", None, build)
    assert result.name == "krkrpatch" and result.dll_installed is False
    assert set(result.files) == {"KrkrPatchLoader.exe", "KrkrPatch.dll", "KrkrPatch.json", "patch.xp3"}
    assert (game / "patch.xp3").read_bytes() == patch.read_bytes()
    assert json.loads((game / "KrkrPatch.json").read_text())["gameExecutableFile"] == "Game.exe"
    assert all(sha((game / n).read_bytes()) == h for n, h in result.files.items())


def test_install_again_replaces_our_own_files(settings, patch, game, build):
    first = install(settings, patch, game, "Game.exe", None, build)
    patch.write_bytes(b"new")
    second = install(settings, patch, game, "Game.exe", first.files, build)
    assert (game / "patch.xp3").read_bytes() == b"new"
    assert second.files["KrkrPatchLoader.exe"] == first.files["KrkrPatchLoader.exe"]


@pytest.mark.parametrize("name", FILES)
def test_a_file_that_is_not_ours_is_refused_and_nothing_is_written(name, settings, patch, game, build):
    (game / name).write_bytes(b"theirs")
    with pytest.raises(InstallConflict, match=name):
        install(settings, patch, game, "Game.exe", None, build)
    assert (game / name).read_bytes() == b"theirs"
    assert not [n for n in FILES if n != name and (game / n).exists()]


def test_an_identical_but_unrecorded_loader_is_refused(settings, patch, game, build, fake_tools):
    (game / "KrkrPatchLoader.exe").write_bytes((fake_tools / "KrkrPatch" / "KrkrPatchLoader.exe").read_bytes())
    with pytest.raises(InstallConflict):
        install(settings, patch, game, "Game.exe", None, build)


@pytest.mark.parametrize("name", ["version.dll", "unencrypted.xp3"])
def test_a_version_dll_install_blocks_krkrpatch(name, settings, patch, game, build):
    (game / name).write_bytes(b"x")
    with pytest.raises(
        InstallConflict, match=f"the game folder has a {name}; uninstall the version.dll patch or move it out first"
    ):
        install(settings, patch, game, "Game.exe", None, build)
    assert not [n for n in FILES if (game / n).exists()]


@pytest.mark.parametrize(
    "exe, message",
    [
        (None, "KrkrPatch needs the game exe set"),
        ("bin/Game.exe", "KrkrPatch needs the game exe directly in the game folder"),
    ],
)
def test_the_game_exe_must_be_set_and_in_the_folder_root(exe, message, settings, patch, game, build):
    with pytest.raises(ValueError, match=message):
        install(settings, patch, game, exe, None, build)
    assert not [n for n in FILES if (game / n).exists()]


def test_a_missing_game_exe_file_is_refused(settings, patch, game, build):
    with pytest.raises(ValueError, match="game executable not found: Nope.exe"):
        install(settings, patch, game, "Nope.exe", None, build)


def test_a_failed_copy_leaves_no_file(settings, patch, game, build, monkeypatch):
    real = shutil.copyfile
    calls = []

    def flaky(src, dst):
        calls.append(dst)
        if len(calls) == 3:
            raise OSError("disk full")
        return real(src, dst)

    monkeypatch.setattr(shutil, "copyfile", flaky)
    with pytest.raises(OSError):
        install(settings, patch, game, "Game.exe", None, build)
    assert sorted(p.name for p in game.iterdir()) == ["Game.exe", "data.xp3"]


def test_uninstall_removes_only_files_still_ours(settings, patch, game, build):
    result = install(settings, patch, game, "Game.exe", None, build)
    (game / "KrkrPatch.json").write_text("{}")  # the owner edited it
    assert uninstall(game, result.files) == ["KrkrPatch.json"]
    assert sorted(p.name for p in game.iterdir()) == ["Game.exe", "KrkrPatch.json", "data.xp3"]


def test_our_archives_names_patch_xp3_only_while_ours(settings, patch, game, build):
    result = install(settings, patch, game, "Game.exe", None, build)
    assert our_archives(game, result.files) == frozenset({"patch.xp3"})
    (game / "patch.xp3").write_bytes(b"theirs")
    assert our_archives(game, result.files) == frozenset()
    assert our_archives(game, None) == frozenset()


def test_launch_args_run_the_loader_wrapped_by_locale_emulator_when_set(settings, patch, game, build):
    install(settings, patch, game, "Game.exe", None, build)
    assert launch_args(game, None) == [str(game / "KrkrPatchLoader.exe")]
    assert launch_args(game, "C:/LE/LEProc.exe") == ["C:/LE/LEProc.exe", "-run", str(game / "KrkrPatchLoader.exe")]


def test_launch_args_refuse_without_the_loader(game):
    with pytest.raises(ValueError, match="install the patch first: KrkrPatchLoader.exe is not in the game folder"):
        launch_args(game, None)


def test_install_takes_the_absolute_exe_path_settings_stores(settings, patch, game, build):
    result = install(settings, patch, game, str(game / "Game.exe"), None, build)
    assert result.name == "krkrpatch"
    assert json.loads((game / "KrkrPatch.json").read_text())["gameExecutableFile"] == "Game.exe"


def test_an_absolute_exe_in_a_subfolder_is_refused(settings, patch, game, build):
    (game / "bin").mkdir()
    (game / "bin" / "Game.exe").write_bytes(b"MZ")
    with pytest.raises(ValueError, match="KrkrPatch needs the game exe directly in the game folder"):
        install(settings, patch, game, str(game / "bin" / "Game.exe"), None, build)
    assert not [n for n in FILES if (game / n).exists()]
