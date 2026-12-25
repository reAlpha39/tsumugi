import hashlib
import json
import os
import re
import struct

import pytest

from app.engines.tyranoscript import asar
from app.engines.tyranoscript.asar import AsarError, is_rewrite_of, open_archive, rewrite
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


GAME = {"data/scenario/a.ks": b"old", "data/scenario/b.ks": b"bee", "index.html": b"<html>"}
CHANGED = {"data/scenario/a.ks": b"a much longer text", "data/scenario/b.ks": b"", "tsumugi.json": b"{}"}


def _rewritten(tmp_path, files=CHANGED, data=None):
    source, target = tmp_path / "app.asar", tmp_path / "new.asar"
    source.write_bytes(make_asar(GAME) if data is None else data)
    return source, target, rewrite(source, files, target)


def test_a_rewrite_keeps_the_old_bytes_and_appends_the_new_files(tmp_path):
    source, target, digest = _rewritten(tmp_path)
    archive = open_archive(target)
    assert {name: archive.read(name) for name in archive.entries} == {**GAME, **CHANGED}
    old_bytes = source.read_bytes()[open_archive(source).start:]
    assert target.read_bytes()[archive.start:] == old_bytes + b"".join(CHANGED.values())
    assert digest == hashlib.sha256(target.read_bytes()).hexdigest()
    assert source.read_bytes() == make_asar(GAME)


def _table(path):
    data = path.read_bytes()
    return json.loads(data[16:16 + struct.unpack_from("<I", data, 12)[0]].decode())


def test_a_rewrite_keeps_what_the_table_says(tmp_path):
    table = ('{"files":{"z.exe":{"size":1,"offset":"0","executable":true},"big.dll":{"size":9,"unpacked":true},'
             '"ln":{"link":"z.exe"},"data":{"files":{"序章.ks":{"offset":"1","size":1,"executable":true}}}}}')
    source, target, _ = _rewritten(tmp_path, {"data/序章.ks": "新".encode()}, pack_asar(table.encode(), b"xy"))
    expected = _table(source)
    expected["files"]["data"]["files"]["序章.ks"].update(offset="2", size=3)
    assert json.dumps(_table(target)) == json.dumps(expected)  # as text, so the order of the keys counts
    assert "序章".encode() in target.read_bytes()


@pytest.mark.parametrize(("mark", "value"), [("unpacked", True), ("link", "b")])
def test_a_file_stored_another_way_is_not_patched(tmp_path, mark, value):
    node = {"offset": "0", "size": 1, mark: value}
    table = {"files": {"data": {"files": {"a.ks": node}}, "b": {"offset": "0", "size": 1}}}
    data = pack_asar(json.dumps(table).encode(), b"x")
    message = f"data/a.ks is stored in a way Tsumugi cannot patch ({mark})"
    with pytest.raises(AsarError, match=re.escape(message)):
        _rewritten(tmp_path, {"data/a.ks": b"y"}, data)
    assert not (tmp_path / "new.asar").exists()
    _, target, _ = _rewritten(tmp_path, {"b": b"y"}, data)
    assert open_archive(target).read("b") == b"y"


# What Electron's own packer (`@electron/asar`) writes for each of these files.
_PATCHED = "87a13111be8e3d8a48d45c45db8c98fa2801e4ef7c1abb7ad10909607d1124f5"
_NOTHING = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
_FOUR_MB = "bb9f8df61474d25e71fa00722318cd387396ca1736605e1248821cc0de3d3af8"
_ONE_MORE = "95e441ca65cd41fa01b2a71799e79fd60db59ed34f13af32a91e85f90378676c"
_ONE_ZERO = "6e340b9cffb37a989ca544e6bb780a2c78901d3fb33738768511a30617afa01d"


def _hashed_archive() -> bytes:
    old = {"algorithm": "SHA256", "hash": "0", "blockSize": 4194304, "blocks": ["0"]}
    table = {"files": {"data": {"files": {"a.ks": {"offset": "0", "size": 1, "integrity": old}}},
                       "b": {"offset": "0", "size": 1, "integrity": old}}}
    return pack_asar(json.dumps(table).encode(), b"x")


@pytest.mark.parametrize(("data", "digest", "blocks"), [
    (b"THE PATCHED TEXT\n", _PATCHED, [_PATCHED]),
    (b"", _NOTHING, [_NOTHING]),
    (bytes(4 << 20), _FOUR_MB, [_FOUR_MB]),
    (bytes((4 << 20) + 1), _ONE_MORE, [_FOUR_MB, _ONE_ZERO]),
], ids=["a script", "nothing", "4 MiB", "a byte more"])
def test_a_changed_file_gets_a_new_hash_when_it_had_one(tmp_path, data, digest, blocks):
    source, target, _ = _rewritten(tmp_path, {"data/a.ks": data, "tsumugi.json": b"{}"}, _hashed_archive())
    old, new = _table(source)["files"], _table(target)["files"]
    assert new["data"]["files"]["a.ks"]["integrity"] == {
        "algorithm": "SHA256", "hash": digest, "blockSize": 4194304, "blocks": blocks}
    assert new["b"] == old["b"]
    assert "integrity" not in new["tsumugi.json"]


def test_only_a_rewrite_of_the_original_counts_as_one(tmp_path):
    source, target, _ = _rewritten(tmp_path)
    original = open_archive(source)
    assert is_rewrite_of(open_archive(target), original)
    repacked = tmp_path / "repacked.asar"
    repacked.write_bytes(make_asar({**GAME, **CHANGED}))
    assert not is_rewrite_of(open_archive(repacked), original)
    repacked.write_bytes(make_asar({"index.html": b"<html>"}))
    assert not is_rewrite_of(open_archive(repacked), original)


def test_a_file_kept_outside_stays_outside(tmp_path):
    (tmp_path / "app.asar").write_bytes(make_asar(GAME, unpacked=["index.html"]))
    (tmp_path / "packed.asar").write_bytes(make_asar(GAME))
    outside, inside = open_archive(tmp_path / "app.asar"), open_archive(tmp_path / "packed.asar")
    assert is_rewrite_of(outside, outside)
    assert not is_rewrite_of(inside, outside)
    assert not is_rewrite_of(outside, inside)


def test_a_target_that_does_not_read_back_is_refused(tmp_path, monkeypatch):
    def damage(_):
        with (tmp_path / "new.asar").open("r+b") as file:
            file.seek(-1, os.SEEK_END)
            file.write(b"!")

    monkeypatch.setattr(asar.os, "fsync", damage)
    with pytest.raises(AsarError, match="new.asar does not read back"):
        _rewritten(tmp_path)
