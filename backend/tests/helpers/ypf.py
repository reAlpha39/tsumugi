"""Test-only YPF writer, following the same format as app.engines.yuris.ypf."""

import json
import struct
import zlib
from pathlib import Path

from app.engines.yuris.extract import Extracted, extract_scripts

MAGIC = b"YPF\x00"
HEADER_SIZE = 0x20  # the four header fields, then 16 unused zero bytes
# Stored name lengths are XORed with 0xFF, then swapped through this table.
SWAP_TABLE = bytes([0x03, 0x48, 0x06, 0x35, 0x0C, 0x10, 0x11, 0x19, 0x1C, 0x1E, 0x09, 0x0B, 0x0D, 0x13, 0x15,
                    0x1B, 0x20, 0x23, 0x26, 0x29, 0x2C, 0x2F, 0x2E, 0x32])
SWAP_TABLE_500 = bytes([0x03, 0x0A, 0x06, 0x35, 0x09, 0x0B, 0x0C, 0x10, 0x0D, 0x13, 0x11, 0x18, 0x14, 0x2E, 0x15, 0x1B,
                        0x1C, 0x1E, 0x20, 0x23, 0x26, 0x29, 0x2C, 0x2F])
TAIL_SIZE = 0x12  # file type, packed flag, unpacked size, size, offset, checksum
_TAIL = struct.Struct("<BBIII")


def _swap(byte: int, version: int = 0x1EE) -> int:
    """The table is a list of pairs, so the same call swaps and unswaps."""
    table = SWAP_TABLE_500 if version >= 500 else SWAP_TABLE
    index = table.find(bytes([byte]))
    if index < 0:
        return byte
    return table[index - 1] if index % 2 else table[index + 1]


def build_ypf(path: Path, files: dict[str, bytes], *, version: int = 0x1EE, key: int = 0xFF,
              trailer: bytes = b"", trailers: list[bytes] | None = None,
              packed: bool = True) -> Path:
    """Write a real-layout archive: header, directory, then each payload followed by its trailer.

    `trailers` overrides `trailer` per entry, so a test can give entries different-sized blocks.
    """
    tail_size = TAIL_SIZE + (4 if version >= 0x1DF else 0) + (8 if version == 0xDE else 0)
    raw_names = [name.replace("/", "\\").encode("cp932") for name in files]
    blocks = trailers if trailers is not None else [trailer] * len(files)
    directory_size = HEADER_SIZE + sum(5 + len(raw) + tail_size for raw in raw_names)

    directory, body, offset = bytearray(), bytearray(), directory_size
    for raw, content, block in zip(raw_names, files.values(), blocks):
        stored = zlib.compress(content) if packed else content
        tail = _TAIL.pack(0, int(packed), len(content), len(stored), offset)
        tail += struct.pack("<I", 0) + bytes(tail_size - len(tail) - 4)  # checksum, then version padding
        directory += (struct.pack("<I", 0) + bytes([_swap(len(raw), version) ^ 0xFF])
                      + bytes(b ^ key for b in raw) + tail)
        body += stored + block
        offset += len(stored) + len(block)

    header = MAGIC + struct.pack("<Iii", version, len(files), directory_size) + bytes(16)
    path.write_bytes(header + bytes(directory) + bytes(body))
    return path


def write_extracted(folder: Path, extracted: Extracted) -> Path:
    """The folder layout the Yu-ris extraction job leaves in `dump/`: each script at its entry name, its JSON beside it
    (`[]` when it holds no text), the command list at its own entry name, and `archives.json` at the root."""
    for rel, data in extracted.scripts.items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.with_name(target.name + ".json").write_text(json.dumps(extracted.entries[rel], ensure_ascii=False),
                                                           encoding="utf-8")
    command_rel, command_data = extracted.command_list
    (folder / command_rel).parent.mkdir(parents=True, exist_ok=True)
    (folder / command_rel).write_bytes(command_data)
    (folder / "archives.json").write_text(json.dumps({"archives": [str(p) for p in extracted.archives]}),
                                          encoding="utf-8")
    return folder


def extract_game(game: Path, folder: Path, excluded: frozenset[str] = frozenset()) -> Path:
    """Extract a fake game into `folder` in the job's layout and return the folder."""
    folder.mkdir(parents=True, exist_ok=True)
    return write_extracted(folder, extract_scripts(game, excluded, lambda _: None))
