"""`BgiAdapter.build_patch` / `install_patch` / `uninstall_patch`: the patch is a folder of loose scripts, and install
copies each under its archive entry name (extensionless) into the game folder.

Everything here must fail loudly rather than look installed: a foreign loose file is a conflict, a half-copied install
leaves nothing behind, and uninstall never deletes a file whose hash is no longer the one we wrote.
"""

import hashlib
import os
from pathlib import Path

import pytest

from app import patching
from app.core.config import load_settings
from app.db.models import Project
from app.engines.base import InstallConflict
from app.engines.bgi.adapter import BgiAdapter, _install_target

FIXTURES = Path(__file__).parents[2] / "fixtures/bgi"
SCENE_A = (FIXTURES / "scene_a.bgi").read_bytes()
SCENE_B = (FIXTURES / "scene_b.bgi").read_bytes()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def patch_dir(tmp_path):
    """What `build` leaves for BGI: the exported scripts, each named `<entry>.bgi`."""
    patch = tmp_path / "build" / "scripts"
    patch.mkdir(parents=True)
    (patch / "scene_a.bgi").write_bytes(SCENE_A)
    (patch / "scene_b.bgi").write_bytes(SCENE_B)
    return patch


@pytest.fixture
def game(tmp_path):
    folder = tmp_path / "ゲーム フォルダ"  # a space and Japanese in the path
    folder.mkdir()
    (folder / "game.exe").write_bytes(b"MZ")
    return folder


def install(patch: Path, game: Path, installed_files: dict[str, str] | None = None):
    adapter = BgiAdapter(load_settings())
    return adapter.install_patch(patch, game, False, None, None, installed_files or {})


def names(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir())


def test_install_copies_each_script_under_its_entry_name(patch_dir, game):
    result = install(patch_dir, game)
    # the archive entries are extensionless, so the `.bgi` the import added is not part of the installed name
    assert (game / "scene_a").read_bytes() == SCENE_A and (game / "scene_b").read_bytes() == SCENE_B
    assert names(game) == ["game.exe", "scene_a", "scene_b"]
    assert (result.name, result.dll_installed) == ("2 files", False)  # BGI needs no DLL
    assert not (game / "version.dll").exists() and not (game / "patch.xp3").exists()


def test_install_records_a_hash_per_file(patch_dir, game):
    result = install(patch_dir, game)
    assert result.files == {"scene_a": sha(SCENE_A), "scene_b": sha(SCENE_B)}
    # one hash standing for the whole install, so the project still has a single value to compare
    assert len(result.sha256) == 64 and set(result.sha256) <= set("0123456789abcdef")


def test_the_install_hash_changes_when_a_script_does(patch_dir, game):
    first = install(patch_dir, game)
    (patch_dir / "scene_b.bgi").write_bytes(b"v2")
    assert install(patch_dir, game, first.files).sha256 != first.sha256


def test_install_refuses_when_the_game_folder_has_a_matching_loose_file_that_is_not_ours(patch_dir, game):
    (game / "scene_a").write_bytes(b"an official loose script")
    with pytest.raises(InstallConflict) as e:
        install(patch_dir, game)
    assert "scene_a" in e.value.message
    # neither overwritten nor joined by the rest: an install that failed must not look half done
    assert (game / "scene_a").read_bytes() == b"an official loose script"
    assert names(game) == ["game.exe", "scene_a"]


def test_install_replaces_the_files_we_installed_last_time(patch_dir, game):
    first = install(patch_dir, game)
    (patch_dir / "scene_a.bgi").write_bytes(b"v2")
    second = install(patch_dir, game, first.files)
    assert (game / "scene_a").read_bytes() == b"v2"
    assert second.files["scene_a"] == sha(b"v2") and second.files["scene_b"] == sha(SCENE_B)


def test_a_reinstall_removes_a_script_the_new_patch_no_longer_holds(patch_dir, game):
    # a rebuild can hold fewer scripts (a translation discarded, a scene no longer readable). The old loose file
    # would otherwise stay in English, untracked, and uninstall could never find it again.
    first = install(patch_dir, game)
    (patch_dir / "scene_b.bgi").unlink()
    second = install(patch_dir, game, first.files)
    assert names(game) == ["game.exe", "scene_a"]
    assert second.files == {"scene_a": sha(SCENE_A)}


def test_a_reinstall_keeps_a_dropped_script_the_user_changed(patch_dir, game):
    first = install(patch_dir, game)
    (patch_dir / "scene_b.bgi").unlink()
    (game / "scene_b").write_bytes(b"the user's own copy")
    install(patch_dir, game, first.files)
    assert (game / "scene_b").read_bytes() == b"the user's own copy"


def test_a_partial_install_leaves_nothing_behind(patch_dir, game, monkeypatch):
    real = Path.write_bytes

    def copy(src, dst):
        real(Path(dst), b"part")  # e.g. a full disk: part of the file is written, then the copy fails
        if Path(dst).name.startswith("scene_b"):
            raise OSError("no space left")

    monkeypatch.setattr("app.engines.bgi.adapter.shutil.copyfile", copy)
    with pytest.raises(OSError):
        install(patch_dir, game)
    assert names(game) == ["game.exe"]  # no target written, and no .tsumugi-new left behind


def test_a_failed_reinstall_drops_no_script_the_new_patch_lacks(patch_dir, game, monkeypatch):
    # the leftovers are removed only once the new files are in place, so a failed install leaves the old one whole
    first = install(patch_dir, game)
    (patch_dir / "scene_b.bgi").unlink()
    (patch_dir / "scene_a.bgi").write_bytes(b"v2")
    real = Path.write_bytes

    def copy(src, dst):
        real(Path(dst), b"part")
        raise OSError("no space left")

    monkeypatch.setattr("app.engines.bgi.adapter.shutil.copyfile", copy)
    with pytest.raises(OSError):
        install(patch_dir, game, first.files)
    assert names(game) == ["game.exe", "scene_a", "scene_b"]


def test_a_failed_reinstall_leaves_the_previous_install_working(patch_dir, game, monkeypatch):
    # scripts are written beside the target and renamed over it, so a failure never destroys a working install
    first = install(patch_dir, game)
    (patch_dir / "scene_a.bgi").write_bytes(b"v2")
    (patch_dir / "scene_b.bgi").write_bytes(b"v2b")
    real = Path.write_bytes

    def copy(src, dst):
        real(Path(dst), b"part")
        if Path(dst).name.startswith("scene_b"):
            raise OSError("no space left")

    monkeypatch.setattr("app.engines.bgi.adapter.shutil.copyfile", copy)
    with pytest.raises(OSError):
        install(patch_dir, game, first.files)
    # the game still runs the v1 translation, and the recorded hashes still describe it
    assert (game / "scene_a").read_bytes() == SCENE_A
    assert (game / "scene_b").read_bytes() == SCENE_B
    assert names(game) == ["game.exe", "scene_a", "scene_b"]
    assert first.files["scene_a"] == sha(SCENE_A)


def test_an_install_that_failed_while_renaming_can_be_run_again(patch_dir, game, monkeypatch):
    # A scanner holding one target fails its rename after another is already in place, and the failed install records
    # nothing. A file that is byte-for-byte this patch's script is ours whatever the record says, so a retry finishes.
    real = os.replace

    def replace(src, dst):
        if Path(dst).name == "scene_b":
            raise PermissionError("locked by a scanner")
        real(src, dst)

    monkeypatch.setattr("app.engines.bgi.adapter.os.replace", replace)
    with pytest.raises(PermissionError):
        install(patch_dir, game)
    monkeypatch.setattr("app.engines.bgi.adapter.os.replace", real)
    result = install(patch_dir, game)
    assert names(game) == ["game.exe", "scene_a", "scene_b"]
    assert result.files == {"scene_a": sha(SCENE_A), "scene_b": sha(SCENE_B)}


def test_a_reserved_device_name_is_refused(game):
    for entry in ("CON", "nul", "COM1", "LPT9.txt"):
        with pytest.raises(InstallConflict):
            _install_target(game, entry)


def test_a_trailing_dot_or_space_is_refused(game):
    # Win32 strips both, so "evil." and "evil" would write one file under two names
    for entry in ("evil.", "evil "):
        with pytest.raises(InstallConflict):
            _install_target(game, entry)


def test_an_unsafe_entry_name_is_refused(patch_dir, game):
    # A legal Windows file name cannot be unsafe, so the guard is exercised where it lives: both install and uninstall
    # go through it with the entry name they are about to write or delete.
    for entry in ("../evil", "C:/evil", "a:b", "", "..", "x/../../evil"):
        with pytest.raises(InstallConflict):
            _install_target(game, entry)
    assert _install_target(game, "scene_a") == (game / "scene_a").resolve()


def test_uninstall_refuses_an_unsafe_name_from_the_database(game, tmp_path):
    # The recorded names come from a database, which a hand edit or an older bug could have filled with a path that
    # climbs out of the game folder. Uninstall must refuse it rather than delete someone else's file.
    outside = tmp_path / "evil"
    outside.write_bytes(b"not ours")
    with pytest.raises(InstallConflict):
        BgiAdapter(load_settings()).uninstall_patch(game, "1 files", "ab" * 32, False, {"../evil": sha(b"not ours")})
    assert outside.read_bytes() == b"not ours"


def test_uninstall_removes_only_our_files(patch_dir, game):
    adapter = BgiAdapter(load_settings())
    result = install(patch_dir, game)
    adapter.uninstall_patch(game, result.name, result.sha256, result.dll_installed, result.files)
    assert names(game) == ["game.exe"]


def test_uninstall_leaves_a_file_the_user_changed(patch_dir, game):
    adapter = BgiAdapter(load_settings())
    result = install(patch_dir, game)
    (game / "scene_a").write_bytes(b"the user's own copy")
    adapter.uninstall_patch(game, result.name, result.sha256, result.dll_installed, result.files)
    assert (game / "scene_a").read_bytes() == b"the user's own copy"
    assert names(game) == ["game.exe", "scene_a"]


def test_uninstall_with_nothing_recorded_is_a_no_op(game):
    BgiAdapter(load_settings()).uninstall_patch(game, None, None, False, {})
    BgiAdapter(load_settings()).uninstall_patch(game, "2 files", "ab" * 32, False, {})
    assert names(game) == ["game.exe"]


def test_install_refuses_a_patch_folder_with_no_script(tmp_path, game):
    empty = tmp_path / "build" / "scripts"
    empty.mkdir(parents=True)
    with pytest.raises(ValueError):
        install(empty, game)
    assert names(game) == ["game.exe"]


def test_build_patch_returns_the_folder_it_was_given(patch_dir):
    # nothing is packed: BGI reads a loose file before the same entry inside an archive
    assert BgiAdapter(load_settings()).build_patch(patch_dir, patch_dir.parent) == patch_dir
    assert names(patch_dir) == ["scene_a.bgi", "scene_b.bgi"]


def test_build_patch_refuses_a_folder_with_no_script(tmp_path):
    empty = tmp_path / "build" / "scripts"
    empty.mkdir(parents=True)
    with pytest.raises(RuntimeError):
        BgiAdapter(load_settings()).build_patch(empty, empty.parent)


def test_patch_path_is_the_archive_for_kirikiri_and_the_folder_for_bgi(tmp_path):
    assert patching.patch_path(tmp_path, "kirikiri", load_settings()) == tmp_path / "patch.xp3"
    assert patching.patch_path(tmp_path, "bgi", load_settings()) == tmp_path / "scripts"


def test_a_kirikiri_project_still_builds_installs_and_uninstalls_a_patch_xp3(project_ctx, db):
    build = project_ctx.dir / "build"
    build.mkdir()
    (build / "patch.xp3").write_bytes(b"XP3")
    result = patching.install(project_ctx, load_settings())
    assert (result.name, result.files) == ("patch.xp3", {})  # no loose files: Kirikiri's install is one archive
    game = Path(db.get_one(Project, project_ctx.slug).game_path)
    assert (game / "patch.xp3").read_bytes() == b"XP3"
    patching.uninstall(project_ctx, load_settings())
    assert names(game) == []


def test_a_bgi_project_records_and_clears_its_installed_files(project_ctx, db, patch_dir):
    project = db.get_one(Project, project_ctx.slug)
    project.engine = "bgi"
    db.commit()
    scripts = project_ctx.dir / "build" / "scripts"
    scripts.mkdir(parents=True)
    for script in patch_dir.iterdir():  # what a BGI build leaves: the exported scripts, not an archive
        (scripts / script.name).write_bytes(script.read_bytes())
    result = patching.install(project_ctx, load_settings())
    assert result.name == "2 files"
    with project_ctx.Session() as fresh:
        stored = fresh.get_one(Project, project_ctx.slug)
        assert stored.installed_files == {"scene_a": sha(SCENE_A), "scene_b": sha(SCENE_B)}
        assert (stored.installed_patch_name, stored.installed_patch_sha256) == ("2 files", result.sha256)
    game = Path(project.game_path)
    assert names(game) == ["scene_a", "scene_b"]
    patching.uninstall(project_ctx, load_settings())
    assert names(game) == []
    with project_ctx.Session() as fresh:
        stored = fresh.get_one(Project, project_ctx.slug)
        assert (stored.installed_files, stored.installed_patch_name) == ({}, None)


def test_a_bgi_build_leaves_a_folder_and_needs_no_packer(project_ctx, db, monkeypatch):
    db.get_one(Project, project_ctx.slug).engine = "bgi"
    db.commit()

    def export(self, workdir, config, messages, out_dir, names=None):
        out_dir.mkdir(parents=True)
        (out_dir / "scene_a.bgi").write_bytes(SCENE_A)
        return [out_dir / "scene_a.bgi"]

    monkeypatch.setattr(BgiAdapter, "export_scripts", export)
    patch = patching.build(project_ctx, load_settings())
    assert patch == project_ctx.dir / "build" / "scripts" and (patch / "scene_a.bgi").is_file()


def test_a_leftover_that_cannot_be_deleted_keeps_the_install_consistent(patch_dir, game, monkeypatch):
    # a locked leftover (the game running) must not fail an install whose new files are already in place, and must
    # stay tracked so uninstall and the next install try again
    first = install(patch_dir, game)
    (patch_dir / "scene_b.bgi").unlink()
    real_unlink = Path.unlink

    def unlink(self, *args, **kwargs):
        if self.name == "scene_b":
            raise PermissionError(13, "in use")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink)
    second = install(patch_dir, game, first.files)
    assert set(second.files) == {"scene_a", "scene_b"}  # the locked one stays tracked
    assert second.files["scene_b"] == first.files["scene_b"]
    assert (game / "scene_b").exists()


def test_a_recorded_name_the_guard_now_refuses_does_not_fail_the_install(patch_dir, game):
    # a database written before a guard existed could name something we would never write; skip it, do not fail
    first = install(patch_dir, game)
    ours = {**first.files, "CON": first.files["scene_b"]}
    second = install(patch_dir, game, ours)
    assert set(second.files) == {"scene_a", "scene_b"}
