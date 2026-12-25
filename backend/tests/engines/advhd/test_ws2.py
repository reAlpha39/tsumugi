"""Reading a `.ws2`. Every script here is built by hand; none comes from a game."""

import struct

import pytest

from app.engines.advhd.arc import parse_arc
from app.engines.advhd.reader import READERS
from app.engines.advhd.ws2 import CHOICE, Ws2Error, read
from tests.engines.advhd.helpers import build_arc, build_ws2, choices, label, message, name, op, op_raw, to

STORY = (name("%LC少女"), message("「おはよう」\\n朝%K%P"), name(""), message("地の文%K"), label("a"), op(0x02, to("a")),
         op(0xFF))
SCREEN = (message("どうする%K"), choices(("はい%K", to("a")), ("いいえ", to("b"))), label("a"), op(0xFF), label("b"),
          op(0x06, to("end")))


def shown(data: bytes, reader: str = "cp932-3") -> list[tuple[str | None, str]]:
    return [(e.name.shown if e.name else None, e.message.shown) for e in read(data, reader).entries]


@pytest.mark.parametrize("reader", READERS)
def test_reads_names_and_messages(reader):
    assert shown(build_ws2(*STORY, reader=reader), reader) == [("少女", "「おはよう」\r\n朝"), (None, "地の文")]


def test_what_the_import_hides_is_kept_beside_the_text():
    entry = read(build_ws2(*STORY), "cp932-3").entries[0]
    assert (entry.name.before, entry.name.after) == ("%LC", "")
    assert (entry.message.before, entry.message.after) == ("", "%K%P")


def test_a_text_says_which_operand_holds_it():
    script = read(build_ws2(*STORY), "cp932-3")
    entry = script.entries[0]
    for text, raw in ((entry.name, "%LC少女"), (entry.message, "「おはよう」\\n朝%K%P")):
        assert script.ops[text.op].operands[text.operand].value == raw.encode("cp932")


@pytest.mark.parametrize("reader", ["cp932-1", "utf16-3"])
def test_reads_a_choice_screen(reader):
    script = read(build_ws2(*SCREEN, reader=reader), reader)
    assert [e.message.shown for e in script.entries] == ["どうする", "はい", "いいえ"]
    assert script.entries[1].message.after == "%K" and script.entries[1].name is None
    codes = [o.code for o in script.ops]
    assert codes[:6] == [0x14, 0x0F, CHOICE, 0x02, CHOICE, 0x02]  # each choice's jump is an instruction of its own
    assert script.ops[script.entries[2].message.op].code == CHOICE


def test_a_code_inside_a_text_stays():
    assert shown(build_ws2(message("あ%XS20い。%K"))) == [(None, "あ%XS20い。")]


def test_letters_right_after_a_trailing_code_go_with_it():
    # VNTextPatch's `\w` takes Japanese letters too, so nothing between the two codes keeps the text.
    entry = read(build_ws2(message("あ%XS20い%K")), "cp932-3").entries[0]
    assert (entry.message.shown, entry.message.after) == ("あ", "%XS20い%K")


def test_every_name_code_is_taken_out_of_a_name():
    entry = read(build_ws2(name("%LF少%LR女"), message("b")), "cp932-3").entries[0]
    assert (entry.name.before, entry.name.shown) == ("%LF", "少女")


def test_a_name_goes_past_a_message_with_only_codes():
    assert shown(build_ws2(name("A"), message("%P"), message("b"))) == [("A", "b")]


def test_a_name_left_over_at_the_end_is_no_entry():
    assert shown(build_ws2(name("A"), message("%P"))) == []


def test_two_names_before_a_message_give_no_speaker():
    assert shown(build_ws2(name("A"), name("B"), message("b"), message("c"))) == [(None, "b"), (None, "c")]


@pytest.mark.parametrize("reader", ["cp932-3", "utf16-3"])
def test_a_games_own_heart_is_read_in_both_encodings(reader):
    assert shown(build_ws2(message("好き\ue63e"), reader=reader), reader) == [(None, "好き\ue63e")]


def test_the_archive_stores_the_counts_plainly():
    data = build_ws2(*STORY, message("%P"))  # a message with only codes counts too
    raw = build_arc({"a.ws2": data})
    assert raw[-8:] == struct.pack("<II", 3, 0)
    assert shown(parse_arc(raw, "x")[0].data) == shown(data)


SHORT = "the script ends inside an instruction"
COUNTS = "the counts at its end do not fit its messages and choices"


@pytest.mark.parametrize("data, reader, reason", [
    (build_ws2(op_raw(0x8D)), "cp932-3", "Opcode 0x8D at 0x0 is not in the operand table"),
    (build_ws2(*STORY)[:-9], "cp932-3", SHORT),
    (b"", "cp932-3", SHORT),
    (build_ws2(op(0x02, b"\0\0")), "cp932-3", SHORT),
    (build_ws2(op(0x02, struct.pack("<I", 1))), "cp932-3", "the address at 0x1 does not point at an instruction"),
    (build_ws2(op(0xE6, bytes(4), struct.pack("<I", 5))), "cp932-3",
     "the address at 0x5 does not point at an instruction"),
    (build_ws2(*STORY, counts=(1, 0)), "cp932-3", COUNTS),
    (build_ws2(*SCREEN, counts=(1, 1)), "cp932-3", COUNTS),
    (build_ws2(message(b"\x81")), "cp932-3", "the text at 0x6 is not cp932"),
    (build_ws2(message(b"\x00\xd8"), reader="utf16-3"), "utf16-3", "the text at 0x7 is not UTF-16"),
], ids=["opcode", "cut", "empty", "cut-operand", "into-middle", "e6", "messages", "choices", "cp932", "utf16"])
def test_says_why_a_script_cannot_be_read(data, reader, reason):
    with pytest.raises(Ws2Error) as refused:
        read(data, reader)
    assert str(refused.value) == reason


def test_addresses_of_0_and_of_the_end_are_fine():
    assert [o.code for o in read(build_ws2(op(0xFF), op(0xE6, bytes(4), to("end"))), "cp932-3").ops] == [0xFF, 0xE6]


@pytest.mark.parametrize("reader", ["cp932-3", "utf16-3"])
def test_a_cut_or_damaged_script_gives_a_ws2_error_or_entries_and_never_hangs(reader):
    data = build_ws2(name("%LC少女"), *SCREEN, reader=reader)
    damaged = [data[:n] for n in range(len(data))]
    damaged += [data[:n] + bytes((data[n] ^ mask,)) + data[n + 1:] for n in range(len(data)) for mask in (1, 0x80, 0xFF)]
    for bad in damaged:
        try:
            read(bad, reader)
        except Ws2Error:
            pass
