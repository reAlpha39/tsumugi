"""`artemis.names`: the slots a message is to show.

Slot one is the character's identity (the key the game looks faces and voices up by), so it is never changed. A
one-slot message gains the English as slot two; a two-slot message keeps its slot one and takes slot two from the
project's names.
"""

import pytest

from app.engines.artemis.names import shown_names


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
