"""NScripter2's `.ns2` archive: read the table, then any one file.

Layout: a uint32 header size (counting itself and the closing byte), then per file `"`, the name in cp932, `"` and a
uint32 size, then the byte `e`. The payloads follow in table order. The bytes come from a user's game folder: a
malformed file gives `Ns2Error`.
"""

from __future__ import annotations

import struct
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

_SIZE = struct.Struct("<I")


class Ns2Error(ValueError):
    def __init__(self, what: str):
        super().__init__(f"{what}; the archive may be encrypted")


@dataclass(frozen=True)
class Archive:
    path: Path
    entries: Mapping[str, tuple[int, int]]  # lower-case name to offset and size

    def read(self, name: str) -> bytes:
        offset, size = self.entries[name]
        with self.path.open("rb") as file:
            file.seek(offset)
            data = file.read(size)
        if len(data) != size:
            raise Ns2Error(f"{name} is outside the file")
        return data


def open_archive(path: Path) -> Archive:
    """Reads the table only: an archive can hold gigabytes of pictures and voices."""
    file_size = path.stat().st_size
    with path.open("rb") as file:
        head = file.read(_SIZE.size)
        header_size = _SIZE.unpack(head)[0] if len(head) == _SIZE.size else 0
        if not _SIZE.size < header_size <= file_size:
            raise Ns2Error("the header size makes no sense")
        table = file.read(header_size - _SIZE.size)
    return Archive(path, _entries(table, header_size, file_size))


def _entries(table: bytes, header_size: int, file_size: int) -> dict[str, tuple[int, int]]:
    entries: dict[str, tuple[int, int]] = {}
    position, offset, end = 0, header_size, len(table) - 1
    if table[end:] != b"e":
        raise Ns2Error("the file table has no end")
    while position < end:
        close = table.find(b'"', position + 1, end)
        size_end = close + 1 + _SIZE.size
        if table[position:position + 1] != b'"' or close < 0 or size_end > end:
            raise Ns2Error("the file table is broken")
        # Only the scripts' ASCII names matter, so an odd picture or voice name must not stop the import.
        name = table[position + 1:close].decode("cp932", errors="replace").lower()
        size = _SIZE.unpack_from(table, close + 1)[0]
        if offset + size > file_size:
            raise Ns2Error(f"{name} runs past the end of the file")
        entries[name] = (offset, size)
        position, offset = size_end, offset + size
    return entries
