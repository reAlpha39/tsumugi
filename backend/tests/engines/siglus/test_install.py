"""`SiglusAdapter.install_patch` / `uninstall_patch`: the game's `Scene.pck` is replaced, its own copy kept beside it
as `Scene.pck.tsumugi-orig`.

The original is the one thing that cannot be got back, so every path here is written to keep it: the backup is made
once and never overwritten, install refuses a `Scene.pck` it cannot account for, and uninstall restores only while the
file in place is still ours. A build that failed can leave `siglus-build.json` with no archive beside it (or an older
archive beside a newer record), so install never trusts the record alone.
"""

import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.base import InstallConflict
from app.engines.siglus.adapter import SiglusAdapter
from tests.engines.siglus.helpers import siglus_game

ORIG = b"the game's own Scene.pck, 5.7 MB of it"
PATCH = b"our first translated Scene.pck"
PATCH2 = b"our second translated Scene.pck"
SUB = "StartData/GameData"  # the folder both layouts below set; `layout` rewrites these per test
REL = BACKUP = EXE = GX = GX_BACKUP = ""
GX_ORIG = b"the game's own Gameexe.dat"
GX_PATCH = b"our Gameexe.dat with a font"
FONT = (GX_PATCH, GX_ORIG)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def at(sub: str, name: str) -> str:
    return f"{sub}/{name}" if sub else name


@pytest.fixture(autouse=True, params=["StartData/GameData", ""], ids=["subfolder", "game-root"])
def layout(request, monkeypatch):
    """Every test runs with `Scene.pck`, `SiglusEngine.exe` and `Gameexe.dat` under a subfolder and at the game root
    (where Sana-chan and anemoi keep them: the folder then relates to the game folder as `.`, not as `""`)."""
    sub = request.param
    for name, value in {"SUB": sub, "REL": at(sub, "Scene.pck"), "BACKUP": at(sub, "Scene.pck.tsumugi-orig"),
                        "EXE": at(sub, "SiglusEngine.exe"), "GX": at(sub, "Gameexe.dat"),
                        "GX_BACKUP": at(sub, "Gameexe.dat.tsumugi-orig")}.items():
        monkeypatch.setitem(globals(), name, value)


@pytest.fixture
def adapter():
    return SiglusAdapter(load_settings())


def game_with(tmp_path, data: bytes = ORIG) -> Path:
    """A game folder of the shape both test games have, its `Scene.pck` holding `data`."""
    game = siglus_game(tmp_path / "game", sub=SUB)
    (game / REL).write_bytes(data)
    return game


def built(tmp_path, patch_bytes: bytes, original_bytes: bytes, gameexe: tuple[bytes, bytes] | None = None) -> Path:
    """What a real build leaves: `build/Scene.pck` and the record of the archive it read, beside it. With `gameexe`
    (our bytes, the game's) a font was set: `build/Gameexe.dat` and its two hashes are there too."""
    build = tmp_path / "build"
    build.mkdir(parents=True, exist_ok=True)
    (build / "Scene.pck").write_bytes(patch_bytes)
    manifest = {"original_sha256": sha(original_bytes), "patch_sha256": sha(patch_bytes), "const_profile": 2}
    (build / "Gameexe.dat").unlink(missing_ok=True)
    if gameexe is not None:
        (build / "Gameexe.dat").write_bytes(gameexe[0])
        manifest |= {"font": "Arial", "gameexe_sha256": sha(gameexe[0]), "gameexe_original_sha256": sha(gameexe[1])}
    (build / "siglus-build.json").write_text(json.dumps(manifest), encoding="utf-8")
    return build / "Scene.pck"


def record(patch: Path, **keys) -> Path:
    """Rewrite the record beside a built patch, keeping the two hashes unless `keys` replaces them."""
    path = patch.with_name("siglus-build.json")
    data = json.loads(path.read_text(encoding="utf-8")) | keys
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def install(adapter, patch: Path, game: Path, files: dict[str, str] | None = None, digest: str | None = None):
    return adapter.install_patch(patch, game, False, REL, digest, files or {})


def folder(game: Path) -> dict[str, bytes]:
    """Every file under the game folder, as `{relative path: bytes}`."""
    return {p.relative_to(game).as_posix(): p.read_bytes() for p in game.rglob("*") if p.is_file()}


def lowered(game: Path) -> dict[str, bytes]:
    """`folder`, with the names lowercased: a restore through a lowercase record renames the file on Windows."""
    return {rel.lower(): data for rel, data in folder(game).items()}


def test_first_install(adapter, tmp_path):
    game = game_with(tmp_path)
    result = install(adapter, built(tmp_path, PATCH, ORIG), game)
    assert (game / REL).read_bytes() == PATCH
    assert (game / BACKUP).read_bytes() == ORIG
    assert (result.name, result.sha256, result.dll_installed) == (REL, sha(PATCH), False)
    assert result.files == {REL: sha(PATCH), BACKUP: sha(ORIG)}
    # nothing else: no `.part` left over, and the exe is the one the game shipped
    assert folder(game) == {EXE: b"MZ", REL: PATCH, BACKUP: ORIG}


def test_reinstall_swaps_only_the_patch(adapter, tmp_path):
    game = game_with(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG), game)
    written = (game / BACKUP).stat().st_mtime_ns
    second = install(adapter, built(tmp_path, PATCH2, ORIG), game, first.files, first.sha256)
    assert (game / REL).read_bytes() == PATCH2
    assert (game / BACKUP).read_bytes() == ORIG and (game / BACKUP).stat().st_mtime_ns == written
    assert second.files == {REL: sha(PATCH2), BACKUP: sha(ORIG)}


def test_an_unknown_scene_pck_is_refused(adapter, tmp_path):
    game = game_with(tmp_path, b"an official update replaced it")
    before = folder(game)
    with pytest.raises(InstallConflict) as e:
        install(adapter, built(tmp_path, PATCH, ORIG), game)
    assert e.value.message == ("the Scene.pck in the game folder is neither the one this patch was built from nor "
                              "our last patch; the game may have been updated: extract and build again")
    assert folder(game) == before  # and no backup was made of a file we cannot vouch for


def test_a_leftover_backup_with_other_bytes_is_refused(adapter, tmp_path):
    game = game_with(tmp_path)
    (game / BACKUP).write_bytes(b"somebody else's backup")
    before = folder(game)
    with pytest.raises(InstallConflict):
        install(adapter, built(tmp_path, PATCH, ORIG), game)
    assert folder(game) == before  # never overwritten


def test_a_leftover_matching_backup_is_not_rewritten(adapter, tmp_path):
    game = game_with(tmp_path)
    (game / BACKUP).write_bytes(ORIG)  # an install that failed before its swap, or a restore by hand
    written = (game / BACKUP).stat().st_mtime_ns
    result = install(adapter, built(tmp_path, PATCH, ORIG), game)
    assert (game / BACKUP).stat().st_mtime_ns == written
    assert (game / REL).read_bytes() == PATCH
    assert result.files == {REL: sha(PATCH), BACKUP: sha(ORIG)}


@pytest.mark.parametrize("damage", ["missing", "changed"])
def test_a_reinstall_with_the_backup_missing_or_changed_is_refused(adapter, tmp_path, damage):
    game = game_with(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG), game)
    if damage == "missing":
        (game / BACKUP).unlink()
    else:
        (game / BACKUP).write_bytes(b"not the game's original")
    before = folder(game)
    with pytest.raises(InstallConflict):
        install(adapter, built(tmp_path, PATCH2, ORIG), game, first.files, first.sha256)
    assert folder(game) == before  # the working install stays whole


def test_a_reinstall_whose_manifest_original_differs_is_refused(adapter, tmp_path):
    game = game_with(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG), game)
    before = folder(game)
    with pytest.raises(InstallConflict):
        # the patch was built from a different game: its record and the backup we hold disagree
        install(adapter, built(tmp_path, PATCH2, b"another copy of the game"), game, first.files, first.sha256)
    assert folder(game) == before


def test_missing_manifest_is_a_value_error(adapter, tmp_path):
    game = game_with(tmp_path)
    patch = built(tmp_path, PATCH, ORIG)
    path = record(patch)
    path.unlink()
    with pytest.raises(ValueError, match="build the patch again"):
        install(adapter, patch, game)
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="build the patch again"):
        install(adapter, patch, game)
    path.write_text(json.dumps({"const_profile": 2}), encoding="utf-8")  # no original to compare against
    with pytest.raises(ValueError, match="build the patch again"):
        install(adapter, patch, game)
    assert folder(game) == {EXE: b"MZ", REL: ORIG}  # nothing was touched


@pytest.mark.parametrize("original", ["", 12], ids=["empty", "not-a-string"])
def test_a_manifest_whose_original_is_not_a_hash_is_a_value_error(adapter, tmp_path, original):
    game = game_with(tmp_path)
    patch = built(tmp_path, PATCH, ORIG)
    record(patch, original_sha256=original)
    with pytest.raises(ValueError, match="build the patch again"):
        install(adapter, patch, game)
    assert folder(game) == {EXE: b"MZ", REL: ORIG}


def test_a_truncated_archive_beside_a_valid_manifest_is_refused(adapter, tmp_path):
    """A repack that was killed leaves part of a `Scene.pck`; the record still names the game's own archive."""
    game = game_with(tmp_path)
    patch = built(tmp_path, PATCH, ORIG)
    patch.write_bytes(b"PK\x03\x04 truncated")
    with pytest.raises(ValueError, match="build the patch again"):
        install(adapter, patch, game)
    assert folder(game) == {EXE: b"MZ", REL: ORIG}  # the game still runs


def test_a_manifest_with_no_patch_hash_is_refused(adapter, tmp_path):
    # an older build recorded only the original, so nothing vouches for the archive: the safe direction is to refuse
    game = game_with(tmp_path)
    patch = built(tmp_path, PATCH, ORIG)
    path = record(patch)
    path.write_text(json.dumps({"original_sha256": sha(ORIG), "const_profile": 2}), encoding="utf-8")
    with pytest.raises(ValueError, match="build the patch again"):
        install(adapter, patch, game)
    assert folder(game) == {EXE: b"MZ", REL: ORIG}


def test_a_manifest_with_no_archive_is_a_value_error(adapter, tmp_path):
    # a build that failed while repacking leaves the record behind with no archive to install
    game = game_with(tmp_path)
    patch = built(tmp_path, PATCH, ORIG)
    patch.unlink()
    with pytest.raises(ValueError, match="build the patch again"):
        install(adapter, patch, game)
    assert folder(game) == {EXE: b"MZ", REL: ORIG}


def test_a_game_folder_with_no_scene_pck_is_a_value_error(adapter, tmp_path):
    game = game_with(tmp_path)
    patch = built(tmp_path, PATCH, ORIG)
    (game / REL).unlink()
    with pytest.raises(ValueError, match="Scene.pck"):
        install(adapter, patch, game)


def test_a_failed_swap_leaves_the_game_untouched(adapter, tmp_path, monkeypatch):
    game = game_with(tmp_path)
    real = os.replace

    def replace(src, dst):
        if Path(dst).name == "Scene.pck":  # the swap itself; the backup's own rename is not it
            raise OSError("no space left on device")
        real(src, dst)

    monkeypatch.setattr("app.engines.yuris.adapter.os.replace", replace)
    with pytest.raises(OSError):
        install(adapter, built(tmp_path, PATCH, ORIG), game)
    assert (game / REL).read_bytes() == ORIG  # the game still runs
    assert not [rel for rel in folder(game) if rel.endswith(".part")]
    # the backup a failed install did make is the original's own copy, so nothing was lost
    assert (game / BACKUP).read_bytes() == ORIG


def test_uninstall_restores_and_removes_the_backup(adapter, tmp_path):
    game = game_with(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG), game)
    adapter.uninstall_patch(game, first.name, first.sha256, first.dll_installed, first.files)
    assert folder(game) == {EXE: b"MZ", REL: ORIG}


def test_uninstall_after_a_hand_replacement_refuses(adapter, tmp_path):
    game = game_with(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG), game)
    (game / REL).write_bytes(b"the owner's own Scene.pck")
    before = folder(game)
    with pytest.raises(InstallConflict) as e:
        adapter.uninstall_patch(game, first.name, first.sha256, False, first.files)
    assert e.value.message == "the Scene.pck in the game folder is not the patch we installed; nothing was changed"
    assert folder(game) == before  # the backup is still there to be restored by hand


@pytest.mark.parametrize("damage", ["missing", "changed"])
def test_uninstall_with_the_backup_missing_or_changed_refuses(adapter, tmp_path, damage):
    game = game_with(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG), game)
    if damage == "missing":
        (game / BACKUP).unlink()
    else:
        (game / BACKUP).write_bytes(b"not the game's original")
    before = folder(game)
    with pytest.raises(InstallConflict):
        adapter.uninstall_patch(game, first.name, first.sha256, False, first.files)
    assert folder(game) == before  # our patch stays: deleting it would leave the game with no archive at all


def test_a_corrupt_backup_copy_is_refused_and_leaves_the_folder_as_it_was(adapter, tmp_path, monkeypatch):
    """A full disk or a scanner can write wrong bytes; a backup left behind would refuse every later install."""
    game = game_with(tmp_path)
    patch = built(tmp_path, PATCH, ORIG)
    real = shutil.copyfile

    def copyfile(src, dst, **kwargs):
        real(src, dst, **kwargs)
        if Path(dst).name == "Scene.pck.tsumugi-orig.part":  # the backup's own staging file, not the patch's
            Path(dst).write_bytes(b"not what was asked for")

    monkeypatch.setattr("app.engines.yuris.adapter.shutil.copyfile", copyfile)
    with pytest.raises(InstallConflict) as e:
        install(adapter, patch, game)
    assert e.value.message == "could not back up Scene.pck as Scene.pck.tsumugi-orig; nothing was changed"
    assert folder(game) == {EXE: b"MZ", REL: ORIG}  # no bad backup to wedge the next install


def test_uninstall_restores_the_original_through_a_differently_spelled_record(adapter, tmp_path):
    """The recorded name may differ in case or separator; the original is looked up by the path found, as install keys
    it, or a hand-restored original would leave the backup orphaned when `patching` clears the record."""
    game = game_with(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG), game)
    for name in (REL.lower(), REL.replace("/", "\\")):
        adapter.uninstall_patch(game, name, first.sha256, False, first.files)
        assert lowered(game) == {EXE.lower(): b"MZ", REL.lower(): ORIG}
        first = install(adapter, built(tmp_path, PATCH, ORIG), game)  # back to our patch for the next spelling


def test_uninstall_after_a_hand_restore_deletes_the_backup_through_a_differently_spelled_record(adapter, tmp_path):
    game = game_with(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG), game)
    (game / REL).write_bytes(ORIG)  # the owner restored the backup by hand
    adapter.uninstall_patch(game, REL.upper(), first.sha256, False, first.files)
    assert lowered(game) == {EXE.lower(): b"MZ", REL.lower(): ORIG}  # the backup is gone, so the record orphans nothing


def test_uninstall_when_the_original_was_put_back_deletes_the_backup(adapter, tmp_path):
    game = game_with(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG), game)
    (game / REL).write_bytes(ORIG)  # the owner restored the backup by hand
    adapter.uninstall_patch(game, first.name, first.sha256, False, first.files)
    assert folder(game) == {EXE: b"MZ", REL: ORIG}


def test_uninstall_after_a_hand_restore_with_a_corrupt_backup_leaves_it(adapter, tmp_path):
    game = game_with(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG), game)
    (game / REL).write_bytes(ORIG)  # restored by hand
    (game / BACKUP).write_bytes(b"not the game's original")
    before = folder(game)
    adapter.uninstall_patch(game, first.name, first.sha256, False, first.files)
    assert folder(game) == before  # not ours to delete: a backup we cannot vouch for is left for the owner


def test_nothing_recorded_is_a_noop(adapter, tmp_path):
    game = game_with(tmp_path)
    before = folder(game)
    adapter.uninstall_patch(game, None, None, False)
    adapter.uninstall_patch(game, REL, None, False)
    adapter.uninstall_patch(game, None, sha(PATCH), False)
    assert folder(game) == before


def test_a_recorded_name_outside_the_game_folder_is_ignored(adapter, tmp_path):
    # the recorded name comes out of the database, which a hand edit or an older bug could have filled
    game = game_with(tmp_path)
    install(adapter, built(tmp_path, PATCH, ORIG), game)
    elsewhere = tmp_path / "elsewhere" / "Scene.pck"
    elsewhere.parent.mkdir()
    elsewhere.write_bytes(PATCH)  # the same bytes as our patch, so only the guard can stop it
    for name in ("../elsewhere/Scene.pck", str(elsewhere), "StartData/../../elsewhere/Scene.pck"):
        adapter.uninstall_patch(game, name, sha(PATCH), False, {name: sha(PATCH)})
        assert elsewhere.read_bytes() == PATCH
    assert (game / REL).read_bytes() == PATCH  # and our own install was not touched either


def test_a_scene_pck_that_is_a_link_out_of_the_game_folder_is_ignored(adapter, tmp_path):
    """The name is inside the game folder but the file it resolves to is not, so the key install wrote cannot be
    derived: nothing recorded is the only safe reading, and the link and the file it points at are both left alone."""
    game = game_with(tmp_path)
    outside = tmp_path / "outside.pck"
    outside.write_bytes(PATCH)  # the same bytes as our patch, so only the guard can stop it
    (game / REL).unlink()
    try:
        (game / REL).symlink_to(outside, target_is_directory=False)
    except OSError:
        pytest.skip("this host cannot link a file: Windows needs Developer Mode or an elevated shell")
    before = folder(game)
    adapter.uninstall_patch(game, REL, sha(PATCH), False, {BACKUP: sha(ORIG)})
    assert (game / REL).is_symlink()  # neither the link nor what it points at was restored over
    assert outside.read_bytes() == PATCH
    assert folder(game) == before


def test_a_recorded_name_that_is_not_scene_pck_is_ignored(adapter, tmp_path):
    game = game_with(tmp_path)
    install(adapter, built(tmp_path, PATCH, ORIG), game)
    for name in (at(SUB, "Scene.pck.bak"), at(SUB, "Gameexe.dat"), at(SUB, "otherscene.pck")):
        (game / name).write_bytes(PATCH)  # the same bytes, so only the name keeps it safe
        adapter.uninstall_patch(game, name, sha(PATCH), False, {name: sha(PATCH)})
        assert (game / name).read_bytes() == PATCH
    assert (game / REL).read_bytes() == PATCH and (game / BACKUP).read_bytes() == ORIG


def game_with_gameexe(tmp_path) -> Path:
    game = game_with(tmp_path)
    (game / GX).write_bytes(GX_ORIG)
    return game


def test_install_with_a_font_replaces_both_and_backs_up_both(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    result = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    assert folder(game) == {EXE: b"MZ", REL: PATCH, BACKUP: ORIG, GX: GX_PATCH, GX_BACKUP: GX_ORIG}
    assert (result.name, result.sha256) == (REL, sha(PATCH))
    assert result.files == {REL: sha(PATCH), BACKUP: sha(ORIG), GX: sha(GX_PATCH), GX_BACKUP: sha(GX_ORIG)}


def test_a_build_with_no_font_leaves_a_gameexe_nobody_installed_alone(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    result = install(adapter, built(tmp_path, PATCH, ORIG), game)
    assert folder(game) == {EXE: b"MZ", REL: PATCH, BACKUP: ORIG, GX: GX_ORIG}
    assert result.files == {REL: sha(PATCH), BACKUP: sha(ORIG)}


def test_a_foreign_gameexe_refuses_and_changes_neither_file(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    (game / GX).write_bytes(b"replaced by hand")
    before = folder(game)
    with pytest.raises(InstallConflict) as e:
        install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    assert "Gameexe.dat" in e.value.message
    assert folder(game) == before  # Scene.pck is still the game's and no backup was made


def test_a_leftover_gameexe_backup_with_other_bytes_refuses_and_changes_nothing(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    (game / GX_BACKUP).write_bytes(b"somebody else's backup")
    before = folder(game)
    with pytest.raises(InstallConflict):
        install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    assert folder(game) == before


def test_a_font_build_with_no_gameexe_in_the_game_refuses_and_changes_nothing(adapter, tmp_path):
    game = game_with(tmp_path)
    before = folder(game)
    with pytest.raises(InstallConflict) as e:
        install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    assert "Gameexe.dat" in e.value.message
    assert folder(game) == before


def test_a_failed_scene_check_leaves_the_gameexe_alone(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    (game / REL).write_bytes(b"an official update replaced it")
    before = folder(game)
    with pytest.raises(InstallConflict):
        install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    assert folder(game) == before


def test_a_reinstall_with_a_font_swaps_both_and_keeps_both_backups(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    second = install(adapter, built(tmp_path, PATCH2, ORIG, (b"gameexe two", GX_ORIG)), game, first.files, first.sha256)
    assert folder(game) == {EXE: b"MZ", REL: PATCH2, BACKUP: ORIG, GX: b"gameexe two", GX_BACKUP: GX_ORIG}
    assert second.files == {REL: sha(PATCH2), BACKUP: sha(ORIG), GX: sha(b"gameexe two"), GX_BACKUP: sha(GX_ORIG)}


def test_a_reinstall_whose_gameexe_was_edited_by_hand_refuses(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    (game / GX).write_bytes(b"edited by hand")
    before = folder(game)
    with pytest.raises(InstallConflict):
        install(adapter, built(tmp_path, PATCH2, ORIG, FONT), game, first.files, first.sha256)
    assert folder(game) == before


def test_a_build_without_the_font_puts_the_original_gameexe_back(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    second = install(adapter, built(tmp_path, PATCH2, ORIG), game, first.files, first.sha256)
    assert folder(game) == {EXE: b"MZ", REL: PATCH2, BACKUP: ORIG, GX: GX_ORIG}
    assert second.files == {REL: sha(PATCH2), BACKUP: sha(ORIG)}


def test_a_build_without_the_font_refuses_over_a_gameexe_edited_by_hand(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    (game / GX).write_bytes(b"edited by hand")
    before = folder(game)
    with pytest.raises(InstallConflict):
        install(adapter, built(tmp_path, PATCH2, ORIG), game, first.files, first.sha256)
    assert folder(game) == before


def test_a_gameexe_whose_hash_is_not_the_manifests_refuses(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    patch = built(tmp_path, PATCH, ORIG, FONT)
    (patch.parent / "Gameexe.dat").write_bytes(b"changed after the build")
    before = folder(game)
    with pytest.raises(ValueError, match="does not match the patch"):
        install(adapter, patch, game)
    assert folder(game) == before


def test_a_manifest_naming_a_gameexe_with_none_beside_it_refuses(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    patch = built(tmp_path, PATCH, ORIG, FONT)
    (patch.parent / "Gameexe.dat").unlink()
    before = folder(game)
    with pytest.raises(ValueError, match="build the patch again"):
        install(adapter, patch, game)
    assert folder(game) == before


def test_a_failed_gameexe_swap_puts_the_scene_pck_back(adapter, tmp_path, monkeypatch):
    game = game_with_gameexe(tmp_path)
    real = os.replace

    def replace(src, dst):
        if Path(dst).name == "Gameexe.dat":
            raise OSError("no space left on device")
        real(src, dst)

    monkeypatch.setattr("app.engines.yuris.adapter.os.replace", replace)
    monkeypatch.setattr("app.engines.siglus.adapter.os.replace", replace)
    with pytest.raises(OSError):
        install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    assert (game / REL).read_bytes() == ORIG and (game / GX).read_bytes() == GX_ORIG
    assert not [rel for rel in folder(game) if rel.endswith(".part")]


def test_uninstall_restores_both(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    adapter.uninstall_patch(game, first.name, first.sha256, False, first.files)
    assert folder(game) == {EXE: b"MZ", REL: ORIG, GX: GX_ORIG}


def test_uninstall_refuses_when_gameexe_is_foreign_and_changes_nothing(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    (game / GX).write_bytes(b"edited by hand")
    before = folder(game)
    with pytest.raises(InstallConflict) as e:
        adapter.uninstall_patch(game, first.name, first.sha256, False, first.files)
    assert "Gameexe.dat" in e.value.message
    assert folder(game) == before  # Scene.pck stays ours


def test_uninstall_refuses_when_the_gameexe_backup_is_changed_and_changes_nothing(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    (game / GX_BACKUP).write_bytes(b"not the original")
    before = folder(game)
    with pytest.raises(InstallConflict):
        adapter.uninstall_patch(game, first.name, first.sha256, False, first.files)
    assert folder(game) == before


def test_uninstall_refuses_when_scene_pck_is_foreign_and_leaves_gameexe_ours(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    (game / REL).write_bytes(b"edited by hand")
    before = folder(game)
    with pytest.raises(InstallConflict):
        adapter.uninstall_patch(game, first.name, first.sha256, False, first.files)
    assert folder(game) == before


def test_uninstall_after_both_were_restored_by_hand_deletes_both_backups(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    (game / REL).write_bytes(ORIG)
    (game / GX).write_bytes(GX_ORIG)
    adapter.uninstall_patch(game, first.name, first.sha256, False, first.files)
    assert folder(game) == {EXE: b"MZ", REL: ORIG, GX: GX_ORIG}


def test_uninstall_restores_a_gameexe_whose_name_the_game_spells_in_another_case(adapter, tmp_path):
    game = game_with(tmp_path)
    (game / SUB / "GAMEEXE.DAT").write_bytes(GX_ORIG)
    first = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    assert (game / SUB / "GAMEEXE.DAT").read_bytes() == GX_PATCH
    adapter.uninstall_patch(game, first.name, first.sha256, False, first.files)
    assert folder(game) == {EXE: b"MZ", REL: ORIG, at(SUB, "GAMEEXE.DAT"): GX_ORIG}


def test_uninstall_restores_a_vanished_gameexe_from_its_backup(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    (game / GX).unlink()
    adapter.uninstall_patch(game, first.name, first.sha256, False, first.files)
    assert folder(game) == {EXE: b"MZ", REL: ORIG, GX: GX_ORIG}


def test_a_build_without_the_font_restores_a_vanished_gameexe(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    (game / GX).unlink()
    second = install(adapter, built(tmp_path, PATCH2, ORIG), game, first.files, first.sha256)
    assert folder(game) == {EXE: b"MZ", REL: PATCH2, BACKUP: ORIG, GX: GX_ORIG}
    assert second.files == {REL: sha(PATCH2), BACKUP: sha(ORIG)}


def test_a_build_with_the_font_over_a_vanished_gameexe_refuses(adapter, tmp_path):
    game = game_with_gameexe(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    (game / GX).unlink()
    before = folder(game)
    with pytest.raises(InstallConflict) as e:
        install(adapter, built(tmp_path, PATCH2, ORIG, FONT), game, first.files, first.sha256)
    assert "Gameexe.dat" in e.value.message
    assert folder(game) == before


@pytest.mark.parametrize("damage", ["gone", "changed"])
def test_uninstall_of_a_vanished_gameexe_with_no_good_backup_refuses_and_leaves_scene_pck_ours(
        adapter, tmp_path, damage):
    game = game_with_gameexe(tmp_path)
    first = install(adapter, built(tmp_path, PATCH, ORIG, FONT), game)
    (game / GX).unlink()
    if damage == "gone":
        (game / GX_BACKUP).unlink()
    else:
        (game / GX_BACKUP).write_bytes(b"not the original")
    before = folder(game)
    with pytest.raises(InstallConflict) as e:
        adapter.uninstall_patch(game, first.name, first.sha256, False, first.files)
    assert "Gameexe.dat" in e.value.message
    assert folder(game) == before  # Scene.pck stays ours
