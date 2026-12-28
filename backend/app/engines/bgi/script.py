"""The messages of a BGI script, read from its code in the order VNTextPatch's `EthornellV1Disassembler` finds them.

The entries have to equal VNTextPatch's, or the translations stored against them are lost, so its handling of odd
code is copied here.
"""

import json
import struct
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

MAGIC = b"BurikoCompiledScriptVer1.00\0"
_TABLE_JSON = json.loads(Path(__file__).with_name("opcodes_table.json").read_text("utf-8"))
TABLE = {int(op, 16): template for op, template in _TABLE_JSON.items()}
SPECIALIZED = {0x0003: "m", 0x001C: "", 0x0140: "", 0x0143: "", 0x0160: ""}
SIZES = {"h": 2, "i": 4, "c": 4, "m": 4}
PUSH_STRING, CALL, MESSAGE_OPS = 0x0003, 0x001C, (0x0140, 0x0143)
CHOICES, END_OPS, CLEAR_OPS = 0x0160, (0x001B, 0x00F4), (0x007E, 0x007F, 0x00FE)


class ScriptError(ValueError):
    """The script cannot be read; the text is the reason shown in the extraction log."""


class Op(NamedTuple):
    code: int
    operands: tuple[tuple[int, int], ...]  # (file offset, value) of the i, c and m operands


class Text(NamedTuple):
    operand: int  # file offset of the address that points at the string
    raw: bytes  # without the NUL


class Event(NamedTuple):
    kind: str  # "name", "message", "choice" or "call"
    text: Text
    at: int  # index in `Code.ops` of the op that shows or calls the string


class Code(NamedTuple):
    ops: tuple[Op, ...]
    events: tuple[Event, ...]


class Entry(NamedTuple):
    names: tuple[Text, ...]
    message: Text


def walk(data: bytes) -> Code:
    """Every op up to the end rule, and the strings the code shows or calls."""
    start = code_start(data)
    ops: list[Op] = []
    events: list[Event] = []
    stack: list[tuple[int, int]] = []  # (file offset, value) of each pushed address, looked up only when used
    for offset, op in read_ops(data, start):
        at = len(ops)
        ops.append(op)
        if op.code == PUSH_STRING:
            stack.append(op.operands[0])
        elif op.code == CALL and stack:
            called = text_at(data, start, stack.pop())
            events.append(Event("call", called, at))
            if called.raw == b"_SelectEx":
                events += _choices(data, start, stack, at)
        elif op.code in MESSAGE_OPS:
            if not stack:
                raise ScriptError(f"the message at 0x{offset:X} has no text")
            events += _message(data, start, stack, at)
        elif op.code == CHOICES:
            events += _choices(data, start, stack, at)
        elif op.code in CLEAR_OPS:
            stack.clear()
    return Code(tuple(ops), tuple(events))


def code_start(data: bytes) -> int:
    if not data.startswith(MAGIC):
        raise ScriptError("not a BurikoCompiledScriptVer1.00 script")
    start = len(MAGIC) + _i32(data, len(MAGIC))
    if not len(MAGIC) <= start <= len(data):
        raise ScriptError("the code starts outside the script")
    return start


def _i32(data: bytes, pos: int) -> int:
    _need(data, pos, 4)
    return struct.unpack_from("<i", data, pos)[0]


def _need(data: bytes, pos: int, size: int) -> None:
    if pos + size > len(data):
        raise ScriptError(f"the code is cut off at 0x{pos:X}")  # a file offset: the header can be what is cut


def read_ops(data: bytes, start: int) -> Iterator[tuple[int, Op]]:
    """`(offset from the code start, op)` up to an end op that no code operand points past."""
    pos, largest = start, 0
    while True:
        offset = pos - start
        opcode = _i32(data, pos)
        pos += 4
        template = SPECIALIZED.get(opcode, TABLE.get(opcode))
        if template is None:
            raise ScriptError(f"Opcode 0x{opcode & 0xFFFFFFFF:04X} at 0x{offset:X} is not in the operand table")
        operands = []
        for kind in template:
            if kind == "z":
                end = data.find(b"\0", pos)
                if end < 0:
                    raise ScriptError(f"the code is cut off at 0x{pos:X}")
                pos = end + 1
                continue
            _need(data, pos, SIZES[kind])
            if kind != "h":
                operands.append((pos, _i32(data, pos)))
                if kind == "c":
                    largest = max(largest, operands[-1][1])
            pos += SIZES[kind]
        yield offset, Op(opcode, tuple(operands))
        if opcode in END_OPS and largest < pos - start:
            return


def text_at(data: bytes, start: int, pushed: tuple[int, int]) -> Text:
    operand, address = pushed
    if not 0 <= address < len(data) - start:
        raise ScriptError(f"the string address at 0x{operand - start:X} points outside the script")
    end = data.find(b"\0", start + address)
    if end < 0:
        raise ScriptError(f"the string at 0x{address:X} has no end")
    return Text(operand, data[start + address:end])


def _message(data: bytes, start: int, stack: list, at: int) -> list[Event]:
    """Pops the message, then a name if one is left; an empty one gives no event."""
    message = text_at(data, start, stack.pop())
    name = text_at(data, start, stack.pop()) if stack else None
    found = (("name", name), ("message", message))
    return [Event(kind, text, at) for kind, text in found if text is not None and text.raw]


def _choices(data: bytes, start: int, stack: list, at: int) -> list[Event]:
    """Every string still pushed, in push order."""
    events = [Event("choice", text_at(data, start, pushed), at) for pushed in stack]
    stack.clear()
    return events


def read_script(data: bytes) -> list[Entry]:
    """The messages and choices, each with the names shown since the one before."""
    entries: list[Entry] = []
    names: list[Text] = []
    for event in walk(data).events:
        if event.kind == "name":
            names.append(event.text)
        elif event.kind != "call":
            entries.append(Entry(tuple(names), event.text))
            names = []
    return entries


def write_script(data: bytes, texts: Mapping[int, bytes], numbers: Mapping[int, int] | None = None) -> bytes:
    """`data` with each `Text.operand` in `texts` pointing at a new string, and each number replaced.

    The new strings are appended and every old byte stays, so marks and shared strings survive.
    """
    start = code_start(data)
    out = bytearray(data)
    for offset, size in (numbers or {}).items():
        struct.pack_into("<i", out, offset, size)
    if texts and not out.endswith(b"\0"):
        out += b"\0"
    addresses: dict[bytes, int] = {}
    for operand, raw in texts.items():
        if raw not in addresses:
            addresses[raw] = len(out) - start  # operands count from the start of the code
            out += raw + b"\0"
        struct.pack_into("<i", out, operand, addresses[raw])
    return bytes(out)


def check_script(
    data: bytes, written: bytes, texts: Mapping[int, bytes], numbers: Mapping[int, int] | None = None,
) -> None:
    """Raises unless `written` differs from `data` only as `write_script` was asked to."""
    numbers = numbers or {}
    operands = [*texts, *numbers]
    if _blanked(written[:len(data)], operands) != _blanked(data, operands):
        raise ScriptError("the written script changed bytes outside its translated text")
    for offset, size in numbers.items():
        if _i32(written, offset) != size:
            raise ScriptError(f"the written script does not hold font size {size} at offset {offset}")
    start = code_start(data)
    # read from `data`: reading `written` would drop an empty translation and shift the entries after it
    for entry in read_script(data):
        for text in (*entry.names, entry.message):
            found = text_at(written, start, (text.operand, _i32(written, text.operand)))
            if found.raw != texts.get(text.operand, text.raw):
                raise ScriptError(f"the written text at offset {text.operand} is not the intended one")


def _blanked(data: bytes, operands: Iterable[int]) -> bytearray:
    out = bytearray(data)
    for at in operands:
        out[at:at + 4] = bytes(4)
    return out


def as_json(entries: Sequence[Entry]) -> list[dict]:
    """VNTextPatch's JSON: `name` for one name, `names` for several, neither for none."""
    out = []
    for entry in entries:
        names = [name.raw.decode("cp932", errors="replace") for name in entry.names]
        speaker = {"name": names[0]} if len(names) == 1 else {"names": names} if names else {}
        out.append({**speaker, "message": entry.message.raw.decode("cp932", errors="replace")})
    return out
