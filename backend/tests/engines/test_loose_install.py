"""`app.engines.loose_install`: the loose files an engine reads before its archived copy, and the folders it needed.

BGI installs bare stems and Artemis a tree, so the shared code is where a folder becomes part of an entry name. A
folder the install made is recorded as `{"script/": ""}` (`FOLDER_MARK`), which is how uninstall knows it may remove
it again, and a folder the game already had is never recorded and never removed.
"""

import hashlib
import os
from pathlib import Path

import pytest

from app.engines.base import InstallConflict
from app.engines.loose_install import FOLDER_MARK, install, install_target, uninstall

SCENE_A = b"invented script one"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def files(*pairs: tuple[str, bytes], root: Path) -> list[tuple[str, Path]]:
    """`(entry, patch file)` pairs written under `root`, as a build leaves them."""
    root.mkdir(parents=True, exist_ok=True)
    written = []
    for entry, data in pairs:
        path = root / entry.replace("/", "-")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        written.append((entry, path))
    return written


@pytest.fixture
def game(tmp_path):
    folder = tmp_path / "ゲーム フォルダ"  # a space and Japanese in the path
    folder.mkdir()
    (folder / "game.exe").write_bytes(b"MZ")
    return folder


def test_a_nested_entry_makes_and_records_its_folder(tmp_path, game):
    patch = files(("script/a.ast", SCENE_A), root=tmp_path / "build")
    result = install(patch, game, None)
    assert (game / "script" / "a.ast").read_bytes() == SCENE_A
    assert result.files == {"script/a.ast": sha(SCENE_A), "script/": FOLDER_MARK}
    assert result.name == "1 files"  # the folder mark is not a file
    uninstall(game, result.files)
    assert not (game / "script").exists()
    assert sorted(p.name for p in game.iterdir()) == ["game.exe"]


def test_a_folder_the_game_had_is_never_removed(tmp_path, game):
    (game / "script").mkdir()
    (game / "script" / "own.ast").write_bytes(b"the game's own script")
    patch = files(("script/a.ast", SCENE_A), root=tmp_path / "build")
    result = install(patch, game, None)
    assert FOLDER_MARK not in result.files.values() and "script/" not in result.files
    uninstall(game, result.files)
    assert sorted(p.name for p in (game / "script").iterdir()) == ["own.ast"]


def test_every_folder_it_made_is_recorded(tmp_path, game):
    patch = files(("script/sub/a.ast", SCENE_A), root=tmp_path / "build")
    result = install(patch, game, None)
    # every level it made, not just the file's own parent, so uninstall can take the whole branch away again
    assert result.files == {"script/sub/a.ast": sha(SCENE_A), "script/sub/": FOLDER_MARK, "script/": FOLDER_MARK}
    uninstall(game, result.files)
    assert not (game / "script").exists()  # deepest first: a `script/` removed while `sub/` was in it would stay


def test_a_marked_folder_that_is_not_empty_stays(tmp_path, game):
    patch = files(("script/a.ast", SCENE_A), root=tmp_path / "build")
    result = install(patch, game, None)
    (game / "script" / "theirs.ast").write_bytes(b"the user's own script")
    uninstall(game, result.files)
    assert sorted(p.name for p in (game / "script").iterdir()) == ["theirs.ast"]


def test_a_failed_install_leaves_no_folder_it_made(tmp_path, game, monkeypatch):
    patch = files(("script/sub/a.ast", SCENE_A), ("script/b.ast", b"two"), root=tmp_path / "build")
    real = Path.write_bytes

    def copy(src, dst):
        if Path(dst).name.startswith("b.ast"):
            real(Path(dst), b"part")  # e.g. a full disk: part of the file is written, then the copy fails
            raise OSError("no space left")
        real(Path(dst), Path(src).read_bytes())

    monkeypatch.setattr("app.engines.loose_install.shutil.copyfile", copy)
    with pytest.raises(OSError):
        install(patch, game, None)
    assert sorted(p.name for p in game.iterdir()) == ["game.exe"]  # no `script/`, no temporary, nothing


def test_a_reinstall_keeps_the_folder_mark(tmp_path, game):
    first = install(files(("script/a.ast", SCENE_A), root=tmp_path / "one"), game, None)
    second = install(files(("script/b.ast", b"two"), root=tmp_path / "two"), game, first.files)
    assert second.files == {"script/b.ast": sha(b"two"), "script/": FOLDER_MARK}
    uninstall(game, second.files)
    assert not (game / "script").exists()


@pytest.mark.parametrize(
    "entry",
    [
        "script/CON.ast",
        "script/aux.txt.ast",
        "script./a.ast",
        "script /a.ast",
        "../a.ast",
        # an empty part: `game / "script/"` resolves inside the folder, so only this rule refuses it
        "a//b.ast",
        "script/",
        # a backslash is a separator to Win32 but not to `str.split("/")`, so it would hide the part after it
        "script\\CON.ast",
        "script\\aux.txt",
    ],
)
def test_reserved_dotted_and_backslash_parts_are_refused(tmp_path, game, entry):
    with pytest.raises(InstallConflict):
        install_target(game, entry)
    patch = files((entry, SCENE_A), root=tmp_path / "build")
    with pytest.raises(InstallConflict):
        install(patch, game, None)
    assert sorted(p.name for p in game.iterdir()) == ["game.exe"]  # nothing written, no folder made


def test_two_entries_that_land_on_one_file_are_refused(tmp_path, game):
    patch = files(("script/a.ast", SCENE_A), ("SCRIPT/A.ast", b"two"), root=tmp_path / "build")
    with pytest.raises(InstallConflict):
        install(patch, game, None)
    # both entries stage `script/a.ast.tsumugi-new`, so the second rename would fail and leave the first file
    # behind untracked, where uninstall could never remove it
    assert sorted(p.name for p in game.iterdir()) == ["game.exe"]


def test_a_folder_that_leads_out_of_the_game_folder_is_refused(tmp_path, game):
    # A junction or symlink named `script/` makes every `script/...` entry resolve outside the game folder: the
    # name-part rules all pass, so only the resolved-path guard stands between the install and the user's disk.
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        os.symlink(outside, game / "script", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("this account cannot create a directory link (Windows needs a privilege)")
    patch = files(("script/a.ast", SCENE_A), root=tmp_path / "build")
    with pytest.raises(InstallConflict):
        install_target(game, "script/a.ast")
    with pytest.raises(InstallConflict):
        install(patch, game, None)
    assert list(outside.iterdir()) == []  # nothing written outside the game folder
