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
