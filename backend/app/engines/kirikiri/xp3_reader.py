"""Pure-Python reader for unencrypted Kirikiri XP3 archives.

Archives come from the user's game folder, so every size and offset read from
one is checked against the data actually present before it is used.
"""

import os
import struct
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

MAGIC = b"XP3\r\n \n\x1a\x8b\x67\x01"
_V2_CUSHION_OFFSET = 0x17
_V2_CUSHION_FLAG = 0x80
_CHUNK_HEADER = struct.Struct("<4sQ")  # name, body size
_INFO = struct.Struct("<IQQH")  # flags, orig size, packed size, name length in UTF-16 code units
_SEGM = struct.Struct("<IQQQ")  # flags (bit 0 = zlib), offset, orig size, packed size
_ADLR = struct.Struct("<I")
# Deflate cannot expand data by more than ~1032x, so a larger declared size is corrupt.
_ZLIB_MAX_RATIO = 1032


class Xp3FormatError(Exception):
    """The file is not a readable, unencrypted XP3 archive."""


@dataclass(frozen=True)
class Xp3Segment:
    compressed: bool
    offset: int
    orig_size: int
    packed_size: int


@dataclass(frozen=True)
class Xp3Entry:
    name: str  # "/" separators
    segments: tuple[Xp3Segment, ...]
    checksum: int | None = None  # adler32 of the file's plain contents, as the archive stores it


def read_index(path: Path) -> list[Xp3Entry]:
    with path.open("rb") as f:
        file_size = os.fstat(f.fileno()).st_size
        if _read_at(f, 0, len(MAGIC), file_size) != MAGIC:
            raise Xp3FormatError("not an XP3 archive (bad magic)")
        (index_offset,) = struct.unpack("<Q", _read_at(f, len(MAGIC), 8, file_size))
        if index_offset == _V2_CUSHION_OFFSET:
            flag, _, index_offset = struct.unpack("<BQQ", _read_at(f, _V2_CUSHION_OFFSET, 17, file_size))
            if flag != _V2_CUSHION_FLAG:
                raise Xp3FormatError(f"unexpected version-2 header flag {flag:#x}")
        index = _read_index_block(f, index_offset, file_size)
    return [_parse_file(body, file_size) for name, body in _chunks(index) if name == b"File"]


def read_entry(path: Path, entry: Xp3Entry) -> bytes:
    with path.open("rb") as f:
        file_size = os.fstat(f.fileno()).st_size
        parts = []
        for seg in entry.segments:
            data = _read_at(f, seg.offset, seg.packed_size, file_size)
            if seg.compressed:
                data = _inflate(data, seg.orig_size, entry.name)
            elif len(data) != seg.orig_size:
                raise Xp3FormatError(f"{entry.name}: raw segment stores {len(data)} bytes, declares {seg.orig_size}")
            parts.append(data)
    return b"".join(parts)


def _read_at(f: BinaryIO, offset: int, size: int, file_size: int) -> bytes:
    if offset + size > file_size:
        raise Xp3FormatError(f"truncated archive: {size} bytes at offset {offset} past its end ({file_size})")
    f.seek(offset)
    data = f.read(size)
    if len(data) != size:
        raise Xp3FormatError(f"truncated read at offset {offset}")
    return data


def _inflate(data: bytes, size: int, what: str) -> bytes:
    if size > len(data) * _ZLIB_MAX_RATIO + 64:
        raise Xp3FormatError(f"{what}: declared size {size} is impossible for {len(data)} compressed bytes")
    d = zlib.decompressobj()
    try:
        out = d.decompress(data, size + 1)  # +1 so excess output shows up as a size mismatch
    except zlib.error as e:
        raise Xp3FormatError(f"{what}: bad zlib data: {e}") from e
    if len(out) != size or not d.eof:
        raise Xp3FormatError(f"{what}: inflated size does not match declared {size}")
    return out


def _read_index_block(f: BinaryIO, offset: int, file_size: int) -> bytes:
    flag = _read_at(f, offset, 1, file_size)[0]
    if flag == 0:
        (size,) = struct.unpack("<Q", _read_at(f, offset + 1, 8, file_size))
        return _read_at(f, offset + 9, size, file_size)
    if flag == 1:
        packed, size = struct.unpack("<QQ", _read_at(f, offset + 1, 16, file_size))
        return _inflate(_read_at(f, offset + 17, packed, file_size), size, "index")
    raise Xp3FormatError(f"unsupported index encoding {flag:#x}")


def _chunks(data: bytes) -> Iterator[tuple[bytes, bytes]]:
    pos = 0
    while pos < len(data):
        if pos + _CHUNK_HEADER.size > len(data):
            raise Xp3FormatError("truncated chunk header in index")
        name, size = _CHUNK_HEADER.unpack_from(data, pos)
        pos += _CHUNK_HEADER.size
        if size > len(data) - pos:
            raise Xp3FormatError(f"chunk {name!r} overruns its parent ({size} bytes)")
        yield name, data[pos:pos + size]
        pos += size


def _parse_file(body: bytes, file_size: int) -> Xp3Entry:
    name, segments, checksum = None, None, None
    for sub, data in _chunks(body):  # unknown sub-chunks are skipped
        if sub == b"info":
            name = _parse_info(data)
        elif sub == b"segm":
            segments = _parse_segm(data, file_size)
        elif sub == b"adlr" and len(data) == _ADLR.size:
            (checksum,) = _ADLR.unpack(data)
    if name is None or segments is None:
        raise Xp3FormatError("File chunk lacks an info or segm sub-chunk")
    return Xp3Entry(name, segments, checksum)


def _parse_info(data: bytes) -> str:
    if len(data) < _INFO.size:
        raise Xp3FormatError("truncated info sub-chunk")
    *_, name_len = _INFO.unpack_from(data)
    raw = data[_INFO.size:_INFO.size + name_len * 2]
    if len(raw) != name_len * 2:
        raise Xp3FormatError("info name runs past its sub-chunk")
    try:
        name = raw.decode("utf-16-le")
    except UnicodeDecodeError as e:
        raise Xp3FormatError(f"entry name is not valid UTF-16: {e}") from e
    return name.replace("\\", "/")


def _parse_segm(data: bytes, file_size: int) -> tuple[Xp3Segment, ...]:
    if len(data) % _SEGM.size:
        raise Xp3FormatError(f"segm sub-chunk size {len(data)} is not a multiple of {_SEGM.size}")
    segments = []
    for flags, offset, orig, packed in _SEGM.iter_unpack(data):
        if offset + packed > file_size:
            raise Xp3FormatError(f"segment at {offset} ({packed} bytes) runs past the archive end ({file_size})")
        segments.append(Xp3Segment(bool(flags & 1), offset, orig, packed))
    return tuple(segments)
