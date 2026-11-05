"""AdvHD install and uninstall: each archive the build repacked is replaced, its original kept beside it.

A game folder is what a bug here leaves half patched, so the order is the whole point: every archive is checked before
any file changes, the backups are made before anything is copied, and a copy that fails puts back what this run
wrote. The build is Task 4's own `build_archives`, so each test installs what a real build wrote.

Every script here is invented text, never a line from a game.
"""

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.advhd import adapter as advhd
from app.engines.advhd import build
from app.engines.base import InstallConflict, InstallResult
from tests.engines.advhd.helpers import advhd_game, build_arc

SUFFIX = ".tsumugi-orig"
SCENE_A = {"01_00.ws2": b"scene one", "02_00.ws2": b"scene two"}
SCENE_B = {"01_00.ws2": b"other scene"}
NEW_A = b"scene one, in English"
NEW_B = b"other scene, in English"
NEW_B2 = b"other scene, translated again"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source(tmp_path: Path, archives: dict[str, dict[str, bytes]]) -> Path:
    """`workdir/source` as the extraction job leaves it: one copy per archive and the manifest naming each one."""
    folder = tmp_path / "work" / "source"
    folder.mkdir(parents=True)
    records = []
    for rel, entries in archives.items():
        raw = build_arc(entries)
        (folder / f"{Path(rel).stem}.arc").write_bytes(raw)
        records.append({"path": f"E:/game/{rel}", "folder": Path(rel).stem, "rel": rel, "sha256": sha(raw)})
    (folder / "archives.json").write_text(json.dumps({"archives": records}), encoding="utf-8")
    return folder.parent


def exported(tmp_path: Path, files: dict[str, bytes]) -> Path:
    """The export's folder: `build/scripts/<stem>/<name>.ws2` per translated script."""
    out = tmp_path / "build/scripts"
    for rel, data in files.items():
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_bytes(data)
    return out


def snapshot(game: Path) -> dict[str, bytes]:
    """Every file of the game folder, by its own path, so "byte-identical" is one comparison."""
    return {p.relative_to(game).as_posix(): p.read_bytes() for p in sorted(game.rglob("*")) if p.is_file()}


def install(game: Path, out: Path, previous: InstallResult | None = None) -> InstallResult:
    """One install carrying the record the previous one left, as `patching.install` does."""
    previous = previous or InstallResult("advhd", None, False, {})
    return advhd.AdvhdAdapter(load_settings()).install_patch(
        out, game, False, previous.name, previous.sha256, previous.files
    )


def uninstall(game: Path, installed: InstallResult) -> None:
    advhd.AdvhdAdapter(load_settings()).uninstall_patch(
        game, installed.name, installed.sha256, False, installed.files
    )


def test_install_replaces_each_archive_and_keeps_the_originals(tmp_path):
    archives = {"Rio.arc": SCENE_A, "Rio1.arc": SCENE_B}
    game = advhd_game(tmp_path, archives)
    originals = {rel: (game / rel).read_bytes() for rel in archives}
    work = source(tmp_path, archives)
    out = exported(tmp_path, {"Rio/01_00.ws2": NEW_A, "Rio1/01_00.ws2": NEW_B})
    build.build_archives(out, work)

    result = install(game, out)

    assert (game / "Rio.arc").read_bytes() == (out / "arc/Rio.arc").read_bytes()
    assert (game / "Rio1.arc").read_bytes() == (out / "arc/Rio1.arc").read_bytes()
    assert (game / f"Rio.arc{SUFFIX}").read_bytes() == originals["Rio.arc"]
    assert (game / f"Rio1.arc{SUFFIX}").read_bytes() == originals["Rio1.arc"]
    assert result.files == {
        "Rio.arc": sha((out / "arc/Rio.arc").read_bytes()),
        f"Rio.arc{SUFFIX}": sha(originals["Rio.arc"]),
        "Rio1.arc": sha((out / "arc/Rio1.arc").read_bytes()),
        f"Rio1.arc{SUFFIX}": sha(originals["Rio1.arc"]),
    }
    assert (result.name, result.dll_installed) == ("advhd", False)
    assert result.sha256 == sha(json.dumps(result.files, sort_keys=True).encode())


def test_uninstall_puts_every_archive_back_and_removes_the_backups(tmp_path):
    archives = {"Rio.arc": SCENE_A, "Rio1.arc": SCENE_B}
    game = advhd_game(tmp_path, archives)
    before = snapshot(game)
    work = source(tmp_path, archives)
    out = exported(tmp_path, {"Rio/01_00.ws2": NEW_A, "Rio1/01_00.ws2": NEW_B})
    build.build_archives(out, work)
    installed = install(game, out)
    assert snapshot(game) != before

    uninstall(game, installed)

    assert snapshot(game) == before  # the backups are gone and both archives are the game's own again


def test_a_second_archive_that_refuses_leaves_the_first_untouched(tmp_path):
    """A game update replaced the second archive: the install refuses before it copies anything."""
    archives = {"Rio.arc": SCENE_A, "Rio1.arc": SCENE_B}
    game = advhd_game(tmp_path, archives)
    original = (game / "Rio.arc").read_bytes()
    work = source(tmp_path, archives)
    out = exported(tmp_path, {"Rio/01_00.ws2": NEW_A, "Rio1/01_00.ws2": NEW_B})
    build.build_archives(out, work)
    (game / "Rio1.arc").write_bytes(build_arc({"01_00.ws2": b"an official update"}))

    with pytest.raises(InstallConflict, match="Rio1.arc"):
        install(game, out)

    assert (game / "Rio.arc").read_bytes() == original
    assert not (game / f"Rio.arc{SUFFIX}").exists()  # not even a backup: nothing was started


def test_a_copy_that_fails_mid_way_restores_what_was_replaced(tmp_path, monkeypatch):
    archives = {"Rio.arc": SCENE_A, "Rio1.arc": SCENE_B}
    game = advhd_game(tmp_path, archives)
    originals = {rel: (game / rel).read_bytes() for rel in archives}
    work = source(tmp_path, archives)
    out = exported(tmp_path, {"Rio/01_00.ws2": NEW_A, "Rio1/01_00.ws2": NEW_B})
    build.build_archives(out, work)
    real = advhd._copy_in_place

    def failing(src, target):
        if Path(src).name == "Rio1.arc" and Path(src).parent.name == "arc":  # the second archive's patch
            raise OSError("disk full")
        real(src, target)

    monkeypatch.setattr(advhd, "_copy_in_place", failing)

    with pytest.raises(InstallConflict, match=r"could not replace Rio1\.arc"):
        install(game, out)

    assert (game / "Rio.arc").read_bytes() == originals["Rio.arc"]
    assert (game / "Rio1.arc").read_bytes() == originals["Rio1.arc"]
    assert not (game / f"Rio.arc{SUFFIX}").exists()  # the backups this run made went with the rollback
    assert not (game / f"Rio1.arc{SUFFIX}").exists()


def test_an_orphan_that_refuses_stops_the_install_before_any_change(tmp_path):
    """A new build no longer touches Rio.arc, and that archive changed by hand since: the install refuses, and the
    patch it would otherwise have swapped stays where it was."""
    archives = {"Rio.arc": SCENE_A, "Rio1.arc": SCENE_B}
    game = advhd_game(tmp_path, archives)
    work = source(tmp_path, archives)
    out = exported(tmp_path, {"Rio/01_00.ws2": NEW_A, "Rio1/01_00.ws2": NEW_B})
    build.build_archives(out, work)
    installed = install(game, out)
    patched = (game / "Rio1.arc").read_bytes()
    backups = {rel: (game / f"{rel}{SUFFIX}").read_bytes() for rel in archives}
    shutil.rmtree(out / "Rio")
    (out / "Rio1/01_00.ws2").write_bytes(NEW_B2)
    build.build_archives(out, work)
    (game / "Rio.arc").write_bytes(b"an official update replaced it")

    with pytest.raises(InstallConflict, match="Rio.arc"):
        install(game, out, installed)

    assert (game / "Rio.arc").read_bytes() == b"an official update replaced it"
    assert (game / "Rio1.arc").read_bytes() == patched  # not the new build's archive
    assert {rel: (game / f"{rel}{SUFFIX}").read_bytes() for rel in archives} == backups


def test_reinstall_after_a_new_build_swaps_only_the_patches(tmp_path):
    archives = {"Rio1.arc": SCENE_B}
    game = advhd_game(tmp_path, archives)
    work = source(tmp_path, archives)
    out = exported(tmp_path, {"Rio1/01_00.ws2": NEW_B})
    build.build_archives(out, work)
    first = install(game, out)
    first_patch = (game / "Rio1.arc").read_bytes()
    backup = (game / f"Rio1.arc{SUFFIX}").read_bytes()
    (out / "Rio1/01_00.ws2").write_bytes(NEW_B2)
    build.build_archives(out, work)

    second = install(game, out, first)

    assert (game / "Rio1.arc").read_bytes() == (out / "arc/Rio1.arc").read_bytes() != first_patch
    assert (game / f"Rio1.arc{SUFFIX}").read_bytes() == backup  # the game's own archive, made once
    assert second.files == {"Rio1.arc": sha((out / "arc/Rio1.arc").read_bytes()),
                            f"Rio1.arc{SUFFIX}": sha(backup)}


def test_an_archive_the_new_build_no_longer_touches_is_restored(tmp_path):
    """The rebuild translated nothing in Rio.arc, so the game's own archive goes back and the record forgets it."""
    archives = {"Rio.arc": SCENE_A, "Rio1.arc": SCENE_B}
    game = advhd_game(tmp_path, archives)
    originals = {rel: (game / rel).read_bytes() for rel in archives}
    work = source(tmp_path, archives)
    out = exported(tmp_path, {"Rio/01_00.ws2": NEW_A, "Rio1/01_00.ws2": NEW_B})
    build.build_archives(out, work)
    first = install(game, out)
    shutil.rmtree(out / "Rio")  # the export wipes its folder, so a script nobody translated leaves no file
    (out / "Rio1/01_00.ws2").write_bytes(NEW_B2)
    build.build_archives(out, work)

    second = install(game, out, first)

    assert (game / "Rio.arc").read_bytes() == originals["Rio.arc"]
    assert not (game / f"Rio.arc{SUFFIX}").exists()
    assert "Rio.arc" not in second.files and f"Rio.arc{SUFFIX}" not in second.files
    assert (game / "Rio1.arc").read_bytes() == (out / "arc/Rio1.arc").read_bytes()


def test_an_orphan_that_cannot_be_restored_puts_the_new_patches_back(tmp_path, monkeypatch):
    """The new build drops Rio.arc, and putting its original back fails after the new patches are already in: the
    folder is what it was before this install, so the next install and uninstall can still account for it."""
    archives = {"Rio.arc": SCENE_A, "Rio1.arc": SCENE_B}
    game = advhd_game(tmp_path, archives)
    work = source(tmp_path, archives)
    out = exported(tmp_path, {"Rio/01_00.ws2": NEW_A, "Rio1/01_00.ws2": NEW_B})
    build.build_archives(out, work)
    installed = install(game, out)
    before = snapshot(game)  # the first patch in place, both originals beside it
    shutil.rmtree(out / "Rio")
    (out / "Rio1/01_00.ws2").write_bytes(NEW_B2)
    build.build_archives(out, work)
    real = advhd.finish_uninstall

    def failing(target, restore, original):
        if Path(target).name == "Rio.arc":  # the orphan
            raise OSError("the archive is locked")
        real(target, restore, original)

    monkeypatch.setattr(advhd, "finish_uninstall", failing)

    with pytest.raises(InstallConflict, match=r"could not restore Rio\.arc"):
        install(game, out, installed)

    assert snapshot(game) == before  # the new patch went back and no backup this run made is left


def test_a_stale_build_is_refused(tmp_path):
    archives = {"Rio1.arc": SCENE_B}
    game = advhd_game(tmp_path, archives)
    work = source(tmp_path, archives)
    out = exported(tmp_path, {"Rio1/01_00.ws2": NEW_B})
    build.build_archives(out, work)
    (out / "arc/Rio1.arc").write_bytes(b"edited after the build")

    with pytest.raises(ValueError, match="build the patch again"):
        install(game, out)

    assert not (game / f"Rio1.arc{SUFFIX}").exists()


def test_a_rel_outside_the_game_folder_is_refused(tmp_path):
    archives = {"Rio1.arc": SCENE_B}
    game = advhd_game(tmp_path, archives)
    before = snapshot(game)
    work = source(tmp_path, archives)
    out = exported(tmp_path, {"Rio1/01_00.ws2": NEW_B})
    build.build_archives(out, work)
    record = json.loads((out / build.BUILD_MANIFEST).read_text(encoding="utf-8"))
    record["archives"][0]["rel"] = "../x.arc"
    (out / build.BUILD_MANIFEST).write_text(json.dumps(record), encoding="utf-8")

    with pytest.raises(InstallConflict, match="not inside the game folder"):
        install(game, out)

    assert snapshot(game) == before


def test_uninstall_reports_every_archive_it_could_not_restore(tmp_path):
    archives = {"Rio.arc": SCENE_A, "Rio1.arc": SCENE_B}
    game = advhd_game(tmp_path, archives)
    work = source(tmp_path, archives)
    out = exported(tmp_path, {"Rio/01_00.ws2": NEW_A, "Rio1/01_00.ws2": NEW_B})
    build.build_archives(out, work)
    installed = install(game, out)
    (game / "Rio.arc").write_bytes(b"an official update")
    (game / "Rio1.arc").write_bytes(b"another official update")

    with pytest.raises(InstallConflict) as failed:
        uninstall(game, installed)

    assert "Rio.arc" in str(failed.value) and "Rio1.arc" in str(failed.value)
    assert (game / "Rio.arc").read_bytes() == b"an official update"
    assert (game / "Rio1.arc").read_bytes() == b"another official update"
    assert (game / f"Rio.arc{SUFFIX}").exists() and (game / f"Rio1.arc{SUFFIX}").exists()


def test_uninstall_says_to_close_the_game_when_an_archive_is_held_open(tmp_path, monkeypatch):
    """A Windows sharing violation is the commonest way a restore fails, and a raw `OSError` reaches the owner as a
    500 with no sentence. It is collected like any other refusal, naming the archive and saying what to do."""
    archives = {"Rio.arc": SCENE_A, "Rio1.arc": SCENE_B}
    game = advhd_game(tmp_path, archives)
    originals = {rel: (game / rel).read_bytes() for rel in archives}
    work = source(tmp_path, archives)
    out = exported(tmp_path, {"Rio/01_00.ws2": NEW_A, "Rio1/01_00.ws2": NEW_B})
    build.build_archives(out, work)
    installed = install(game, out)
    real = advhd.finish_uninstall

    def held_open(target, restore, original):
        if Path(target).name == "Rio.arc":
            raise PermissionError(13, "The process cannot access the file", str(target))
        real(target, restore, original)

    monkeypatch.setattr(advhd, "finish_uninstall", held_open)

    with pytest.raises(InstallConflict) as failed:
        uninstall(game, installed)

    assert "Rio.arc" in str(failed.value) and "close the game" in str(failed.value)
    assert (game / "Rio1.arc").read_bytes() == originals["Rio1.arc"]  # the others were still put back


def test_install_says_to_close_the_game_when_a_copy_is_refused(tmp_path, monkeypatch):
    """A sharing violation on the patch copy: the rollback runs as it always does, then the owner gets a sentence
    rather than a 500."""
    archives = {"Rio.arc": SCENE_A, "Rio1.arc": SCENE_B}
    game = advhd_game(tmp_path, archives)
    before = snapshot(game)
    work = source(tmp_path, archives)
    out = exported(tmp_path, {"Rio/01_00.ws2": NEW_A, "Rio1/01_00.ws2": NEW_B})
    build.build_archives(out, work)
    real = advhd._copy_in_place

    def refuses_the_second(patch, target):
        if Path(target).name == "Rio1.arc":
            raise PermissionError(13, "The process cannot access the file", str(target))
        real(patch, target)

    monkeypatch.setattr(advhd, "_copy_in_place", refuses_the_second)

    with pytest.raises(InstallConflict) as failed:
        install(game, out)

    assert "Rio1.arc" in str(failed.value) and "close the game" in str(failed.value)
    assert snapshot(game) == before  # rolled back: no patch, no backup left behind


def test_a_rollback_that_fails_keeps_the_backup_it_could_not_restore(tmp_path, monkeypatch):
    """The second archive's copy fails and the first cannot be put back either (a lock arriving between the copies).
    The first archive's backup is then the only copy of the game's own archive left, so it must survive: deleting it
    would leave the folder holding our English with nothing to restore and no record to say so."""
    archives = {"Rio.arc": SCENE_A, "Rio1.arc": SCENE_B}
    game = advhd_game(tmp_path, archives)
    work = source(tmp_path, archives)
    out = exported(tmp_path, {"Rio/01_00.ws2": NEW_A, "Rio1/01_00.ws2": NEW_B})
    build.build_archives(out, work)
    real = advhd._copy_in_place

    def fails_the_second_and_the_restore(patch, target):
        name = Path(target).name
        if name == "Rio1.arc" and Path(patch).parent.name == "arc":  # the second archive's patch
            raise OSError("disk full")
        if name == "Rio.arc" and Path(patch).name == f"Rio.arc{SUFFIX}":  # putting the first back
            raise OSError("the archive is locked")
        real(patch, target)

    monkeypatch.setattr(advhd, "_copy_in_place", fails_the_second_and_the_restore)

    with pytest.raises(InstallConflict, match=r"could not replace Rio1\.arc"):
        install(game, out)

    backup = game / f"Rio.arc{SUFFIX}"
    assert backup.is_file(), "the backup was the only copy of the game's archive left"
    assert backup.read_bytes() == build_arc(SCENE_A)


def test_uninstall_with_nothing_recorded_does_nothing(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": SCENE_B})
    before = snapshot(game)

    uninstall(game, InstallResult("advhd", None, False, {}))
    uninstall(game, InstallResult("advhd", "0" * 64, False, {}))

    assert snapshot(game) == before
