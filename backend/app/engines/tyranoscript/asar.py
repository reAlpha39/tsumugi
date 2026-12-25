"""Electron's `app.asar` archive: read the table, then any one file.

Layout: four little-endian uint32 (4, the header size `hs`, `hs - 4`, the JSON's length `n`), `n` bytes of UTF-8 JSON and
zeros up to a multiple of 4. A file's bytes start at `8 + hs` plus its offset. The JSON nests folders as
`{"files": {name: ...}}`. The bytes come from a user's game folder: a malformed table gives `AsarError`. The names in it
are only ever keys here, never a path on disk.

A patched archive keeps every byte of the original's files where it was, counted from where they start, and appends the
changed ones, so a gigabyte is copied but never unpacked.
"""

from __future__ import annotations

import hashlib
import json
import os
import struct
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from itertools import chain
from pathlib import Path

_HEADER = struct.Struct("<IIII")
_PICKLE = 4  # the first number is always the size of the second
_PIECE = 1 << 20
_MARKS = ("unpacked", "link")  # the bytes are elsewhere
_BLOCK = 4 << 20  # what Electron's packer uses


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
    start: int  # where the files' bytes start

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
    return _open(path)[1]


def _open(path: Path) -> tuple[dict, Archive]:
    """Also gives the JSON as read: a new table is made from it, because `entries` drops what it does not know."""
    file_size = path.stat().st_size
    with path.open("rb") as file:
        try:
            table, start = _read_table(file.read(_HEADER.size), file, file_size)
            tree = json.loads(table.decode("utf-8"))
            entries = dict(_entries(tree, "", start, file_size))
        except (ValueError, KeyError, RecursionError) as error:  # deep nesting is a RecursionError
            raise AsarError(f"the table of {path.name} cannot be read") from error
    return tree, Archive(path, entries, start)


def rewrite(source: Path, files: Mapping[str, bytes], target: Path) -> str:
    """Writes `target` as `source` with `files` in place or added, and gives its sha256.

    The caller removes a `target` that failed.
    """
    tree, original = _open(source)
    head = _new_head(tree, files, source.stat().st_size - original.start)
    digest = hashlib.sha256()
    with source.open("rb") as old, target.open("wb") as new:
        old.seek(original.start)
        for piece in chain([head], iter(lambda: old.read(_PIECE), b""), files.values()):
            digest.update(piece)
            new.write(piece)
        new.flush()
        os.fsync(new.fileno())
    _check(target, digest.hexdigest(), original, files)
    return digest.hexdigest()


def _new_head(tree: dict, files: Mapping[str, bytes], end: int) -> bytes:
    """The header and table with each of `files` placed after the `end` bytes the original's files take."""
    for name, data in files.items():
        *folders, last = name.split("/")
        folder = tree
        for part in folders:
            folder = folder["files"][part]
        node = folder["files"].setdefault(last, {})
        for mark in _MARKS:
            if node.get(mark):
                raise AsarError(f"{name} is stored in a way Tsumugi cannot patch ({mark})")
        node.update(offset=str(end), size=len(data))
        if "integrity" in node:
            node["integrity"] = _integrity(data)
        end += len(data)
    table = json.dumps(tree, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    padded = table + b"\0" * (-len(table) % 4)
    header_size = 8 + len(padded)
    return _HEADER.pack(_PICKLE, header_size, header_size - 4, len(table)) + padded


def _integrity(data: bytes) -> dict:
    """As Electron's packer writes it. An exe that checks hashes also checks the table (`electron.py`)."""
    blocks = [hashlib.sha256(data[at:at + _BLOCK]).hexdigest() for at in range(0, len(data) or 1, _BLOCK)]
    return {"algorithm": "SHA256", "hash": hashlib.sha256(data).hexdigest(), "blockSize": _BLOCK, "blocks": blocks}


def _check(target: Path, digest: str, original: Archive, files: Mapping[str, bytes]) -> None:
    """The disk, not what was meant to be written, is what the game will read."""
    with target.open("rb") as file:
        same = hashlib.file_digest(file, "sha256").hexdigest() == digest
    if same:
        patched = open_archive(target)
        same = is_rewrite_of(patched, original) and all(patched.read(name) == data for name, data in files.items())
    if not same:
        raise AsarError(f"{target.name} does not read back")


def is_rewrite_of(patched: Archive, original: Archive) -> bool:
    """Tells our patched archive from one the game's maker packed again: that one moves the files it did not change."""
    end = original.path.stat().st_size - original.start
    for name, old in original.entries.items():
        new = patched.entries.get(name)
        if new is None or (new.offset is None) != (old.offset is None):
            return False
        if old.offset is None:
            continue
        at = new.offset - patched.start
        if at < end and (at, new.size) != (old.offset - original.start, old.size):
            return False
    return True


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
