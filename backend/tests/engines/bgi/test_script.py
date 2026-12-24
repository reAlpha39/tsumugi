import json
import os
import random
import struct
from contextlib import suppress
from pathlib import Path

import pytest

from app.engines.bgi.script import MAGIC, ScriptError, as_json, check_script, read_script, write_script
from tests.engines.bgi.helpers import FIXTURES, SCENE_A, bgi_script, font_call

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


def test_only_the_translated_text_changes_and_the_marks_stay():
    data = bgi_script(push("なな"), push("あ@@"), SAY, push("い@@"), SAY).replace(b"@@", CUE)
    first, _ = read_script(data)
    texts = {first.names[0].operand: b"Nana", first.message.operand: b"Ah" + CUE}
    written = write_script(data, texts)
    check_script(data, written, texts)
    assert as_json(read_script(written)) == [{"name": "Nana", "message": "Ah\uf8f3\x01"}, {"message": "い\uf8f3\x01"}]
    assert written[len(data):] == b"Nana\0Ah" + CUE + b"\0"


def test_nothing_translated_gives_the_same_file():
    assert write_script(SCENE_A, {}) == SCENE_A


def test_a_string_two_messages_share_changes_only_where_it_is_translated():
    data = bytearray(bgi_script(push("やあ"), SAY, push("やあ"), SAY))
    data[52:56] = data[40:44]  # both messages now point at the first string
    data = bytes(data)
    assert as_json(read_script(write_script(data, {40: b"Hi"}))) == [{"message": "Hi"}, {"message": "やあ"}]
    both = write_script(data, {40: b"Hi", 52: b"Hi"})
    assert both[len(data):] == b"Hi\0"  # one new string, used twice


def test_a_file_without_a_final_zero_byte_gets_one_first():
    data = bgi_script(push("やあ"), SAY) + b"X"
    written = write_script(data, {40: b"Hi"})
    assert written[len(data):] == b"\0Hi\0"
    check_script(data, written, {40: b"Hi"})


def test_an_empty_translation_is_written_and_passes_the_check():
    data = bgi_script(push("やあ"), SAY)
    written = write_script(data, {40: b""})
    check_script(data, written, {40: b""})
    assert read_script(written) == []


def test_the_check_refuses_what_was_not_asked_for():
    data = bgi_script(*font_call(65), push("やあ"), SAY, push("うん"), SAY)
    first, second = read_script(data)
    texts, sizes = {first.message.operand: b"Hi"}, {40: 54}
    written = write_script(data, texts, sizes)
    check_script(data, written, texts, sizes)
    assert struct.unpack_from("<i", written, 40) == (54,)
    for wrong, why in (
        (written[:36] + b"\x01" + written[37:], "changed bytes outside"),
        (write_script(data, {**texts, second.message.operand: b"No"}, sizes), "changed bytes outside"),
        (write_script(data, {first.message.operand: b"Ho"}, sizes), "not the intended"),
        (write_script(data, texts), "font size 54"),
    ):
        with pytest.raises(ScriptError, match=why):
            check_script(data, wrong, texts, sizes)


@pytest.mark.skipif(not os.environ.get("BGI_REAL_SCRIPTS"), reason="BGI_REAL_SCRIPTS is not set in local.env")
def test_every_real_script_reads_as_stored_and_can_be_rewritten():
    scripts = sorted(Path(os.environ["BGI_REAL_SCRIPTS"]).glob("*.bgi"))
    assert scripts
    for path in scripts:
        data = path.read_bytes()
        entries = read_script(data)
        assert as_json(entries) == json.loads(path.with_name(path.name + ".json").read_text("utf-8-sig")), path.name
        texts = {e.message.operand: f"Line {i}.".encode() for i, e in enumerate(entries)}
        check_script(data, write_script(data, texts), texts)
