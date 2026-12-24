"""Blowfish as CatSystem2 uses it: little-endian uint32 pairs, and the bytes past the last whole block stay as they are.

The key is mixed in big-endian words, as the standard says.
"""

from __future__ import annotations

import struct
from collections.abc import Sequence

_MASK = 0xFFFFFFFF


def _pi_words(count: int) -> list[int]:
    """The first `count` 32-bit words after pi's binary point (Machin's formula)."""
    guard = 64
    bits = count * 32 + guard
    one = 1 << bits

    def atan_inverse(x: int) -> int:
        term = total = one // x
        k = 1
        while term:
            term //= x * x
            k += 2
            total += -(term // k) if (k // 2) % 2 else term // k
        return total

    fraction = ((16 * atan_inverse(5) - 4 * atan_inverse(239)) - 3 * one) >> guard
    return [fraction >> 32 * (count - 1 - i) & _MASK for i in range(count)]


# The standard's tables are the fraction of pi: 18 subkeys, then four boxes of 256.
_PI = _pi_words(18 + 4 * 256)


class Blowfish:
    def __init__(self, key: bytes) -> None:
        self._boxes = [_PI[18 + 256 * i:18 + 256 * (i + 1)] for i in range(4)]
        key_words = (bytes(key[(i + j) % len(key)] for j in range(4)) for i in range(0, 72, 4))
        self._keys = [p ^ int.from_bytes(word, "big") for p, word in zip(_PI, key_words)]
        left = right = 0
        for table in (self._keys, *self._boxes):
            for i in range(0, len(table), 2):
                left, right = self._block(left, right, self._keys)
                table[i], table[i + 1] = left, right

    def encrypt(self, data: bytes) -> bytes:
        return self._run(data, self._keys)

    def decrypt(self, data: bytes) -> bytes:
        return self._run(data, self._keys[::-1])

    def _run(self, data: bytes, keys: Sequence[int]) -> bytes:
        whole = len(data) // 8 * 8
        words = struct.unpack(f"<{whole // 4}I", data[:whole])
        out: list[int] = []
        for i in range(0, len(words), 2):
            out += self._block(words[i], words[i + 1], keys)
        return struct.pack(f"<{len(out)}I", *out) + data[whole:]

    def _block(self, left: int, right: int, keys: Sequence[int]) -> tuple[int, int]:
        a, b, c, d = self._boxes
        for i in range(16):
            left ^= keys[i]
            right ^= (((a[left >> 24] + b[left >> 16 & 255]) ^ c[left >> 8 & 255]) + d[left & 255]) & _MASK
            left, right = right, left
        return right ^ keys[17], left ^ keys[16]
