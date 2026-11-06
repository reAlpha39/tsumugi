"""Shared by the AdvHD tests: a container builder and a game folder the fakes can read."""

import struct
from pathlib import Path

from app.engines.advhd.arc import encrypt, is_script_file

FIXTURES = Path(__file__).parents[2] / "fixtures/advhd"
UNPINNED_CONFIG = (
    '<configuration><appSettings>\n  <add key="MonospaceCharactersPerLine" value="50" />\n'
    '  <add key="AdvHdReader" value="" />\n</appSettings></configuration>\n'
)


def build_arc(entries: dict[str, bytes]) -> bytes:
    """An archive from name -> raw bytes, encrypting scripts as the engine does."""
    idx, body, off = b"", b"", 0
    for name, data in entries.items():
        stored = encrypt(data) if is_script_file(name) else data
        idx += struct.pack("<II", len(stored), off) + name.encode("utf-16-le") + b"\x00\x00"
        body += stored
        off += len(stored)
    return struct.pack("<II", len(entries), len(idx)) + idx + body


def advhd_game(tmp_path: Path, archives: dict[str, dict[str, bytes]], *, exe: bool = True) -> Path:
    """A game folder holding one ARC archive per name."""
    game = tmp_path / "game"
    game.mkdir(parents=True, exist_ok=True)
    if exe:
        (game / "AdvHD.exe").write_bytes(b"MZ")
    for name, entries in archives.items():
        (game / name).write_bytes(build_arc(entries))
    return game
