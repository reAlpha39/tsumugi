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


def test_t_gf_takes_five_arguments_and_its_hash_z_is_stripped():
    source = (
        'KOE(000200202,002)@T_GF("#Z【ゆうか】「ンあああッ！？　きてるッ！　NLIきてるうぅぅッ！」",'
        '"CG_SN01_GF",1699,413,0)R'
    )
    assert parse_ss(source) == [
        SsMessage(
            0,
            "macro",
            "ゆうか",
            "「ンあああッ！？　きてるッ！　\nきてるうぅぅッ！」",
            "「ンあああッ！？　きてるッ！　NLIきてるうぅぅッ！」",
        )
    ]


def test_hash_z_is_stripped_from_a_plain_t_call():
    [message] = parse_ss('@T("#Z【A】「あ」")R')
    assert (message.speaker, message.text, message.text_raw) == ("A", "「あ」", "「あ」")


@pytest.mark.parametrize("source", ['@T_GF("a",1)X', '@T_GF("a","x"', '@T_GF("a" ,1)R'])
def test_a_t_gf_tail_that_cannot_be_read_raises(source):
    with pytest.raises(SsParseError, match="line 2"):
        parse_ss('@T("ok")R\n' + source)


@pytest.mark.parametrize("source", ['@T_GFX("x")R', '@T ("a")R', 'KOE(1,2,3)@T("a")R'])
def test_a_t_call_that_cannot_be_read_raises(source):
    with pytest.raises(SsParseError, match="line 2"):
        parse_ss('@T("ok")R\n' + source)


def test_a_commented_t_call_and_ordinary_code_are_skipped():
    assert parse_ss('//@T("x")\nset_flag(1)\n#ラベル') == []


def test_a_block_comment_holding_a_t_call_yields_no_message():
    text = '/*\n@T("【A】あ")R\n*/\n@T("【B】い")R'
    assert [message.text for message in parse_ss(text)] == ["い"]


def test_a_one_line_block_comment_does_not_swallow_what_follows_it():
    assert [message.text for message in parse_ss('/*@T("x")R*/@T("【A】あ")R')] == ["あ"]


def test_a_trailing_semicolon_comment_after_the_terminator_is_ignored():
    [message] = parse_ss("KOE(000100001,001)【ツミレ】「オロォ！　オロロォ！　オロォ！」R\t;>>魚を食べている")
    assert (message.speaker, message.text) == ("ツミレ", "「オロォ！　オロロォ！　オロォ！」")


def test_a_trailing_slash_comment_hiding_a_t_call_is_not_a_message():
    source = (
        'L[0000]=@nyef_dispchat(@nyef_chatset01)R\t'
        '//@T("ゆうか『おはよー！　ゆうかからモーニングコールだよ』")R'
    )
    assert parse_ss(source) == []


def test_an_inline_tag_with_a_japanese_name_is_stripped():
    [message] = parse_ss("【麦】@大声「うわあああああああ」@声リセットR")
    assert (message.shape, message.speaker, message.text) == ("native", "麦", "「うわあああああああ」")


def test_an_inline_tag_after_a_koe_speaker_is_stripped():
    [message] = parse_ss("KOE(999300003,050)【奇声１】@大声「くけー！！！」@声リセットR")
    assert (message.speaker, message.text) == ("奇声１", "「くけー！！！」")


def test_a_koe_line_with_no_trailing_r_is_a_message():
    [message] = parse_ss("KOE(099900005,001)【紗波】「フリル」")
    assert (message.shape, message.speaker, message.text) == ("native", "紗波", "「フリル」")


def test_a_text_statement_with_no_koe_and_no_terminator_is_a_message():
    # Spec rule 4 overturns the old refusal: anemoi writes `もしかしたら。` alone, and a bare choice label reads the
    # same way. Choice menus are claimed by their `selbtn(` call, not by this rule.
    assert [m.text for m in parse_ss("選択肢のテキスト")] == ["選択肢のテキスト"]


@pytest.mark.parametrize("source", ["@TIME_FADE(52)", "@TIME_FADE_W(3)", "@TIME(1)", "@TRIAL()"])
def test_a_directive_starting_with_t_is_not_a_macro_call(source):
    assert parse_ss(source) == []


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


# `010_プロローグ0705.ss:257` writes `@大声なんかいた！`: the tag name `大声` is fused to real dialogue, which a
# whole-token strip would eat. The scene's own delimited `@大声「…」` (59 lines in anemoi) is what says `大声` is a name.
FUSED_SCENE = '【麦】@大声「ぎゃー」@声リセットR\n@大声なんかいた！@声リセットR'


def test_a_tag_fused_to_its_text_loses_only_the_tag_name():
    first, fused = parse_ss(FUSED_SCENE)
    assert (first.speaker, first.text) == ("麦", "「ぎゃー」")
    assert (fused.shape, fused.speaker, fused.text) == ("native", None, "なんかいた！")


@pytest.mark.parametrize(
    ("source", "speaker", "text"),
    [
        ("【麦】@大声「うわあああああああ」@声リセットR", "麦", "「うわあああああああ」"),
        ("KOE(999300003,050)【奇声１】@大声「くけー！！！」@声リセットR", "奇声１", "「くけー！！！」"),
    ],
)
def test_a_tag_with_its_own_delimiter_loses_only_its_name(source, speaker, text):
    assert parse_ss(source) == [SsMessage(0, "native", speaker, text, text)]


def test_a_tag_fused_to_its_text_in_the_middle_of_a_line():
    [message] = parse_ss(
        "KOE(000301108,051)【祈祷ばーさん】@大声「あ」@声リセットR\n"
        "KOE(000301108,051)【祈祷ばーさん】「ほんじゃま、@大声かー！！！」@delay(1428)@声リセットR"
    )[1:]
    assert (message.speaker, message.text) == ("祈祷ばーさん", "「ほんじゃま、かー！！！」")


def test_a_fused_tag_whose_name_the_scene_never_writes_alone_is_stripped_whole():
    # Nothing in the scene says `大声` is a tag name, so the whole token goes; the row then goes unclaimed and the
    # scene is refused, which is loud, not silent.
    assert parse_ss("【麦】@謎タグ「あ」@声リセットR\n【麦】「い」R")[1].text == "「い」"


@pytest.mark.parametrize("opener", ['// see /* note', ';>> fix /* later', '@T("【A】「/*」")R'],
                         ids=["slash_comment", "semicolon_comment", "string_literal"])
def test_a_block_opener_inside_a_line_comment_or_a_string_opens_nothing(opener):
    """`/*` only opens a block in code: inside a line comment or a string literal it is text, so the lines after it
    are still read and the end of the scene does not report an unclosed block."""
    texts = [message.text for message in parse_ss(f'{opener}\n@T("【B】「い」")R')]
    assert texts[-1] == "「い」"


def test_a_line_comment_marker_inside_a_block_comment_does_not_end_the_block():
    assert [m.text for m in parse_ss('/* a // b\n@T("【A】「あ」")R\n*/\n@T("【B】「い」")R')] == ["「い」"]


def test_an_unclosed_block_comment_raises_naming_the_line_it_opened_on():
    with pytest.raises(SsParseError, match=r"line 2: a /\* block comment"):
        parse_ss('@T("【A】「あ」")R\n/* ここから\n@T("【A】「い」")R')


@pytest.mark.parametrize("source", ['@T_GF("a",1)X)R', '@T_GF("a",1))R'])
def test_a_t_gf_tail_with_text_after_the_terminator_raises(source):
    with pytest.raises(SsParseError, match="line 2"):
        parse_ss('@T("ok")R\n' + source)


def test_spaces_before_the_terminator_are_not_text():
    # Measured on anemoi: `010_プロローグ0703.ss:603` writes `…速川麦（ティアーズブラッド） R`, and line 1004 ends
    # `@bf(ch13_15)R` after a run of inline tags. A space is ASCII, so the narrow screen would read both as code.
    [message] = parse_ss("愛に敗れてさすらう男、速川麦（ティアーズブラッド） R")
    assert message.text == "愛に敗れてさすらう男、速川麦（ティアーズブラッド）"
    [tagged] = parse_ss("KOE(1,1)【河瀬】「Ｇｏ！」@delay(1596) @千春法被メット @bf(ch13_15)R")
    assert (tagged.speaker, tagged.text) == ("河瀬", "「Ｇｏ！」")


# Native markup (specs/2026-11-05-siglus-full-import-design.md, rules 3 to 5). The lines are the spec's Problem
# table, written the way the game stores them: cp932 with CRLF line ends.
def _scene(*lines: str) -> str:
    return decode_ss("\r\n".join(lines).encode("cp932") + b"\r\n")


@pytest.mark.parametrize(
    ("source", "text", "raw"),
    [
        (
            "【麦】「俺たちは旅の途中で。nl　この先の七竈町…」R",
            "「俺たちは旅の途中で。\n　この先の七竈町…」",
            "「俺たちは旅の途中で。nl　この先の七竈町…」",
        ),
        ("【麦】「あnlい」R", "「あ\nい」", "「あnlい」"),
        ("【麦】「あNlIい」R", "「あ\nい」", "「あNlIい」"),
        (
            "【麦】「なのでは……NLIなんかパズー…」R",
            "「なのでは……\nなんかパズー…」",
            "「なのでは……NLIなんかパズー…」",
        ),
    ],
)
def test_a_native_line_break_is_a_newline_in_text_and_kept_in_raw(source, text, raw):
    [message] = parse_ss(_scene(source))
    assert (message.shape, message.speaker, message.text, message.text_raw) == ("native", "麦", text, raw)


def test_native_ruby_keeps_its_base_and_drops_the_reading():
    [message] = parse_ss(_scene('【麦】「ruby("りっか")六花ruby──」R'))
    assert message.text == "「六花──」"
    assert message.text_raw == '「ruby("りっか")六花ruby──」'


def test_native_ruby_may_have_spaces_around_each_part():
    [message] = parse_ss(_scene('【麦】「ruby ( "ネイチャー" ) 大自然 ruby」R'))
    assert message.text == "「大自然」"
    assert message.text_raw == '「ruby ( "ネイチャー" ) 大自然 ruby」'


def test_two_ruby_constructs_and_a_break_inside_a_base():
    [message] = parse_ss(_scene('ruby("あ")亜rubyとruby("い")伊nl井ruby。R'))
    assert message.text == "亜と伊\n井。"


@pytest.mark.parametrize("source", ['ruby("あ")亜', 'ruby("あ"亜ruby', 'ruby(あ)亜ruby', 'ruby("あ")亜rub'])
def test_a_ruby_construct_that_is_not_whole_is_not_a_message(source):
    assert parse_ss(_scene(source + "R")) == []


def test_a_quoted_literal_is_text_with_its_ascii_and_spaces():
    [message] = parse_ss(_scene('"by "スピカR'))
    assert (message.shape, message.speaker, message.text, message.text_raw) == (
        "native", None, "by スピカ", '"by "スピカ'
    )


def test_a_break_word_inside_a_literal_is_literal_text():
    [message] = parse_ss(_scene('【麦】"nl"と"NLI"R'))
    assert (message.text, message.text_raw) == ("nlとNLI", '"nl"と"NLI"')


def test_a_literal_with_no_closing_quote_is_not_a_message():
    assert parse_ss(_scene('"byスピカR')) == []


def test_a_half_width_space_outside_a_literal_is_a_row_split_not_text():
    # `KOE(…)【スピカ】「！？ 私のピザも不味いということに？」R` compiles to the rows `「！？` and `私のピザ…？」`: the
    # space is in no row, so `text` (what the player reads) drops it and `text_raw` keeps it.
    [message] = parse_ss(_scene("【スピカ】「！？ 私のピザも不味いということに？」R"))
    assert (message.text, message.text_raw) == ("「！？私のピザも不味いということに？」", "「！？ 私のピザも不味いということに？」")


def test_a_half_width_space_between_two_ruby_constructs_is_dropped_from_text():
    [message] = parse_ss(_scene('ruby("・")ひruby ruby("・")とruby'))
    assert (message.text, message.text_raw) == ("ひと", 'ruby("・")ひruby ruby("・")とruby')


def test_a_half_width_space_inside_a_literal_stays_text():
    [message] = parse_ss(_scene('"by " スピカR'))
    assert (message.text, message.text_raw) == ("by スピカ", '"by " スピカ')


def test_an_inline_command_after_the_closing_quote_is_removed():
    [message] = parse_ss(_scene("KOE(1,1)【麦】「あ」@bc(4555, sp13_14)R"))
    assert (message.speaker, message.text, message.text_raw) == ("麦", "「あ」", "「あ」")


def test_an_inline_command_between_markup_is_removed():
    [message] = parse_ss(_scene("【麦】「あnl@delay(100)い」R"))
    assert (message.text, message.text_raw) == ("「あ\nい」", "「あnlい」")


@pytest.mark.parametrize("terminator", ["", "R"])
def test_the_closing_r_is_optional(terminator):
    [message] = parse_ss(_scene("もしかしたら。" + terminator))
    assert (message.shape, message.speaker, message.text, message.text_raw) == (
        "native", None, "もしかしたら。", "もしかしたら。"
    )


def test_a_speaker_line_with_no_r_is_a_message():
    [message] = parse_ss(_scene("【麦】「あ」"))
    assert (message.speaker, message.text) == ("麦", "「あ」")


@pytest.mark.parametrize(
    "source",
    [
        "@選択肢終了",
        "$$x = 1",
        "if(a)",
        "#ラベル",
        "abc「あ」R",
        "「あ」RR",
        "「あ」nlx",
        "set_flag(1)",
        "KOE(1,1)",
        "【麦】",
    ],
)
def test_a_statement_that_is_not_dialogue_is_not_a_message(source):
    assert parse_ss(_scene(source)) == []


def test_an_assigned_selbtn_call_is_not_a_native_message():
    source = "@選択肢 = selbtn(背景, 生意気盛りの１０歳, 優しい人)"
    assert [m for m in parse_ss(_scene(source)) if m.shape == "native"] == []


@pytest.mark.parametrize("source", ['"  レベル別＞["', '"\'1\'キーで一時停止→"', '"あ" "い"'])
def test_a_statement_of_only_string_literals_with_no_closing_r_is_not_a_message(source):
    # `___mng_hhp_debug.ss`: an argument line of a call that spans lines.
    assert parse_ss(_scene(source)) == []


@pytest.mark.parametrize("source", ['"あ"R', '"by "スピカ', 'KOE(1,1)"あ"', '【麦】"あ"R'])
def test_a_literal_is_still_a_message_with_unquoted_text_a_voice_cue_or_the_closing_r(source):
    assert len(parse_ss(_scene(source))) == 1


def test_a_markup_message_keeps_its_place_among_the_others():
    messages = parse_ss(_scene("【麦】「あ」R", "【麦】「いnlう」R", '@T("【サナ】「え」")R', "もしかしたら。"))
    assert [(m.ordinal, m.shape, m.text) for m in messages] == [
        (0, "native", "「あ」"),
        (1, "native", "「い\nう」"),
        (2, "macro", "「え」"),
        (3, "native", "もしかしたら。"),
    ]


def test_read_native_markup_reads_one_argument_of_markup():
    from app.engines.siglus.ss_parser import read_native_markup

    assert read_native_markup('ruby("あ")亜ruby nl"x y"', frozenset()) == ("亜\nx y", 'ruby("あ")亜ruby nl"x y"')
    assert read_native_markup("背景", frozenset()) == ("背景", "背景")
    assert read_native_markup("a, b", frozenset()) is None
    assert read_native_markup("@選択肢終了", frozenset()) is None


SELBTN_BLOCK = (
    "@選択肢 = selbtn(",
    "生意気盛りの１０歳,",
    "ちょっと大人びた１４歳,",
    "しっかり者の１６歳,",
    "頼れるお姉さんの１９歳",
    ")@選択肢終了",
)


def test_a_multi_line_selbtn_block_is_one_choice_per_option():
    messages = parse_ss(_scene(*SELBTN_BLOCK))
    assert [(m.ordinal, m.shape, m.speaker, m.text, m.text_raw) for m in messages] == [
        (0, "choice", None, "生意気盛りの１０歳", "生意気盛りの１０歳"),
        (1, "choice", None, "ちょっと大人びた１４歳", "ちょっと大人びた１４歳"),
        (2, "choice", None, "しっかり者の１６歳", "しっかり者の１６歳"),
        (3, "choice", None, "頼れるお姉さんの１９歳", "頼れるお姉さんの１９歳"),
    ]


def test_the_last_option_of_a_block_is_not_also_a_native_message():
    assert [m.shape for m in parse_ss(_scene(*SELBTN_BLOCK))] == ["choice"] * 4


def test_a_one_line_selbtn_call_is_one_choice_per_argument():
    messages = parse_ss(_scene("selbtn(はい, いいえ)"))
    assert [(m.shape, m.text) for m in messages] == [("choice", "はい"), ("choice", "いいえ")]


def test_an_indexed_assignment_and_a_bare_call_are_read():
    messages = parse_ss(_scene("l[0] = selbtn(あ, い)", "selbtn(", "う", ")"))
    assert [m.text for m in messages] == ["あ", "い", "う"]


def test_a_choice_argument_is_read_by_the_native_markup():
    [ruby, literal, split] = parse_ss(_scene('selbtn(ruby("あ")亜ruby, "go, now (ok)", ひnlふ)'))
    assert (ruby.text, ruby.text_raw) == ("亜", 'ruby("あ")亜ruby')
    assert (literal.text, literal.text_raw) == ("go, now (ok)", '"go, now (ok)"')
    assert (split.text, split.text_raw) == ("ひ\nふ", "ひnlふ")


def test_choices_keep_their_place_among_the_messages():
    messages = parse_ss(_scene("【麦】「あ」R", *SELBTN_BLOCK[:3], ")", '@T("【サナ】「え」")R', "もしかしたら。"))
    assert [(m.ordinal, m.shape, m.text) for m in messages] == [
        (0, "native", "「あ」"),
        (1, "choice", "生意気盛りの１０歳"),
        (2, "choice", "ちょっと大人びた１４歳"),
        (3, "macro", "「え」"),
        (4, "native", "もしかしたら。"),
    ]


def test_a_comment_inside_a_selbtn_block_is_ignored():
    messages = parse_ss(_scene("selbtn(", "あ, // 一つ目", "/* い,", "う, */ え", ")"))
    assert [m.text for m in messages] == ["あ", "え"]


def test_a_trailing_comma_and_blank_lines_are_layout():
    messages = parse_ss(_scene("selbtn(", "あ,", "", "い,", ")"))
    assert [m.text for m in messages] == ["あ", "い"]


@pytest.mark.parametrize("option", ["abc", "@選択肢終了", "あ「い」nlx"])
def test_two_arguments_in_a_row_that_are_not_text_refuse_the_scene(option):
    with pytest.raises(SsParseError, match="selbtn"):
        parse_ss(_scene(f"selbtn(あ, {option}, {option})"))


def test_a_non_text_argument_first_in_the_call_is_a_mode_and_is_skipped():
    # `999_バストアップテスト.ss`: `selbtn(1, "■スピカ_正面", …)`.
    messages = parse_ss(_scene('selbtn(1, "■スピカ_正面", "■スピカ_左")'))
    assert [m.text for m in messages] == ["■スピカ_正面", "■スピカ_左"]


def test_a_non_text_argument_after_an_option_is_its_condition_and_is_skipped():
    # `020_スピカ0002.ss`: each option is followed by `$$reverse_flag(@…)`.
    messages = parse_ss(_scene(
        "@選択肢 = selbtn(歌ってみる, $$reverse_flag(@スピカ0002_歌ってみる),",
        "ものでつる, $$reverse_flag(@スピカ0002_ものでつる),",
        "やめる)",
    ))
    assert [(m.ordinal, m.shape, m.text) for m in messages] == [
        (0, "choice", "歌ってみる"), (1, "choice", "ものでつる"), (2, "choice", "やめる"),
    ]


def test_a_non_text_argument_after_a_skipped_one_refuses_the_scene():
    with pytest.raises(SsParseError, match="selbtn"):
        parse_ss(_scene("selbtn(1, 2, あ)"))


def test_a_selbtn_call_never_closed_refuses_the_scene():
    with pytest.raises(SsParseError, match="never closed"):
        parse_ss(_scene("selbtn(", "あ,", "い,"))


def test_a_word_ending_in_selbtn_is_not_a_choice_call():
    assert parse_ss(_scene("myselbtn(あ, い)")) == []


# Task 8 (R8 to R13): the last shapes measured on the full anemoi. The lines are the owner's, written as the game
# stores them.
@pytest.mark.parametrize(
    ("line", "speaker", "text"),
    [
        ("KOE(603800817)【小森・ドムじーさん・誠・塁】「……」R", "小森・ドムじーさん・誠・塁", "「……」"),
        ("KOE(999300001, 002)【愛乃】「食べられるんですか。小さいですけど」R", "愛乃", "「食べられるんですか。小さいですけど」"),
        ("KOE( 1 , 2 )【麦】「あ」R", "麦", "「あ」"),
    ],
)
def test_a_voice_cue_has_one_or_two_numbers_with_optional_spaces(line, speaker, text):
    [message] = parse_ss(_scene(line))
    assert (message.speaker, message.text) == (speaker, text)


@pytest.mark.parametrize("line", ["KOE(1,2,3)【麦】「あ」R", "KOE()【麦】「あ」R", "KOE(a)【麦】「あ」R", "KOE(1,)【麦】「あ」R"])
def test_a_voice_cue_of_another_shape_is_not_a_message(line):
    assert parse_ss(_scene(line)) == []


FUSED_LINES = [
    ("@大声愛乃がワカメに食われている……！？@声リセットR", "愛乃がワカメに食われている……！？"),
    ("@大声──バキッ。@声リセットR", "──バキッ。"),
    ("KOE(1,2)【文弥】「@大声──かれっ！？@声リセット　そ、そうだったの？」R", "「──かれっ！？　そ、そうだったの？」"),
]


@pytest.mark.parametrize(("line", "text"), FUSED_LINES)
def test_a_fused_tag_keeps_its_text_when_another_scene_writes_the_name_alone(line, text):
    [message] = parse_ss(_scene(line), frozenset({"大声"}))
    assert message.text == text


@pytest.mark.parametrize(("line", "text"), FUSED_LINES)
def test_a_fused_tag_is_stripped_whole_without_the_game_vocabulary(line, text):
    assert [m.text for m in parse_ss(_scene(line))] != [text]


def test_the_extra_names_add_to_the_scenes_own_and_never_remove_one():
    scene = _scene("【麦】@大声「あ」@声リセットR", "@大声なんかいた！@声リセットR")
    assert parse_ss(scene, frozenset({"謎"})) == parse_ss(scene)


@pytest.mark.parametrize(
    ("line", "speaker", "text"),
    [
        ("KOE(505900402,001)@大声【陽彩】「クマを洗うわ！」@声リセットR", "陽彩", "「クマを洗うわ！」"),
        (
            "KOE(505900402,007)@大声【文弥】「私の見たことあるのかーー！nl　妹のでも問題でしょーー！」@声リセットR",
            "文弥",
            "「私の見たことあるのかーー！\n　妹のでも問題でしょーー！」",
        ),
        ("@bc(1,2)@大声【麦】「あ」R", "麦", "「あ」"),
    ],
)
def test_tags_in_front_of_the_speaker_box_are_removed_before_the_speaker_is_read(line, speaker, text):
    [message] = parse_ss(_scene(line))
    assert (message.speaker, message.text) == (speaker, text)


def test_a_tag_in_front_of_a_quote_is_not_a_speaker_prefix():
    [message] = parse_ss(_scene("【麦】@大声「あ」@声リセットR"))
    assert (message.speaker, message.text) == ("麦", "「あ」")


@pytest.mark.parametrize(
    ("line", "text"),
    [
        ("こいつ、いったい……PPなんて。R", "こいつ、いったい……なんて。"),
        ("俺のおねーさんは……PP", "俺のおねーさんは……"),
        ("──歩いた。timewait(2000) clear", "──歩いた。"),
        ("鏡のような水面の湖を。timewait( 3500 ) clear", "鏡のような水面の湖を。"),
        ("あ。clearい", "あ。い"),
    ],
)
def test_the_three_inline_commands_without_an_at_are_removed(line, text):
    [message] = parse_ss(_scene(line))
    assert (message.text, message.text_raw) == (text, text)


@pytest.mark.parametrize(
    "line",
    ["あPPx", "あxPP", "あ_PP", "あCLEAR", "あtimewait(abc)", "あtimewait(1", "あtimewait", "あPPP", "clear", "PP", "timewait(5)"],
)
def test_other_unquoted_ascii_still_refuses_the_statement(line):
    assert parse_ss(_scene(line)) == []


def test_a_command_word_inside_a_literal_is_text():
    assert [m.text for m in parse_ss(_scene('"あPPい"R', '"clear"R'))] == ["あPPい", "clear"]


def test_an_inline_tag_whose_arguments_run_over_the_line_end_continues_on_the_next_line():
    [message] = parse_ss(_scene(
        "KOE(001800040,008)【塁】「この際いないよりはマシだろう。さぁ、これを使ってくれ」@bc(2765,ri11_04@0a", ")R",
    ))
    assert (message.speaker, message.text) == ("塁", "「この際いないよりはマシだろう。さぁ、これを使ってくれ」")


def test_an_open_tag_followed_by_a_line_that_does_not_close_it_joins_nothing():
    messages = parse_ss(_scene("「あ」@bc(1,2", "【麦】「い」R"))
    assert [(m.speaker, m.text) for m in messages] == [("麦", "「い」")]


def test_an_open_tag_at_the_end_of_the_scene_reads_what_it_did_before():
    assert parse_ss(_scene("「あ」@bc(1,2")) == []


def test_the_ordinals_stay_in_source_order_across_a_joined_tag_call():
    messages = parse_ss(_scene("「あ」R", "「い」@bc(1,", "2)R", "「う」R"))
    assert [(m.ordinal, m.text) for m in messages] == [(0, "「あ」"), (1, "「い」"), (2, "「う」")]


# Task 9: the game's own `.inc` dictionary decides first (D2 commands, D3 speakers, D4 a command's leftover text); the
# inferred vocabulary and the matcher's alias rule are what is left when it says nothing.
from app.engines.siglus.inc_dict import parse_inc  # noqa: E402

INC = parse_inc("\r\n".join([
    "#define\t\t@揺れ\t\t\t@shake_round",
    "#macro\t@揺れ弱(@wait(0), @time(120), @end_order(0))\t\t@shake_round(@wait, @time, 2, 10, @end_order)",
    "#define\t\t【有村さん】\t\t\t【町民女性１】",
    "#define\t\t【瑞希＿２】\t\t\t【女の子２】",
]))


def test_an_inc_command_name_splits_a_token_no_scene_writes_alone():  # D2
    source = _scene("@揺れ弱雑に背中を叩いてきて、そのまま去っていった。R")
    assert [m.text for m in parse_ss(source, dictionary=INC)] == ["雑に背中を叩いてきて、そのまま去っていった。"]
    assert parse_ss(source) == []  # without the dictionary the token only ever appears fused: stripped whole


def test_the_longest_inc_name_wins_over_its_own_prefix():  # D2
    [message] = parse_ss(_scene("@揺れ弱雑にR"), dictionary=INC)
    assert message.text == "雑に"  # `揺れ弱`, not `揺れ` and the text `弱雑に`


def test_a_token_no_inc_name_is_a_prefix_of_falls_back_to_the_inferred_vocabulary_and_is_counted():  # D2, D6
    scene = _scene("@大声なんかいた！@声リセットR")
    [fallback] = parse_ss(scene, frozenset({"大声"}), INC)
    assert (fallback.text, fallback.fallback_tags) == ("なんかいた！", 1)
    [by_inc] = parse_ss(_scene("@揺れ弱雑にR"), frozenset({"大声"}), INC)
    assert by_inc.fallback_tags == 0  # the dictionary split it


def test_the_inferred_vocabulary_splits_as_before_without_a_dictionary_and_counts_too():  # D2, D6
    [message] = parse_ss(_scene("@大声なんかいた！@声リセットR"), frozenset({"大声"}))
    assert (message.text, message.fallback_tags) == ("なんかいた！", 1)
    [whole] = parse_ss(_scene("@大声R", "「あ」R"), frozenset({"大声"}))
    assert whole.fallback_tags == 0  # a token that is a whole name leaves nothing to split


def test_a_defined_speaker_box_keeps_its_written_speaker_and_carries_the_define_for_the_matcher():  # D3 step 2
    [message] = parse_ss(_scene("KOE(609300150,051)【有村さん】「妹にチャイナ服を着せていたらしいわよ」R"), dictionary=INC)
    assert (message.speaker, message.text) == ("有村さん", "「妹にチャイナ服を着せていたらしいわよ」")
    assert message.defined_speaker == "町民女性１"


def test_an_undefined_speaker_and_a_game_without_a_dictionary_carry_no_define():  # D3
    line = _scene("【有村さん】「あ」R", "【麦】「い」R")
    assert [(m.speaker, m.defined_speaker) for m in parse_ss(line, dictionary=INC)] == [
        ("有村さん", "町民女性１"), ("麦", None)]
    assert [(m.speaker, m.defined_speaker) for m in parse_ss(line)] == [("有村さん", None), ("麦", None)]


def test_a_define_is_looked_up_by_the_whole_written_name():  # D3: the `＿N` handling is the matcher's, after the define
    [message] = parse_ss(_scene("【瑞希＿２】「あ」R"), dictionary=INC)
    assert (message.speaker, message.defined_speaker) == ("瑞希＿２", "女の子２")


LEFTOVER = ["@揺れ小", "雑に背中を叩いてきて、そのまま去っていった。R"]


def test_the_leftover_of_an_inc_command_on_a_line_with_no_r_joins_the_next_text():  # D4
    [message] = parse_ss(_scene(*LEFTOVER), dictionary=INC)
    assert (message.shape, message.speaker) == ("native", None)
    assert (message.text, message.text_raw) == ("小雑に背中を叩いてきて、そのまま去っていった。",) * 2


def test_the_leftover_does_not_join_without_the_dictionary_or_across_a_closing_r():  # D4
    # today `揺れ小` is one token stripped whole, and the next line is a message of its own
    assert [m.text for m in parse_ss(_scene(*LEFTOVER))] == ["雑に背中を叩いてきて、そのまま去っていった。"]
    assert [m.text for m in parse_ss(_scene("@揺れ小R", LEFTOVER[1]), dictionary=INC)] == [
        "小", "雑に背中を叩いてきて、そのまま去っていった。"]


def test_a_leftover_followed_by_something_else_is_a_message_of_its_own():  # D4: anything else keeps today's rules
    assert [m.text for m in parse_ss(_scene("@揺れ小", "【麦】「あ」R"), dictionary=INC)] == ["小", "「あ」"]
    assert [m.text for m in parse_ss(_scene("@揺れ小", "@bc(1,2)", "「あ」R"), dictionary=INC)] == ["小", "「あ」"]
    assert [m.text for m in parse_ss(_scene("@揺れ小"), dictionary=INC)] == ["小"]


def test_a_command_with_no_leftover_is_no_message_and_joins_nothing():  # D4
    assert [m.text for m in parse_ss(_scene("@揺れ", "「あ」R"), dictionary=INC)] == ["「あ」"]


def test_a_blank_line_or_a_comment_between_the_leftover_and_the_text_still_joins():  # D4
    [message] = parse_ss(_scene("@揺れ小", "", "// 間", LEFTOVER[1]), dictionary=INC)
    assert message.text == "小雑に背中を叩いてきて、そのまま去っていった。"


def test_the_leftover_before_a_choice_menu_is_a_message_of_its_own():  # D4
    messages = parse_ss(_scene("@揺れ小", "selbtn(あ, い)"), dictionary=INC)
    assert [(m.shape, m.text) for m in messages] == [("native", "小"), ("choice", "あ"), ("choice", "い")]
    assert [m.ordinal for m in messages] == [0, 1, 2]
