"""Pure-Python reader and writer for Yu-ris YPF archives.

Archives come from the user's game folder, so every size and offset read from
one is checked against the data actually present before it is used. Each entry's
payload is followed by a block of undocumented bytes that the engine needs; it is
carried through verbatim and never parsed, in both directions.

An entry's trailer describes its *compressed* stream: its second header word is
the stream's length in 1024-byte blocks, and the block after that header is a
digest of it by an unknown algorithm. So a trailer is only written back beside
bytes it was read with: an entry whose payload changed is re-compressed and gets
an empty trailer, because a stale trailer is provably wrong while an absent one
is merely unproven.
"""

import mmap
import os
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

MAGIC = b"YPF\x00"
# magic, version, entry count, directory size, then 16 unused zero bytes.
_HEADER = struct.Struct("<4sIii")
_HEADER_SIZE = 0x20
_ENTRY_HEAD = struct.Struct("<IB")  # name hash, obfuscated name length
_TAIL = struct.Struct("<BBIII")  # file type, packed flag, unpacked size, size, offset
_TAIL_SIZE = 0x12
# The stored name length is XORed with 0xFF, then swapped through this table. The table is a
# list of pairs, so the same call swaps and unswaps.
_SWAP_TABLE = bytes([0x03, 0x48, 0x06, 0x35, 0x0C, 0x10, 0x11, 0x19, 0x1C, 0x1E, 0x09, 0x0B, 0x0D, 0x13, 0x15,
                     0x1B, 0x20, 0x23, 0x26, 0x29, 0x2C, 0x2F, 0x2E, 0x32])
_SWAP_TABLE_500 = bytes([0x03, 0x0A, 0x06, 0x35, 0x09, 0x0B, 0x0C, 0x10, 0x0D, 0x13, 0x11, 0x18, 0x14, 0x2E, 0x15,
                         0x1B, 0x1C, 0x1E, 0x20, 0x23, 0x26, 0x29, 0x2C, 0x2F])  # version 500, the last one known


class YpfFormatError(Exception):
    """The file is not a readable YPF archive."""


class NotYpfError(YpfFormatError):
    """The file does not start as a YPF archive: a game may name a video `op.ypf`."""


@dataclass(frozen=True)
class YpfEntry:
    name: str  # "/" separators
    payload: bytes
    packed: bool
    trailer: bytes  # the undocumented block after the payload, carried verbatim
    file_type: int
    name_hash: int
    checksum: int
    stored: bytes = b""  # the payload exactly as the archive stores it: compressed when packed


@dataclass(frozen=True)
class YpfArchive:
    version: int
    key: int
    entries: list[YpfEntry]


@dataclass(frozen=True)
class _RawEntry:
    name_hash: int
    raw_name: bytes
    file_type: int
    packed: bool
    unpacked_size: int
    size: int
    offset: int
    checksum: int


def is_ypf(path: Path) -> bool:
    """Whether the file starts as a YPF archive, so a video named `op.ypf` is not one. No more is asked: a header our
    reader rejects must reach the extraction, which has GARbro and msg-tool to try."""
    try:
        with path.open("rb") as f:
            return f.read(len(MAGIC)) == MAGIC
    except OSError:
        return False


def read_names(path: Path) -> list[str]:
    """The entry names, from the header and directory alone: probing a game's archives for scripts
    must not read the payloads of a 1.6 GB one."""
    size = path.stat().st_size
    with path.open("rb") as f:
        head = f.read(_HEADER_SIZE)
        version, count, directory_size = _parse_header(head, size)
        directory = head + f.read(directory_size - _HEADER_SIZE)
    if len(directory) < directory_size:
        raise YpfFormatError(f"truncated archive: the directory needs {directory_size} bytes")
    raw = _parse_directory(directory, version, count, directory_size)
    key = _guess_key(raw)
    return [_decode_name(entry.raw_name, key) for entry in raw]


def read_ypf(path: Path) -> YpfArchive:
    data = path.read_bytes()
    version, count, directory_size = _parse_header(data)
    raw = _parse_directory(data, version, count, directory_size)
    key = _guess_key(raw)
    # Payloads are not stored in directory order, so a trailer runs to the next payload in file
    # order; the last one runs to the end of the file.
    starts = sorted({entry.offset for entry in raw})
    ends = {offset: (starts[i + 1] if i + 1 < len(starts) else len(data)) for i, offset in enumerate(starts)}
    return YpfArchive(version, key, [_build_entry(data, entry, key, ends[entry.offset]) for entry in raw])


def read_entry(path: Path, file_name: str) -> bytes | None:
    """The payload of the first entry with this file name, without reading the rest of a large archive."""
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
        version, count, directory_size = _parse_header(data)
        raw = _parse_directory(data[:directory_size], version, count, directory_size)
        key = _guess_key(raw)
        for entry in raw:
            if _decode_name(entry.raw_name, key).rsplit("/", 1)[-1].lower() == file_name:
                return _build_entry(data, entry, key, entry.offset + entry.size).payload
    return None


def _parse_header(data: bytes, size: int | None = None) -> tuple[int, int, int]:
    """`size` is the file's length, given when `data` holds only its first 32 bytes."""
    size = len(data) if size is None else size
    if data[:len(MAGIC)] != MAGIC:
        raise NotYpfError(f"not a YPF archive (bad magic {data[:len(MAGIC)]!r})")
    if size < _HEADER_SIZE or len(data) < _HEADER.size:
        raise YpfFormatError(f"truncated archive: {size} bytes is shorter than a YPF header")
    _, version, count, directory_size = _HEADER.unpack_from(data)
    if count < 0:
        raise YpfFormatError(f"negative entry count {count}")
    if not _HEADER_SIZE <= directory_size <= size:
        raise YpfFormatError(f"directory size {directory_size} does not fit the {size}-byte archive")
    return version, count, directory_size


def write_ypf(path: Path, entries: list[YpfEntry], *, version: int, key: int) -> None:
    """Write a fresh archive: header, directory, then each payload followed by its trailer.

    Names are keyed and `\\`-separated and the name hash and checksum are carried through. A packed
    entry whose `stored` bytes still inflate to its payload is written back untouched, trailer and
    all, so a read-write cycle only disturbs what actually changed; anything else is re-compressed
    and loses its trailer (see the module docstring).
    """
    tail_size = _tail_size(version)
    raw_names = [_raw_name(entry.name) for entry in entries]
    directory_size = _HEADER_SIZE + sum(_ENTRY_HEAD.size + len(raw) + tail_size for raw in raw_names)

    directory, body, offset = bytearray(), bytearray(), directory_size
    for raw, entry in zip(raw_names, entries):
        stored, trailer = _carried(entry) or (zlib.compress(entry.payload) if entry.packed else entry.payload, b"")
        tail = _TAIL.pack(entry.file_type, int(entry.packed), len(entry.payload), len(stored), offset)
        # The checksum is the tail's last field; anything between it and _TAIL is version padding,
        # which the reader also drops, so it is written as zeroes.
        tail += bytes(tail_size - _TAIL.size - 4) + struct.pack("<I", entry.checksum)
        directory += (struct.pack("<I", entry.name_hash) + bytes([_swap(len(raw), version) ^ 0xFF])
                      + bytes(b ^ key for b in raw) + tail)
        body += stored + trailer
        offset += len(stored) + len(trailer)

    header = MAGIC + struct.pack("<Iii", version, len(entries), directory_size) + bytes(16)
    _replace(path, header + bytes(directory) + bytes(body))


def _raw_name(name: str) -> bytes:
    """The archive's name bytes, before keying. The length byte is one byte, so 1 to 255 is all it
    can hold."""
    try:
        raw = name.replace("/", "\\").encode("cp932")
    except UnicodeEncodeError as e:
        raise YpfFormatError(f"{name!r}: a name must be cp932-encodable: {e}") from e
    if not 1 <= len(raw) <= 255:
        raise YpfFormatError(f"{name!r}: a name must be 1 to 255 bytes, this one is {len(raw)}")
    return raw


def _carried(entry: YpfEntry) -> tuple[bytes, bytes] | None:
    """The stored bytes and trailer to write unchanged, or None if the payload no longer matches."""
    if not entry.stored:
        return None
    if not entry.packed:
        return (entry.stored, entry.trailer) if entry.stored == entry.payload else None
    try:
        return (entry.stored, entry.trailer) if zlib.decompress(entry.stored) == entry.payload else None
    except zlib.error:
        return None


def _replace(path: Path, data: bytes) -> None:
    """Write beside the target, then swap it in, so a failure never truncates an installed patch."""
    temp = path.with_name(path.name + ".tmp")
    try:
        temp.write_bytes(data)
        os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def _tail_size(version: int) -> int:
    # The `version == 0xDE` +8 branch is unverified on this machine: no such archive was found,
    # and the test helper shares the same assumption, so its test proves nothing.
    return _TAIL_SIZE + (4 if version >= 0x1DF else 0) + (8 if version == 0xDE else 0)


def _parse_directory(data: bytes, version: int, count: int, directory_size: int) -> list[_RawEntry]:
    """Walk `count` entries, which must land exactly on `directory_size`."""
    tail_size = _tail_size(version)
    entries, pos = [], _HEADER_SIZE
    for _ in range(count):
        if pos + _ENTRY_HEAD.size > directory_size:
            raise YpfFormatError(f"directory entry at {pos} runs past the stated directory size")
        name_hash, stored_len = _ENTRY_HEAD.unpack_from(data, pos)
        name_len = _swap(stored_len ^ 0xFF, version)
        pos += _ENTRY_HEAD.size
        if name_len == 0 or pos + name_len + tail_size > directory_size:
            raise YpfFormatError(f"directory entry at {pos} has an impossible name length {name_len}")
        raw_name = data[pos:pos + name_len]
        pos += name_len
        file_type, packed, unpacked_size, size, offset = _TAIL.unpack_from(data, pos)
        # The checksum is the tail's last field; anything before it is version padding.
        (checksum,) = struct.unpack_from("<I", data, pos + tail_size - 4)
        entries.append(_RawEntry(name_hash, raw_name, file_type, bool(packed), unpacked_size, size, offset,
                                 checksum))
        pos += tail_size
    if pos != directory_size:
        raise YpfFormatError(f"directory walk ended at {pos}, not its stated size {directory_size}")
    return entries


def _swap(byte: int, version: int) -> int:
    table = _SWAP_TABLE_500 if version >= 500 else _SWAP_TABLE
    index = table.find(bytes([byte]))
    if index < 0:
        return byte
    return table[index - 1] if index % 2 else table[index + 1]


def _guess_key(entries: list[_RawEntry]) -> int:
    """Names end in a 3-character extension, so the byte before it is a `.` once unkeyed."""
    if not entries:
        return 0
    if len(entries[0].raw_name) < 4:
        raise YpfFormatError("cannot guess the archive's name key: the first name is too short")
    return entries[0].raw_name[-4] ^ ord(".")


def _decode_name(raw_name: bytes, key: int) -> str:
    try:
        return bytes(b ^ key for b in raw_name).decode("cp932").replace("\\", "/")
    except UnicodeDecodeError as e:
        raise YpfFormatError(f"cannot guess the archive's name key: {e}") from e


def _build_entry(data: bytes, entry: _RawEntry, key: int, trailer_end: int) -> YpfEntry:
    name = _decode_name(entry.raw_name, key)
    if entry.offset + entry.size > len(data):
        raise YpfFormatError(f"{name}: payload at offset {entry.offset} ({entry.size} bytes) "
                             f"runs past the archive end ({len(data)})")
    if trailer_end < entry.offset + entry.size:
        raise YpfFormatError(f"{name}: its payload runs into the next one")
    stored = data[entry.offset:entry.offset + entry.size]
    payload = stored
    if entry.packed:
        # Inflate only up to the declared size (plus one byte, so an overrun is detectable), so a
        # damaged entry cannot allocate far more than it declares.
        try:
            inflater = zlib.decompressobj()
            payload = inflater.decompress(payload, entry.unpacked_size + 1)
        except zlib.error as e:
            raise YpfFormatError(f"{name}: bad zlib data: {e}") from e
        if inflater.unconsumed_tail or len(payload) > entry.unpacked_size:
            raise YpfFormatError(f"{name}: inflates past its declared size {entry.unpacked_size}")
        if not inflater.eof:
            raise YpfFormatError(f"{name}: truncated zlib stream")
        if len(payload) != entry.unpacked_size:
            raise YpfFormatError(f"{name}: inflated to {len(payload)} bytes, declares {entry.unpacked_size}")
    elif len(payload) != entry.unpacked_size:
        raise YpfFormatError(f"{name}: stored payload is {len(payload)} bytes, declares {entry.unpacked_size}")
    return YpfEntry(name, payload, entry.packed, data[entry.offset + entry.size:trailer_end],
                    entry.file_type, entry.name_hash, entry.checksum, stored)
