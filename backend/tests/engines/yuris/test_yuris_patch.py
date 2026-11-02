"""Install and uninstall: the patch becomes a new `updateN.ypf`, and only a file of ours is ever removed.

The engine loads `pac/*.ypf` with `update1.ypf` winning over `update9.ypf`, so the game's own `pac/data.ypf` is
never touched: the patch takes the lowest free slot instead, and a second install reuses the slot the first took
rather than leaving the first behind as an orphan.
"""

import hashlib
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.base import InstallConflict
from app.engines.yuris.adapter import YurisAdapter


def adapter():
    return YurisAdapter(load_settings())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def game(tmp_path, pac=True):
    """A Yu-ris game folder, with the `pac/` folder a real one keeps its archives in."""
    g = tmp_path / "game"
    if pac:
        (g / "pac").mkdir(parents=True)
        (g / "pac/data.ypf").write_bytes(b"the game's own archive")
    else:
        g.mkdir(parents=True)
    (g / "game.exe").write_bytes(b"MZ")
    return g


def patch_file(tmp_path, data=b"ours"):
    p = tmp_path / "build" / "patch.ypf"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def slots(game_path):
    return sorted(p.relative_to(game_path).as_posix() for p in game_path.rglob("update*.ypf"))


def test_a_first_install_takes_update1(tmp_path):
    g = game(tmp_path)
    r = adapter().install_patch(patch_file(tmp_path), g, False, None, None)
    assert r.name == "pac/update1.ypf" and r.dll_installed is False
    assert (g / "pac/update1.ypf").read_bytes() == b"ours" and r.sha256 == sha(g / "pac/update1.ypf")


def test_a_game_without_a_pac_folder_gets_the_slot_at_its_root(tmp_path):
    g = game(tmp_path, pac=False)
    r = adapter().install_patch(patch_file(tmp_path), g, False, None, None)
    assert r.name == "update1.ypf" and (g / "update1.ypf").read_bytes() == b"ours"


def test_a_second_install_reuses_its_own_slot(tmp_path):
    g, a, p = game(tmp_path), adapter(), patch_file(tmp_path)
    r1 = a.install_patch(p, g, False, None, None)
    p.write_bytes(b"ours v2")
    r2 = a.install_patch(p, g, False, r1.name, r1.sha256)
    assert r2.name == r1.name == "pac/update1.ypf"
    assert slots(g) == ["pac/update1.ypf"]  # no orphan left in update2.ypf
    assert (g / "pac/update1.ypf").read_bytes() == b"ours v2" and r2.sha256 == sha(g / "pac/update1.ypf")


def test_install_refuses_when_every_slot_is_someone_elses(tmp_path):
    g = game(tmp_path)
    for i in range(1, 9):  # eight beside the game's own archives
        (g / "pac" / f"update{i}.ypf").write_bytes(f"theirs {i}".encode())
    (g / "update9.ypf").write_bytes(b"theirs 9")  # and one in the root: a slot counts wherever it sits
    with pytest.raises(InstallConflict) as e:
        adapter().install_patch(patch_file(tmp_path), g, False, None, None)
    assert "update1.ypf" in e.value.message and "update9.ypf" in e.value.message
    assert (g / "update9.ypf").read_bytes() == b"theirs 9" and len(slots(g)) == 9


def test_install_does_not_overwrite_a_foreign_update1(tmp_path):
    g = game(tmp_path)
    (g / "update1.ypf").write_bytes(b"someone else")
    r = adapter().install_patch(patch_file(tmp_path), g, False, None, None)
    assert r.name == "pac/update2.ypf"
    assert (g / "update1.ypf").read_bytes() == b"someone else"


def test_uninstall_removes_our_file(tmp_path):
    g, a = game(tmp_path), adapter()
    r = a.install_patch(patch_file(tmp_path), g, False, None, None)
    a.uninstall_patch(g, r.name, r.sha256, False)
    assert slots(g) == [] and (g / "pac/data.ypf").is_file()


def test_uninstall_leaves_a_foreign_file_alone(tmp_path):
    g, a = game(tmp_path), adapter()
    r = a.install_patch(patch_file(tmp_path), g, False, None, None)
    (g / "pac/update1.ypf").write_bytes(b"replaced by the user")
    a.uninstall_patch(g, r.name, r.sha256, False)
    assert (g / "pac/update1.ypf").read_bytes() == b"replaced by the user"


def test_uninstall_with_nothing_installed_is_a_no_op(tmp_path):
    g, a = game(tmp_path), adapter()
    a.uninstall_patch(g, None, None, False)
    a.uninstall_patch(g, "pac/update1.ypf", None, False)  # a name without a hash never matches
    assert slots(g) == [] and (g / "pac/data.ypf").read_bytes() == b"the game's own archive"


def test_the_games_own_archive_is_never_touched(tmp_path):
    g, a = game(tmp_path), adapter()
    before = sha(g / "pac/data.ypf")
    r = a.install_patch(patch_file(tmp_path), g, False, None, None)
    assert sha(g / "pac/data.ypf") == before
    a.uninstall_patch(g, r.name, r.sha256, False)
    assert sha(g / "pac/data.ypf") == before


def test_needs_dll_is_refused_because_yuris_has_no_dll(tmp_path):
    g = game(tmp_path)
    with pytest.raises(ValueError):  # a caller bug, not a conflict with the game folder
        adapter().install_patch(patch_file(tmp_path), g, True, None, None)
    assert slots(g) == []


def test_a_failed_copy_leaves_nothing_in_the_game_folder(tmp_path, monkeypatch):
    g = game(tmp_path)
    before = slots(g)

    def copy(src, dst):  # e.g. a full disk: part of the file is written, then the copy fails
        dst.write_bytes(b"part")
        raise OSError("no space left")

    monkeypatch.setattr("app.engines.yuris.adapter.shutil.copyfile", copy)
    with pytest.raises(OSError):
        adapter().install_patch(patch_file(tmp_path), g, False, None, None)
    assert slots(g) == before


def symlink(link, target):
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):  # Windows without the privilege
        pytest.skip("symlinks unavailable")


def test_a_traversal_name_is_not_reused(tmp_path):
    g, a = game(tmp_path), adapter()
    victim = tmp_path / "victim.ypf"  # what "../victim.ypf" would resolve to from the game folder
    victim.write_bytes(b"ours")
    r = a.install_patch(patch_file(tmp_path, b"ours v2"), g, False, "../victim.ypf", sha(victim))
    assert r.name == "pac/update1.ypf" and victim.read_bytes() == b"ours"


def test_an_absolute_name_is_not_reused(tmp_path):
    g, a = game(tmp_path), adapter()
    victim = tmp_path / "victim.ypf"
    victim.write_bytes(b"ours")
    r = a.install_patch(patch_file(tmp_path, b"ours v2"), g, False, str(victim), sha(victim))
    assert r.name == "pac/update1.ypf" and victim.read_bytes() == b"ours"


@pytest.mark.parametrize("recorded", ["../victim.ypf", "pac/../victim.ypf", "{abs}"])
def test_uninstall_with_a_name_outside_the_slots_deletes_nothing(tmp_path, recorded):
    g, a = game(tmp_path), adapter()
    victim = tmp_path / "victim.ypf"
    victim.write_bytes(b"ours")
    a.uninstall_patch(g, recorded.replace("{abs}", str(victim)), sha(victim), False)
    assert victim.read_bytes() == b"ours"


def test_a_dangling_symlink_at_a_slot_counts_as_taken(tmp_path):
    g, a = game(tmp_path), adapter()
    outside = tmp_path / "outside.ypf"
    link = g / "pac/update1.ypf"
    symlink(link, outside)
    r = a.install_patch(patch_file(tmp_path), g, False, None, None)
    assert r.name == "pac/update2.ypf" and link.is_symlink()
    assert not outside.exists()  # a copy through the link would have created it


def test_a_live_symlink_at_a_slot_counts_as_taken(tmp_path):
    g, a = game(tmp_path), adapter()
    target = tmp_path / "theirs.ypf"
    target.write_bytes(b"theirs")
    link = g / "update1.ypf"
    symlink(link, target)
    r = a.install_patch(patch_file(tmp_path), g, False, None, None)
    assert r.name == "pac/update2.ypf" and target.read_bytes() == b"theirs"


def test_a_directory_at_a_slot_counts_as_taken(tmp_path):
    g, a = game(tmp_path), adapter()
    (g / "pac/update1.ypf").mkdir()
    r = a.install_patch(patch_file(tmp_path), g, False, None, None)
    assert r.name == "pac/update2.ypf"


def test_reuse_finds_the_recorded_slot_in_the_game_root(tmp_path):
    g, a = game(tmp_path), adapter()
    (g / "update1.ypf").write_bytes(b"ours")
    r = a.install_patch(patch_file(tmp_path, b"ours v2"), g, False, "update1.ypf", sha(g / "update1.ypf"))
    assert r.name == "update1.ypf" and (g / "update1.ypf").read_bytes() == b"ours v2"
    assert not (g / "pac/update1.ypf").exists()


def test_a_backslash_separator_names_the_same_slot(tmp_path):
    g, a = game(tmp_path), adapter()
    (g / "pac/update1.ypf").write_bytes(b"ours")
    r = a.install_patch(patch_file(tmp_path, b"ours v2"), g, False, r"pac\update1.ypf", sha(g / "pac/update1.ypf"))
    assert r.name == "pac/update1.ypf" and (g / "pac/update1.ypf").read_bytes() == b"ours v2"


def test_a_failed_copy_keeps_the_patch_already_installed(tmp_path, monkeypatch):
    g, a = game(tmp_path), adapter()
    r1 = a.install_patch(patch_file(tmp_path), g, False, None, None)

    def copy(src, dst):  # e.g. a full disk: part of the file is written, then the copy fails
        Path(dst).write_bytes(b"part")
        raise OSError("no space left")

    monkeypatch.setattr("app.engines.yuris.adapter.shutil.copyfile", copy)
    with pytest.raises(OSError):
        a.install_patch(patch_file(tmp_path, b"ours v2"), g, False, r1.name, r1.sha256)
    assert (g / "pac/update1.ypf").read_bytes() == b"ours" and not list(g.rglob("*.part"))


def test_uninstall_does_not_delete_through_a_linked_pac_folder(tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "update1.ypf").write_bytes(b"ours")  # the same bytes, so the hash matches
    g = tmp_path / "game"
    g.mkdir()
    (g / "game.exe").write_bytes(b"MZ")
    symlink(g / "pac", outside)
    adapter().uninstall_patch(g, "pac/update1.ypf", sha(outside / "update1.ypf"), False)
    assert (outside / "update1.ypf").read_bytes() == b"ours"
