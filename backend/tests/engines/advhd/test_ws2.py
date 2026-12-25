"""Reading a `.ws2`. Every script here is built by hand; none comes from a game."""

import struct

import pytest

from app.engines.advhd.arc import parse_arc
from app.engines.advhd.reader import READERS
from app.engines.advhd.ws2 import CHOICE, TABLES, Ws2Error, check, read, write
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


def test_the_version_3_rows_written_by_hand():
    rows = {0xE6: "aa", 0x6D: "sffbbb", 0x89: "sff", 0x8A: "ssbbb", 0x91: "", 0xA0: "ffff", 0xA1: "",
            0xAA: "hbbfffffhf", 0xAB: "hbb", 0xAC: "", 0xB4: "ssbb", 0xB6: "sf", 0xB7: "sf"}
    assert {code: TABLES["3"].get(code) for code in rows} == rows
    assert not {0x8C, 0x8D, 0x8E} & TABLES["3"].keys()


# --- writing ---


def test_writes_a_name_and_a_message():
    source = read(build_ws2(*STORY), "cp932-3")
    out = write(source, {0: ("Girl", "Morning.\r\nHi.")})
    # the space before the break stays
    assert out == build_ws2(name("%LCGirl"), message("Morning. \\nHi.%K%P"), *STORY[2:])


@pytest.mark.parametrize("reader", READERS)
def test_writing_nothing_gives_the_same_bytes(reader):
    data = build_ws2(*STORY, *SCREEN[:2], label("b"), op(0x06, to("end")), reader=reader)
    assert write(read(data, reader), {}) == data


def test_an_untranslated_break_and_heart_are_not_touched():
    heart = b"\xf8\x9f"  # the game's heart, U+E63E
    kept = message(b"a\\n" + heart + b"%K")
    out = write(read(build_ws2(kept, message("b")), "cp932-3"), {1: (None, "c")})
    assert out == build_ws2(kept, message("c"))


def _with_jumps(code: int, fixed: bytes, count: int, text: str) -> bytes:
    """Jumps before and after the changed message, each to before it, right at it, right after it and the end."""
    jumps = [op(code, fixed, to(mark), *(to("end"),) * (count - 1)) for mark in ("start", "at", "after", "end")]
    return build_ws2(label("start"), *jumps, label("at"), message(text), label("after"), *jumps, op(0xFF))


@pytest.mark.parametrize("text", ["x", "a much longer line than before"])
@pytest.mark.parametrize("code, fixed, count", [(0x01, bytes(7), 2), (0x02, b"", 1), (0x06, b"", 1), (0xE6, b"", 2)],
                         ids=["01", "02", "06", "E6"])
def test_every_address_follows_its_instruction(text, code, fixed, count):
    source = read(_with_jumps(code, fixed, count, "middle line"), "cp932-3")
    out = write(source, {0: (None, text)})
    assert out == _with_jumps(code, fixed, count, text)
    check(source, out, {0: (None, text)})


def test_an_address_of_0_stays_0():
    def story(text):
        return build_ws2(message(text), op(0x02, bytes(4)))

    assert write(read(story("a"), "cp932-3"), {0: (None, "longer")}) == story("longer")


def test_a_choice_and_its_jump():
    source = read(build_ws2(*SCREEN), "cp932-3")
    edits = {1: (None, "Yes, of course")}
    out = write(source, edits)
    screen = choices(("Yes, of course%K", to("a")), ("いいえ", to("b")))
    assert out == build_ws2(SCREEN[0], screen, *SCREEN[2:])
    check(source, out, edits)


def test_a_name_for_a_line_without_one_is_left_out():
    source = read(build_ws2(message("a")), "cp932-3")
    edits = {0: ("Girl", "b")}
    out = write(source, edits)
    assert out == build_ws2(message("b"))
    check(source, out, edits)


def test_a_dash_and_an_accent_in_utf16():
    source = read(build_ws2(message("a%K"), reader="utf16-3"), "utf16-3")
    assert shown(write(source, {0: (None, "—é")}), "utf16-3") == [(None, "—é")]


def test_a_character_cp932_lacks_is_refused():
    with pytest.raises(Ws2Error, match="é"):
        write(read(build_ws2(message("a")), "cp932-3"), {0: (None, "café")})


def test_a_percent_at_the_end_reads_back():
    source = read(build_ws2(message("a%K%P")), "cp932-3")
    edits = {0: (None, "100%")}
    out = write(source, edits)
    assert shown(out) == [(None, "100%")]
    check(source, out, edits)


# --- checking ---


@pytest.mark.parametrize("reader", ["cp932-3", "utf16-3"])
def test_check_passes_what_write_made(reader):
    # UTF-16 of "上" holds the byte of a line feed.
    source = read(build_ws2(*STORY, *SCREEN[:2], label("b"), op(0x06, to("end")), reader=reader), reader)
    edits = {0: ("Girl", "上\r\n下"), 1: (None, "A space before the break \r\nstays."), 3: (None, "Yes")}
    check(source, write(source, edits), edits)


SOURCE = (name("%LFAnn"), message("one%K%P"), label("a"), message("two"), label("b"), op(0x02, to("a")),
          op(0x08, b"\x01"))
EDITS = {0: (None, "Hi\r\nthere")}
GOOD = (name("%LFAnn"), message("Hi \\nthere%K%P"), *SOURCE[2:])


def _damaged(at: int, *items) -> bytes:
    """`GOOD` with the item at `at` replaced."""
    return build_ws2(*GOOD[:at], *items, *GOOD[at + 1:])


KEPT = "a value or a text that was not translated changed"


@pytest.mark.parametrize("written, reason", [
    (_damaged(5, op(0x02, to("b"))), "an address points at another instruction"),
    (_damaged(6, op(0x08, b"\x02")), KEPT),
    (_damaged(3, message("tw0")), KEPT),
    (_damaged(0, name("%LFBob")), KEPT),
    (_damaged(6, op(0x08, b"\x01"), op(0xFF)), "the instructions differ"),
    (_damaged(1, message("Hi \\nthere")), "codes"),
    (_damaged(0, name("Ann")), KEPT),
    (_damaged(1, message("Hi\r\nthere%K%P")), "holds a line break"),
    (_damaged(1, message("Hi\\nthere%K%P")), "does not read back"),
    (_damaged(1, message("Bye%K%P")), "does not read back"),
], ids=["address", "number", "text", "name", "more", "lost-k", "lost-lf", "real-break", "no-space", "other-text"])
def test_check_refuses(written, reason):
    """Each is built by hand, so the check meets a well-formed file."""
    source = read(build_ws2(*SOURCE), "cp932-3")
    check(source, build_ws2(*GOOD), EDITS)
    with pytest.raises(Ws2Error, match=reason):
        check(source, written, EDITS)


def test_check_refuses_a_translated_name_without_its_code():
    source = read(build_ws2(*SOURCE), "cp932-3")
    with pytest.raises(Ws2Error, match="codes"):
        check(source, build_ws2(name("Ann"), *SOURCE[1:]), {0: ("Ann", "one")})


def test_check_refuses_a_name_that_is_gone():
    source = read(build_ws2(*SOURCE), "cp932-3")
    edits = {0: ("", "one")}
    with pytest.raises(Ws2Error, match="entries"):
        check(source, write(source, edits), edits)


@pytest.mark.parametrize("codes", ["%K%P", ""])
@pytest.mark.parametrize("text", ["Sale %abc", "%XS19Hiii", "%abc"])
def test_check_refuses_a_text_that_runs_into_the_games_codes(text, codes):
    source = read(build_ws2(message("a" + codes)), "cp932-3")
    edits = {0: (None, text)}
    with pytest.raises(Ws2Error, match=f"'{text}'.*codes"):
        check(source, write(source, edits), edits)


def test_check_shortens_a_long_translation():
    source = read(build_ws2(message("a")), "cp932-3")
    edits = {0: (None, "long " * 100 + "%abc")}
    with pytest.raises(Ws2Error) as refused:
        check(source, write(source, edits), edits)
    assert "'long long" in str(refused.value) and len(str(refused.value)) < 150


# --- name codes, and edits `write` refuses ---


def test_every_leading_code_of_a_name_is_kept():
    source = read(build_ws2(name("%LF%LCAnn"), message("a")), "cp932-3")
    assert (source.entries[0].name.before, source.entries[0].name.shown) == ("%LF%LC", "Ann")
    edits = {0: ("Bo", "b")}
    out = write(source, edits)
    assert out == build_ws2(name("%LF%LCBo"), message("b"))
    check(source, out, edits)


def test_check_refuses_a_name_code_that_write_would_lose():
    source = read(build_ws2(name("%LFAnn%LC"), message("a")), "cp932-3")
    edits = {0: ("Bo", "b")}
    with pytest.raises(Ws2Error, match="'Bo'.*codes"):
        check(source, write(source, edits), edits)


def test_check_refuses_name_codes_that_were_added():
    source = read(build_ws2(name("%LFAnn"), message("a")), "cp932-3")
    with pytest.raises(Ws2Error, match="'Bo'.*codes"):
        check(source, build_ws2(name("%LF%LFBo%LR"), message("b")), {0: ("Bo", "b")})


@pytest.mark.parametrize("index", [1, -1])
def test_an_edit_for_an_entry_that_is_not_there_is_refused(index):
    with pytest.raises(Ws2Error, match=f"no entry {index}"):
        write(read(build_ws2(message("a")), "cp932-3"), {index: (None, "b")})


@pytest.mark.parametrize("blank", ["", " \r\n\u3000"])
def test_a_blank_message_is_refused(blank):
    with pytest.raises(Ws2Error, match="entry 0 is blank"):
        write(read(build_ws2(message("a")), "cp932-3"), {0: (None, blank)})


@pytest.mark.parametrize("edit", [("Bo", "b\0c"), ("B\0o", "b")], ids=["message", "name"])
def test_a_nul_is_refused(edit):
    with pytest.raises(Ws2Error, match=r"'(b\\x00c|B\\x00o)' holds a NUL"):
        write(read(build_ws2(name("Ann"), message("a")), "cp932-3"), {0: edit})
