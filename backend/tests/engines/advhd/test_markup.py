"""AdvHD message markup: `{base:reading}` ruby and `%` control codes, masked on import and restored on export."""

import pytest

from app.engines.advhd.markup import UnknownMarkup, from_plain, to_plain


def test_ruby_becomes_a_reading_hint_with_no_token():
    assert to_plain("空が{茜:あかね}色だ。") == ("空が茜《あかね》色だ。", ())


def test_a_name_ruby_is_a_hint_too():
    assert to_plain("その{ＰＮ:ペンネーム}は有名だ") == ("そのＰＮ《ペンネーム》は有名だ", ())


def test_a_blank_reading_leaves_the_base():
    assert to_plain("{雨:}が降る") == ("雨が降る", ())


def test_emphasis_marks_leave_the_words_without_a_reading_hint():
    assert to_plain("{これ;・}は大切") == ("これは大切", ())


def test_empty_emphasis_mark_keeps_the_words():
    assert to_plain("{魔女が出なくなった;}だろ？") == ("魔女が出なくなっただろ？", ())


def test_unknown_semicolon_markup_is_refused():
    with pytest.raises(UnknownMarkup):
        to_plain("{これ;unknown}")


def test_a_control_code_is_a_kept_token():
    assert to_plain("%XS20「待って！」") == ("[T0]「待って！」", ("%XS20",))


def test_two_codes_get_their_own_tokens():
    assert to_plain("%XS20大きい%XS0小さい") == ("[T0]大きい[T1]小さい", ("%XS20", "%XS0"))


def test_a_percent_sign_is_text():
    assert to_plain("成功率は50%だ") == ("成功率は50%だ", ())


def test_from_plain_restores_codes_and_drops_hints():
    view, tokens = to_plain("%XS20「{茜:あかね}だ」")
    assert from_plain("[T0]\"It's Akane《あかね》\"", tokens) == "%XS20\"It's Akane\""


def test_an_out_of_range_token_is_left_standing():
    assert from_plain("[T3]x", ("%XS20",)) == "[T3]x"


@pytest.mark.parametrize("message", ["{茜あかね", "閉じ}る", "[r]改行", "a]b", "{:よみ}"])
def test_unknown_markup_is_refused(message):
    with pytest.raises(UnknownMarkup):
        to_plain(message)


@pytest.mark.parametrize("message", [
    "本は《吾輩は猫である》だ",   # a literal 《》 in the text: export would delete it and the words inside
    "「《はじめ》」",              # the same, bracketed
    "{a:b》c}d",                 # a ruby reading holding 》: the view would close its hint early
    "{《a:b}",                   # a ruby base holding 《
])
def test_a_literal_angle_bracket_is_refused(message):
    with pytest.raises(UnknownMarkup):
        to_plain(message)


def test_ruby_still_round_trips_through_the_view():
    """The hint is a view-only device: the tokens come back and the 《》 is dropped, nothing else is lost."""
    view, tokens = to_plain("%XS20「{茜:あかね}色！」")
    assert view == "[T0]「茜《あかね》色！」"
    assert from_plain(view, tokens) == "%XS20「茜色！」"
