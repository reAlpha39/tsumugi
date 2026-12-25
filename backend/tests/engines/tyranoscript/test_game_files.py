import hashlib
import json

import pytest

from app.engines.base import ImportFailed
from app.engines.tyranoscript.game_files import MARKER, is_game_folder, open_game
from tests.engines.tyranoscript.helpers import make_asar, pack_asar, write_game

NO_ORIGINAL = "app.asar.tsumugi-orig is missing or is not the original"


def test_a_tyranoscript_folder_is_recognised(tmp_path):
    assert is_game_folder(write_game(tmp_path / "game", {}))


@pytest.mark.parametrize("files", [
    {"index.html": b""},                                                        # another Electron app
    {"data/scenario/first.ks": b""}, {"tyrano/plugins/kag/kag.js": b""},        # only one of the two
])
def test_another_electron_app_is_not(tmp_path, files):
    (tmp_path / "resources").mkdir()
    (tmp_path / "resources/app.asar").write_bytes(make_asar(files))
    assert not is_game_folder(tmp_path)


def test_a_folder_with_no_or_a_broken_archive_is_not(tmp_path):
    assert not is_game_folder(tmp_path) and not is_game_folder(tmp_path / "missing")
    (tmp_path / "resources").mkdir()
    for junk in (b"junk", pack_asar(b"[" * 100_000)):
        (tmp_path / "resources/app.asar").write_bytes(junk)
        assert not is_game_folder(tmp_path)


@pytest.mark.parametrize("archive", [None, b"junk"])
def test_a_missing_or_broken_archive_stops_the_import(tmp_path, archive):
    (tmp_path / "resources").mkdir()
    if archive is not None:
        (tmp_path / "resources/app.asar").write_bytes(archive)
    with pytest.raises(ImportFailed) as failed:
        open_game(tmp_path)
    assert failed.value.relative_path == "resources/app.asar"


def patched(game, backup: bytes | None):
    """Turns `game` into one our Part 2 patched: English with the marker, and `backup` beside it."""
    original = game / "resources/app.asar"
    sha = hashlib.sha256(original.read_bytes()).hexdigest()
    marker = json.dumps({"project": "p", "original_sha256": sha}).encode()
    if backup is not None:
        (game / "resources/app.asar.tsumugi-orig").write_bytes(backup)
    write_game(game, {"data/scenario/a.ks": b"english", MARKER: marker})


def test_the_games_own_archive_is_read_even_beside_a_stray_backup(tmp_path):
    game = write_game(tmp_path, {"data/scenario/a.ks": b"japanese"})
    (game / "resources/app.asar.tsumugi-orig").write_bytes(b"an older version")
    assert open_game(game).read("data/scenario/a.ks") == b"japanese"


def test_our_patch_is_never_read(tmp_path):
    game = write_game(tmp_path, {"data/scenario/a.ks": b"japanese"})
    patched(game, (game / "resources/app.asar").read_bytes())
    assert open_game(game).read("data/scenario/a.ks") == b"japanese"


@pytest.mark.parametrize("backup", [None, b"something else"])
def test_our_patch_without_its_original_stops_the_import(tmp_path, backup):
    game = write_game(tmp_path, {"data/scenario/a.ks": b"japanese"})
    patched(game, backup)
    with pytest.raises(ImportFailed, match=NO_ORIGINAL) as failed:
        open_game(game)
    assert failed.value.relative_path == "resources/app.asar"


@pytest.mark.parametrize("marker", [b"not json", b"\xff", b"[]", b"null", b"{}", b'{"original_sha256": 1}'])
def test_our_patch_with_an_unreadable_marker_stops_the_import(tmp_path, marker):
    game = write_game(tmp_path, {MARKER: marker})
    (game / "resources/app.asar.tsumugi-orig").write_bytes(make_asar({}))
    with pytest.raises(ImportFailed, match=NO_ORIGINAL):
        open_game(game)


def test_a_backup_that_is_our_own_patch_is_never_read(tmp_path):
    backup = make_asar({MARKER: b'{"original_sha256": "older"}'})
    marker = json.dumps({"original_sha256": hashlib.sha256(backup).hexdigest()}).encode()
    game = write_game(tmp_path, {MARKER: marker})
    (game / "resources/app.asar.tsumugi-orig").write_bytes(backup)
    with pytest.raises(ImportFailed, match=NO_ORIGINAL):
        open_game(game)
