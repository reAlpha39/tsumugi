"""An AdvHD `.ws2` script, read into its instructions and the texts the import shows, written back with translations,
and checked against its source.

The entries have to equal VNTextPatch's (`AdvHdScript.GetStrings`), or the translations stored against them are lost,
so its rules about name codes, trailing codes and blank texts are copied here. The reader itself is strict: every byte
belongs to an instruction, every address lands on one, and the two counts at the end fit.

A reader name such as `cp932-3` gives the encoding and the version of the operand table. This module imports nothing of
`reader.py`, which imports it.
"""

import json
import re
import struct
from bisect import bisect_right
from collections.abc import Iterator, Mapping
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
_NAME_CODE = re.compile("|".join(_NAME_CODES))
_LEADING_CODES = re.compile(rf"(?:{_NAME_CODE.pattern})*")
_TRAILING_CODES = re.compile(r"(?:%\w+)+$")  # not `markup.CODE`, which finds codes inside a text
_COUNTS_SIZE = 8
_QUOTED = 60  # as much of a translation as an error shows, so the owner can find the line

Edits = Mapping[int, tuple[str | None, str]]  # entry index -> (new name or None to leave it, new message)


class Ws2Error(ValueError):
    """The script cannot be read or written, or fails the check; the text is the reason shown to the owner."""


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
    before: str  # the codes a name starts with, which the import hides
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


def write(script: Script, edits: Edits) -> bytes:
    """The script with the edited strings replaced. Every address moves with its instruction; all other bytes, the
    counts at the end included, are copied."""
    wide, data = script.reader.startswith("utf16"), script.data
    _check_edits(edits)
    changes = []  # (the operand replaced, its new bytes)
    for text, new in _replaced(script, edits):
        operand = script.ops[text.op].operands[text.operand]
        if script.ops[text.op].code != _NAME:
            new = new.replace("\r\n", " \\n")  # without the space the last letter of a row is cut off while typing out
        changes.append((operand, _encode(text.before, new, text.after, wide)))
    parts: list[bytes] = []
    ends: list[int] = []  # where each replaced string stopped in the source
    growth: list[int] = []  # how much longer the file is from there on
    last = total = 0
    for operand, new_bytes in sorted(changes, key=lambda change: change[0].at):
        parts += [data[last:operand.at], new_bytes]
        last = operand.at + len(operand.value)
        total += len(new_bytes) - len(operand.value)
        ends.append(last)
        growth.append(total)
    out = bytearray(b"".join([*parts, data[last:]]))

    def moved(pos: int) -> int:
        before = bisect_right(ends, pos)
        return pos + (growth[before - 1] if before else 0)

    for op in script.ops:
        for operand in op.operands:
            if operand.kind == "a":
                _NUMBERS["a"].pack_into(out, moved(operand.at), moved(operand.value))
    return bytes(out)


def check(source: Script, written: bytes, edits: Edits) -> None:
    """Reads `written` afresh and raises `Ws2Error` unless it is `source` with exactly `edits` in it."""
    out = read(written, source.reader)
    if [op.code for op in out.ops] != [op.code for op in source.ops]:
        raise Ws2Error("the instructions differ from the source's")
    replaced = _replaced(source, edits)
    _check_operands(source, out, {(text.op, text.operand) for text, _ in replaced})
    for text, new in replaced:  # before the entries: a translation the import would not show takes its entry along
        _check_text(source, out, text, new)
    if _layout(out) != _layout(source):
        raise Ws2Error("the written script has other entries than its source")


def _check_edits(edits: Edits) -> None:
    """Refused here, where the reason can be told: a blank message loses its entry, and a NUL ends its string."""
    for index, (new_name, new_message) in edits.items():
        if not new_message.strip():
            raise Ws2Error(f"the translation of entry {index} is blank")
        for new in (new_name, new_message):
            if new and "\0" in new:
                raise Ws2Error(f"the translation {_quoted(new)} holds a NUL character")


def _replaced(script: Script, edits: Edits) -> list[tuple[Text, str]]:
    """Each string the edits replace, with its new text. A name for a line that has none is left out."""
    found: list[tuple[Text, str]] = []
    for index, (new_name, new_message) in edits.items():
        if not 0 <= index < len(script.entries):
            raise Ws2Error(f"there is no entry {index}; the script has {len(script.entries)}")
        entry = script.entries[index]
        if new_name is not None and entry.name:
            found.append((entry.name, new_name))
        found.append((entry.message, new_message))
    return found


def _encode(before: str, text: str, after: str, wide: bool) -> bytes:
    try:
        return (before + text + after).encode("utf-16-le" if wide else "cp932")
    except UnicodeEncodeError as e:
        encoding = "UTF-16" if wide else "cp932"
        raise Ws2Error(f"{encoding} cannot hold {e.object[e.start]!r} in {_quoted(text)}") from None


def _quoted(text: str) -> str:
    return repr(text if len(text) <= _QUOTED else text[:_QUOTED] + "...")


def _check_operands(source: Script, out: Script, translated: set[tuple[int, int]]) -> None:
    """Every operand but the `translated` ones is the source's, and every address points at the same instruction."""
    old, new = _places(source), _places(out)
    for index, (was, now) in enumerate(zip(source.ops, out.ops)):
        changed = f"a value or a text that was not translated changed (at 0x{was.at:X} of the source)"
        if len(was.operands) != len(now.operands):
            raise Ws2Error(changed)
        for n, (x, y) in enumerate(zip(was.operands, now.operands)):
            if x.kind == "a":
                if old[x.value] != new[y.value]:
                    raise Ws2Error(f"an address points at another instruction (at 0x{x.at:X} of the source)")
            elif (index, n) not in translated and x.value != y.value:
                raise Ws2Error(changed)


def _places(script: Script) -> dict[int, int]:
    """Address -> the index of the instruction there; the end of the code counts as one past the last."""
    return {op.at: index for index, op in enumerate(script.ops)} | {len(script.data) - _COUNTS_SIZE: len(script.ops)}


def _check_text(source: Script, out: Script, text: Text, new: str) -> None:
    """The written string, split by the import's own rules, is `new` between the codes the source had."""
    op, wide = out.ops[text.op], out.reader.startswith("utf16")
    raw = _decode(op.operands[text.operand], wide)
    if "\r" in raw or "\n" in raw:
        raise Ws2Error(f"the translation {_quoted(new)} holds a line break the game does not read")
    before, shown, after = _split_name(raw) if op.code == _NAME else _split_message(raw)
    lost = op.code == _NAME and (
        _NAME_CODE.findall(raw) != _NAME_CODE.findall(_decode(source.ops[text.op].operands[text.operand], wide)))
    if lost or (before, after) != (text.before, text.after):
        raise Ws2Error(f"the translation {_quoted(new)} does not keep the game's codes apart from the text")
    wanted = new if op.code == _NAME else new.replace("\r\n", " \r\n")  # the space `write` adds before a break
    if shown != wanted:
        raise Ws2Error(f"the translation {_quoted(new)} does not read back as written")


def _layout(script: Script) -> list[tuple[int | None, int]]:
    """Which instructions hold each entry's name and message."""
    return [(entry.name.op if entry.name else None, entry.message.op) for entry in script.entries]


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
    before = _LEADING_CODES.match(raw).group()
    for code in _NAME_CODES:
        raw = raw.replace(code, "")
    return before, raw, ""


def _split_message(raw: str) -> tuple[str, str, str]:
    codes = _TRAILING_CODES.search(raw)
    body, after = (raw[:codes.start()], codes.group()) if codes else (raw, "")
    return "", body.replace("\\n", "\r\n"), after
