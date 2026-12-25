"""Made-up TyranoScript games: `app.asar` archives."""

from __future__ import annotations

import json
import struct
from collections.abc import Sequence
from pathlib import Path

_ENGINE_FILES = {"data/scenario/first.ks": b"[s]\n", "tyrano/plugins/kag/kag.js": b""}


def pack_asar(table: bytes, payload: bytes = b"") -> bytes:
    """The four numbers, the JSON table padded to a multiple of 4, then the files' bytes."""
    padded = table + b"\0" * (-len(table) % 4)
    header_size = 8 + len(padded)
    return struct.pack("<IIII", 4, header_size, header_size - 4, len(table)) + padded + payload


def make_asar(files: dict[str, bytes], unpacked: Sequence[str] = ()) -> bytes:
    root: dict = {"files": {}}
    payload = bytearray()
    for name, data in files.items():
        *folders, last = name.split("/")
        node = root
        for folder in folders:
            node = node["files"].setdefault(folder, {"files": {}})
        if name in unpacked:
            node["files"][last] = {"size": len(data), "unpacked": True}
            continue
        node["files"][last] = {"offset": str(len(payload)), "size": len(data)}
        payload += data
    table = json.dumps(root, separators=(",", ":"), ensure_ascii=False).encode()
    return pack_asar(table, bytes(payload))


def write_game(folder: Path, files: dict[str, bytes]) -> Path:
    (folder / "resources").mkdir(parents=True, exist_ok=True)
    (folder / "game.exe").write_bytes(b"")
    (folder / "resources/app.asar").write_bytes(make_asar({**_ENGINE_FILES, **files}))
    return folder
