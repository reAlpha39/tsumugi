"""The older Kirikiri protection (Wamsoft's CxEncryption) for a game whose exe holds its own key data.

File names are readable, contents are XORed. The bytes to XOR with come from a small program that the game builds from a
seed; the key data says how. Here that program is an expression that is evaluated, so no code from the exe ever runs.
The algorithm follows GARbro's KiriKiriCx.cs (MIT, Copyright (C) 2014-2018 by morkt;
the license text is in tools/GARbro/LICENSE-GARbro.txt).
"""

import struct
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

EXE_LIMIT = 256 * 1024 * 1024  # an exe over this is not searched; the two known ones are under 5 MB
MODULE_LIMIT = 16 * 1024 * 1024  # what the packed DLL may unpack to; the known one is 105,984 bytes

_MODULE_MARKER = b"internal module\0"
_ZLIB_WITHIN = 0x100  # the zlib data starts this close after the marker
_PARAMS_MARKER = b"--data--PARAMS\0"
_TABLE_MARKER = b"TABLE\0"
_PARAMS = struct.Struct("<8s6s3sBHH")  # order bytes (even, odd, prolog), generator, mask, offset
_TABLE = struct.Struct("<1024I")
_SIZE = struct.Struct("<H")

_M32 = 0xFFFFFFFF
_SEEDS = 0x80
_STAGES = range(5, 0, -1)
_PROGRAM_LIMIT = 128  # bytes of x86 code; a program over it is built again one stage smaller, from where the generator is

# What the DLL does in its branches, in the order in which its order bytes name them.
_EVEN = ("not", "neg", "inc", "dec", "swap", "xor", "add", "table")
_ODD = ("sum", "sub", "rsub", "mul", "shl", "shr")
_PROLOG = ("const", "arg", "table")
# The same steps in GARbro's numbering, which `CxKey` uses, and the bytes of code each one takes.
_EVEN_STEPS = (("not", 2), ("dec", 1), ("neg", 2), ("inc", 1), ("table", 13), ("swap", 21), ("xor", 5), ("add", 5))
_ODD_STEPS = (("shr", 9), ("shl", 9), ("sum", 2), ("rsub", 4), ("mul", 3), ("sub", 2))
_PROLOG_STEPS = ("const", "arg", "table")

Node = tuple  # ("arg",), ("const", value), (step, node), (step, node, value) or (step, left, right)


class CxUnsupported(Exception):
    """The exe holds a key record that this reader cannot use."""


@dataclass(frozen=True)
class CxKey:
    even: tuple[int, ...]
    odd: tuple[int, ...]
    prolog: tuple[int, ...]
    mask: int
    offset: int
    table: tuple[int, ...]


@dataclass(frozen=True)
class CxPart:
    """How one part of a file is scrambled: every byte with `byte`, and the ones at `at1` and `at2` once more."""
    byte: int
    at1: int
    extra1: int
    at2: int
    extra2: int


def find_key(exe: bytes) -> CxKey | None:
    """The key in a DLL packed in the exe, or None. Raises CxUnsupported for a record of a kind we do not know."""
    at = exe.find(_MODULE_MARKER)
    while at >= 0:
        start = at + len(_MODULE_MARKER)
        module = _unpack_module(exe, start)
        if module is not None and (record := module.find(_PARAMS_MARKER)) >= 0:
            return _parse_record(module, record + len(_PARAMS_MARKER))
        at = exe.find(_MODULE_MARKER, start)
    return None


def _unpack_module(exe: bytes, start: int) -> bytes | None:
    at = exe.find(b"\x78", start, start + _ZLIB_WITHIN)
    while at >= 0:
        unpacker = zlib.decompressobj()
        try:
            module = unpacker.decompress(memoryview(exe)[at:at + MODULE_LIMIT], MODULE_LIMIT)
        except zlib.error:
            module = b""
        if unpacker.eof and module.startswith(b"MZ"):
            return module
        at = exe.find(b"\x78", at + 1, start + _ZLIB_WITHIN)
    return None


def _parse_record(module: bytes, at: int) -> CxKey:
    params = _sized(module, at, _PARAMS.size, "parameters")
    at += _SIZE.size + _PARAMS.size
    if module[at:at + len(_TABLE_MARKER)] != _TABLE_MARKER:
        raise CxUnsupported("the key record has no table where its size says")
    table = _sized(module, at + len(_TABLE_MARKER), _TABLE.size, "table")
    even, odd, prolog, generator, mask, offset = _PARAMS.unpack(params)
    if generator != 0:
        raise CxUnsupported(f"the key uses random generator {generator}, and only generator 0 is supported")
    return CxKey(_order(even, _EVEN, [name for name, _ in _EVEN_STEPS]), _order(odd, _ODD, [name for name, _ in _ODD_STEPS]),
                 _order(prolog, _PROLOG, _PROLOG_STEPS), mask, offset, _TABLE.unpack(table))


def _sized(module: bytes, at: int, size: int, what: str) -> bytes:
    data = module[at + _SIZE.size:at + _SIZE.size + size]
    if len(data) != size or _SIZE.unpack_from(module, at)[0] != size:
        raise CxUnsupported(f"the key record's {what} have an unknown size")
    return data


def _order(stored: bytes, branches: tuple[str, ...], steps: list[str] | tuple[str, ...]) -> tuple[int, ...]:
    """The DLL stores the random value that picks each branch; this turns it round to the step for each value."""
    if sorted(stored) != list(range(len(branches))):
        raise CxUnsupported("the key record holds an order that repeats or skips a value")
    return tuple(steps.index(branches[stored.index(value)]) for value in range(len(stored)))


class _TooLong(Exception):
    pass


class _Builder:
    """Builds one program. The generator and the size count change with every step, as they do in the DLL."""

    def __init__(self, key: CxKey, seed: int):
        self._key, self._state, self._size = key, seed, 0

    def build(self) -> Node:
        for stage in _STAGES:
            self._size = 0
            try:
                self._take(9)
                node = self._binary(stage)
                self._take(6)
                return node
            except _TooLong:
                continue
        raise AssertionError("a program of one stage always fits")

    def _random(self) -> int:
        old = self._state
        self._state = (old * 0x41C64E6D + 12345) & _M32
        return self._state ^ (old << 16 & _M32) ^ (old >> 16)

    def _take(self, size: int) -> None:
        if self._size + size > _PROGRAM_LIMIT:
            raise _TooLong
        self._size += size

    def _const(self, before: int) -> int:
        self._take(before)
        value = self._random()
        self._take(4)
        return value

    def _either(self, stage: int) -> Node:
        return self._binary(stage) if self._random() & 1 else self._unary(stage)

    def _first(self) -> Node:
        step = _PROLOG_STEPS[self._key.prolog[self._random() % 3]]
        if step == "arg":
            self._take(2)
            return ("arg",)
        if step == "const":
            return ("const", self._const(1))
        return ("table", ("const", self._const(7)))

    def _binary(self, stage: int) -> Node:
        if stage == 1:
            return self._first()
        self._take(1)
        right = self._either(stage - 1)
        self._take(2)
        left = self._either(stage - 1)
        step, size = _ODD_STEPS[self._key.odd[self._random() % 6]]
        self._take(size)
        self._take(1)
        return (step, left, right)

    def _unary(self, stage: int) -> Node:
        if stage == 1:
            return self._first()
        node = self._either(stage - 1)
        step, size = _EVEN_STEPS[self._key.even[self._random() & 7]]
        if step == "xor":
            return (step, node, self._const(1))
        if step == "add":
            adds = self._random() & 1
            value = self._const(1)
            return (step, node, value if adds else -value)
        self._take(size)
        return (step, node)


_UNARY: dict[str, Callable[[int], int]] = {
    "not": lambda a: ~a, "dec": lambda a: a - 1, "neg": lambda a: -a, "inc": lambda a: a + 1,
    "swap": lambda a: (a & 0xAAAAAAAA) >> 1 | (a & 0x55555555) << 1,
}
_BINARY: dict[str, Callable[[int, int], int]] = {
    "shr": lambda a, b: a >> (b & 15), "shl": lambda a, b: a << (b & 15), "sum": lambda a, b: a + b,
    "rsub": lambda a, b: b - a, "mul": lambda a, b: a * b, "sub": lambda a, b: a - b,
}


class CxCipher:
    def __init__(self, key: CxKey):
        self._key = key
        self.program = lru_cache(maxsize=_SEEDS)(lambda seed: _Builder(key, seed).build())

    def decode(self, data: bytes, checksum: int) -> bytes:
        """The whole file `data` (its segments joined) whose stored checksum is `checksum`. Encoding is the same step."""
        boundary = min((checksum & self._key.mask) + self._key.offset, len(data))
        return (_apply(self.parts(checksum), data[:boundary], 0)
                + _apply(self.parts(checksum ^ checksum >> 16), data[boundary:], boundary))

    def parts(self, key: int) -> CxPart:
        node, arg = self.program(key % _SEEDS), key // _SEEDS
        first, second = self.evaluate(node, arg), self.evaluate(node, arg ^ _M32)
        at1, at2 = second >> 16, second & 0xFFFF
        return CxPart(first & 0xFF or 1, at1, first >> 8 & 0xFF, at2 + (at1 == at2), first >> 16 & 0xFF)

    def evaluate(self, node: Node, arg: int) -> int:
        step = node[0]
        if step == "arg":
            return arg
        if step == "const":
            return node[1]
        value = self.evaluate(node[1], arg)
        if step == "table":
            return self._key.table[value & 0x3FF]
        if step == "xor":
            return value ^ node[2]
        if step == "add":
            return value + node[2] & _M32
        if step in _UNARY:
            return _UNARY[step](value) & _M32
        return _BINARY[step](value, self.evaluate(node[2], arg)) & _M32


def _apply(part: CxPart, data: bytes, start: int) -> bytes:
    out = bytearray(data.translate(bytes(b ^ part.byte for b in range(256))))
    for at, extra in ((part.at1, part.extra1), (part.at2, part.extra2)):
        if start <= at < start + len(out):
            out[at - start] ^= extra
    return bytes(out)
