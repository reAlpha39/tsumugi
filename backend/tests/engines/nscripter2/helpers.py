"""Made-up NScripter2 games: `.ns2` archives and loose scripts."""

from __future__ import annotations

import struct
from pathlib import Path


def make_ns2(files: dict[str, bytes]) -> bytes:
    table = b"".join(b'"' + name.encode("cp932") + b'"' + struct.pack("<I", len(data)) for name, data in files.items())
    return struct.pack("<I", 4 + len(table) + 1) + table + b"e" + b"".join(files.values())


def write_game(folder: Path, archives: dict[str, dict[str, bytes]] | None = None,
               loose: dict[str, bytes] | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "game.exe").write_bytes(b"")
    for name, files in (archives or {}).items():
        (folder / name).write_bytes(make_ns2(files))
    for name, data in (loose or {}).items():
        (folder / name).write_bytes(data)
    return folder


def script(*lines: str) -> bytes:
    return b"".join(line.encode("cp932") + b"\r\n" for line in lines)


ROOT = b"basic.utf8_flag=0\r\n"
SYSTEM = b"local DIVISION=32\r\n"
UI = script('spputtext "window:text",0,%text,{font="text",wait=(7-_textspeed)*15,w=30,h=5},{font="rubytext"}')
