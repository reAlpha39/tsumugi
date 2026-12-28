"""The names Yu-ris scripts had before they became `yst00061.ybn`."""

import json
import struct

from app.engines.yuris.script_names import script_names
from tests.helpers.ypf import build_ypf


def _listing(*paths: str) -> bytes:
    rows = [struct.pack("<II", i, len(p.encode("cp932"))) + p.encode("cp932") + bytes(20) for i, p in enumerate(paths)]
    return b"YSTL" + struct.pack("<II", 494, len(paths)) + b"".join(rows)


def _game(tmp_path, *listings: bytes):
    archives = []
    for i, data in enumerate(listings):
        archives.append(str(tmp_path / f"{i}.ypf"))
        build_ypf(tmp_path / f"{i}.ypf", {"ysbin/yst00000.ybn": b"x", "ysbin/yst_list.ybn": data})
    (tmp_path / "archives.json").write_text(json.dumps({"archives": archives}), encoding="utf-8")
    return tmp_path


def test_reads_the_names_and_a_later_archive_wins(tmp_path):
    source = _game(tmp_path, _listing("data\\script\\old.txt"),
                   _listing("data\\script\\eris\\es_cash.yst", "data\\script\\物語\\小春_01h.txt"))
    assert script_names(source) == {"yst00000": "es_cash.yst", "yst00001": "小春_01h.txt"}


def test_a_newer_list_holds_utf_8_beside_cp932(tmp_path):
    rows = [struct.pack("<II", i, len(raw)) + raw + bytes(20)
            for i, raw in enumerate(("物語\\小春.txt".encode(), "物語\\澪.txt".encode("cp932")))]
    source = _game(tmp_path, b"YSTL" + struct.pack("<II", 500, 2) + b"".join(rows))
    assert script_names(source) == {"yst00000": "小春.txt", "yst00001": "澪.txt"}


def test_an_older_list_has_shorter_rows(tmp_path):
    rows = [struct.pack("<II", i, len(raw)) + raw + bytes(16) for i, raw in enumerate((b"s\\op.txt", b"s\\com_01.txt"))]
    source = _game(tmp_path, b"YSTL" + struct.pack("<II", 466, 2) + b"".join(rows))
    assert script_names(source) == {"yst00000": "op.txt", "yst00001": "com_01.txt"}


def test_a_game_that_cannot_be_read_gives_no_names(tmp_path):
    assert script_names(tmp_path) == {}
    (tmp_path / "archives.json").write_text('{"archives": ["/none/ysbin.ypf"]}', encoding="utf-8")
    assert script_names(tmp_path) == {}
    assert script_names(_game(tmp_path, _listing("a.txt")[:-25])) == {}
    assert script_names(_game(tmp_path, b"nothing")) == {}
