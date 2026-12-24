"""Made-up CatSystem2 games: an exe holding an archive key, and archives sealed with it."""

from __future__ import annotations

import base64
import struct
import zlib
from pathlib import Path

from app.engines.catsystem2.blowfish import Blowfish
from app.engines.catsystem2.kif import build_archive, toc_seed
from tests.engines.test_pe import make_pe

PASSPHRASE = b"TEST-1234567"
_EXE_KEY = b"keyTEST"

# Built by the prototype whose archive a real game loaded: made-up text, key seed 42.
REFERENCE = zlib.decompress(base64.b64decode(
    "eNrz9nRjYGZgYIiPz06tjI/XS0ksYSAXaAFxaHG8gaFeblgImWbU9jIKPi1aeCdRr7g4hYF8cG1S+zOXVJ0HrJUrHAra1SxdXKv9"
    "fx7ZyqhadIH/f/+bvjMrZC6ICn7MW8dz05IxSvOuU+xPOzv+jR+8S2cYHPYtuuD5NdOdRf7+UzeJ1xeeMCo6Tf9rO1FrYZXHjbcT"
    "Z5uUHH7Katw17brGK/+Cz19VKn0MJi9ITEoGAPXvRcQ="))


def make_exe(passphrase: bytes = PASSPHRASE) -> bytes:
    padded = passphrase.ljust((len(passphrase) // 8 + 1) * 8, b"\0")
    return make_pe({
        ("KEY_CODE", "KEY"): bytes(c ^ 0xCD for c in _EXE_KEY),
        ("V_CODE2", "DATA"): Blowfish(_EXE_KEY).encrypt(padded),
    })


def write_archive(path: Path, files: dict[str, bytes], *, passphrase: bytes = PASSPHRASE, key_seed: int = 1) -> None:
    path.write_bytes(build_archive(list(files.items()), toc_seed(passphrase), key_seed))


def make_cst(strings: list[tuple[int, str]], *, compress: bool = True) -> bytes:
    """A `.cst` script: one block, then an offset table and the `(type, text)` strings."""
    area, offsets = b"", []
    for kind, text in strings:
        offsets.append(len(area))
        area += bytes((1, kind)) + text.encode("cp932") + b"\0"
    table = struct.pack(f"<{len(offsets)}I", *offsets)
    rest = struct.pack("<3I", 1, 8, 8 + len(table)) + struct.pack("<2I", len(strings), 0) + table + area
    body = struct.pack("<I", len(rest) - 12) + rest  # the body less its 16 header bytes
    packed = zlib.compress(body) if compress else b""
    return b"CatScene" + struct.pack("<II", len(packed), len(body)) + (packed or body)


def write_game(folder: Path, scripts: dict[str, bytes], updates: dict[str, dict[str, bytes]] = {}) -> Path:
    """A game folder: `scene.int`, the named update archives, and the exe that holds their key."""
    folder.mkdir(parents=True, exist_ok=True)
    write_archive(folder / "scene.int", scripts)
    for name, files in updates.items():
        write_archive(folder / name, files)
    (folder / "game.exe").write_bytes(make_exe())
    return folder
