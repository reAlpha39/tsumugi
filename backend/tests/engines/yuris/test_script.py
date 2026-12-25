"""Reading a `.ybn` into the entries VNTextPatch gave, keeping the attributes that hold each one."""

import struct

import pytest

from app.engines.yuris import script
from tests.helpers.ybn import (
    KEY, NAMES, build_ybn, build_ysc, const, jump, rowbreak, text, var, xor,
)


def found(commands):
    return script.entries(script.read(build_ybn(commands), NAMES))


def as_json(commands):
    return script.as_json(found(commands))


def gosub(*args):
    return ("GOSUB", [const(a) for a in args])


@pytest.mark.parametrize("line,expected", [
    ("【脩平】「おはよう」", {"name": "【脩平】", "message": "おはよう"}),
    ("【脩平】『おはよう』", {"name": "【脩平】", "message": "おはよう"}),
    ("【脩平】（……）", {"name": "【脩平】", "message": "（……）"}),
])
def test_a_story_line_gives_its_name_and_message(line, expected):
    assert as_json([("WORD", [text(line)]), ("RETURNCODE", [jump(1)])]) == [expected]


def test_a_line_in_several_pieces_is_one_entry():
    entries = found([("WORD", [text("一")]), ("_", [rowbreak()]), ("WORD", [text("二")]), ("RETURNCODE", [])])
    assert entries == (script.Entry("text", (0, 1, 2), None, "一\r\n二"),)


def test_a_variable_speaker_gives_an_empty_tag():
    entries = found([("WORD", [text("【")]), ("_", [var()]), ("WORD", [text("】「うん」")])])
    assert entries == (script.Entry("text", (0, 1, 2), "【】", "うん"),)


@pytest.mark.parametrize("command", [
    ("_", [var()]),
    ("WORD", [b""]),
])
def test_a_piece_with_nothing_to_show_is_no_entry(command):
    assert as_json([command, ("RETURNCODE", [])]) == []


def test_a_wait_mark_or_a_picture_ends_a_line():
    commands = [("WORD", [text("一")]), ("_", [const("\\p")]), ("WORD", [text("二")]), ("CG", [const("絵")]),
                ("WORD", [text("三")])]
    assert [e.message for e in found(commands)] == ["一", "二", "三"]


def test_json_has_no_name_key_without_a_name():
    assert as_json([("WORD", [text("朝だ。")])]) == [{"message": "朝だ。"}]


@pytest.mark.parametrize("raw,message", [
    (b"a\xef\xf2b\xef\xf3", "a\\pb\\c"),
    (b"\x8e\xef\xf0\x40", b"\x8e\xef\xf0\x40".decode("cp932")),  # EF ends one letter, F0 starts the next
])
def test_control_marks(raw, message):
    assert [e.message for e in found([("WORD", [raw])])] == [message]


def test_choices_names_and_strings_each_give_entries():
    entries = found([
        gosub("ES.SEL.SET", "はい", "いいえ", ""),
        gosub("es.CHAR.NAME", "【脩平】", "【脩平】", ""),
        ("LET", [var(), const("確認")]),
        ("LET", [var(), const("abc")]),
        gosub("ES.OTHER", "無視"),
        ("IF", [var(), jump(0), jump(0)]),
    ])
    assert [(e.kind, e.slots, e.message) for e in entries] == [
        ("choice", (1,), "はい"), ("choice", (2,), "いいえ"),
        ("name", (5,), "【脩平】"), ("name", (6,), "【脩平】"),
        ("string", (9,), "確認"),
    ]


def test_listed_names_are_the_first_argument_of_each_call():
    one = script.read(build_ybn([gosub("es.char.name", "【脩平】", "【しゅうへい】", "")]), NAMES)
    two = script.read(build_ybn([gosub("ES.CHAR.NAME", "【こはる】"), gosub("ES.SEL.SET", "はい")]), NAMES)
    assert script.listed_names([one, two]) == {"【脩平】", "【こはる】"}


def test_a_constant_is_unescaped():
    raw = b'"' + "a\\\\b\\n「".encode("cp932") + b'"'
    value = (3, b"M" + struct.pack("<H", len(raw)) + raw)
    assert [e.message for e in found([("LET", [var(), value])])] == ["a\\b\r\n「"]


def test_a_script_with_no_values_has_no_entries():
    read = script.read(build_ybn([("RETURN", []), ("IFEND", [])]), ())
    assert script.entries(read) == ()


def sections(blob):
    """Where each of the four sections ends."""
    ends, at = [], 32
    for size in struct.unpack_from("<4I", blob, 12):
        at += size
        ends.append(at)
    return ends


def poke(blob, at, value):
    """`blob` with the clear 32-bit number at `at`, a multiple of 4 into its section, set to `value`."""
    return blob[:at] + xor(struct.pack("<I", value), KEY) + blob[at + 4:]


GOOD = build_ybn([("WORD", [text("一二")]), ("RETURNCODE", [jump(1)])])
COMMANDS_END, DESCRIPTORS_END, VALUES_END, LINES_END = sections(GOOD)


@pytest.mark.parametrize("blob", [
    b"",
    b"YSTB",
    b"MZ" + GOOD[2:],
    GOOD[:COMMANDS_END - 2],
    GOOD[:DESCRIPTORS_END - 2],
    GOOD[:VALUES_END - 2],
    GOOD[:LINES_END - 2],
    GOOD[:32] + bytes([GOOD[32] ^ 0x70]) + GOOD[33:],  # command id past the names
    GOOD[:33] + bytes([GOOD[33] ^ 4]) + GOOD[34:],  # more attributes than descriptors
    poke(GOOD, COMMANDS_END + 4, 99),  # the first value's size
    poke(GOOD, COMMANDS_END + 4, 0xFFFFFFFF),
], ids=["empty", "short header", "magic", "commands", "descriptors", "values", "lines", "command id", "attr count",
        "value size", "huge size"])
def test_what_cannot_be_read_says_so(blob):
    with pytest.raises(script.ScriptError):
        script.read(blob, NAMES)


@pytest.mark.parametrize("name", ["WORD", "_", "GOSUB"])
def test_a_command_without_its_value_says_so(name):
    read = script.read(build_ybn([(name, []), ("LET", [const("あ")])]), NAMES)
    with pytest.raises(script.ScriptError):
        script.entries(read)


def test_values_out_of_order_are_still_read():
    blob = build_ybn([("WORD", [text("一")]), ("RETURNCODE", []), ("WORD", [text("二")]), ("RETURNCODE", []),
                      ("WORD", [text("三")])])
    start, middle, end, _ = sections(blob)
    values = xor(blob[middle:end], KEY)
    values = values[:2] + values[4:6] + values[2:4]
    swapped = blob[:middle] + xor(values, KEY) + blob[end:]
    swapped = poke(poke(swapped, start + 12 + 8, 4), start + 24 + 8, 2)
    assert [e.message for e in script.entries(script.read(swapped, NAMES))] == ["一", "二", "三"]


def test_command_names_reads_the_list():
    assert script.command_names(build_ysc()) == NAMES


def test_command_names_skips_each_commands_arguments():
    blob = b"YSCM" + struct.pack("<III", 500, 2, 0) + b"IF\0\x01cond\0\x00\x00END\0\x00"
    assert script.command_names(blob) == ("IF", "END")


@pytest.mark.parametrize("blob", [
    b"", b"YSTB" + bytes(12), build_ysc()[:-1], build_ysc()[:20],
    b"YSCM" + struct.pack("<III", 500, 1, 0) + b"IF\0\x01cond\0\x00",
], ids=["empty", "magic", "no count", "no end of name", "cut argument"])
def test_a_cut_command_list_says_so(blob):
    with pytest.raises(script.ScriptError):
        script.command_names(blob)


@pytest.mark.parametrize("name,listed,expected", [
    ("KOH_strt_010000000100_00【こはる】", {"【こはる】"}, "【こはる】"),
    ("よちよち", {"【こはる】"}, None),
    ("こはる", {"こはる"}, "こはる"),
    ("脩平", set(), "脩平"),
    ("【】", {"【こはる】"}, "【】"),
    ("KOH_strt_010000000100_00", set(), None),
    (None, set(), None),
])
def test_speaker(name, listed, expected):
    assert script.speaker(name, listed) == expected


def test_a_voice_code_is_ascii():
    assert script.CODE.match("KOH_strt_0100_１５") is None
