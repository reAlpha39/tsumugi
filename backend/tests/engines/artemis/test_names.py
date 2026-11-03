"""`artemis.names`: the slots a message is to show, and the name-table edit of a written script.

Slot one is the character's identity (the key the game looks faces and voices up by), so it is never written. A
one-slot message gains the English as slot two; a two-slot message keeps its slot one and takes slot two from the
project's names. The `.ast` string escape for a quote, a backslash or a line break is not measured, so a name holding
one is refused rather than guessed.
"""

import pytest

from app.engines.artemis.names import NAME_LINE, set_names, shown_names

TEXT = (
    'astver = 2.0\r\n'
    '{\r\n'
    'name={"鈴芽"},\r\n'
    'msg="a"\r\n'
    '}\r\n'
    '{\r\n'
    'name={"鈴芽","少女"},\r\n'
    'msg="b"\r\n'
    '}\r\n'
)


def test_a_one_slot_message_gains_the_english_as_slot_two():
    assert shown_names(["鈴芽"], "Suzume", {}) == (["鈴芽", "Suzume"], None)


def test_a_two_slot_message_keeps_slot_one_and_takes_slot_two_from_the_names():
    assert shown_names(["鈴芽", "少女"], "Suzume", {"少女": "Girl"}) == (["鈴芽", "Girl"], None)


def test_a_two_slot_message_with_no_english_keeps_the_japanese_and_says_so():
    assert shown_names(["玲那", "？？？"], "Rena", {}) == (["玲那", "？？？"], "？？？")


def test_a_padded_slot_two_is_found_by_its_stripped_key():
    # `speaker_raw` is stored verbatim, and the project's names are keyed on the trimmed tag (app/characters.py)
    assert shown_names(["鈴芽", "少女 "], "Suzume", {"少女": "Girl"}) == (["鈴芽", "Girl"], None)


def test_a_table_with_three_slots_is_refused_rather_than_truncated():
    # the game's name box shows two slots, so a third would be dropped with nothing saying so
    with pytest.raises(RuntimeError, match="name box holds at most two"):
        shown_names(["鈴芽", "少女", "鈴芽２"], "Suzume", {"少女": "Girl"})


def test_a_message_with_no_speaker_keeps_its_slots():
    assert shown_names(["鈴芽"], None, {"鈴芽": "Suzume"}) == (["鈴芽"], None)


def test_a_narration_has_no_slots_to_show():
    assert shown_names([], "Suzume", {}) == ([], None)


def test_set_names_rewrites_every_name_table_and_nothing_else():
    got = set_names(TEXT, [["鈴芽", "Suzume"], ["鈴芽", "Girl"]])
    assert got == TEXT.replace('name={"鈴芽"},', 'name={"鈴芽","Suzume"},').replace(
        'name={"鈴芽","少女"},', 'name={"鈴芽","Girl"},'
    )
    assert got.count("\r\n") == TEXT.count("\r\n")  # each line keeps its own ending


def test_set_names_keeps_a_line_ending_that_is_not_crlf():
    assert set_names('name={"a"},\n', [["a", "b"]]) == 'name={"a","b"},\n'


@pytest.mark.parametrize("wanted", [[], [["a"], ["b"], ["c"]]])
def test_set_names_refuses_a_count_that_does_not_match_the_name_tables(wanted):
    with pytest.raises(RuntimeError, match="name tables"):
        set_names(TEXT, wanted)


@pytest.mark.parametrize("name", ['Su"zu', "Su\\zu", "Su\rzu", "Su\nzu", "Su\tzu", "Su\x07zu"])
def test_set_names_refuses_a_name_it_cannot_write(name):
    with pytest.raises(RuntimeError, match="is not measured"):
        set_names(TEXT, [[name], ["a", "b"]])


def test_set_names_leaves_a_table_it_already_holds_byte_for_byte():
    # a source written with `\u` escapes: rewriting it would change bytes the export was told not to touch
    escaped = 'name={"\\u9234\\u82bd"},\n'
    assert set_names(escaped, [["鈴芽"]]) == escaped


def test_the_name_line_matches_a_two_slot_table_and_leaves_msg_alone():
    assert [m.group(0) for m in NAME_LINE.finditer(TEXT)] == ['name={"鈴芽"},\r', 'name={"鈴芽","少女"},\r']


# What the real `insertlocal` writes: reformatted, indented, a space around `=` and after each comma (measured on the
# bundled VNTextPatch). A pattern that only knows the source shape matches none of these, and every real export fails.
WRITTEN = (
    'astver = 2.0\r\n'
    '{\r\n'
    '    name = {"鈴芽", "少女"},\r\n'
    'msg="a"\r\n'
    '}\r\n'
)


def test_set_names_matches_the_shape_vntextpatch_writes():
    assert [m.group(0) for m in NAME_LINE.finditer(WRITTEN)] == ['    name = {"鈴芽", "少女"},\r']
    assert set_names(WRITTEN, [["鈴芽", "Girl"]]) == (
        'astver = 2.0\r\n{\r\nname={"鈴芽","Girl"},\r\nmsg="a"\r\n}\r\n'
    )


def test_the_whitespace_is_horizontal_so_the_crlf_count_survives():
    # A name table that is the file's last line: a whitespace class in the pattern swallows the `\r\n` after it, the
    # match no longer ends with `\r`, and `set_names` re-emits the line without one — the CRLF count drops by one per
    # such table (measured on a real script: 1337 in, 1336 out).
    last = '{\r\n    name = {"鈴芽"},\r\n'
    assert set_names(last, [["鈴芽", "Suzume"]]) == '{\r\nname={"鈴芽","Suzume"},\r\n'
    assert set_names(last, [["鈴芽", "Suzume"]]).count("\r\n") == last.count("\r\n")


def test_a_line_that_is_not_a_name_table_is_not_matched():
    # `astname = "ast"` is not a name table: the anchor is on the word `name`, not on a suffix of it
    assert list(NAME_LINE.finditer('astname = "ast",\r\n')) == []
