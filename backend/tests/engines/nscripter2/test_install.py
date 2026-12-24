"""Install and Uninstall: loose files beside the game's own, a backup for each one replaced."""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.base import (
    ExportMessage,
    ImportFailed,
    InstallConflict,
    InstallResult,
    promote_source,
)
from app.engines.nscripter2 import install as installer
from app.engines.nscripter2.adapter import NScripter2Adapter
from app.engines.nscripter2.game_files import META_FILE, read_game_files
from tests.engines.nscripter2.helpers import ROOT, SYSTEM, UI, make_ns2, script, write_game

SCRIPT = script("　朝だ。")
BASE = {"root.lua": ROOT, "system.lua": SYSTEM, "00.txt": UI, "02.txt": SCRIPT}
LOOSE = {"root.lua": ROOT, "System.lua": SYSTEM, "00.txt": UI, "02.txt": SCRIPT}
BACKUP = ".tsumugi-orig"
CHANGED = "the game's files changed; import the game again, then build"
EDITED = ("02.txt: Tsumugi installed this file and it has been changed since; move it out of the game folder and put "
          "the .tsumugi-orig copy, if there is one, in its place, then try again")
UNREADABLE = "could not read the game's files: close the game and try again"


class Game:
    """A made-up game imported and built, with the files it shipped remembered."""

    def __init__(self, root: Path, archived: dict[str, bytes] | None = None, loose: dict[str, bytes] | None = None):
        if archived is None and loose is None:
            archived = BASE
        self.adapter = NScripter2Adapter(load_settings())
        self.folder = write_game(root / "g", {"00.ns2": archived} if archived else {}, loose)
        self.workdir = root / "w"
        self.patch = self.workdir / "build" / "scripts"
        self.installed: dict[str, str] = {}
        self.shipped = self.listing()
        self.build()

    def import_(self):
        result = self.adapter.import_scripts(self.folder, None, self.workdir, {}, frozenset(), None,
                                             installed_files=self.installed)
        promote_source(self.workdir)
        return result

    def build(self, english: str = "Morning.", without: tuple[str, ...] = ()) -> None:
        messages = {f.relative_path: [ExportMessage(0, f.messages[0].source_hash, None, english)]
                    for f in self.import_().files if f.relative_path[:2] not in without}
        self.adapter.export_scripts(self.workdir, {}, messages, self.patch)
        self.adapter.build_patch(self.patch, self.workdir / "build", self.workdir)

    def listing(self) -> dict[str, str]:
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.folder.iterdir()}

    def install(self) -> InstallResult:
        result = self.adapter.install_patch(self.patch, self.folder, False, None, None, self.installed)
        self.installed = result.files
        return result

    def uninstall(self) -> None:
        self.adapter.uninstall_patch(self.folder, None, None, False, self.installed)
        self.installed = {}

    def refused(self, match: str, action: str = "install") -> None:
        before = self.listing()
        with pytest.raises(InstallConflict, match=match):
            getattr(self, action)()
        assert self.listing() == before


def fail_once(monkeypatch, owner, attribute: str, *names: str):
    """`owner.attribute` raises `PermissionError` the first time its last path argument is each of `names`."""
    real = getattr(owner, attribute)
    left = list(names)

    def held(*args, **kwargs):
        target = Path(args[1] if owner is os else args[0])
        if target.name in left:
            left.remove(target.name)
            raise PermissionError("in use")
        return real(*args, **kwargs)

    monkeypatch.setattr(owner, attribute, held)


def test_a_game_with_everything_archived_gets_two_new_files(tmp_path):
    game = Game(tmp_path)
    result = game.install()
    assert result.name == "2 files"
    ours = {name: hashlib.sha256((game.patch / name).read_bytes()).hexdigest() for name in ("02.txt", "system.lua")}
    assert result.files == ours
    assert game.listing() == {**game.shipped, **ours}
    game.uninstall()
    assert game.listing() == game.shipped


def test_a_loose_games_own_files_are_backed_up_under_their_own_names(tmp_path):
    game = Game(tmp_path, loose=LOOSE)
    result = game.install()
    now = game.listing()
    assert sorted(set(now) - set(game.shipped)) == ["02.txt" + BACKUP, "System.lua" + BACKUP]
    assert "system.lua" not in now
    for name in ("02.txt", "System.lua"):
        assert now[name + BACKUP] == game.shipped[name] != now[name]
        assert result.files[name.lower() + BACKUP] == game.shipped[name]
    assert result.name == "2 files"
    game.uninstall()
    assert game.listing() == game.shipped


def test_a_second_install_replaces_ours_and_keeps_the_backups(tmp_path):
    game = Game(tmp_path, loose=LOOSE)
    first = game.install()
    game.build("Changed.")
    second = game.install()
    assert second.sha256 != first.sha256
    assert b"Changed." in (game.folder / "02.txt").read_bytes()
    assert (game.folder / ("02.txt" + BACKUP)).read_bytes() == SCRIPT
    game.uninstall()
    assert game.listing() == game.shipped


def test_scripts_dropped_from_the_patch_are_removed_or_restored(tmp_path):
    game = Game(tmp_path, {**BASE, "04.txt": SCRIPT}, {"03.txt": SCRIPT})
    game.install()
    assert {"02.txt", "03.txt", "03.txt" + BACKUP, "04.txt"} <= game.listing().keys()
    game.build("Changed.", without=("02", "03"))
    result = game.install()
    assert sorted(result.files) == ["04.txt", "system.lua"]
    now = game.listing()
    assert sorted(now) == ["00.ns2", "03.txt", "04.txt", "game.exe", "system.lua"]
    assert now["03.txt"] == game.shipped["03.txt"]


@pytest.mark.parametrize("change", ["grow the archive", "add 01.ns2", "add 05.txt", "change root.lua"])
def test_a_game_changed_since_the_import_stops_the_install(tmp_path, change):
    game = Game(tmp_path, BASE, {"root.lua": ROOT})
    if change == "grow the archive":
        (game.folder / "00.ns2").write_bytes(make_ns2({**BASE, "02.txt": SCRIPT + SCRIPT}))
    elif change == "add 01.ns2":
        (game.folder / "01.ns2").write_bytes(make_ns2({"x.png": b"x"}))
    elif change == "add 05.txt":
        (game.folder / "05.txt").write_bytes(SCRIPT)
    else:
        (game.folder / "root.lua").write_bytes(ROOT + b"-- new\r\n")
    game.refused(CHANGED)


def test_an_import_alone_does_not_lift_the_refusal(tmp_path):
    game = Game(tmp_path)
    (game.folder / "05.txt").write_bytes(SCRIPT)
    record = (game.patch.parent / META_FILE).read_bytes()
    game.import_()
    assert (game.patch.parent / META_FILE).read_bytes() == record
    game.refused(CHANGED)


def test_another_projects_patch_is_left_alone(tmp_path):
    game = Game(tmp_path)
    game.install()
    game.installed = {}
    game.refused(r"^system\.lua: .*did not install")


def test_a_backup_that_is_not_the_games_file_stops_the_first_install(tmp_path):
    game = Game(tmp_path, loose=LOOSE)
    (game.folder / ("02.txt" + BACKUP)).write_bytes(b"other")
    game.refused(r"02\.txt\.tsumugi-orig")


def test_a_backup_that_is_not_the_games_file_is_never_written_over(tmp_path):
    """The original was put back by hand, so nothing else looks at the backup."""
    game = Game(tmp_path, loose=LOOSE)
    game.install()
    (game.folder / "02.txt").write_bytes(SCRIPT)
    (game.folder / ("02.txt" + BACKUP)).write_bytes(b"other")
    game.refused(r"02\.txt\.tsumugi-orig is not the game's own file")


@pytest.mark.parametrize("action", ["install", "uninstall"])
def test_an_installed_script_edited_by_hand_stops_both(tmp_path, action):
    game = Game(tmp_path)
    game.install()
    (game.folder / "02.txt").write_bytes(b"mine")
    game.refused(f"^{re.escape(EDITED)}$", action)


@pytest.mark.parametrize("action", ["install", "uninstall"])
def test_a_newer_games_own_script_is_never_said_to_be_deleted(tmp_path, action):
    """A clean reinstall of a newer version: the game's own file, and no backup."""
    game = Game(tmp_path, loose=LOOSE)
    game.install()
    (game.folder / "02.txt").write_bytes(b"newer")
    (game.folder / ("02.txt" + BACKUP)).unlink()
    before = game.listing()
    with pytest.raises(InstallConflict) as failure:
        getattr(game, action)()
    assert str(failure.value) == EDITED
    assert "delete" not in str(failure.value)
    assert game.listing() == before


@pytest.mark.parametrize("action", ["install", "uninstall"])
def test_a_game_file_that_cannot_be_read_is_said_plainly(tmp_path, monkeypatch, action):
    game = Game(tmp_path, loose=LOOSE)
    if action == "uninstall":
        game.install()
    before = game.listing()
    real = Path.read_bytes

    def held(path):
        if path == game.folder / "02.txt":  # the patch's own 02.txt stays readable
            raise PermissionError("in use")
        return real(path)

    monkeypatch.setattr(Path, "read_bytes", held)
    with pytest.raises(InstallConflict) as failure:
        game.install() if action == "install" else game.uninstall()
    monkeypatch.undo()
    assert str(failure.value) == UNREADABLE
    assert game.listing() == before


@pytest.mark.parametrize("backup", [None, b"other"], ids=["deleted", "edited"])
def test_a_lost_backup_stops_uninstall(tmp_path, backup):
    game = Game(tmp_path, loose=LOOSE)
    game.install()
    path = game.folder / ("02.txt" + BACKUP)
    path.unlink() if backup is None else path.write_bytes(backup)
    game.refused(r"02\.txt\.tsumugi-orig", "uninstall")


def test_uninstall_finishes_what_was_already_done_by_hand(tmp_path):
    game = Game(tmp_path, {**BASE, "03.txt": SCRIPT}, {"System.lua": SYSTEM, "04.txt": SCRIPT})
    game.install()
    (game.folder / "02.txt").unlink()  # added
    (game.folder / "04.txt").write_bytes(SCRIPT)  # replaced, and put back
    (game.folder / "System.lua").unlink()  # replaced, and deleted
    game.uninstall()
    assert game.listing() == game.shipped


@pytest.mark.parametrize("record", [None, "not json", "[]", "{}"])
def test_a_build_without_its_record_is_told_to_build_again(tmp_path, record):
    game = Game(tmp_path)
    meta = game.patch.parent / META_FILE
    meta.unlink() if record is None else meta.write_text(record, encoding="utf-8")
    with pytest.raises(ValueError, match="^build the patch again$"):
        game.install()
    assert game.listing() == game.shipped


def test_a_refused_build_leaves_nothing_to_install(tmp_path):
    game = Game(tmp_path)
    (game.patch / "system.lua").unlink()
    with pytest.raises(ValueError, match="^build the patch again$"):
        game.install()
    assert game.listing() == game.shipped


@pytest.mark.parametrize("action", ["first install", "second install", "uninstall"])
def test_a_file_in_use_puts_everything_back(tmp_path, monkeypatch, action):
    game = Game(tmp_path, loose=LOOSE)
    if action != "first install":
        game.install()
        game.build("Changed.")
    before = game.listing()
    fail_once(monkeypatch, os, "replace", "02.txt")
    with pytest.raises(InstallConflict, match="could not change 02.txt: close the game and try again"):
        game.uninstall() if action == "uninstall" else game.install()
    assert game.listing() == before


def test_a_file_that_cannot_be_deleted_puts_everything_back(tmp_path, monkeypatch):
    game = Game(tmp_path)
    game.install()
    before = game.listing()
    fail_once(monkeypatch, Path, "unlink", "system.lua")
    game.refused("could not change system.lua: close the game and try again", "uninstall")
    assert game.listing() == before


def test_every_file_that_cannot_be_put_back_is_named(tmp_path, monkeypatch):
    game = Game(tmp_path, {**BASE, "03.txt": SCRIPT})
    fail_once(monkeypatch, os, "replace", "03.txt")
    fail_once(monkeypatch, Path, "unlink", "02.txt")
    with pytest.raises(InstallConflict) as failure:
        game.install()
    assert str(failure.value) == (
        "could not change 03.txt, and could not put back 02.txt, system.lua; close the game and try again. "
        "If that is refused, restore any .tsumugi-orig file and delete the other files Tsumugi added")
    assert sorted(game.listing()) == ["00.ns2", "02.txt", "game.exe", "system.lua"]  # ours stays beside English
    with pytest.raises(ImportFailed, match="did not install"):
        read_game_files(game.folder, {})


def test_scripts_stay_japanese_when_our_system_lua_cannot_come_back(tmp_path, monkeypatch):
    game = Game(tmp_path, loose=LOOSE)
    game.install()
    real, broken = os.replace, []

    def replace(source, target):
        if broken and Path(target).name == "System.lua":
            raise PermissionError("in use")
        real(source, target)

    unlink = Path.unlink

    def held(path, missing_ok=False):
        if path.name == "System.lua" + BACKUP:  # the last step of Uninstall fails
            broken.append(path)
            raise PermissionError("in use")
        unlink(path, missing_ok=missing_ok)

    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(Path, "unlink", held)
    with pytest.raises(InstallConflict, match="could not put back System.lua, "):
        game.uninstall()
    assert (game.folder / "System.lua").read_bytes() == SYSTEM
    assert (game.folder / "02.txt").read_bytes() == SCRIPT
    monkeypatch.undo()
    game.uninstall()  # a second try finishes
    assert game.listing() == game.shipped


@pytest.mark.parametrize(("action", "held"), [("install", "02.txt"), ("uninstall", "02.txt" + BACKUP)])
def test_a_put_back_that_fails_never_loses_the_games_own_bytes(tmp_path, monkeypatch, action, held):
    """The other half of the pair is left as it is: it is where the game's bytes still are."""
    game = Game(tmp_path, {**BASE}, {"02.txt": SCRIPT, "03.txt": SCRIPT})
    if action == "uninstall":
        game.install()
    real, broken = os.replace, []

    def replace(source, target):
        name = Path(target).name
        if name == ("03.txt" if action == "install" else "system.lua"):  # the change that fails
            broken.append(name)
            raise PermissionError("in use")
        if broken and name == held:  # and then putting this one back
            raise PermissionError("in use")
        real(source, target)

    monkeypatch.setattr(os, "replace", replace)
    if action == "uninstall":  # an added system.lua is deleted, not replaced
        fail_once(monkeypatch, Path, "unlink", "system.lua")
        broken.append("system.lua")
    with pytest.raises(InstallConflict, match="could not put back"):
        game.install() if action == "install" else game.uninstall()
    assert any(p.read_bytes() == SCRIPT for p in game.folder.glob("02.txt*"))
    assert not list(game.folder.glob("*.tsumugi-new"))


def record_changes(monkeypatch) -> list[str]:
    changed, put = [], installer._put

    def record(path, data):
        changed.append(path.name)
        put(path, data)

    monkeypatch.setattr(installer, "_put", record)
    return changed


def test_each_backup_goes_beside_its_own_change(tmp_path, monkeypatch):
    game = Game(tmp_path, loose=LOOSE)
    changed = record_changes(monkeypatch)
    game.install()
    assert changed == ["System.lua" + BACKUP, "System.lua", "02.txt" + BACKUP, "02.txt"]
    changed.clear()
    game.uninstall()
    assert changed == ["02.txt", "02.txt" + BACKUP, "System.lua", "System.lua" + BACKUP]


def test_english_never_stands_without_our_system_lua(tmp_path, monkeypatch):
    game = Game(tmp_path, {**BASE, "03.txt": SCRIPT, "04.txt": SCRIPT})
    changed = record_changes(monkeypatch)
    game.install()
    assert changed == ["system.lua", "02.txt", "03.txt", "04.txt"]
    game.build("Changed.", without=("02",))
    changed.clear()
    game.install()
    assert changed == ["system.lua", "03.txt", "04.txt", "02.txt"]
    changed.clear()
    game.uninstall()
    assert changed == ["03.txt", "04.txt", "system.lua"]
