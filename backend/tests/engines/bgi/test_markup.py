"""BGI inline markup: the cue is preserved byte for byte, ruby becomes a reading hint, a stray `<` goes.

Every case here is taken from a real message in Triple Pairing or Happy Weekend, with the counts noted in
`app/engines/bgi/markup.py`.
"""

import pytest

from app.engines.bgi.markup import CUE, from_plain, to_plain


def test_the_cue_becomes_a_placeholder_and_comes_back_byte_for_byte():
    # 0xFF decodes to U+F8F3 and VNTextPatch re-encodes it as "?", so it must never reach the encoder
    source = "「お泊まりデート用セクシーパジャマ" + CUE + "」"
    view, tokens = to_plain(source)
    assert view == "「お泊まりデート用セクシーパジャマ[T0]」"
    assert tokens == (CUE,)
    assert from_plain(view, tokens) == source


def test_the_player_name_placeholders_are_kept_for_the_game_to_fill_in():
    # ONE NIGHT AFTER, prologue_01 #514: the engine writes the player's chosen name where these strings stand
    source = "「ちなみに俺の名前は主人公（姓）主人公（名）」"
    view, tokens = to_plain(source)
    assert view == "「ちなみに俺の名前は[T0][T1]」"
    assert tokens == ("主人公（姓）", "主人公（名）")
    assert from_plain('"By the way, my name is [T1] [T0]."', tokens) == '"By the way, my name is 主人公（名） 主人公（姓）."'


def test_a_cue_and_a_player_name_number_their_placeholders_in_reading_order():
    source = "主人公（名）" + CUE + "あ"
    view, tokens = to_plain(source)
    assert view == "[T0][T1]あ"
    assert tokens == ("主人公（名）", CUE)
    assert from_plain(view, tokens) == source


def test_every_cue_in_a_message_gets_its_own_placeholder():
    source = CUE + "あ" + CUE
    view, tokens = to_plain(source)
    assert view == "[T0]あ[T1]"
    assert from_plain(view, tokens) == source


def test_a_ruby_span_becomes_base_then_reading():
    # the pun: 女王様 read クイーンビー. The model sees both, so it can choose "Queen Bee".
    view, tokens = to_plain("「<R クイーンビー>女王様</R>気取って五人で」")
    assert view == "「女王様《クイーンビー》気取って五人で」"
    assert tokens == ()


def test_a_ruby_reading_is_dropped_on_export():
    # the engine would draw 《…》 as furigana over English text
    assert from_plain("「Queen Bee《クイーンビー》気取って」", ()) == "「Queen Bee気取って」"


def test_ordinary_furigana_is_translated_as_its_base_text():
    # 水母 read くらげ: the reading is only how to say the kanji
    view, _ = to_plain("<Rくらげ>水母</R>")
    assert view == "水母《くらげ》"


def test_a_dot_emphasis_reading_is_kept_as_a_hint():
    view, _ = to_plain("とても<R・・・・>楽しそう</R>だった")
    assert view == "とても楽しそう《・・・・》だった"


def test_two_ruby_spans_in_one_message_both_survive():
    view, _ = to_plain("『<Rラ>Le</R> <Rコロレ>colore</R>』は")
    assert view == "『Le《ラ》 colore《コロレ》』は"


def test_a_stray_opening_angle_is_dropped():
    # 677 messages end with a bare "<": the opening of a ruby tag whose body is in another string
    view, _ = to_plain("「詠美…………!!」<")
    assert view == "「詠美…………!!」"


def test_a_complete_tag_is_not_mistaken_for_a_stray_one():
    view, _ = to_plain("<Rあいじょう>材料</R>が入ってる")
    assert view == "材料《あいじょう》が入ってる"


@pytest.mark.parametrize("source", ["plain text", "「ふつうの台詞」", ""])
def test_plain_text_is_untouched(source):
    assert to_plain(source) == (source, ())


def test_the_cue_and_ruby_together_round_trip():
    source = "「うわぁ" + CUE + "そんな<R女王>お方</R>が」"
    view, tokens = to_plain(source)
    assert view == "「うわぁ[T0]そんなお方《女王》が」"
    assert from_plain(view, tokens) == "「うわぁ" + CUE + "そんなお方が」"
