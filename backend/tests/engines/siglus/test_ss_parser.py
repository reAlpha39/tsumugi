"""The Siglus `.ss` parser: which lines are messages, who speaks them and what the player reads.

The fixtures are real lines from the two test games: Sana-chan calls a project macro (`@T("…")`), anemoi writes the
text as a bare string statement.
"""

import pytest

from app.engines.siglus.ss_parser import (
    SsMessage,
    SsParseError,
    decode_ss,
    nli_to_newline,
    parse_ss,
)


def test_macro_with_speaker():
    assert parse_ss('KOE(000100020,001)@T("【サナ】「さむっ…」")R') == [
        SsMessage(0, "macro", "サナ", "「さむっ…」", "「さむっ…」")
    ]


def test_macro_without_koe_or_speaker_is_narration():
    [message] = parse_ss('@T("見るとテーブルには焼きたてと思われるパンが並べられている。")R')
    assert (message.shape, message.speaker) == ("macro", None)
    assert message.text == "見るとテーブルには焼きたてと思われるパンが並べられている。"


def test_t_gf_macro():
    [message] = parse_ss('@T_GF("【麦】「うん」")R')
    assert (message.shape, message.speaker, message.text) == ("macro", "麦", "「うん」")


@pytest.mark.parametrize(
    ("source", "speaker", "text"),
    [
        ('KOE(000400009,005)【六花】「おはようございます、兄さん」R', "六花", "「おはようございます、兄さん」"),
        ("【麦】「ふぁぁ」R", "麦", "「ふぁぁ」"),
        (
            "見るとテーブルには焼きたてと思われるパンが並べられている。R",
            None,
            "見るとテーブルには焼きたてと思われるパンが並べられている。",
        ),
    ],
)
def test_native_shapes(source, speaker, text):
    assert parse_ss(source) == [SsMessage(0, "native", speaker, text, text)]


def test_nli_is_a_newline_in_text_and_kept_in_raw():
    [native] = parse_ss("駅前でしゃがみ込んで、NLIブルッと震える。R")
    assert native.text == "駅前でしゃがみ込んで、\nブルッと震える。"
    assert native.text_raw == "駅前でしゃがみ込んで、NLIブルッと震える。"
    [macro] = parse_ss('@T("【六花】駅前でしゃがみ込んで、NLIブルッと震える。")R')
    assert macro.text == "駅前でしゃがみ込んで、\nブルッと震える。"
    assert macro.text_raw == "駅前でしゃがみ込んで、NLIブルッと震える。"


def test_nli_inside_an_ascii_word_is_left_alone():
    assert parse_ss('@T("【A】ONLINEゲーム")R')[0].text == "ONLINEゲーム"
    assert nli_to_newline("NLI") == "\n"


def test_nli_converts_unless_ascii_letters_sit_on_both_sides():
    assert nli_to_newline("NLINLI") == "\n\n"
    assert nli_to_newline("abcNLI") == "abc\n"
    assert nli_to_newline("NLIabc") == "\nabc"
    assert nli_to_newline("ONLINE") == "ONLINE"
    assert parse_ss('@T("【A】あNLINLIい")R')[0].text == "あ\n\nい"


@pytest.mark.parametrize(
    ("source", "text"),
    [
        ('@T("【A】「(笑)」")R', "「(笑)」"),
        ('@T("【A】「\\"引用\\"」")R', '「"引用"」'),
        ('@T("【A】「\\")R」")R', '「")R」'),
        ('@T("【A】a\\\\b")R', "a\\b"),
    ],
)
def test_literal_is_consumed_properly(source, text):
    assert parse_ss(source)[0].text == text


def test_a_newline_escape_is_a_newline_in_text_and_raw():
    [message] = parse_ss('@T("【A】a\\nb")R')
    assert message.text == "a\nb"
    assert message.text_raw == "a\nb"


def test_ordinals_follow_source_order_and_other_lines_are_skipped():
    text = "\n".join(
        [
            "//ここは説明",
            "#ラベル",
            "set_flag(1)",
            "R",
            "KOE(000100020,001)R",
            "【麦】R",
            "",
            'KOE(000100020,001)@T("【サナ】「さむっ…」")R',
            "KOE(000100020,001)",
            "【麦】「ふぁぁ」R",
            "見るとテーブルには焼きたてと思われるパンが並べられている。R",
        ]
    )
    messages = parse_ss(text)
    assert [m.ordinal for m in messages] == [0, 1, 2]
    assert [m.text for m in messages] == [
        "「さむっ…」",
        "「ふぁぁ」",
        "見るとテーブルには焼きたてと思われるパンが並べられている。",
    ]


@pytest.mark.parametrize("source", ["「3回」R", "「ok!」R", "abc R"])
def test_native_text_with_ascii_is_not_a_message(source):
    assert parse_ss(source) == []


def test_a_full_width_indent_before_the_call_is_ignored():
    [message] = parse_ss('\u3000@T("【A】あ")R')
    assert (message.shape, message.speaker, message.text) == ("macro", "A", "あ")


@pytest.mark.parametrize("source", ['@T_GFX("x")R', '@T ("a")R', 'KOE(1,2,3)@T("a")R'])
def test_a_t_call_that_cannot_be_read_raises(source):
    with pytest.raises(SsParseError, match="line 2"):
        parse_ss('@T("ok")R\n' + source)


def test_a_commented_t_call_and_ordinary_code_are_skipped():
    assert parse_ss('//@T("x")\nset_flag(1)\n#ラベル') == []


def test_crlf_gives_the_same_messages():
    lf = 'KOE(000100020,001)@T("【サナ】「さむっ…」")R\n【麦】「ふぁぁ」R'
    assert len(parse_ss(lf)) == 2
    assert parse_ss(lf.replace("\n", "\r\n")) == parse_ss(lf)


def test_unterminated_literal_names_the_line():
    with pytest.raises(SsParseError, match="line 3"):
        parse_ss('@T("a")R\n@T("b")R\n@T("abc)R')


def test_unknown_escape_raises():
    with pytest.raises(SsParseError):
        parse_ss('@T("a\\q")R')


def test_text_after_the_call_raises():
    with pytest.raises(SsParseError):
        parse_ss('@T("a")X')


def test_second_argument_raises():
    with pytest.raises(SsParseError):
        parse_ss('@T("a", 1)R')


def test_a_parse_error_is_a_value_error():
    assert issubclass(SsParseError, ValueError)


def test_decode_ss_is_strict_cp932():
    source = 'KOE(000100020,001)@T("【サナ】「さむっ…」")R'
    assert decode_ss(source.encode("cp932")) == source
    with pytest.raises(UnicodeDecodeError):
        decode_ss(b"\x81")
