import struct
import zlib

import pytest

from app.engines.kirikiri.xp3_reader import (
    Xp3Entry,
    Xp3FormatError,
    Xp3Segment,
    read_entry,
    read_index,
)
from tests.helpers.xp3 import write_xp3


@pytest.mark.parametrize("v2", [False, True])
def test_roundtrip_files(tmp_path, v2):
    p = tmp_path / "data.xp3"
    write_xp3(p, {"scenario/first.ks": b"abc", "image/bg.png": b"\x89PNG"}, v2_header=v2)
    entries = {e.name: e for e in read_index(p)}
    assert read_entry(p, entries["scenario/first.ks"]) == b"abc"


def test_multi_segment_and_unknown_chunks(tmp_path):  # Review Focus 5
    p = tmp_path / "data.xp3"
    write_xp3(p, {"a.ks": [b"hello ", b"world"]}, extra_chunks={b"hnfn": b"\x00" * 12, b"eliF": b"zz"})
    (e,) = read_index(p)
    assert len(e.segments) == 2 and read_entry(p, e) == b"hello world"


def test_raw_index(tmp_path):
    p = tmp_path / "d.xp3"
    write_xp3(p, {"a.ks": b"x"}, compress_index=False)
    assert [e.name for e in read_index(p)] == ["a.ks"]


def test_an_entry_keeps_the_checksum_its_archive_stores(tmp_path):
    p = tmp_path / "d.xp3"
    write_xp3(p, {"a.ks": b"hello"})
    assert read_index(p)[0].checksum == zlib.adler32(b"hello")


def test_an_entry_without_a_usable_checksum_still_reads(tmp_path):
    p = tmp_path / "d.xp3"
    write_xp3(p, {"a.ks": b"hello"}, compress_index=False)
    whole = struct.pack("<4sQI", b"adlr", 4, zlib.adler32(b"hello"))
    p.write_bytes(p.read_bytes().replace(whole, whole.replace(b"adlr", b"xxxx")))
    (e,) = read_index(p)
    assert e.checksum is None and read_entry(p, e) == b"hello"


def test_bad_magic(tmp_path):
    p = tmp_path / "d.xp3"; p.write_bytes(b"NOTXP3" * 10)
    with pytest.raises(Xp3FormatError):
        read_index(p)


def test_backslash_names_use_slashes(tmp_path):
    p = tmp_path / "d.xp3"
    write_xp3(p, {"scenario\\first.ks": b"x"})
    assert [e.name for e in read_index(p)] == ["scenario/first.ks"]


def test_truncated_archive(tmp_path):
    p = tmp_path / "d.xp3"
    write_xp3(p, {"a.ks": b"x"})
    p.write_bytes(p.read_bytes()[:-5])
    with pytest.raises(Xp3FormatError):
        read_index(p)


@pytest.mark.parametrize("marker, field_offset", [
    (b"hnfn", 4),       # top-level chunk size overruns the index
    (b"segm", 12 + 4),  # segment offset points past the end of the file
])
def test_corrupt_sizes_in_index(tmp_path, marker, field_offset):
    p = tmp_path / "d.xp3"
    write_xp3(p, {"a.ks": b"x"}, compress_index=False, extra_chunks={b"hnfn": b""})
    data = bytearray(p.read_bytes())
    at = data.index(marker) + field_offset
    data[at:at + 8] = struct.pack("<Q", 2**63)
    p.write_bytes(bytes(data))
    with pytest.raises(Xp3FormatError):
        read_index(p)


@pytest.mark.parametrize("segment", [
    Xp3Segment(compressed=False, offset=2**63, orig_size=1, packed_size=1),
    Xp3Segment(compressed=False, offset=0, orig_size=2**64 - 1, packed_size=2**64 - 1),
    Xp3Segment(compressed=True, offset=0, orig_size=2**64 - 1, packed_size=4),  # impossible inflate size
    Xp3Segment(compressed=True, offset=0, orig_size=3, packed_size=4),  # not zlib data
])
def test_bad_segment_raises(tmp_path, segment):
    p = tmp_path / "d.xp3"
    write_xp3(p, {"a.ks": b"abc"})
    with pytest.raises(Xp3FormatError):
        read_entry(p, Xp3Entry("a.ks", (segment,)))
