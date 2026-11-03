"""`ArtemisAdapter.build_patch` / `install_patch` / `uninstall_patch`: the build folder mirrors the archive tree, so
install copies each script into its archive folder in the game folder.

The engine reads a loose file before the archived copy, so the install writes loose files and never touches the
`.pfs`. Everything here must fail loudly rather than look installed: a foreign loose file is a conflict, and uninstall
never deletes a file whose hash is no longer the one we wrote, nor a folder the game already had.
"""

import hashlib
from pathlib import Path

import pytest

from app import patching
from app.core.config import load_settings
from app.db.models import Project
from app.engines.artemis.adapter import ArtemisAdapter
from app.engines.base import InstallConflict

SCENE_A = b"invented astver = 2.0 script one"
SCENE_B = b"invented astver = 2.0 script two"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def patch_dir(tmp_path):
    """What `build` leaves for Artemis: the exported tree, under the archive's own folders."""
    patch = tmp_path / "build" / "scripts"
    (patch / "script").mkdir(parents=True)
    (patch / "script" / "scene_a.ast").write_bytes(SCENE_A)
    (patch / "script" / "scene_b.ast").write_bytes(SCENE_B)
    return patch


@pytest.fixture
def game(tmp_path):
    folder = tmp_path / "ゲーム フォルダ"  # a space and Japanese in the path
    folder.mkdir()
    (folder / "game.exe").write_bytes(b"MZ")
    (folder / "game.pfs").write_bytes(b"pf8" + b"\x00" * 8)
    return folder


def install(patch: Path, game: Path, installed_files: dict[str, str] | None = None):
    return ArtemisAdapter(load_settings()).install_patch(patch, game, False, None, None, installed_files or {})


def uninstall(game: Path, installed_files: dict[str, str]) -> None:
    ArtemisAdapter(load_settings()).uninstall_patch(game, "2 files", "ab" * 32, False, installed_files)


def test_install_copies_the_tree_and_hashes_each_file(patch_dir, game):
    result = install(patch_dir, game)
    assert (game / "script" / "scene_a.ast").read_bytes() == SCENE_A
    assert (game / "script" / "scene_b.ast").read_bytes() == SCENE_B
    assert result.files == {
        "script/scene_a.ast": sha(SCENE_A),
        "script/scene_b.ast": sha(SCENE_B),
        "script/": "",  # the folder this install made, recorded so uninstall may remove it again
    }
    assert result.name == "2 files"  # the folder is not a file
    assert (result.dll_installed, (game / "version.dll").exists()) == (False, False)  # no DLL
    assert (game / "game.pfs").read_bytes() == b"pf8" + b"\x00" * 8  # the archive is never touched


def test_install_refuses_a_file_that_is_not_ours(patch_dir, game):
    (game / "script").mkdir()
    (game / "script" / "scene_a.ast").write_bytes(b"an official loose script")
    with pytest.raises(InstallConflict) as e:
        install(patch_dir, game)
    assert "script/scene_a.ast" in e.value.message
    # neither overwritten nor joined by the rest: an install that failed must not look half done
    assert (game / "script" / "scene_a.ast").read_bytes() == b"an official loose script"
    assert sorted(p.name for p in (game / "script").iterdir()) == ["scene_a.ast"]


def test_a_rebuild_with_fewer_scripts_removes_the_dropped_one(patch_dir, game):
    # a rebuild can hold fewer scripts (a translation discarded, a scene no longer readable); the leftover loose file
    # would stay in English and `files` would no longer name it, so uninstall could never remove it
    first = install(patch_dir, game)
    (patch_dir / "script" / "scene_b.ast").unlink()
    second = install(patch_dir, game, first.files)
    assert sorted(p.name for p in (game / "script").iterdir()) == ["scene_a.ast"]
    assert second.files == {"script/scene_a.ast": sha(SCENE_A), "script/": ""}


def test_uninstall_removes_only_ours_and_the_folder_it_made(patch_dir, game):
    result = install(patch_dir, game)
    (game / "script" / "scene_b.ast").write_bytes(b"the user's own copy")
    uninstall(game, result.files)
    # scene_a was ours and went; scene_b was the user's, so it stayed and the folder holding it stays too
    assert sorted(p.name for p in (game / "script").iterdir()) == ["scene_b.ast"]
    assert (game / "script" / "scene_b.ast").read_bytes() == b"the user's own copy"


def test_build_patch_refuses_a_folder_with_no_ast(tmp_path):
    empty = tmp_path / "build" / "scripts"
    empty.mkdir(parents=True)
    with pytest.raises(RuntimeError, match="no script to install"):
        ArtemisAdapter(load_settings()).build_patch(empty, empty.parent, tmp_path)


def test_patch_path_is_the_scripts_folder(tmp_path):
    # `patch_filename` is empty, which is how `patch_path` reaches the folder of loose scripts
    assert patching.patch_path(tmp_path, "artemis", load_settings()) == tmp_path / "scripts"


def test_an_artemis_project_builds_installs_and_uninstalls(project_ctx, db, monkeypatch):
    db.get_one(Project, project_ctx.slug).engine = "artemis"
    db.commit()

    def export(self, workdir, config, messages, out_dir, names=None):
        (out_dir / "script").mkdir(parents=True)
        (out_dir / "script" / "scene_a.ast").write_bytes(SCENE_A)
        return [out_dir / "script" / "scene_a.ast"]

    monkeypatch.setattr(ArtemisAdapter, "export_scripts", export)
    patch = patching.build(project_ctx, load_settings())
    assert patch == project_ctx.dir / "build" / "scripts"
    assert (patch / "script" / "scene_a.ast").read_bytes() == SCENE_A

    game = Path(db.get_one(Project, project_ctx.slug).game_path)
    (game / "game.pfs").write_bytes(b"pf8" + b"\x00" * 8)
    result = patching.install(project_ctx, load_settings())
    assert (game / "script" / "scene_a.ast").read_bytes() == SCENE_A
    assert (game / "game.pfs").read_bytes() == b"pf8" + b"\x00" * 8  # the archive is never touched
    with project_ctx.Session() as fresh:
        stored = fresh.get_one(Project, project_ctx.slug)
        assert stored.installed_files == {"script/scene_a.ast": sha(SCENE_A), "script/": ""}
        assert (stored.installed_patch_name, stored.installed_patch_sha256) == ("1 files", result.sha256)

    patching.uninstall(project_ctx, load_settings())
    assert not (game / "script").exists()  # the folder the install made, gone with it
    with project_ctx.Session() as fresh:
        stored = fresh.get_one(Project, project_ctx.slug)
        assert (stored.installed_files, stored.installed_patch_name) == ({}, None)
