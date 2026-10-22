"""Test-only XP3 writer, following the same format as app.engines.kirikiri.xp3_reader."""

import struct
import zlib
from pathlib import Path

MAGIC = b"XP3\r\n \n\x1a\x8b\x67\x01"
V1_HEADER_SIZE = len(MAGIC) + 8
V2_CUSHION_OFFSET = 0x17
V2_HEADER_SIZE = V2_CUSHION_OFFSET + 17


def _chunk(name: bytes, body: bytes) -> bytes:
    return name + struct.pack("<Q", len(body)) + body


def write_xp3(
    path: Path,
    files: dict[str, bytes | list[bytes]],
    *,
    v2_header: bool = False,
    compress_index: bool = True,
    extra_chunks: dict[bytes, bytes] | None = None,
) -> None:
    """A bytes value is one segment; a list writes one segment per element.
    Even-numbered segments are zlib-compressed, odd ones stored raw."""
    pos = V2_HEADER_SIZE if v2_header else V1_HEADER_SIZE
    data, index = bytearray(), bytearray()
    for name, content in files.items():
        parts = content if isinstance(content, list) else [content]
        segm, start = bytearray(), pos
        for i, part in enumerate(parts):
            compressed = i % 2 == 0
            stored = zlib.compress(part) if compressed else part
            segm += struct.pack("<IQQQ", int(compressed), pos, len(part), len(stored))
            data += stored
            pos += len(stored)
        whole = b"".join(parts)
        encoded = name.encode("utf-16-le")
        info = struct.pack("<IQQH", 0, len(whole), pos - start, len(encoded) // 2) + encoded
        index += _chunk(b"File", _chunk(b"info", info) + _chunk(b"segm", bytes(segm))
                        + _chunk(b"adlr", struct.pack("<I", zlib.adler32(whole))))
    for name, body in (extra_chunks or {}).items():
        index += _chunk(name, body)

    if v2_header:
        header = (MAGIC + struct.pack("<QI", V2_CUSHION_OFFSET, 1)
                  + struct.pack("<BQQ", 0x80, 0, pos))
    else:
        header = MAGIC + struct.pack("<Q", pos)
    if compress_index:
        packed = zlib.compress(bytes(index))
        block = struct.pack("<BQQ", 1, len(packed), len(index)) + packed
    else:
        block = struct.pack("<BQ", 0, len(index)) + bytes(index)
    path.write_bytes(header + bytes(data) + block)
