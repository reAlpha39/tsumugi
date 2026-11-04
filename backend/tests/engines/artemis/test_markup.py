"""Artemis inline markup: ruby becomes a reading hint, a font tag survives as a token, any other bracket is refused.

Every message here is invented; the counts quoted in `app/engines/artemis/markup.py` are the measured facts.
"""

import pytest

from app.engines.artemis.markup import UnknownMarkup, from_plain, to_plain


def test_txruby_becomes_a_reading_hint():
    view, tokens = to_plain('[txruby text="あ"]安[txruby][txruby text="す"]鈴[txruby]')
    assert view == "安《あ》鈴《す》"  # non-greedy: two spans in a row stay two
    assert tokens == ()
    # a blank reading is no hint at all
    assert to_plain('[txruby text=""]安[txruby]') == ("安", ())


def test_the_lua_games_ruby_form_becomes_the_same_reading_hint():
    # the `.lua` scenes spell it `[ruby text="…"]base[/ruby]`, not `[txruby …]base[txruby]`
    assert to_plain('[ruby text="・・・・・"]激し過ぎた[/ruby]のだ') == ("激し過ぎた《・・・・・》のだ", ())
    assert to_plain('[ruby text=""]激し過ぎた[/ruby]') == ("激し過ぎた", ())
    # the two forms do not mix: one form's close does not end the other's span
    with pytest.raises(UnknownMarkup):
        to_plain('[ruby text="あ"]安[txruby]')
    with pytest.raises(UnknownMarkup):
        to_plain('[txruby text="あ"]安[/ruby]')


def test_exfont_is_kept_as_a_token():
    view, tokens = to_plain('[exfont size="f4"]「ふん」[exfont]')
    assert view == "[T0]「ふん」[T1]"  # `[Tn]`, not `[[Tn]]`: the Kirikiri parser keeps `[Tn]` as a tag
    assert tokens == ('[exfont size="f4"]', "[exfont]")


def test_plain_text_and_breaks_pass_through():
    assert to_plain("あ\r\nい") == ("あ\r\nい", ())


@pytest.mark.parametrize(
    "message, offending",
    [
        ("[rt2]あ", "[rt2]"),  # an unknown tag
        ('[txruby text="あ"]安', '[txruby text="あ"]'),  # a ruby span left open
        ('[ruby text="あ"]安', '[ruby text="あ"]'),  # the same, in the Lua form
        ("安[txruby]", "[txruby]"),  # a closing tag with no opening
        ("a [ b", "["),  # a bare bracket
        ("a ] b", "]"),
        ('[txruby text="a]b"]安[txruby]', "[txruby"),  # a reading holding `]` is not a tag we can read
        # a reading holding `[` must not let the font pass swallow the reading's tail
        ('[txruby text="[exfont"]あ[txruby] ]', "[txruby"),
        ("[exfontX]あ", "[exfontX]"),  # only the measured `[exfont]` / `[exfont …]` is a font tag
    ],
)
def test_unknown_markup_is_refused(message, offending):
    with pytest.raises(UnknownMarkup) as exc:
        to_plain(message)
    assert offending in str(exc.value)


@pytest.mark.parametrize(
    "message, exported",
    [
        ('[txruby text="あ"]安[txruby][txruby text="す"]鈴[txruby]', "安鈴"),  # readings are dropped on purpose
        ('[txruby text=""]安[txruby]', "安"),
        ('[ruby text="・・・・・"]激し過ぎた[/ruby]', "激し過ぎた"),  # the Lua form's reading is dropped too
        ('[exfont size="f4"]「ふん」[exfont]', '[exfont size="f4"]「ふん」[exfont]'),  # a token comes back exactly
        ("あ\r\nい", "あ\r\nい"),
    ],
)
def test_round_trip(message, exported):
    assert from_plain(*to_plain(message)) == exported


def test_from_plain_drops_a_left_reading_and_keeps_an_unknown_token():
    assert from_plain("Azumino《あずみの》 [T0] [T5]", ("[exfont]",)) == "Azumino [exfont] [T5]"
