"""Install and Uninstall: a patched `app.asar` in the game's place, and the game's own kept beside it."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import load_settings
from app.engines.base import ExportMessage, InstallConflict, InstallResult, promote_source
from app.engines.tyranoscript import install as installer
from app.engines.tyranoscript.adapter import TyranoScriptAdapter
from app.engines.tyranoscript.asar import AsarError, open_archive
from app.engines.tyranoscript.electron import CHECKED
from app.engines.tyranoscript.game_files import MARKER
from tests.engines.tyranoscript.helpers import make_asar, make_electron_exe, pack_asar
from tests.engines.tyranoscript.test_adapter import make_game, run

ARCHIVE = "app.asar"
BACKUP = "app.asar.tsumugi-orig"
STAGED = "app.asar.tsumugi-new"
CHANGED = "the game's archive changed; import the game again, then build"
PUT_BACK = "put the game's own app.asar back first"
REPACKED = f"app.asar was changed after Tsumugi patched it; {PUT_BACK}"
OTHER_PROJECT = 'this game has the patch of the project "other"; uninstall it in that project first'
HELD = "could not change app.asar: close the game and try again\nin use"


class Game:
    """A made-up game imported into the project folder `name` and built with one English line."""

    def __init__(self, root: Path, name: str = "proj", folder: Path | None = None):
        self.adapter = TyranoScriptAdapter(load_settings())
        self.folder = folder or make_game(root / "game")
        self.resources = self.folder / "resources"
        self.target = self.resources / ARCHIVE
        self.backup = self.resources / BACKUP
        self.workdir = root / name
        self.patch = self.workdir / "build" / "scripts"
        self.sha: str | None = None
        self.files: dict[str, str] = {}
        self.shipped = self.listing()
        self.original = self.target.read_bytes()
        self.build()

    def import_(self):
        result = run(self.folder, self.workdir)
        promote_source(self.workdir)
        return result

    def build(self, english: str = "Which?") -> None:
        first = self.import_().files[1].messages[0]
        messages = {"sub_a.ks": [ExportMessage(first.ordinal, first.source_hash, None, english)]}
        self.adapter.export_scripts(self.workdir, {}, messages, self.patch, names={"ジク": "Jikrid"})
        self.adapter.build_patch(self.patch, self.workdir / "build", self.workdir)

    def listing(self) -> dict[str, str]:
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.resources.iterdir()}

    def install(self) -> InstallResult:
        result = self.adapter.install_patch(self.patch, self.folder, False, None, self.sha, self.files)
        self.sha, self.files = result.sha256, result.files
        return result

    def uninstall(self) -> None:
        self.adapter.uninstall_patch(self.folder, ARCHIVE, self.sha, False, self.files)
        self.sha, self.files = None, {}

    def refused(self, message: str, action: str = "install") -> None:
        before = self.listing()
        with pytest.raises(InstallConflict) as refused:
            getattr(self, action)()
        assert message in refused.value.message
        assert self.listing() == before


def _nothing(game: Game) -> None:
    pass


def _same_backup(game: Game) -> None:
    game.backup.write_bytes(game.original)


def _moved(game: Game) -> None:
    game.target.rename(game.backup)


@pytest.mark.parametrize("start", [_nothing, _same_backup, _moved], ids=["shipped", "same backup", "only the backup"])
def test_install_from_the_games_own_archive(tmp_path, start):
    game = Game(tmp_path)
    start(game)

    result = game.install()

    shipped = game.shipped[ARCHIVE]
    assert (result.name, result.sha256, result.dll_installed) == (ARCHIVE, game.listing()[ARCHIVE], False)
    assert result.files == {BACKUP: shipped}
    assert game.listing() == {ARCHIVE: result.sha256, BACKUP: shipped}
    assert MARKER in open_archive(game.target).entries


def test_the_patched_archive_holds_the_built_scripts_at_their_paths(tmp_path):
    game = Game(tmp_path)
    original = open_archive(game.target)
    japanese = [m.source_raw for f in game.import_().files for m in f.messages]
    before = {name: original.read(name) for name in original.entries}
    built = {p.name: p.read_bytes() for p in game.patch.iterdir()}
    assert sorted(built) == ["sub_a.ks", "title.ks"]

    game.install()

    patched = open_archive(game.target)
    after = {name: patched.read(name) for name in patched.entries}
    marker = json.loads(after.pop(MARKER))
    assert marker == {"project": "proj", "original_sha256": game.shipped[ARCHIVE]}
    assert after == {**before, "data/scenario/sub/a.ks": built["sub_a.ks"], "data/scenario/title.ks": built["title.ks"]}
    assert [m.source_raw for f in game.import_().files for m in f.messages] == japanese


def test_a_second_install_patches_the_original_anew(tmp_path):
    game = Game(tmp_path)
    first = game.install()
    game.build("Which one?")

    second = game.install()

    assert second.sha256 != first.sha256
    assert b"Which one?" in open_archive(game.target).read("data/scenario/sub/a.ks")
    assert game.listing() == {ARCHIVE: second.sha256, BACKUP: game.shipped[ARCHIVE]}


def _other_backup(game: Game) -> None:
    game.backup.write_bytes(b"something else")


def _nothing_left(game: Game) -> None:
    game.target.unlink()


def _only_another_backup(game: Game) -> None:
    game.target.unlink()
    _other_backup(game)


def _patched_without_backup(game: Game) -> None:
    game.install()
    game.backup.unlink()


def _patched_with_another_backup(game: Game) -> None:
    game.install()
    _other_backup(game)


def _packed_again(game: Game) -> None:
    game.install()
    patched = open_archive(game.target)
    files = {name: patched.read(name) for name in patched.entries}
    files["data/system/Config.tjs"] += b"// longer\n"
    game.target.write_bytes(make_asar(files))


def _other_projects_patch(game: Game, backup: str) -> None:
    Game(game.workdir.parent, "other", game.folder).install()
    if backup == "no backup":
        game.backup.unlink()
    elif backup == "another backup":
        _other_backup(game)


def _updated(game: Game) -> None:
    game.target.write_bytes(make_asar({"data/scenario/first.ks": b"new"}))


def _updated_beside_the_backup(game: Game) -> None:
    _updated(game)
    _same_backup(game)


def _not_an_archive(game: Game) -> None:
    game.target.write_bytes(b"junk")
    _same_backup(game)


def _marker_unreadable(game: Game) -> None:
    game.target.write_bytes(make_asar({MARKER: b"junk"}))
    _same_backup(game)


def _marker_without_a_project(game: Game) -> None:
    game.target.write_bytes(make_asar({MARKER: b"{}"}))
    _same_backup(game)


@pytest.mark.parametrize(("start", "message"), [
    (_other_backup, f"{BACKUP} that is not this game's original; move it out first"),
    (_nothing_left, PUT_BACK),
    (_only_another_backup, PUT_BACK),
    (_patched_without_backup, PUT_BACK),
    (_patched_with_another_backup, PUT_BACK),
    (_packed_again, REPACKED),
    (lambda game: _other_projects_patch(game, "backup"), OTHER_PROJECT),
    (lambda game: _other_projects_patch(game, "no backup"), OTHER_PROJECT),
    (lambda game: _other_projects_patch(game, "another backup"), OTHER_PROJECT),
    (_updated, CHANGED),
    (_updated_beside_the_backup, CHANGED),
    (_not_an_archive, CHANGED),
    (_marker_unreadable, CHANGED),
    (_marker_without_a_project, CHANGED),
], ids=["another backup", "nothing", "only another backup", "patched, no backup", "patched, another backup",
        "packed again", "other project", "other project, no backup", "other project, another backup", "updated",
        "updated beside the backup", "not an archive", "marker unreadable", "marker without a project"])
def test_a_refused_install_changes_nothing(tmp_path, start, message):
    game = Game(tmp_path)
    start(game)
    game.refused(message)


@pytest.mark.parametrize("free", [10, None], ids=["ten bytes", "the original only"])
def test_a_full_drive_is_refused_before_anything_is_written(tmp_path, monkeypatch, free):
    game = Game(tmp_path)
    (game.resources / STAGED).write_bytes(b"cut off")

    def disk_usage(path):
        assert not (game.resources / STAGED).exists()
        return SimpleNamespace(free=len(game.original) if free is None else free)

    monkeypatch.setattr(shutil, "disk_usage", disk_usage)
    with pytest.raises(InstallConflict) as refused:
        game.install()
    assert refused.value.message == "the game's drive has 0 MB free and the patch needs 1 MB"
    assert game.listing() == game.shipped


def test_the_space_is_given_in_whole_megabytes(tmp_path, monkeypatch):
    game = Game(tmp_path)
    (game.patch / "title.ks").write_bytes(b"a" * (1500 << 20 >> 10))  # 1.46 MB
    monkeypatch.setattr(shutil, "disk_usage", lambda path: SimpleNamespace(free=(1 << 20) - 1))
    with pytest.raises(InstallConflict, match="has 0 MB free and the patch needs 2 MB"):
        game.install()


def test_thousands_of_megabytes_have_a_comma(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "disk_usage", lambda path: SimpleNamespace(free=1500 << 20))
    archive = SimpleNamespace(parent=tmp_path, stat=lambda: SimpleNamespace(st_size=2000 << 20))
    with pytest.raises(InstallConflict, match="has 1,500 MB free and the patch needs 2,000 MB"):
        installer._check_space(archive, {})


def _title(archive: Path) -> dict:
    data = archive.read_bytes()
    table = json.loads(data[16:16 + int.from_bytes(data[12:16], "little")])
    return table["files"]["data"]["files"]["scenario"]["files"]["title.ks"]


def test_a_game_with_file_hashes_is_patched(tmp_path):
    folder = make_game(tmp_path / "game")
    data = (folder / "resources" / ARCHIVE).read_bytes()
    header_size, length = int.from_bytes(data[4:8], "little"), int.from_bytes(data[12:16], "little")
    table = json.loads(data[16:16 + length])
    table["files"]["data"]["files"]["scenario"]["files"]["title.ks"]["integrity"] = {"hash": "0"}
    (folder / "resources" / ARCHIVE).write_bytes(pack_asar(json.dumps(table).encode(), data[8 + header_size:]))
    game = Game(tmp_path, folder=folder)

    for english in ("Which?", "Which one?"):  # the second goes over our own patch
        game.build(english)
        game.install()
        script = open_archive(game.target).read("data/scenario/title.ks")
        assert _title(game.target)["integrity"]["hash"] == hashlib.sha256(script).hexdigest()
    game.uninstall()

    assert game.listing() == game.shipped


def test_a_game_that_now_checks_its_archive_is_refused(tmp_path):
    game = Game(tmp_path)
    (game.folder / "game.exe").write_bytes(make_electron_exe())
    _moved(game)  # a state that Install would repair first
    game.refused(CHECKED)


def test_a_game_folder_that_is_gone_is_refused(tmp_path):
    game = Game(tmp_path)
    game.folder.rename(tmp_path / "moved")
    with pytest.raises(InstallConflict) as refused:
        game.install()
    assert refused.value.message.endswith(PUT_BACK)


def test_an_archive_that_cannot_be_rewritten_is_refused_with_the_reason(tmp_path, monkeypatch):
    game = Game(tmp_path)

    def rewrite(*_args):
        raise AsarError("data/a.ks is stored in a way Tsumugi cannot patch (unpacked)")

    monkeypatch.setattr(installer, "rewrite", rewrite)
    game.refused("data/a.ks is stored in a way Tsumugi cannot patch (unpacked)")


def fail(monkeypatch, *names: str) -> None:
    """`os.replace` raises `PermissionError` the first time its target is each of `names`."""
    real, left = os.replace, list(names)

    def held(source, target):
        if Path(target).name in left:
            left.remove(Path(target).name)
            raise PermissionError("in use")
        return real(source, target)

    monkeypatch.setattr(os, "replace", held)


@pytest.mark.parametrize(("installs", "action", "name"), [
    (0, "install", BACKUP), (0, "install", ARCHIVE), (1, "install", ARCHIVE), (1, "uninstall", ARCHIVE),
], ids=["first rename", "second rename", "second install", "uninstall"])
def test_a_running_game_changes_nothing(tmp_path, monkeypatch, installs, action, name):
    game = Game(tmp_path)
    for _ in range(installs):
        game.install()
    before = game.listing()
    fail(monkeypatch, name)

    with pytest.raises(InstallConflict) as refused:
        getattr(game, action)()

    assert refused.value.message == HELD
    assert game.listing() == before


def test_when_the_way_back_fails_too_the_next_install_puts_it_right(tmp_path, monkeypatch):
    game = Game(tmp_path)
    fail(monkeypatch, ARCHIVE, ARCHIVE)

    with pytest.raises(InstallConflict) as refused:
        game.install()

    assert f"{ARCHIVE} is now called {BACKUP}" in refused.value.message
    assert "Install" in refused.value.message and refused.value.message.endswith("\nin use")
    assert game.listing() == {BACKUP: game.shipped[ARCHIVE]}
    game.install()
    game.uninstall()
    assert game.listing() == game.shipped


def _after_the_first_rename(game: Game) -> None:
    game.install()
    game.target.rename(game.resources / STAGED)
    game.sha, game.files = None, {}


def _after_the_second_rename(game: Game) -> None:
    game.install()
    game.sha, game.files = None, {}


def _after_a_second_installs_rename(game: Game) -> None:
    game.install()
    sha, files = game.sha, game.files
    game.build("Which one?")
    game.install()
    game.sha, game.files = sha, files


@pytest.mark.parametrize("cut", [_after_the_first_rename, _after_the_second_rename, _after_a_second_installs_rename])
def test_a_cut_off_install_is_put_right_by_the_next(tmp_path, cut):
    game = Game(tmp_path)
    cut(game)

    game.install()

    assert game.listing() == {ARCHIVE: game.sha, BACKUP: game.shipped[ARCHIVE]}
    game.uninstall()
    assert game.listing() == game.shipped


def test_an_original_backed_up_during_the_copy_is_not_written_over(tmp_path, monkeypatch):
    game = Game(tmp_path)
    real = installer.rewrite

    def another_project_installs(source, files, target):
        sha256 = real(source, files, target)
        game.target.rename(game.backup)
        game.target.write_bytes(b"another patch")
        return sha256

    monkeypatch.setattr(installer, "rewrite", another_project_installs)
    game.install()

    assert game.listing() == {ARCHIVE: game.sha, BACKUP: game.shipped[ARCHIVE]}


def test_uninstall_gives_the_folder_back_as_shipped(tmp_path):
    game = Game(tmp_path)
    game.install()
    (game.resources / STAGED).write_bytes(b"cut off")

    game.uninstall()

    assert game.listing() == game.shipped


def test_uninstall_clears_the_backup_when_the_original_is_back(tmp_path):
    game = Game(tmp_path)
    game.install()
    game.target.write_bytes(game.original)

    game.uninstall()

    assert game.listing() == game.shipped


def test_uninstall_leaves_an_updated_game_alone(tmp_path):
    game = Game(tmp_path)
    game.install()
    _updated(game)
    (game.resources / STAGED).write_bytes(b"cut off")
    game.refused("the app.asar in the game folder is not the patch we installed", "uninstall")


def test_uninstall_with_nothing_recorded_does_nothing(tmp_path):
    game = Game(tmp_path)
    _after_the_second_rename(game)
    before = game.listing()

    game.uninstall()

    assert game.listing() == before


def test_install_without_the_record_says_to_build_again(tmp_path):
    game = Game(tmp_path)
    (game.workdir / "build" / "tyranoscript-import.json").unlink()
    with pytest.raises(ValueError, match=re.escape("build the patch again")):
        game.install()
    assert game.listing() == game.shipped
