import json
import random
import struct
from contextlib import suppress

import pytest

from app.engines.bgi.script import MAGIC, ScriptError, as_json, read_script
from tests.engines.bgi.helpers import FIXTURES, SCENE_A, bgi_script

CUE = b"\xff\x01"
SAY = (0x0140,)


def push(text):
    return (0x0003, text)


@pytest.mark.parametrize("name", ["scene_a", "scene_b"])
def test_real_scripts_read_as_vntextpatch_read_them(name):
    entries = as_json(read_script((FIXTURES / f"{name}.bgi").read_bytes()))
    assert entries == json.loads((FIXTURES / f"{name}.json").read_text("utf-8"))


def test_an_entry_knows_where_its_operands_are():
    [entry] = read_script(bgi_script(push("なな"), push("こんにちは"), SAY))
    assert [n.operand for n in entry.names] == [40]
    assert entry.message == (48, "こんにちは".encode("cp932"))


def test_the_opcodes_found_in_one_night_after_have_no_operands():
    data = bgi_script((0x017B,), (0x020D,), (0x04B8,), push("なな"), push("こんにちは"), SAY)
    assert as_json(read_script(data)) == [{"name": "なな", "message": "こんにちは"}]


def test_the_mark_is_read_as_the_import_stores_it():
    data = bgi_script(push("あ@@い"), SAY).replace(b"@@", CUE)
    assert as_json(read_script(data)) == [{"message": "あ\uf8f3\x01い"}]


def test_choices_come_from_select_ex_and_from_0x0160():
    by_call = bgi_script(push("はい"), push("いいえ"), push("_SelectEx"), (0x001C,))
    by_opcode = bgi_script(push("はい"), push("いいえ"), (0x0160,))
    assert as_json(read_script(by_call)) == as_json(read_script(by_opcode)) == [{"message": "はい"}, {"message": "いいえ"}]


def test_odd_code_follows_vntextpatch():
    say_hello = (push("こんにちは"), SAY)
    # a call with nothing pushed is skipped; a name before an empty message goes to the next message
    assert as_json(read_script(bgi_script((0x001C,), push("なな"), push(""), SAY, *say_hello))) == [
        {"name": "なな", "message": "こんにちは"}]
    assert as_json(read_script(bgi_script(push("なな"), push(""), SAY, push("リコ"), *say_hello))) == [
        {"names": ["なな", "リコ"], "message": "こんにちは"}]
    assert read_script(bgi_script(push("flag"), (0x00FE,))) == []  # a string nobody shows


@pytest.mark.parametrize("data, reason", [
    (bgi_script((0x0021,), (0x7FFF,)), "Opcode 0x7FFF at 0x4 is not in the operand table"),
    (bgi_script(SAY), "the message at 0x0 has no text"),
    (bgi_script((0x0003, 9999), SAY), "the string address at 0x4 points outside the script"),
    (b"BurikoCompiledScriptVer0.98\0" + bytes(16), "not a BurikoCompiledScriptVer1.00 script"),
    (MAGIC + struct.pack("<i", -99) + bytes(16), "the code starts outside the script"),
    (MAGIC, "the code is cut off at 0x1C"),
])
def test_a_script_that_cannot_be_read_says_why(data, reason):
    with pytest.raises(ScriptError) as error:
        read_script(data)
    assert str(error.value) == reason


def test_a_bad_address_nobody_reads_is_not_an_error():
    assert read_script(bgi_script((0x0003, 9999), (0x00FE,))) == []


def test_a_damaged_script_never_raises_anything_else():
    rng = random.Random(1)
    for length in range(0, len(SCENE_A), 101):
        data = bytearray(SCENE_A[:length])
        if length > 40:
            data[rng.randrange(28, length)] ^= 0xFF
        with suppress(ScriptError):
            read_script(bytes(data))
