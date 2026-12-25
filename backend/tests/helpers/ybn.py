"""Small `.ybn` and `ysc.ybn` files for tests, laid out the way the Yu-ris compiler lays them out."""

import struct
from typing import NamedTuple

NAMES = ("WORD", "_", "RETURNCODE", "GOSUB", "LET", "IF", "ELSE", "IFEND", "LOOP", "CG", "RETURN")
KEY = b"\x60\x5e\x41\x4a"


class Jump(NamedTuple):
    target: int  # a command index


def xor(data: bytes, key: bytes) -> bytes:
    return bytes(b ^ key[i % 4] for i, b in enumerate(data))


def build_ysc(names=NAMES) -> bytes:
    body = b"".join(name.encode("cp932") + b"\0\0" for name in names)  # name, then no arguments
    return b"YSCM" + struct.pack("<III", 500, len(names), 0) + body


def text(s: str) -> bytes:
    return s.encode("cp932").replace(b"\r\n", b"\xef\xf0")


def const(s: str) -> tuple[int, bytes]:
    quoted = b'"' + s.encode("cp932").replace(b"\\", b"\\\\") + b'"'
    return 3, b"M" + struct.pack("<H", len(quoted)) + quoted


def var(n: int = 1) -> tuple[int, bytes]:
    return 3, b"V\x03\x00$" + struct.pack("<H", n)


def rowbreak() -> tuple[int, bytes]:
    """`($v[239]+$v[240])`: one byte of the break per array item."""
    items = [var(9)[1] + b"W\x02\x00" + struct.pack("<H", code) + b")\x01\x00\x00" for code in (0xEF, 0xF0)]
    return 3, items[0] + items[1] + b"+\x00\x00"


def jump(target: int) -> Jump:
    return Jump(target)


def build_ybn(commands: list[tuple[str, list]], key: bytes = KEY, names=NAMES) -> bytes:
    """An attribute is `bytes` (a WORD value), a `(type, bytes)` pair, or a `jump`."""
    values, starts, flat = b"", [], []
    for _, attrs in commands:
        starts.append(len(values))
        for attr in attrs:
            if not isinstance(attr, Jump):
                attr = (0, attr) if isinstance(attr, bytes) else attr
                flat.append((attr[0], len(attr[1]), len(values)))
                values += attr[1]
            else:
                flat.append(attr)
    starts.append(len(values))
    descriptors = b"".join(
        struct.pack("<HHII", 0, *((0, a.target, starts[a.target]) if isinstance(a, Jump) else a)) for a in flat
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
        commands.append(("RETURNCODE", [jump(len(commands))]))
    return build_ybn(commands)
