"""AdvHD (WillPlus) ARC archives: a flat container with a UTF-16LE index and byte-rotated script payloads.

Header: `[uint32 count][uint32 index_size]`. Then per entry `[uint32 size][uint32 offset][UTF-16LE name][NUL NUL]`,
with payloads starting at `8 + index_size`. `.ws2` and `.json` payloads are rotated (`b >> 2 | b << 6` to read,
`b << 2 | b >> 6` to write); everything else is stored raw. An unmodified archive rebuilt by `write_arc` is
byte-identical to the original (measured on a real game's `Scn.arc` and `Rio.arc`).

Archives come from the user's game folder, so every size and offset is checked against the data actually present
before it is used: a wrong guess here reads a gigabyte into memory or walks off the end.
"""

import struct
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

_HEADER = struct.Struct("<II")
_ENTRY = struct.Struct("<II")
_MIN_ENTRY = _ENTRY.size + 4  # size, offset, a one-character name and its NUL NUL
_NAME_PROBE = 2 * 260  # bytes of the first name `is_arc` looks at: a Windows path is at most 260 characters
_MAX_ENTRY = _ENTRY.size + _NAME_PROBE + 2  # size, offset, a 260-character name and its NUL NUL
_SCRIPTS = frozenset({".ws2", ".json"})
_READ = bytes(((b >> 2) | (b << 6)) & 0xFF for b in range(256))
_WRITE = bytes(((b << 2) | (b >> 6)) & 0xFF for b in range(256))


class ArcFormatError(Exception):
    """The file is not a readable ARC archive."""


@dataclass(frozen=True)
class ArcEntry:
    name: str
    data: bytes  # decoded: the rotation already undone for a script


def is_script_file(name: str) -> bool:
    return Path(name).suffix.lower() in _SCRIPTS


def decrypt(data: bytes) -> bytes:
    return data.translate(_READ)


def encrypt(data: bytes) -> bytes:
    return data.translate(_WRITE)


def is_arc(path: Path) -> bool:
    """True when the header parses and the first entry's name ends inside the index. At most 536 bytes are read, so a
    500 MB media archive is never read whole, and an unrelated file that only ends in `.arc` almost never passes."""
    try:
        size = path.stat().st_size
        with path.open("rb") as f:
            head = f.read(_HEADER.size + _ENTRY.size + _NAME_PROBE)
    except OSError:
        return False
    if len(head) < _HEADER.size + _MIN_ENTRY:
        return False
    count, index_size = _HEADER.unpack_from(head)
    if count == 0 or index_size < count * _MIN_ENTRY or _HEADER.size + index_size > size:
        return False
    if index_size > count * _MAX_ENTRY:  # a header claiming more than its entries could need is not this container
        return False
    name = head[_HEADER.size + _ENTRY.size:_HEADER.size + min(index_size, _ENTRY.size + _NAME_PROBE)]
    return any(name[i:i + 2] == b"\x00\x00" for i in range(2, len(name) - 1, 2))


def _index(head: bytes, file_size: int, label: str) -> tuple[int, list[tuple[str, int, int]]]:
    """The payload base and `(name, size, offset)` per entry. `head` holds the header and the whole index; every entry
    is checked against `file_size` before anyone reads it, and a name may not repeat (case-insensitive, as Windows)."""
    if len(head) < _HEADER.size:
        raise ArcFormatError(f"{label} is too small to be an ARC archive")
    count, index_size = _HEADER.unpack_from(head, 0)
    if index_size > count * _MAX_ENTRY:
        raise ArcFormatError(
            f"{label}: index size {index_size} is larger than {count} entries can need ({count * _MAX_ENTRY})"
        )
    base = _HEADER.size + index_size
    if base > file_size or base > len(head):
        raise ArcFormatError(f"{label}: index size {index_size} runs past the end of the file")
    found: list[tuple[str, int, int]] = []
    seen: set[str] = set()
    pos = _HEADER.size
    for _ in range(count):
        if pos + _ENTRY.size > base:
            raise ArcFormatError(f"{label}: the index ends before its {count} entries")
        size, offset = _ENTRY.unpack_from(head, pos)
        pos += _ENTRY.size
        end = pos
        while end + 1 < base and head[end:end + 2] != b"\x00\x00":
            end += 2
        if end + 1 >= base:
            raise ArcFormatError(f"{label}: an entry name has no terminator")
        try:
            name = head[pos:end].decode("utf-16-le")
        except UnicodeDecodeError as e:
            raise ArcFormatError(f"{label}: an entry name is not UTF-16") from e
        pos = end + 2
        if base + offset + size > file_size:
            raise ArcFormatError(f"{label}: entry {name!r} runs past the end of the file")
        if name.lower() in seen:
            raise ArcFormatError(f"{label}: entry {name!r} appears twice")
        seen.add(name.lower())
        found.append((name, size, offset))
    if pos != base:
        raise ArcFormatError(f"{label}: the index size does not match its entries")
    return base, found


def list_names(path: Path) -> list[str]:
    """Entry names in archive order. Only the header and the index are read, never a payload, so asking a 500 MB media
    archive what it holds costs its index."""
    try:
        size = path.stat().st_size
        with path.open("rb") as f:
            head = f.read(_HEADER.size)
            if len(head) == _HEADER.size:
                count, index_size = _HEADER.unpack(head)
                if index_size > count * _MAX_ENTRY:  # read no more than the entries could need; `_index` names it
                    head += f.read(min(count * _MAX_ENTRY, size))
                else:
                    head += f.read(min(index_size, size))  # never more than the file holds
    except OSError as e:
        raise ArcFormatError(f"cannot read {path.name}: {e}") from e
    return [name for name, _, _ in _index(head, size, path.name)[1]]


def read_bytes(path: Path) -> bytes:
    """The whole file, with the message `read_arc` gives for a file it cannot read."""
    try:
        return path.read_bytes()
    except OSError as e:
        raise ArcFormatError(f"cannot read {path.name}: {e}") from e


def parse_arc(raw: bytes, label: str) -> list[ArcEntry]:
    """Every entry in archive order, payloads decoded. `label` names the file the bytes came from in every error, since
    the caller may hold the bytes of a backup rather than of the archive it is extracting."""
    base, found = _index(raw, len(raw), label)
    entries = []
    for name, size, offset in found:
        data = raw[base + offset:base + offset + size]
        entries.append(ArcEntry(name, decrypt(data) if is_script_file(name) else data))
    return entries


def read_arc(path: Path) -> list[ArcEntry]:
    """Every entry in archive order, payloads decoded."""
    return parse_arc(read_bytes(path), path.name)


def write_arc(target: Path, entries: Sequence[ArcEntry]) -> None:
    """The entries in the order given, scripts re-encrypted. An unmodified archive comes out byte-identical."""
    index, body, offset = bytearray(), bytearray(), 0
    for entry in entries:
        stored = encrypt(entry.data) if is_script_file(entry.name) else entry.data
        index += _ENTRY.pack(len(stored), offset)
        index += entry.name.encode("utf-16-le") + b"\x00\x00"
        body += stored
        offset += len(stored)
    target.write_bytes(_HEADER.pack(len(entries), len(index)) + bytes(index) + bytes(body))
