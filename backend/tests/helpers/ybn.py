"""Small `.ybn` and `ysc.ybn` files for tests, laid out the way the Yu-ris compiler lays them out."""

import struct
from typing import NamedTuple

NAMES = ("WORD", "_", "RETURNCODE", "GOSUB", "LET", "IF", "ELSE", "IFEND", "LOOP", "CG", "RETURN")
KEY = b"\x60\x5e\x41\x4a"


class Jump(NamedTuple):
    target: int  # a command index
    own: bool = False  # the offset is the position after its own condition, not the target's


class Number(NamedTuple):
    value: int  # a message number: offset 0, whatever the number


def xor(data: bytes, key: bytes) -> bytes:
    return bytes(b ^ key[i % 4] for i, b in enumerate(data))


def build_ysc(names=NAMES) -> bytes:
    body = b"".join(name.encode("cp932") + b"\0\0" for name in names)  # name, then no arguments
    return b"YSCM" + struct.pack("<III", 500, len(names), 0) + body


def text(s: str) -> bytes:
    return s.encode("cp932").replace(b"\r\n", b"\xef\xf0")


def const(s: str) -> tuple[int, bytes]:
    quoted = b'"' + s.replace("\\", "\\\\").encode("cp932") + b'"'
    return 3, b"M" + struct.pack("<H", len(quoted)) + quoted


def var(n: int = 1) -> tuple[int, bytes]:
    return 3, b"V\x03\x00$" + struct.pack("<H", n)


def rowbreak(mark: int = 0xF0) -> tuple[int, bytes]:
    """`($v[239]+$v[240])`: one byte of the break, or of another `EF xx` mark, per array item."""
    items = [var(9)[1] + b"W\x02\x00" + struct.pack("<H", code) + b")\x01\x00\x00" for code in (0xEF, mark)]
    return 3, items[0] + items[1] + b"+\x00\x00"


def jump(target: int) -> Jump:
    return Jump(target)


def own_jump(target: int) -> Jump:
    return Jump(target, own=True)


def number(value: int) -> Number:
    return Number(value)


def build_ybn(commands: list[tuple[str, list]], key: bytes = KEY, names=NAMES) -> bytes:
    """An attribute is `bytes` (a WORD value), a `(type, bytes)` pair, a `jump` or a `number`."""
    values, starts, flat = b"", [], []
    for at, (_, attrs) in enumerate(commands):
        starts.append(len(values))
        for attr in attrs:
            if isinstance(attr, Jump):
                flat.append((attr, at + 1))
            elif isinstance(attr, Number):
                flat.append((0, attr.value, 0))
            else:
                attr = (0, attr) if isinstance(attr, bytes) else attr
                flat.append((attr[0], len(attr[1]), len(values)))
                values += attr[1]
    starts.append(len(values))
    descriptors = b"".join(
        struct.pack("<HHII", 0, *(
            (0, a[0].target, starts[a[1] if a[0].own else a[0].target]) if isinstance(a[0], Jump) else a
        ))
        for a in flat
    )
    code = b"".join(struct.pack("<4B", names.index(name), len(attrs), 0, 0) for name, attrs in commands)
    lines = bytes(4 * len(commands))
    header = struct.pack("<4s7I", b"YSTB", 500, len(commands), len(code), len(descriptors), len(values), len(lines), 0)
    return header + b"".join(xor(section, key) for section in (code, descriptors, values, lines))


def story(entries: list[dict]) -> bytes:
    commands = []
    for entry in entries:
        name, message = entry.get("name"), entry["message"]
        line = f"{name}「{message}」" if name else message
        commands.append(("WORD", [text(line)]))
        commands.append(("RETURNCODE", [number(len(commands))]))
    return build_ybn(commands)
