import hashlib
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.base import ExportMessage, InstallConflict, InstallResult, promote_source
from app.engines.catsystem2.adapter import META_FILE, CatSystem2Adapter
from app.engines.catsystem2.kif import OUR_KEY_SEED
from tests.engines.catsystem2.helpers import make_cst, write_archive, write_game

T, W = 0x20, 0x02
CHANGED = "the game's archives changed; import the game again, then build"
SCRIPT = make_cst([(T, "雪だ。"), (W, "")])


class Game:
    """A made-up game imported and built, with the files it shipped remembered."""

    def __init__(self, root: Path, updates: tuple[str, ...] = ()):
        self.adapter = CatSystem2Adapter(load_settings())
        self.folder = write_game(root / "g", {"a.cst": SCRIPT}, {name: {"a.cst": SCRIPT} for name in updates})
        self.workdir = root / "w"
        self.patch = self.workdir / "build" / "patch.int"
        self.shipped = self.listing()
        self.build()

    def build(self, english: str = "Snow.") -> None:
        result = self.adapter.import_scripts(self.folder, None, self.workdir, {}, frozenset(), None)
        promote_source(self.workdir)
        file = result.files[0]
        messages = {file.relative_path: [ExportMessage(0, file.messages[0].source_hash, None, english)]}
        scripts = self.workdir / "build" / "scripts"
        self.adapter.export_scripts(self.workdir, {}, messages, scripts, names={})
        self.adapter.build_patch(scripts, self.workdir / "build", self.workdir)

    def listing(self) -> dict[str, str]:
        """Every entry in the game folder and, for a file, its hash."""
        return {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "not a file"
            for p in self.folder.iterdir()
        }

    def added(self) -> set[str]:
        """What the folder holds beyond the shipped files, which must be as they were."""
        now = self.listing()
        assert {name: now.get(name) for name in self.shipped} == self.shipped
        return set(now) - set(self.shipped)

    def install(self, recorded: InstallResult | None = None) -> InstallResult:
        name, sha = (recorded.name, recorded.sha256) if recorded else (None, None)
        return self.adapter.install_patch(self.patch, self.folder, False, name, sha)

    def uninstall(self, name: str, sha: str) -> None:
        self.adapter.uninstall_patch(self.folder, name, sha, False)

    def stranger(self, name: str) -> Path:
        """Another project's patch: our seed, not our record."""
        path = self.folder / name
        write_archive(path, {"a.cst": make_cst([(T, "よそ"), (W, "")])}, key_seed=OUR_KEY_SEED)
        return path


@pytest.mark.parametrize(("shipped", "name"), [
    ((), "update01.int"),
    (("UPDATE01.INT", "UPDATE04.INT"), "update05.int"),  # above the highest, not the gap at 02
])
def test_the_patch_goes_above_the_games_highest_update(tmp_path, shipped, name):
    game = Game(tmp_path, shipped)
    result = game.install()
    assert result == InstallResult(name, hashlib.sha256(game.patch.read_bytes()).hexdigest(), False)
    assert game.added() == {name}
    assert (game.folder / name).read_bytes() == game.patch.read_bytes()


def test_a_reinstall_reuses_our_archive_while_it_is_the_highest(tmp_path):
    game = Game(tmp_path)
    first = game.install()
    assert game.install(first).name == first.name
    assert game.added() == {"update01.int"}


def test_a_reinstall_moves_above_a_stranger_and_removes_our_old_one(tmp_path):
    game = Game(tmp_path)
    first = game.install()
    theirs = game.stranger("update02.int").read_bytes()
    assert game.install(first).name == "update03.int"
    assert game.added() == {"update02.int", "update03.int"}
    assert (game.folder / "update02.int").read_bytes() == theirs


def test_a_move_that_cannot_remove_our_old_archive_changes_nothing(tmp_path, monkeypatch):
    game = Game(tmp_path)
    first = game.install()
    game.stranger("update02.int")
    before = game.listing()
    unlink = Path.unlink

    def held(path, missing_ok=False):
        if path.name == first.name:  # the running game holds it
            raise PermissionError("in use")
        unlink(path, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", held)
    with pytest.raises(PermissionError):
        game.install(first)
    assert game.listing() == before


def test_an_archive_with_our_seed_that_we_did_not_record_is_left_alone(tmp_path):
    game = Game(tmp_path)
    theirs = game.stranger("update01.int").read_bytes()  # a deleted project's
    assert game.install().name == "update02.int"
    assert game.added() == {"update01.int", "update02.int"}
    assert (game.folder / "update01.int").read_bytes() == theirs


@pytest.mark.parametrize("change", ["grow scene.int", "add UPDATE02.INT", "remove UPDATE01.INT", "break UPDATE01.INT"])
def test_an_archive_that_changed_since_the_import_stops_the_install(tmp_path, change):
    game = Game(tmp_path, ("UPDATE01.INT",))
    if change == "grow scene.int":
        write_archive(game.folder / "scene.int", {"a.cst": SCRIPT + b"x"})
    elif change == "add UPDATE02.INT":
        write_archive(game.folder / "UPDATE02.INT", {"a.cst": SCRIPT})
    elif change == "remove UPDATE01.INT":
        (game.folder / "UPDATE01.INT").unlink()
    else:
        (game.folder / "UPDATE01.INT").write_bytes(b"not an archive")
    before = game.listing()
    with pytest.raises(InstallConflict, match=CHANGED):
        game.install()
    assert game.listing() == before


def test_an_import_alone_does_not_lift_the_refusal_but_a_new_build_does(tmp_path):
    game = Game(tmp_path)
    write_archive(game.folder / "UPDATE02.INT", {"a.cst": SCRIPT})
    game.shipped = game.listing()
    game.adapter.import_scripts(game.folder, None, game.workdir, {}, frozenset(), None)
    promote_source(game.workdir)
    with pytest.raises(InstallConflict, match=CHANGED):
        game.install()
    assert game.added() == set()
    game.build()
    assert game.install().name == "update03.int"
    assert game.added() == {"update03.int"}


def test_a_makers_archive_under_our_recorded_name_is_kept_byte_for_byte(tmp_path):
    game = Game(tmp_path)
    first = game.install()
    write_archive(game.folder / first.name, {"a.cst": SCRIPT})  # a game update reusing the number we had taken
    game.shipped = game.listing()
    with pytest.raises(InstallConflict, match=CHANGED):
        game.install(first)
    assert game.added() == set()
    game.build()  # imports the game again
    assert game.install(first).name == "update02.int"
    assert game.added() == {"update02.int"}


def test_a_recorded_name_in_another_case_is_still_ours(tmp_path):
    game = Game(tmp_path)
    first = game.install()
    shouted = InstallResult(first.name.upper(), first.sha256, False)
    assert game.install(shouted).name == first.name
    assert game.added() == {first.name}
    game.uninstall(shouted.name, shouted.sha256)
    assert game.added() == set()


def test_install_rebuild_install_keeps_the_number(tmp_path):
    game = Game(tmp_path, ("UPDATE01.INT",))
    first = game.install()
    game.build("Snow again.")  # with our patch in the folder
    second = game.install(first)
    assert (second.name, second.sha256 != first.sha256) == (first.name, True)
    assert game.added() == {first.name}


def test_update99_leaves_no_number(tmp_path):
    game = Game(tmp_path, ("update99.int",))
    with pytest.raises(InstallConflict, match="^the game folder already has update99.int, so no higher number is left$"):
        game.install()
    assert game.added() == set()


def test_a_folder_named_like_an_update_counts_as_taken(tmp_path):
    game = Game(tmp_path)
    (game.folder / "update01.int").mkdir()
    assert game.install().name == "update02.int"
    assert game.added() == {"update01.int", "update02.int"}


def test_a_broken_link_named_like_an_update_counts_as_taken(tmp_path):
    game = Game(tmp_path)
    try:
        (game.folder / "update01.int").symlink_to(tmp_path / "gone")
    except OSError:
        pytest.skip("this account may not make links")
    assert game.install().name == "update02.int"
    assert not (tmp_path / "gone").exists()
    assert game.added() == {"update01.int", "update02.int"}


@pytest.mark.parametrize("record", [None, "not json", "[]", '{"archives": [{}]}'])
def test_a_build_without_its_record_is_told_to_build_again(tmp_path, record):
    game = Game(tmp_path)
    meta = game.patch.parent / META_FILE
    meta.unlink()
    if record is not None:
        meta.write_text(record, encoding="utf-8")
    with pytest.raises(ValueError, match="^build the patch again$"):
        game.install()
    assert game.added() == set()


def test_uninstall_deletes_our_own_file(tmp_path):
    game = Game(tmp_path)
    result = game.install()
    game.uninstall(result.name, result.sha256)
    assert game.added() == set()


def test_uninstall_keeps_an_archive_changed_after_the_install(tmp_path):
    game = Game(tmp_path)
    result = game.install()
    game.stranger(result.name)
    game.uninstall(result.name, result.sha256)
    assert game.added() == {result.name}


@pytest.mark.parametrize("name", ["scene.int", "../update01.int"])
def test_uninstall_never_deletes_a_name_that_is_not_an_update_in_the_folder(tmp_path, name):
    game = Game(tmp_path)
    outside = tmp_path / "update01.int"
    outside.write_bytes(game.patch.read_bytes())
    target = game.folder / name
    game.uninstall(name, hashlib.sha256(target.read_bytes()).hexdigest())
    assert target.is_file()
    assert game.added() == set()


def test_a_linked_update_archive_counts_as_the_games_own(tmp_path):
    target = tmp_path / "elsewhere.int"
    write_archive(target, {"a.cst": SCRIPT})
    folder = tmp_path / "g"
    folder.mkdir()
    try:
        (folder / "update01.int").symlink_to(target)
    except OSError:
        pytest.skip("this account may not make links")
    before = target.read_bytes()
    game = Game(tmp_path)
    assert game.install().name == "update02.int"
    assert game.added() == {"update02.int"}
    assert (game.folder / "update01.int").is_symlink()
    assert target.read_bytes() == before
