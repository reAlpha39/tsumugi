"""CatSystem2's `.cst` script: its strings, and the messages and choices they make.

Layout: `CatScene`, uint32 compressed length, uint32 plain length, then the body (zlib, or stored as it is when the
compressed length is 0). Body: uint32 `body length - 16`, block count, offset-table offset, string offset (both from
byte 16), the blocks, one uint32 per string counted from the start of the string area, then each string as a `0x01`
byte, a type byte, cp932 text and a NUL. The bytes are untrusted: a malformed file gives `CstError`.
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
import zlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from app.engines.catsystem2.markup import to_plain

_MAGIC = b"CatScene"
_HEADER = struct.Struct("<8sII")
_FIELDS = struct.Struct("<4I")
_FLAG = 0x01
_TEXT, _SPEAKER, _COMMAND = 0x20, 0x21, 0x30
_ENDS = (0x02, 0x03)  # wait for a click, page break
_CHOICE = re.compile(r"([0-9]+) (\S+) (.+)")
_PLAYER = "主人公"


class CstError(ValueError):
    pass


@dataclass(frozen=True)
class String:
    type: int
    text: str


@dataclass(frozen=True)
class Message:
    kind: Literal["message", "choice"]
    speaker: str | None  # as the script has it
    pieces: tuple[tuple[int, str], ...]  # (string index, text), empty pieces included
    speaker_index: int | None = None  # the string that named the speaker

    @property
    def raw(self) -> str:
        return "".join(text for _, text in self.pieces)

    @property
    def source(self) -> str:
        return to_plain(self.raw)[0]

    @property
    def source_hash(self) -> str:
        key = [self.kind, self.speaker, [text for _, text in self.pieces]]
        return hashlib.sha1(json.dumps(key, ensure_ascii=False).encode()).hexdigest()


def _body(data: bytes) -> bytes:
    if len(data) < _HEADER.size or not data.startswith(_MAGIC):
        raise CstError("not a CatSystem2 script")
    _, packed, plain = _HEADER.unpack_from(data)
    if packed == 0:
        body = data[_HEADER.size:_HEADER.size + plain]
    else:
        stream = zlib.decompressobj()
        try:
            # One byte over the stated length: a limit of 0 would mean no limit.
            body = stream.decompress(data[_HEADER.size:_HEADER.size + packed], plain + 1)
        except zlib.error as error:
            raise CstError(f"the script's compressed data is damaged: {error}") from None
        if not stream.eof:
            raise CstError("the script's compressed data is cut off or longer than stated")
    if len(body) != plain:
        raise CstError("the script's length is not the one its header states")
    return body


def read_strings(data: bytes) -> list[String]:
    body = _body(data)
    if len(body) < _FIELDS.size:
        raise CstError("the script is too short")
    _, _, table, area = _FIELDS.unpack_from(body)
    table, area = table + _FIELDS.size, area + _FIELDS.size
    if not table <= area <= len(body) or (area - table) % 4:
        raise CstError("the script's string table is outside the script")
    strings, end = [], 0
    for (offset,) in struct.iter_unpack("<I", body[table:area]):
        start = area + offset
        # Strings never overlap, or many offsets into one long string would fill the memory.
        if start < end or start + 2 > len(body) or body[start] != _FLAG:
            raise CstError(f"the script's string {len(strings)} has a bad offset")
        nul = body.find(b"\0", start + 2)
        if nul < 0:
            raise CstError(f"the script's string {len(strings)} has no end")
        try:
            text = body[start + 2:nul].decode("cp932")
        except UnicodeDecodeError:
            raise CstError(f"the script's string {len(strings)} is not cp932") from None
        strings.append(String(body[start + 1], text))
        end = nul + 1
    return strings


def write_strings(data: bytes, changes: Mapping[int, str]) -> bytes:
    """The script with these strings' texts replaced, always compressed. Every other byte of the body is kept."""
    count = len(read_strings(data))  # also proves the offsets are in order and inside the body
    if unknown := [index for index in changes if not 0 <= index < count]:
        raise CstError(f"the script has no string {unknown[0]}")
    body = _body(data)
    _, _, table, area = _FIELDS.unpack_from(body)
    table, area = table + _FIELDS.size, area + _FIELDS.size
    offsets = [offset for (offset,) in struct.iter_unpack("<I", body[table:area])]
    strings = body[area:]
    # Each part runs to the next string, so bytes between and after strings stay where they are.
    parts = [strings[start:end] for start, end in zip([0, *offsets], [*offsets, len(strings)])]
    for index, text in changes.items():
        part = parts[index + 1]  # parts[0] is what comes before the first string
        parts[index + 1] = part[:2] + _encode(index, text) + part[part.index(b"\0", 2):]
    moved, position = [], 0
    for part in parts[:-1]:
        position += len(part)
        moved.append(position)
    rest = body[4:table] + struct.pack(f"<{count}I", *moved) + b"".join(parts)
    new = struct.pack("<I", len(rest) + 4 - _FIELDS.size) + rest
    packed = zlib.compress(new)
    return _HEADER.pack(_MAGIC, len(packed), len(new)) + packed


def _encode(index: int, text: str) -> bytes:
    if "\0" in text:
        raise CstError(f"the new text of string {index} holds a NUL")
    try:
        return text.encode("cp932")
    except UnicodeEncodeError:
        raise CstError(f"the new text of string {index} is not cp932") from None


def read_messages(data: bytes) -> list[Message]:
    """Messages and choices in script order. Raises `UnknownMarkup` rather than returning part of a script."""
    messages: list[Message] = []
    pieces: list[tuple[int, str]] = []
    speaker: str | None = None
    speaker_index: int | None = None
    choosing = False

    def flush() -> None:
        nonlocal speaker, speaker_index
        if pieces:
            message = Message("message", speaker, tuple(pieces), speaker_index)
            if message.source:
                messages.append(message)
            pieces.clear()
            speaker, speaker_index = None, None

    for index, string in enumerate(read_strings(data)):
        if choosing and string.type == _COMMAND and (choice := _CHOICE.fullmatch(string.text)):
            message = Message("choice", None, ((index, choice[3]),))
            if message.source:
                messages.append(message)
            continue
        choosing = string.type == _COMMAND and string.text == "fselect"
        if string.type == _TEXT:
            pieces.append((index, string.text))
        elif string.type == _SPEAKER:
            speaker = string.text or None
            speaker_index = index if speaker else None
        elif string.type in _ENDS:
            flush()
    flush()  # text with no final click
    # A message still open at an `fselect` is added after its choices.
    return sorted(messages, key=lambda message: message.pieces[0][0])


def speaker_tag(speaker: str | None) -> str | None:
    """Who is talking: `identity＠shown` gives the identity, and the player's name variable the protagonist."""
    if speaker and "$str" in speaker:
        return _PLAYER
    return (speaker or "").partition("＠")[0] or None


def shown_name(speaker: str | None) -> str | None:
    """The name the game shows instead of the speaker's own, if the script gives one."""
    return (speaker or "").partition("＠")[2] or None
