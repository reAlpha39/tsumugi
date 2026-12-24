import hashlib

import pytest

from app.engines.base import ImportFailed
from app.engines.nscripter2.game_files import MARKER, is_game_folder, read_game_files
from tests.engines.nscripter2.helpers import ROOT, SYSTEM, write_game

OURS, ORIG = b"english", b"japanese"
BACKUP = "02.txt.tsumugi-orig"


def read(folder, installed=None):
    result = read_game_files(folder, installed or {})
    return {name: (file.data, file.origin) for name, file in result.files.items()}


def test_the_highest_archive_wins_and_a_loose_file_beats_it(tmp_path):
    game = write_game(tmp_path, {"00.ns2": {"01.txt": b"a0", "02.txt": b"b0", "SYSTEM.LUA": b"s", "bg.png": b"x"},
                                 "01.NS2": {"01.txt": b"a1", "02.txt": b"b1"}}, {"02.TXT": b"loose"})
    assert read(game) == {"01.txt": (b"a1", "01.NS2"), "02.txt": (b"loose", "loose"), "system.lua": (b"s", "00.ns2")}
    assert [p.name for p in read_game_files(game, {}).archives] == ["00.ns2", "01.NS2"]


def test_an_unreadable_archive_stops_the_import_by_name(tmp_path):
    game = write_game(tmp_path, {"00.ns2": {"02.txt": b"b"}}, {"01.ns2": b"\xa1\xd6\x81#"})
    with pytest.raises(ImportFailed, match="01.ns2.*may be encrypted"):
        read_game_files(game, {})


def test_other_names_are_no_scripts(tmp_path):  # `._00.ns2` is what macOS leaves beside a copied file
    game = write_game(tmp_path, {"00.ns2": {"data\\02.txt": b"x", "002.txt": b"x"}},
                      {"._00.ns2": b"junk", "read me.txt": b"x"})
    assert read(game) == {}


def sha(data):
    return hashlib.sha256(data).hexdigest()


NOTHING = {}
OUR_FILE = {"02.txt": sha(OURS)}
BOTH = {**OUR_FILE, BACKUP: sha(ORIG)}
ARCHIVE = (b"archive", "00.ns2")
LOOSE = (ORIG, "loose")
SKIPPED = ("02.txt",)


@pytest.mark.parametrize(("installed", "loose", "backup", "result", "skipped"), [
    (NOTHING, ORIG, None, LOOSE, ()),
    (NOTHING, ORIG, ORIG, LOOSE, ()),
    (NOTHING, OURS, ORIG, "no record of", ()),
    (NOTHING, None, ORIG, BACKUP, ()),
    (OUR_FILE, OURS, None, ARCHIVE, SKIPPED),
    (OUR_FILE, None, None, ARCHIVE, ()),
    (OUR_FILE, b"edited", None, r"^02\.txt: Tsumugi installed", ()),
    (BOTH, OURS, ORIG, LOOSE, SKIPPED),
    (BOTH, None, ORIG, LOOSE, ()),
    (BOTH, ORIG, None, LOOSE, ()),
    (BOTH, ORIG, ORIG, LOOSE, ()),
    (BOTH, OURS, None, BACKUP, ()),
    (BOTH, OURS, b"other", BACKUP, ()),
    (BOTH, b"edited", ORIG, r"^02\.txt: Tsumugi installed", ()),
])
def test_what_is_read_around_our_install(tmp_path, installed, loose, backup, result, skipped):
    files = {name: data for name, data in (("02.txt", loose), (BACKUP, backup)) if data is not None}
    game = write_game(tmp_path, {"00.ns2": {"02.txt": b"archive"}}, files)
    if isinstance(result, str):
        with pytest.raises(ImportFailed, match=result):
            read_game_files(game, installed)
        return
    assert read(game, installed) == {"02.txt": result}
    assert read_game_files(game, installed).skipped == skipped


def test_a_patch_of_another_project_stops_the_import(tmp_path):
    ours = MARKER.encode() + b"\r\n" + SYSTEM
    game = write_game(tmp_path, {"00.ns2": {"system.lua": SYSTEM}}, {"system.lua": ours, "02.txt": b"english"})
    with pytest.raises(ImportFailed, match="a Tsumugi patch that this project did not install"):
        read_game_files(game, {})


@pytest.mark.parametrize("backup", ["system.lua.tsumugi-orig", BACKUP])
def test_a_patch_of_another_project_is_named_before_its_backups(tmp_path, backup):
    """Not the message for a stray backup, which offers to delete the only copy of the game's own file."""
    ours = MARKER.encode() + b"\r\n" + SYSTEM
    game = write_game(tmp_path, {"00.ns2": {"02.txt": b"archive"}},
                      {"system.lua": ours, "02.txt": OURS, backup: ORIG})
    with pytest.raises(ImportFailed, match=r"^system\.lua: this game folder holds a Tsumugi patch that this project"):
        read_game_files(game, {})


@pytest.mark.parametrize(("archives", "loose", "expected"), [
    ({"00.ns2": {}}, {}, True),
    ({}, {"07.NS2": b"encrypted"}, True),
    ({}, {"Root.lua": ROOT, "system.lua": SYSTEM}, True),
    ({}, {"system.lua": SYSTEM}, False),
    ({}, {"arc.ns2": b""}, False),
    ({}, {"nscript.dat": b""}, False),
])
def test_what_counts_as_an_nscripter2_folder(tmp_path, archives, loose, expected):
    assert is_game_folder(write_game(tmp_path, archives, loose)) is expected
