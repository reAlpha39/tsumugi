"""Reading a Yu-ris `YSTB` scenario far enough to prove what an export actually wrote.

A scenario is a 32-byte plain header, then an attribute descriptor whose own header holds the XOR key, then the
attribute values. Everything from `0x20` on is XORed with that key as a rotating 4-byte pattern.

This exists because VNTextPatch's Yu-ris extractor reports `Total lines: 0` for some script shapes whose text it
wrote perfectly well, so re-extracting cannot tell a lost translation from a parsing quirk. Reading the values can.
"""

import struct

MAGIC = b"YSTB"
BREAK = b"\xef\xf0"  # the line break VNTextPatch writes into a message
_HEADER_SIZE = 0x20
_DESCRIPTOR_SIZE_AT = 0x0C  # the descriptor's size, which places its start after the header
_VALUES_AT_AT = 0x10  # where the values start, relative to the descriptor
_VALUES_LENGTH_AT = 0x14  # how long the values are
_KEY_AT = 8  # within the descriptor: the XOR key, which decodes to zero there


class YstbFormatError(Exception):
    """The file is not a YSTB scenario this can read."""


def _parse(blob: bytes) -> tuple[bytes, int, int]:
    """(key, values offset, values length), every offset checked against the bytes actually present."""
    if len(blob) < _HEADER_SIZE or blob[:4] != MAGIC:
        raise YstbFormatError("not a YSTB scenario")
    descriptor = _HEADER_SIZE + struct.unpack_from("<i", blob, _DESCRIPTOR_SIZE_AT)[0]
    if descriptor < _HEADER_SIZE or descriptor + _KEY_AT + 4 > len(blob):
        raise YstbFormatError("the attribute descriptor runs past the end of the file")
    values = descriptor + struct.unpack_from("<i", blob, _VALUES_AT_AT)[0]
    length = struct.unpack_from("<i", blob, _VALUES_LENGTH_AT)[0]
    if length < 0 or values < _HEADER_SIZE or values + length > len(blob):
        raise YstbFormatError("the attribute values run past the end of the file")
    return blob[descriptor + _KEY_AT:descriptor + _KEY_AT + 4], values, length


def decode(blob: bytes) -> bytes:
    """The scenario with its XORed sections in the clear; the header is never encrypted."""
    key = _parse(blob)[0]
    return blob[:_HEADER_SIZE] + bytes(b ^ key[i % 4] for i, b in enumerate(blob[_HEADER_SIZE:]))


def values(blob: bytes) -> bytes:
    """The attribute values, decoded: where every message of the scenario lives."""
    _, offset, length = _parse(blob)
    return decode(blob)[offset:offset + length]


def strip_breaks(values: bytes) -> bytes:
    """The decoded values with the tool's line breaks removed, so where it broke a message cannot hide its text.
    `values()` XORs the whole section, so a caller checking many messages decodes and strips once."""
    return values.replace(BREAK, b"")


def holds(plain: bytes, message: str) -> bool:
    """True when the break-free values carry `message` as cp932. A message's own breaks are `\\r\\n` in the
    sidecar and `BREAK` in the script, so both sides are normalised."""
    return message.replace("\r\n", "").encode("cp932") in plain


def contains(blob: bytes, message: str) -> bool:
    """One message against a whole script, for a caller with a single question: this decodes the script, so a
    loop over a script's messages must call `values()` and `strip_breaks()` once and `holds()` per message."""
    return holds(strip_breaks(values(blob)), message)
