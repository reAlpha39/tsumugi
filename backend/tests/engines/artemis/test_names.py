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


@pytest.mark.parametrize("name", ['Su"zu', "Su\\zu", "Su\rzu", "Su\nzu"])
def test_set_names_refuses_a_name_it_cannot_write(name):
    with pytest.raises(RuntimeError, match="is not measured"):
        set_names(TEXT, [[name], ["a", "b"]])


def test_the_name_line_matches_a_two_slot_table_and_leaves_msg_alone():
    assert [m.group(0) for m in NAME_LINE.finditer(TEXT)] == ['name={"鈴芽"},\r', 'name={"鈴芽","少女"},\r']
