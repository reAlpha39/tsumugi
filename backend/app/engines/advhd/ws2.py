"""An AdvHD `.ws2` script, read into its instructions and the texts the import shows.

The entries have to equal VNTextPatch's (`AdvHdScript.GetStrings`), or the translations stored against them are lost,
so its rules about name codes, trailing codes and blank texts are copied here. The reader itself is strict: every byte
belongs to an instruction, every address lands on one, and the two counts at the end fit.

A reader name such as `cp932-3` gives the encoding and the version of the operand table. This module imports nothing of
`reader.py`, which imports it.
"""

import json
import re
import struct
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

from app.engines.advhd.arc import encrypt

_TABLE_JSON = json.loads(Path(__file__).with_name("opcodes_table.json").read_text("utf-8"))
TABLES = {version: {int(code, 16): shape for code, shape in table.items()} for version, table in _TABLE_JSON.items()}
CHOICE = -1  # the code of one choice inside a choice screen (0x0F)
_SHOW_CHOICES, _MESSAGE, _NAME = 0x0F, 0x14, 0x15
_CHOICE_SHAPE = "hsbh"  # followed by one whole instruction, its jump
_TEXT_OPERAND = {_MESSAGE: 2, CHOICE: 1, _NAME: 0}
_NUMBERS = {"b": struct.Struct("<B"), "h": struct.Struct("<H"), "i": struct.Struct("<I"), "a": struct.Struct("<I")}
_NAME_CODES = ("%LC", "%LF", "%LR")
_TRAILING_CODES = re.compile(r"(?:%\w+)+$")  # not `markup.CODE`, which finds codes inside a text
_COUNTS_SIZE = 8


class Ws2Error(ValueError):
    """The script cannot be read; the text is the reason shown to the owner."""


class Operand(NamedTuple):
    kind: str  # a letter of the table
    at: int  # file offset
    value: int | bytes  # bytes for "s" (without its end) and "f"


class Op(NamedTuple):
    at: int
    code: int
    operands: tuple[Operand, ...]


class Text(NamedTuple):
    op: int  # index in `Script.ops`
    operand: int  # index in that op's operands
    before: str  # the code a name starts with, which the import hides
    shown: str
    after: str  # the codes a message ends with, which the import hides


class Entry(NamedTuple):
    name: Text | None
    message: Text


class Script(NamedTuple):
    data: bytes
    reader: str
    ops: tuple[Op, ...]
    entries: tuple[Entry, ...]


def read(data: bytes, reader: str) -> Script:
    """`data` is the decoded payload, as `dump/` holds it."""
    encoding, version = reader.split("-")
    wide = encoding == "utf16"
    end = len(data) - _COUNTS_SIZE  # where the code ends
    if end < 0:
        raise Ws2Error("the script ends inside an instruction")
    ops = tuple(_ops(data, end, TABLES[version], wide))
    _check_addresses(ops, end)
    _check_counts(ops, data[end:])
    return Script(data, reader, ops, _entries(ops, wide))


def _ops(data: bytes, end: int, table: dict[int, str], wide: bool) -> Iterator[Op]:
    pos = 0
    while pos < end:
        op, pos = _instruction(data, pos, end, table, wide)
        yield op
        if op.code != _SHOW_CHOICES:
            continue
        for _ in range(op.operands[0].value):
            operands, after = _operands(data, pos, end, _CHOICE_SHAPE, wide)
            yield Op(pos, CHOICE, operands)
            jump, pos = _instruction(data, after, end, table, wide)
            yield jump


def _instruction(data: bytes, pos: int, end: int, table: dict[int, str], wide: bool) -> tuple[Op, int]:
    if pos >= end:
        raise Ws2Error("the script ends inside an instruction")
    code = data[pos]
    if (shape := table.get(code)) is None:
        raise Ws2Error(f"Opcode 0x{code:02X} at 0x{pos:X} is not in the operand table")
    operands, after = _operands(data, pos + 1, end, shape, wide)
    return Op(pos, code, operands), after


def _operands(data: bytes, pos: int, end: int, shape: str, wide: bool) -> tuple[tuple[Operand, ...], int]:
    """The operands of one `shape` from `pos`, and where they stop. `x*` is a u8 count and that many `x`."""
    found: list[Operand] = []

    def take(kind: str) -> Operand:
        nonlocal pos
        value, after = _value(data, pos, end, kind, wide)
        found.append(Operand(kind, pos, value))
        pos = after
        return found[-1]

    for kind, star in re.findall(r"(.)(\*?)", shape):
        if star:
            for _ in range(take("b").value):
                take(kind)
        else:
            take(kind)
    return tuple(found), pos


def _value(data: bytes, pos: int, end: int, kind: str, wide: bool) -> tuple[int | bytes, int]:
    if kind == "s":
        stop = _terminator(data, pos, end, wide)
        return data[pos:stop], stop + (2 if wide else 1)
    after = pos + (4 if kind == "f" else _NUMBERS[kind].size)
    if after > end:
        raise Ws2Error("the script ends inside an instruction")
    return (data[pos:after] if kind == "f" else _NUMBERS[kind].unpack_from(data, pos)[0]), after


def _terminator(data: bytes, start: int, end: int, wide: bool) -> int:
    zero = b"\0\0" if wide else b"\0"
    stop = data.find(zero, start, end)
    while wide and stop >= 0 and (stop - start) % 2:  # two zero bytes that belong to two characters
        stop = data.find(zero, stop + 1, end)
    if stop < 0:
        raise Ws2Error("the script ends inside an instruction")
    return stop


def _check_addresses(ops: tuple[Op, ...], end: int) -> None:
    targets = {op.at for op in ops if op.code != CHOICE} | {0, end}
    for op in ops:
        for operand in op.operands:
            if operand.kind == "a" and operand.value not in targets:
                raise Ws2Error(f"the address at 0x{operand.at:X} does not point at an instruction")


def _check_counts(ops: tuple[Op, ...], tail: bytes) -> None:
    """The archive stores the counts plainly and `arc` decodes the whole script, so they are turned back first."""
    counted = (sum(op.code == _MESSAGE for op in ops), sum(op.code == CHOICE for op in ops))
    if struct.unpack("<II", encrypt(tail)) != counted:
        raise Ws2Error("the counts at its end do not fit its messages and choices")


def _entries(ops: tuple[Op, ...], wide: bool) -> tuple[Entry, ...]:
    """The messages and choices in order, each with the one name before it. A blank text is passed over, and the names
    before it wait for the next one; names left at the end belong to nothing."""
    entries: list[Entry] = []
    names: list[Text] = []
    for index, op in enumerate(ops):
        if (operand := _TEXT_OPERAND.get(op.code)) is None:
            continue
        raw = _decode(op.operands[operand], wide)
        before, shown, after = _split_name(raw) if op.code == _NAME else _split_message(raw)
        if not shown.strip():
            continue
        text = Text(index, operand, before, shown, after)
        if op.code == _NAME:
            names.append(text)
        else:
            entries.append(Entry(names[0] if len(names) == 1 else None, text))
            names = []
    return tuple(entries)


def _decode(operand: Operand, wide: bool) -> str:
    try:
        return operand.value.decode("utf-16-le" if wide else "cp932")
    except UnicodeDecodeError:
        raise Ws2Error(f"the text at 0x{operand.at:X} is not {'UTF-16' if wide else 'cp932'}") from None


def _split_name(raw: str) -> tuple[str, str, str]:
    before = next((code for code in _NAME_CODES if raw.startswith(code)), "")
    for code in _NAME_CODES:
        raw = raw.replace(code, "")
    return before, raw, ""


def _split_message(raw: str) -> tuple[str, str, str]:
    codes = _TRAILING_CODES.search(raw)
    body, after = (raw[:codes.start()], codes.group()) if codes else (raw, "")
    return "", body.replace("\\n", "\r\n"), after
