"""Reading a `YSTB` far enough to prove what an export wrote: the layout, the key, and the values it carries."""

import struct

import pytest

from app.engines.yuris import ystb
from tests.fakes import fake_ystb

MESSAGES = [{"message": "こんにちは"}, {"name": "少女", "message": "「え？」"}]


def test_values_are_decoded_from_the_descriptor_key():
    blob = fake_ystb(MESSAGES)
    values = ystb.values(blob)
    assert values != blob[0x20:]  # the sections really are XORed
    assert "こんにちは".encode("cp932") in values


def test_contains_finds_a_message_the_script_holds():
    assert ystb.contains(fake_ystb(MESSAGES), "こんにちは")
    assert ystb.contains(fake_ystb(MESSAGES), "「え？」")


def test_contains_does_not_find_a_message_the_script_lacks():
    assert not ystb.contains(fake_ystb(MESSAGES), "a translation nobody wrote")
    assert not ystb.contains(fake_ystb(MESSAGES), "こんにちは、世界")  # not a prefix match


def test_contains_ignores_where_the_tool_broke_a_line():
    """The tool may break a message it writes; the text is still there, so the check must not read that as loss."""
    broken = fake_ystb([{"message": "あ" * 20 + "\r\n" + "い" * 20}])
    assert ystb.contains(broken, "あ" * 20 + "\r\n" + "い" * 20)


def test_holds_checks_a_message_against_values_decoded_once():
    """A caller with many messages for one script decodes once and asks `holds` per message; `contains` is the
    one-question convenience and must agree with it."""
    blob = fake_ystb(MESSAGES)
    plain = ystb.strip_breaks(ystb.values(blob))
    assert ystb.holds(plain, "こんにちは")
    assert ystb.holds(plain, "「え？」")
    assert not ystb.holds(plain, "a translation nobody wrote")
    assert ystb.holds(plain, "こんにちは") == ystb.contains(blob, "こんにちは")


def test_a_real_shaped_header_is_read_at_its_documented_offsets():
    """The layout the real tool writes, checked against the fields this module claims: the descriptor starts at
    `0x20 + instructions`, and the values at the descriptor plus its own size."""
    instructions, descriptor = 8, 16
    values = b"\x00" * 4 + "テスト".encode("cp932") + b"\x00" * 10
    header = struct.pack("<4s7i", b"YSTB", 0x1EE, 0, instructions, descriptor, len(values), 0, 0)
    key = b"\x11\x22\x33\x44"
    plain = header + b"\x00" * instructions + b"\x00" * descriptor + values
    blob = plain[:0x20] + bytes(b ^ key[i % 4] for i, b in enumerate(plain[0x20:]))
    assert ystb._parse(blob) == (key, 0x20 + instructions + descriptor, len(values))
    assert ystb.contains(blob, "テスト")


def test_a_file_that_is_not_a_ystb_raises():
    with pytest.raises(ystb.YstbFormatError, match="not a YSTB"):
        ystb.values(b"NOTAYSTB" + b"\x00" * 64)


def test_a_truncated_script_raises_rather_than_reading_past_its_end():
    blob = fake_ystb(MESSAGES)
    with pytest.raises(ystb.YstbFormatError):
        ystb.values(blob[:0x24])


def test_a_values_length_past_the_end_of_the_file_raises():
    blob = bytearray(fake_ystb(MESSAGES))
    struct.pack_into("<i", blob, 0x14, 1 << 20)  # the values claim far more than the file holds
    with pytest.raises(ystb.YstbFormatError, match="run past the end"):
        ystb.values(bytes(blob))
