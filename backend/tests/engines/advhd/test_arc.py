"""The AdvHD ARC container: header, UTF-16LE index, byte-rotated script payloads."""

import struct
from pathlib import Path

import pytest

from app.engines.advhd.arc import (
    ArcEntry, ArcFormatError, decrypt, encrypt, is_arc, is_script_file, list_names, parse_arc, read_arc, write_arc,
)


def build(entries, count=None, index_size=None):
    """An archive from (name, raw bytes) pairs, encrypting scripts as the engine does."""
    idx, body, off = b"", b"", 0
    for name, data in entries:
        stored = encrypt(data) if is_script_file(name) else data
        idx += struct.pack("<II", len(stored), off) + name.encode("utf-16-le") + b"\x00\x00"
        body += stored
        off += len(stored)
    return struct.pack("<II", len(entries) if count is None else count,
                       len(idx) if index_size is None else index_size) + idx + body


def test_a_script_entry_is_decrypted_and_a_media_entry_is_not(tmp_path):
    script, media = b"\x00\x01script bytes", b"PNGDATA"
    path = tmp_path / "Rio.arc"
    path.write_bytes(build([("a.ws2", script), ("pic.png", media)]))
    assert is_arc(path) is True
    assert read_arc(path) == [ArcEntry("a.ws2", script), ArcEntry("pic.png", media)]


def test_parse_arc_reads_bytes_as_read_arc_reads_the_file(tmp_path):
    """The job reads an archive's bytes itself (the backup while a patch is installed), so the reader is split in two."""
    raw = build([("a.ws2", b"\x00\x01script bytes"), ("pic.png", b"PNGDATA")])
    path = tmp_path / "Rio.arc"
    path.write_bytes(raw)
    assert parse_arc(raw, "Rio.arc") == read_arc(path) == [ArcEntry("a.ws2", b"\x00\x01script bytes"),
                                                           ArcEntry("pic.png", b"PNGDATA")]
    with pytest.raises(ArcFormatError, match="Rio1.arc.tsumugi-orig is too small"):
        parse_arc(b"\x01\x02", "Rio1.arc.tsumugi-orig")  # the label names the file the bytes came from


def test_an_unmodified_archive_rebuilds_byte_for_byte(tmp_path):
    """The build repacks an archive it only partly translated, so the untouched entries must survive exactly."""
    entries = [("a.ws2", b"\x16\x00\x00\x64"), ("b.ws2", b"x" * 300), ("c.png", b"\x89PNG")]
    original = build(entries)
    path = tmp_path / "Scn.arc"
    path.write_bytes(original)
    target = tmp_path / "out.arc"
    write_arc(target, read_arc(path))
    assert target.read_bytes() == original


def test_a_header_that_overruns_the_file_is_refused(tmp_path):
    path = tmp_path / "bad.arc"
    path.write_bytes(struct.pack("<II", 2, 10_000) + b"\x00" * 4)
    with pytest.raises(ArcFormatError, match="index size"):
        read_arc(path)


def test_an_entry_past_the_end_of_the_file_is_refused(tmp_path):
    idx = struct.pack("<II", 9_999, 0) + "a.ws2".encode("utf-16-le") + b"\x00\x00"
    path = tmp_path / "bad.arc"
    path.write_bytes(struct.pack("<II", 1, len(idx)) + idx + b"short")
    with pytest.raises(ArcFormatError, match="past the end"):
        read_arc(path)


def test_a_name_with_no_terminator_is_refused(tmp_path):
    idx = struct.pack("<II", 1, 0) + "a.ws2".encode("utf-16-le")  # no NUL NUL
    path = tmp_path / "bad.arc"
    path.write_bytes(struct.pack("<II", 1, len(idx)) + idx)
    with pytest.raises(ArcFormatError, match="name"):
        read_arc(path)


def test_a_file_too_small_for_a_header_is_refused(tmp_path):
    path = tmp_path / "tiny.arc"
    path.write_bytes(b"\x01\x02")
    assert is_arc(path) is False
    with pytest.raises(ArcFormatError):
        read_arc(path)


def test_an_empty_archive_reads_as_no_entries(tmp_path):
    path = tmp_path / "empty.arc"
    path.write_bytes(struct.pack("<II", 0, 0))
    assert read_arc(path) == []


def test_is_arc_is_false_for_a_png_and_for_a_missing_file(tmp_path):
    png = tmp_path / "x.arc"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16)
    assert is_arc(png) is False
    assert is_arc(tmp_path / "nope.arc") is False


def test_the_rotation_is_its_own_inverse():
    data = bytes(range(256))
    assert decrypt(encrypt(data)) == data
    assert encrypt(b"\x62") == b"\x89"  # 'b' -> 0x89, the rotate left by two


def test_a_header_whose_first_name_never_ends_is_not_an_arc(tmp_path):
    """A file that only happens to end in .arc: the header numbers fit, but no name ends inside the index."""
    path = tmp_path / "x.arc"
    path.write_bytes(struct.pack("<IIII", 1, 12, 0, 0) + b"A\x00A\x00" + b"\x00" * 16)
    assert is_arc(path) is False


def test_a_duplicate_name_is_refused(tmp_path):
    path = tmp_path / "dup.arc"
    path.write_bytes(build([("a.ws2", b"1"), ("A.WS2", b"2")]))
    with pytest.raises(ArcFormatError, match="twice"):
        read_arc(path)


def test_list_names_reads_only_the_index(tmp_path, monkeypatch):
    path = tmp_path / "Chip0.arc"
    path.write_bytes(build([("a.png", b"x" * 1000), ("b.ws2", b"s")]))
    assert list_names(path) == [e.name for e in read_arc(path)] == ["a.png", "b.ws2"]
    monkeypatch.setattr(Path, "read_bytes", lambda self: pytest.fail(f"list_names read all of {self.name}"))
    assert list_names(path) == ["a.png", "b.ws2"]


def test_list_names_refuses_what_read_arc_refuses(tmp_path):
    path = tmp_path / "bad.arc"
    path.write_bytes(struct.pack("<II", 2, 10_000) + b"\x00" * 4)
    with pytest.raises(ArcFormatError, match="index size"):
        list_names(path)


def test_an_index_bigger_than_its_entries_could_need_is_refused(tmp_path):
    """A header claiming a huge index would make `list_names` read it whole before `_index` rejects it."""
    path = tmp_path / "huge.arc"
    body = b"\x00" * 8_000
    path.write_bytes(struct.pack("<II", 1, 8 + len(body)) + body)  # index_size = file size - 8, far over the cap
    assert is_arc(path) is False
    with pytest.raises(ArcFormatError, match="is larger than"):
        list_names(path)
    with pytest.raises(ArcFormatError, match="is larger than"):
        read_arc(path)


def test_list_names_never_reads_past_the_cap(tmp_path, monkeypatch):
    """The cap is count * (8 + 2*260 + 2): a real index may not exceed it, so nothing more is ever read."""
    from app.engines.advhd import arc

    cap = 1 * (8 + 2 * 260 + 2)
    path = tmp_path / "big.arc"
    path.write_bytes(struct.pack("<II", 1, 4_000) + b"\x00" * 8_000)
    read = []
    original = Path.open

    class Spy:
        def __init__(self, real):
            self.real = real

        def read(self, n=-1):
            read.append(n)
            return self.real.read(n)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return self.real.__exit__(*exc)

    monkeypatch.setattr(Path, "open", lambda self, *a, **k: Spy(original(self, *a, **k)))
    with pytest.raises(ArcFormatError, match="is larger than"):
        arc.list_names(path)
    assert sum(n for n in read if n > 0) <= 8 + cap
