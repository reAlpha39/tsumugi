import struct

import pytest

from app.engines.nscripter2.archive import Ns2Error, open_archive
from tests.engines.nscripter2.helpers import make_ns2


def test_every_file_reads_back(tmp_path):
    (tmp_path / "00.ns2").write_bytes(make_ns2({"00.txt": b"abc", "voice\\音.ogg": b"", "02.TXT": b"defg"}))
    archive = open_archive(tmp_path / "00.ns2")
    assert list(archive.entries) == ["00.txt", "voice\\音.ogg", "02.txt"]
    assert [archive.read(name) for name in archive.entries] == [b"abc", b"", b"defg"]


def test_an_odd_asset_name_does_not_stop_the_scripts(tmp_path):
    data = make_ns2({"bg0.png": b"xy", "02.txt": b"abc"}).replace(b"bg0.png", b"bg\x82.png")  # no valid cp932
    (tmp_path / "00.ns2").write_bytes(data)
    assert open_archive(tmp_path / "00.ns2").read("02.txt") == b"abc"


@pytest.mark.parametrize("data", [
    b"", b"\x05\x00", bytes(range(256)) * 16,  # fixed bytes: random ones break pytest -n
    make_ns2({"00.txt": b"abc"})[:9],            # the table is cut off
    make_ns2({"00.txt": b"abc"})[:-1],           # the last file runs past the end
    struct.pack("<I", 0xFFFFFFF0) + b'"a"',      # a table larger than the file
    make_ns2({"00.txt": b"abc"}).replace(b"e", b"x", 1),
])
def test_a_table_that_makes_no_sense_is_refused(tmp_path, data):
    (tmp_path / "00.ns2").write_bytes(data)
    with pytest.raises(Ns2Error, match="may be encrypted"):
        open_archive(tmp_path / "00.ns2")


@pytest.mark.parametrize("table", [
    b'"00.txt' + struct.pack("<I", 0),   # no closing quote
    b'00.txt"' + struct.pack("<I", 0),   # no opening quote
])
def test_a_missing_quote_in_the_table_is_refused(tmp_path, table):
    (tmp_path / "00.ns2").write_bytes(struct.pack("<I", 4 + len(table) + 1) + table + b"e")
    with pytest.raises(Ns2Error, match="the file table is broken"):
        open_archive(tmp_path / "00.ns2")


def test_a_file_cut_short_after_opening_is_refused(tmp_path):
    path = tmp_path / "00.ns2"
    path.write_bytes(make_ns2({"00.txt": b"abc"}))
    archive = open_archive(path)
    path.write_bytes(path.read_bytes()[:-1])
    with pytest.raises(Ns2Error, match="00.txt is outside the file"):
        archive.read("00.txt")
