"""Test-only games of the older Kirikiri protection: an exe with the key packed in it, and archives scrambled with that key."""

import struct
import zlib
from pathlib import Path

from app.engines.kirikiri.cx import CxCipher, find_key
from tests.helpers.xp3 import write_xp3

# The order bytes as the DLL stores them. The table is made up, so no real game opens with this key.
EVEN, ODD, PROLOG = bytes([6, 7, 5, 0, 2, 3, 4, 1]), bytes([2, 3, 1, 0, 5, 4]), bytes([2, 1, 0])
TABLE = struct.pack("<1024I", *((i * 2654435761 ^ 0x5BD1E995) & 0xFFFFFFFF for i in range(1024)))


def key_record(*, even=EVEN, odd=ODD, prolog=PROLOG, generator=0, mask=0x1D4, offset=0x2A, table=TABLE) -> bytes:
    params = even + odd + prolog + struct.pack("<BHH", generator, mask, offset)
    return (b"--data--PARAMS\0" + struct.pack("<H", len(params)) + params
            + b"TABLE\0" + struct.pack("<H", len(table)) + table)


def packed_exe(record: bytes, *, before: bytes = b"") -> bytes:
    """An exe that holds a DLL with `record` in it, as the D.C.4 games do: marker, 16 bytes, zlib."""
    module = b"MZ" + bytes(600) + record + bytes(300)
    return b"MZ" + bytes(500) + before + b"internal module\0" + bytes(16) + zlib.compress(module, 9) + bytes(400)


def write_protected_game(folder: Path, archives: dict[str, dict[str, bytes]], exe: str = "game.exe", **record) -> None:
    data = packed_exe(key_record(**record))
    (folder / exe).write_bytes(data)
    cipher = CxCipher(find_key(data))
    for name, files in archives.items():
        write_xp3(folder / name, files, encode=cipher.decode)  # an XOR, so decoding scrambles too
