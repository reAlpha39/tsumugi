"""Electron's `app.asar` archive: read the table, then any one file.

Layout: four little-endian uint32 (4, the header size `hs`, `hs - 4`, the JSON's length `n`), `n` bytes of UTF-8 JSON and
zeros up to a multiple of 4. A file's bytes start at `8 + hs` plus its offset. The JSON nests folders as
`{"files": {name: ...}}`. The bytes come from a user's game folder: a malformed table gives `AsarError`. The names in it
are only ever keys here, never a path on disk.
"""

from __future__ import annotations

import json
import struct
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

_HEADER = struct.Struct("<IIII")
_PICKLE = 4  # the first number is always the size of the second


class AsarError(ValueError):
    pass


@dataclass(frozen=True)
class Entry:
    offset: int | None  # from the start of the archive; None: kept outside it, or a symlink
    size: int


@dataclass(frozen=True)
class Archive:
    path: Path
    entries: Mapping[str, Entry]  # "data/scenario/first.ks", letter case as stored

    def read(self, name: str) -> bytes:
        entry = self.entries[name]
        if entry.offset is None:
            raise AsarError(f"{name} is kept outside the archive or is a link")
        with self.path.open("rb") as file:
            file.seek(entry.offset)
            data = file.read(entry.size)
        if len(data) != entry.size:
            raise AsarError(f"{name} is outside the file")
        return data


def open_archive(path: Path) -> Archive:
    """Reads the table only: an archive can hold a gigabyte of pictures and voices."""
    file_size = path.stat().st_size
    with path.open("rb") as file:
        try:
            table, start = _read_table(file.read(_HEADER.size), file, file_size)
            entries = dict(_entries(json.loads(table.decode("utf-8")), "", start, file_size))
        except (ValueError, KeyError, RecursionError) as error:  # deep nesting is a RecursionError
            raise AsarError(f"the table of {path.name} cannot be read") from error
    return Archive(path, entries)


def _read_table(head: bytes, file, file_size: int) -> tuple[bytes, int]:
    """The JSON and the position the files start at."""
    if len(head) != _HEADER.size:
        raise ValueError("the header is cut off")
    pickle, header_size, payload_size, length = _HEADER.unpack(head)
    start = 8 + header_size
    if pickle != _PICKLE or payload_size != header_size - 4 or length > header_size - 8 or start > file_size:
        raise ValueError("the header makes no sense")
    return file.read(length), start


def _entries(folder: object, prefix: str, start: int, file_size: int) -> Iterator[tuple[str, Entry]]:
    if not isinstance(folder, dict) or not isinstance(folder["files"], dict):
        raise ValueError("a folder is not a folder")
    for name, node in folder["files"].items():
        if not isinstance(node, dict):
            raise ValueError("an entry is not an object")
        # A folder can be marked `unpacked` too, so it is told apart first.
        if "files" in node:
            yield from _entries(node, f"{prefix}{name}/", start, file_size)
        else:
            yield prefix + name, _entry(node, start, file_size)


def _entry(node: dict, start: int, file_size: int) -> Entry:
    if isinstance(node.get("link"), str):  # Electron's packer writes one for a node_modules symlink
        return Entry(None, 0)
    size = node["size"]
    if type(size) is not int or size < 0:  # a negative size would make `read` take the whole file
        raise ValueError("a size is not a size")
    if node.get("unpacked"):
        return Entry(None, size)
    offset = node["offset"]
    if not (isinstance(offset, str) and offset.isascii() and offset.isdigit()):
        raise ValueError("an offset is not a number")
    position = start + int(offset)
    if position + size > file_size:
        raise ValueError("a file runs past the end")
    return Entry(position, size)
