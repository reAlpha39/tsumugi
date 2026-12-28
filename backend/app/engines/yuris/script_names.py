"""The names a Yu-ris game's scripts had before the engine numbered them: `yst_list.ybn` beside them holds the path of
each. The import keeps no engine file, so they are read from the archives it recorded."""

import json
import struct
from pathlib import Path

from app.engines.yuris.adapter import MANIFEST
from app.engines.yuris.ypf import YpfFormatError, read_entry

_LIST = "yst_list.ybn"
_HEADER = struct.Struct("<4sII")
_ROW = struct.Struct("<II")
_ROW_TAILS = (20, 16)  # behind each path: time, variables, labels and, in a newer engine, texts


def script_names(source: Path) -> dict[str, str]:
    """{`yst00061`: `小春_01h.txt`}, or nothing when the game's archives cannot be read."""
    try:
        return _parse(engine_file(source, _LIST))
    except (OSError, ValueError, KeyError, TypeError, struct.error, YpfFormatError):
        return {}  # the numbers are all the caller had before


def engine_file(source: Path, name: str) -> bytes:
    """An engine file of the game an import was made from, empty when it has none. A later archive wins."""
    found = b""
    for archive in json.loads((source / MANIFEST).read_text("utf-8"))["archives"]:
        if (data := read_entry(Path(archive), name)) is not None:
            found = data
    return found


def _parse(data: bytes) -> dict[str, str]:
    magic, _, count = _HEADER.unpack_from(data)
    if magic != b"YSTL":
        raise ValueError("not a script list")
    for tail in _ROW_TAILS:
        rows, at = [], _HEADER.size
        while len(rows) < count and at + _ROW.size <= len(data):
            number, size = _ROW.unpack_from(data, at)
            at += _ROW.size
            rows.append((number, data[at:at + size]))
            at += size + tail
        if len(rows) == count and at == len(data):
            return {f"yst{number:05}": _path(raw).replace("\\", "/").rsplit("/", 1)[-1] for number, raw in rows}
    raise ValueError("the rows do not fill the script list")


def _path(raw: bytes) -> str:
    """One list can hold both: a newer engine writes UTF-8, and cp932 bytes are hardly ever valid UTF-8."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp932", "replace")
