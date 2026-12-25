"""Shared by the AdvHD tests: a container builder and a game folder the fakes can read."""

import struct
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from app.engines.advhd.arc import decrypt, encrypt, is_script_file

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


# --- .ws2 scripts, in the decoded form `dump/` holds ---
# The operands are written out here, not taken from the product's table, so that a wrong table shows.


class to(NamedTuple):
    """The u32 address of a label; `to("end")` is the end of the code."""
    label: str


class Item(NamedTuple):
    pieces: Callable[[str], list]  # reader -> bytes, `to` and the labels this item sets
    messages: int = 0
    choices: int = 0


class _Label(NamedTuple):
    name: str


def _string(text: str | bytes, reader: str) -> bytes:
    """A string and its end; `bytes` go in as they are."""
    encoding, end = ("utf-16-le", b"\0\0") if reader.startswith("utf16") else ("cp932", b"\0")
    return (text if isinstance(text, bytes) else text.encode(encoding)) + end


def _extra(reader: str) -> bytes:
    """Version 3's one more byte after a name or a message. 0x10 is no opcode, so versions 1 and 2 cannot read it."""
    return b"\x10" if reader.endswith("3") else b""


def name(text: str | bytes) -> Item:
    return Item(lambda r: [b"\x15" + _string(text, r) + _extra(r)])


def message(text: str | bytes) -> Item:
    return Item(lambda r: [b"\x14" + struct.pack("<I", 7) + _string("", r) + _string(text, r) + _extra(r)], messages=1)


def choices(*options: tuple[str, to]) -> Item:
    """A choice screen; each choice is followed by its jump."""
    def pieces(reader: str) -> list:
        out: list = [bytes((0x0F, len(options)))]
        for n, (text, target) in enumerate(options):
            out += [struct.pack("<H", n) + _string(text, reader) + struct.pack("<BH", 0, 0), b"\x02", target]
        return out

    return Item(pieces, choices=len(options))


def op(code: int, *operands: bytes | to) -> Item:
    """Any other instruction: ready bytes, or an address."""
    return Item(lambda _: [bytes((code,)), *operands])


def op_raw(code: int) -> Item:
    return op(code)


def label(mark: str) -> Item:
    return Item(lambda _: [_Label(mark)])


def build_ws2(*items: Item, reader: str = "cp932-3", counts: tuple[int, int] | None = None) -> bytes:
    pieces = [piece for item in items for piece in item.pieces(reader)]
    at, pos = {}, 0
    for piece in pieces:
        if isinstance(piece, _Label):
            at[piece.name] = pos
        else:
            pos += 4 if isinstance(piece, to) else len(piece)
    at["end"] = pos
    code = b"".join(struct.pack("<I", at[p.label]) if isinstance(p, to) else p
                    for p in pieces if not isinstance(p, _Label))
    counts = counts or (sum(i.messages for i in items), sum(i.choices for i in items))
    return code + decrypt(struct.pack("<II", *counts))  # the archive stores the counts plainly
