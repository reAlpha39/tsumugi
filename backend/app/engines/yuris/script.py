"""Yu-ris `.ybn` scripts: the entries in them, and the attributes that hold each one.

The entries have to equal VNTextPatch's, or the translations stored against them are lost, so its handling of odd
code is copied here.
"""

import re
import struct
from collections.abc import Collection, Iterable, Iterator, Sequence
from typing import NamedTuple

MAGIC = b"YSTB"
COMMANDS_MAGIC = b"YSCM"
HEADER = struct.Struct("<4s7I")
DESCRIPTOR = struct.Struct("<HHII")  # id, type, size, offset
_KEY_AT = 8  # in the descriptors: the first value's offset, which is 0, so these bytes are the key
WORD_TYPE, EXPRESSION_TYPE = 0, 3
JUMPS = ("IF", "ELSE", "LOOP")  # their attributes after the first are jumps
CONSTANT, _INDEX, _SET = 0x4D, 0x56, 0x57  # operations in an expression

CODE = re.compile(r"[A-Za-z0-9]+_[A-Za-z0-9]+_\d+_\d\d", re.ASCII)  # a voice code
NAMED = re.compile(r"^(?P<name>.+?)(?:[「『](?P<text>.+)[』」]|(?P<paren>（.+）))$", re.S)
_CONTROL = {0xF0: b"\r\n", 0xF2: b"\\p", 0xF3: b"\\c", 0xF5: b"\\u"}
_ESCAPES = dict(zip("abfnrtv", "\a\b\f\n\r\t\v"))
_ARGUMENT_KINDS = {"ES.SEL.SET": "choice", "ES.CHAR.NAME": "name"}


class ScriptError(ValueError):
    """The script cannot be read; the text is the reason shown to the owner."""


class Attr(NamedTuple):
    id: int
    type: int
    size: int
    offset: int
    value: bytes | None  # None for a number: a jump or a RETURNCODE


class Command(NamedTuple):
    name: str
    attrs: range  # indexes into Script.attrs


class Script(NamedTuple):
    blob: bytes
    key: bytes
    commands: tuple[Command, ...]
    attrs: tuple[Attr, ...]


class Entry(NamedTuple):
    kind: str  # "text", "choice", "name" (a name-list call) or "string"
    slots: tuple[int, ...]  # the attributes that hold it, in order
    name: str | None
    message: str


def command_names(ysc: bytes) -> tuple[str, ...]:
    """The command names of `ysc.ybn`, by command id."""
    if len(ysc) < 16 or ysc[:4] != COMMANDS_MAGIC:
        raise ScriptError("not a command list")
    at = 16

    def word() -> str:
        nonlocal at
        end = ysc.index(0, at)
        found, at = ysc[at:end].decode("cp932"), end + 1
        return found

    names = []
    try:
        for _ in range(struct.unpack_from("<I", ysc, 8)[0]):
            names.append(word())
            arguments, at = ysc[at], at + 1
            for _ in range(arguments):
                word()
                at += 2
    except (ValueError, IndexError) as error:  # no NUL, past the end, or not cp932
        raise ScriptError("the command list is cut short or broken") from error
    if at > len(ysc):
        raise ScriptError("the command list is cut short or broken")
    return tuple(names)


def xor(data: bytes, key: bytes) -> bytes:
    pad = (key * (len(data) // 4 + 1))[:len(data)]
    return (int.from_bytes(data, "little") ^ int.from_bytes(pad, "little")).to_bytes(len(data), "little")


def sections(blob: bytes) -> list[bytes]:
    """The four sections, still encrypted, each inside the file."""
    if len(blob) < HEADER.size or blob[:4] != MAGIC:
        raise ScriptError("not a YSTB script")
    _, _, count, *sizes, _ = HEADER.unpack_from(blob)
    if sizes[0] != count * 4 or sizes[1] % DESCRIPTOR.size:
        raise ScriptError("the section sizes do not fit the command count")
    if HEADER.size + sum(sizes) > len(blob):
        raise ScriptError("the script is cut short")
    found, at = [], HEADER.size
    for size in sizes:
        found.append(blob[at:at + size])
        at += size
    return found


def read(blob: bytes, names: Sequence[str]) -> Script:
    """The commands and attributes. Values out of order are read like any others, as VNTextPatch reads them."""
    code, descriptors, values, _ = sections(blob)
    if not descriptors:  # no key, so the commands cannot be decoded; there is no text either
        return Script(blob, bytes(4), (), ())
    key = descriptors[_KEY_AT:_KEY_AT + 4]
    code, descriptors, values = xor(code, key), xor(descriptors, key), xor(values, key)
    total = len(descriptors) // DESCRIPTOR.size
    commands, numbers, used = [], set(), 0
    for command_id, count in zip(code[::4], code[1::4]):
        if command_id >= len(names):
            raise ScriptError(f"unknown command {command_id}")
        name, attrs = names[command_id], range(used, used + count)
        used += count
        if used > total:
            raise ScriptError("the commands hold more values than the script describes")
        commands.append(Command(name, attrs))
        if name == "RETURNCODE":
            numbers.update(attrs)
        elif name in JUMPS:
            numbers.update(attrs[1:])
    attrs = tuple(
        _attr(fields, values, index in numbers) for index, fields in enumerate(DESCRIPTOR.iter_unpack(descriptors))
    )
    return Script(blob, key, tuple(commands), attrs)


def _attr(fields: tuple[int, int, int, int], values: bytes, is_number: bool) -> Attr:
    attr_id, kind, size, offset = fields
    if is_number:  # size and offset are a jump's target, not a place in the values
        return Attr(attr_id, kind, size, offset, None)
    if offset + size > len(values):
        raise ScriptError("a value lies outside the script")
    return Attr(attr_id, kind, size, offset, values[offset:offset + size])


def is_lead(byte: int) -> bool:
    """Whether a cp932 letter that starts with `byte` has a second byte."""
    return 0x81 <= byte < 0xA0 or 0xE0 <= byte < 0xFD


def letters(data: bytes) -> list[bytes]:
    """The cp932 letters. A second byte can be a backslash or a backtick, so bytes are never searched."""
    found, at = [], 0
    while at < len(data):
        size = 2 if is_lead(data[at]) else 1
        found.append(data[at:at + size])
        at += size
    return found


def standard(data: bytes) -> bytes:
    """The game's two-byte control marks, as VNTextPatch shows them."""
    out, i = bytearray(data), 0
    while i < len(out) - 1:
        if out[i] == 0xEF:
            out[i:i + 2] = _CONTROL.get(out[i + 1], out[i:i + 2])
            i += 2
        else:
            i += 2 if is_lead(out[i]) else 1
    return bytes(out)


def _spelled(expression: bytes) -> bytes | None:
    """The bytes of `$_CHR(0xEF)+$_CHR(0xF0)...`, which spells them one at a time in `EF xx` pairs."""
    if len(expression) < 33 or (len(expression) - 15) % 36 != 18:
        return None
    out, at, variable = bytearray(), 0, expression[4:6]
    while at < len(expression):
        item = expression[at:at + 15]
        if not (item[0] == _INDEX and item[4:6] == variable and item[6] == _SET and item[11] == ord(")")):
            return None
        code = int.from_bytes(item[9:11], "little")
        if code > 255 or len(out) % 2 == 0 and code != 0xEF:
            return None
        out.append(code)
        at += 15
        if len(out) > 1:
            if expression[at] != ord("+"):
                return None
            at += 3
    return bytes(out)


def constant_text(expression: bytes) -> str | None:
    """The text of an expression that is one quoted string."""
    if len(expression) < 3 or expression[0] != CONSTANT:
        return None
    if 3 + int.from_bytes(expression[1:3], "little") != len(expression):
        return None
    quoted = expression[4:-1].decode("cp932", "replace")
    plain = re.sub(r"\\(.)", lambda m: _ESCAPES.get(m[1], m[1]), quoted, flags=re.S)
    return re.sub(r"(?<!\r)\n", "\r\n", plain)


def shown_text(attr: Attr) -> str | None:
    """The text an attribute shows; None for a number or an expression that is not fixed text."""
    if attr.value is None:
        return None
    if attr.type == WORD_TYPE:
        return standard(attr.value).decode("cp932", "replace")
    if attr.type != EXPRESSION_TYPE:
        return None
    found = constant_text(attr.value)
    if found is None and (spelled := _spelled(attr.value)) is not None:
        found = standard(spelled).decode("cp932", "replace")
    return found


def call_arguments(script: Script, command: Command) -> tuple[str, list[int]]:
    """For a `GOSUB` that shows its arguments: their kind and attributes. Else no attributes."""
    if not command.attrs:
        raise ScriptError("a call has no target")
    first, *rest = command.attrs
    kind = _ARGUMENT_KINDS.get((shown_text(script.attrs[first]) or "").upper(), "")
    return kind, rest if kind else []


def _groups(script: Script) -> Iterator[tuple[str, tuple[int, ...]]]:
    """The kind and attributes of every entry. A sentence runs over `WORD` and `_` commands until another one."""
    pieces: list[int] = []
    shown = False  # whether any piece has something to show
    for command in script.commands:
        is_word = command.name == "WORD"
        if is_word or command.name == "_":
            if not command.attrs:
                raise ScriptError("a text command has no value")
            attr = script.attrs[command.attrs[0]]
            text = shown_text(attr)
            if is_word or "\\p" not in (text or ""):
                pieces.append(command.attrs[0])
                shown = shown or bool(attr.size) and (is_word or text is not None)
                continue
        if shown:
            yield "text", tuple(pieces)
        pieces, shown = [], False
        if command.name == "GOSUB":
            kind, arguments = call_arguments(script, command)
            for index in arguments:
                if not shown_text(script.attrs[index]):
                    break
                yield kind, (index,)
        elif command.name not in ("RETURNCODE", "_", "CG"):
            for index in command.attrs:
                attr = script.attrs[index]
                if attr.type == EXPRESSION_TYPE and any(c >= "\u3000" for c in shown_text(attr) or ""):
                    yield "string", (index,)
    if shown:
        yield "text", tuple(pieces)


def entries(script: Script) -> tuple[Entry, ...]:
    found = []
    for kind, slots in _groups(script):
        whole = "".join(shown_text(script.attrs[i]) or "" for i in slots)
        named = NAMED.match(whole)
        name, message = (named["name"], named["text"] or named["paren"]) if named else (None, whole)
        found.append(Entry(kind, slots, name, message))
    return tuple(found)


def as_json(found: Iterable[Entry]) -> list[dict]:
    """The entries as VNTextPatch writes them."""
    return [
        {"message": e.message} if e.name is None else {"name": e.name, "message": e.message} for e in found
    ]


def listed_names(scripts: Iterable[Script]) -> frozenset[str]:
    """The first argument of every `ES.CHAR.NAME` call: the names the game looks for."""
    found = set()
    for script in scripts:
        for command in script.commands:
            if command.name != "GOSUB":
                continue
            kind, arguments = call_arguments(script, command)
            if kind == "name" and arguments and (name := shown_text(script.attrs[arguments[0]])):
                found.add(name)
    return frozenset(found)


def speaker(name: str | None, listed: Collection[str]) -> str | None:
    """Who speaks: the name without its voice code. A game with a name list has no other speakers than those."""
    if name is None:
        return None
    if code := CODE.match(name):
        name = name[code.end():]
    bracketed = name.startswith("【") and name.endswith("】")
    if listed and not bracketed and name not in listed:
        return None
    return name or None
