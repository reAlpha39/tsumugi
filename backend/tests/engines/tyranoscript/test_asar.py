import struct

import pytest

from app.engines.tyranoscript.asar import AsarError, open_archive
from tests.engines.tyranoscript.helpers import make_asar, pack_asar

FILES = {"index.html": b"<html>", "data/scenario/序章.ks": "あ".encode(), "data/empty.txt": b""}
DEEP = b'{"files":{"a":' * 100_000 + b"{}" + b"}}" * 100_000


def test_every_file_reads_back(tmp_path):
    (tmp_path / "app.asar").write_bytes(make_asar(FILES))
    archive = open_archive(tmp_path / "app.asar")
    assert {name: archive.read(name) for name in archive.entries} == FILES


def test_a_file_kept_outside_the_archive_is_named(tmp_path):
    (tmp_path / "app.asar").write_bytes(make_asar({**FILES, "data/a.ks": b"x"}, unpacked=["data/a.ks"]))
    archive = open_archive(tmp_path / "app.asar")
    assert archive.read("index.html") == b"<html>"
    with pytest.raises(AsarError, match="data/a.ks is kept outside the archive"):
        archive.read("data/a.ks")


def test_a_file_outside_the_archive_may_be_bigger_than_it(tmp_path):
    table = b'{"files":{"big.dll":{"size":999999,"unpacked":true},"d":{"unpacked":true,"files":{}}}}'
    (tmp_path / "app.asar").write_bytes(pack_asar(table))
    assert list(open_archive(tmp_path / "app.asar").entries) == ["big.dll"]


@pytest.mark.parametrize("data", [
    b"", b"\x04\x00\x00\x00", pytest.param(bytes(range(256)) * 16, id="random bytes"),
    make_asar(FILES)[:40],                                   # the table is cut off
    make_asar(FILES)[:-1],                                   # the last file runs past the end
    struct.pack("<IIII", 4, 0xFFFFFFF0, 0xFFFFFFEC, 9) + b"{}",
    make_asar(FILES).replace(b'"offset":"0"', b'"offset":"x"'),
    make_asar(FILES).replace(b'{"files"', b'["files"', 1),
    pack_asar(b'{"files":[]}'),
    pack_asar(b'{"files":{"a":1}}'),
    pack_asar(b'{"files":{"a":{"offset":"0","size":-1}}}'),
    pack_asar(b'{"files":{"a":{"offset":"-1","size":0}}}'),
    pack_asar(b'{"files":{"a":{"offset":"0","size":true}}}', b"x"),
    pytest.param(pack_asar(DEEP), id="nested-too-deep"),  # without an id, pytest names the test after the bytes
])
def test_a_table_that_makes_no_sense_is_refused(tmp_path, data):
    (tmp_path / "app.asar").write_bytes(data)
    with pytest.raises(AsarError, match="cannot be read"):
        open_archive(tmp_path / "app.asar")


def test_a_symlink_does_not_stop_the_archive_from_opening(tmp_path):
    table = b'{"files":{"node_modules":{"files":{"a":{"link":"lib/a"}}},"a.js":{"offset":"0","size":1}}}'
    (tmp_path / "app.asar").write_bytes(pack_asar(table, b"x"))
    archive = open_archive(tmp_path / "app.asar")
    assert archive.read("a.js") == b"x"
    with pytest.raises(AsarError, match="node_modules/a is kept outside the archive or is a link"):
        archive.read("node_modules/a")
