"""The Siglus `.dat.csv` text map: its rows, and which row holds each parsed message.

The CSV is the game's own string table, written beside each scene; part 2 writes the translation back into the rows
this module matches. Two measured layouts have to work: Sana-chan merges a repeated string into one `kind 3` row and
lists its rows out of source order, anemoi has one row per occurrence and splits speaker names (kind 2) from
dialogue (kind 1).
"""

import pytest

from app.engines.siglus.ss_parser import parse_ss
from app.engines.siglus.textmap import (
    CsvError,
    CsvRow,
    UnmatchedMessage,
    match_messages,
    read_rows,
)

HEADER = "index,kind,original,replacement\n"
SANA = 'KOE(000100020,001)@T("【サナ】「さむっ…」")R'


def message(source: str):
    return parse_ss(source)[0]


def test_read_rows_keeps_file_order_and_types():
    text = HEADER + "0,3,_00ef_ny,\n" + '1,3,"【サナ】「さむっ…」",「Brr…」\n' + "2,1,駅前で震える,\n"
    assert read_rows(text) == [
        CsvRow(0, 3, "_00ef_ny", ""),
        CsvRow(1, 3, "【サナ】「さむっ…」", "「Brr…」"),
        CsvRow(2, 1, "駅前で震える", ""),
    ]


def test_read_rows_unescapes_fields():
    [row] = read_rows(HEADER + "0,1,a\\nb\\\\c\\td,x\\ry\\tz\n")
    assert row.original == "a\nb\\c\td"
    assert row.replacement == "x\ry\tz"


def test_a_escaped_backslash_before_an_n_is_not_a_newline():
    [row] = read_rows(HEADER + "0,1,a\\\\nb,\n")
    assert row.original == "a\\nb"


def test_read_rows_unescapes_a_lone_surrogate():
    [row] = read_rows(HEADER + "0,1,\\ud800,\\uDFFF\n")
    assert (row.original, row.replacement) == ("\ud800", "\udfff")


def test_read_rows_leaves_an_unknown_sequence_alone():
    [row] = read_rows(HEADER + "0,1,\\x41,\\u0041\n")
    assert (row.original, row.replacement) == ("\\x41", "\\u0041")


def test_read_rows_reads_a_quoted_field():
    [row] = read_rows(HEADER + '0,3,"a,b""c",\n')
    assert row.original == 'a,b"c'


def test_a_wrong_header_raises():
    with pytest.raises(CsvError, match="index,kind,original,replacement"):
        read_rows("id,kind,original,replacement\n0,1,a,b\n")


@pytest.mark.parametrize(
    "text",
    [
        HEADER + "0,1\n",
        HEADER + "0,1,a,b,c\n",
        HEADER + "x,1,a,b\n",
        HEADER + "0,k,a,b\n",
        HEADER + "0,1,a\n",
    ],
)
def test_a_bad_row_raises_naming_the_row(text):
    with pytest.raises(CsvError, match="row 2"):
        read_rows(text)


def test_macro_matches_the_kind_3_row_and_ignores_asset_names():
    result = match_messages(
        [message(SANA)],
        [CsvRow(0, 3, "_00ef_ny", ""), CsvRow(1, 3, "【サナ】「さむっ…」", "")],
    )
    assert result.rows == [(1,)]
    assert result.unclaimed == []


def test_nli_equivalence():
    [native] = parse_ss("駅前でNLI震えるR")
    assert match_messages([native], [CsvRow(0, 1, "駅前でNLI震える", "")]).rows == [(0,)]
    assert match_messages([native], [CsvRow(0, 1, "駅前で\n震える", "")]).rows == [(0,)]
    [real_newline] = parse_ss('@T("駅前で\\n震える")R')
    assert match_messages([real_newline], [CsvRow(0, 3, "駅前でNLI震える", "")]).rows == [(0,)]


def test_native_name_and_text():
    rows = [CsvRow(4, 2, "六花", ""), CsvRow(5, 1, "「おはようございます、兄さん」", "")]
    assert match_messages([message("【六花】「おはようございます、兄さん」R")], rows).rows == [(4, 5)]
    narration = "見るとテーブルには焼きたてと思われるパンが並べられている。"
    assert match_messages([message(narration + "R")], [CsvRow(5, 1, narration, "")]).rows == [(5,)]


def test_a_native_name_row_holding_the_brackets_does_not_match():
    # Rule 8 overturns the old refusal: a row holding `【六花】` is no row for `六花`, so the message is nameless and
    # claims its text alone; the bracketed row is still never taken as the speaker row. Task 7's R2 marks it as the
    # alias row directly before the run, so it is no longer reported unclaimed.
    result = match_messages(
        [message("【六花】「おはよう」R")],
        [CsvRow(4, 2, "【六花】", ""), CsvRow(5, 1, "「おはよう」", "")],
    )
    assert result.rows == [(5,)]
    assert result.nameless == {0}
    assert result.unclaimed == []


def test_identical_native_texts_take_successive_rows():
    messages = parse_ss("「ふぁぁ」R\n「ふぁぁ」R")
    rows = [CsvRow(5, 1, "「ふぁぁ」", ""), CsvRow(9, 1, "「ふぁぁ」", "")]
    assert match_messages(messages, rows).rows == [(5,), (9,)]


def test_a_repeat_shares_one_row():
    messages = parse_ss(SANA + "\n" + SANA)
    assert match_messages(messages, [CsvRow(3, 3, "【サナ】「さむっ…」", "")]).rows == [(3,), (3,)]


def test_rows_out_of_source_order():
    messages = parse_ss('@T("【A】「あ」")R\n@T("【B】「い」")R')
    rows = [CsvRow(0, 3, "【B】「い」", ""), CsvRow(1, 3, "【A】「あ」", "")]
    assert match_messages(messages, rows).rows == [(1,), (0,)]


def test_earlier_row_choice_is_the_nearest_below_the_cursor():
    messages = parse_ss('@T("【A】「い」")R\n@T("【A】「あ」")R')
    rows = [
        CsvRow(5, 3, "【A】「あ」", ""),
        CsvRow(6, 3, "【A】「あ」", ""),
        CsvRow(10, 3, "【A】「い」", ""),
    ]
    assert match_messages(messages, rows).rows == [(10,), (6,)]


def test_two_identical_macro_messages_over_two_rows_take_both():
    messages = parse_ss('@T("【A】「い」")R\n@T("【A】「あ」")R\n@T("【A】「あ」")R')
    rows = [
        CsvRow(0, 3, "【A】「あ」", ""),
        CsvRow(1, 3, "【A】「あ」", ""),
        CsvRow(2, 3, "【A】「い」", ""),
    ]
    result = match_messages(messages, rows)
    assert result.rows == [(2,), (1,), (0,)]
    assert result.unclaimed == []


def test_a_repeat_after_a_forward_jump_takes_the_row_it_skipped():
    messages = parse_ss("はいR\nふぁぁR\nふぁぁR")
    rows = [CsvRow(0, 1, "ふぁぁ", ""), CsvRow(1, 1, "ふぁぁ", ""), CsvRow(2, 1, "はい", "")]
    result = match_messages(messages, rows)
    assert result.rows == [(2,), (1,), (0,)]
    assert result.unclaimed == []


def test_three_repeats_over_one_row_share_it():
    messages = parse_ss("\n".join([SANA] * 3))
    result = match_messages(messages, [CsvRow(3, 3, "【サナ】「さむっ…」", "")])
    assert result.rows == [(3,), (3,), (3,)]
    assert result.unclaimed == []


def test_a_shared_name_row_is_reused_and_the_text_row_after_it_still_taken():
    messages = parse_ss("【麦】「あ」R\n【麦】「い」R")
    rows = [CsvRow(5, 2, "麦", ""), CsvRow(6, 1, "「あ」", ""), CsvRow(7, 1, "「い」", "")]
    result = match_messages(messages, rows)
    assert result.rows == [(5, 6), (5, 7)]
    assert result.unclaimed == []


def test_unmatched_message_raises_with_its_ordinal():
    messages = parse_ss('@T("【A】「あ」")R\n@T("【A】「い」")R')
    with pytest.raises(UnmatchedMessage) as caught:
        match_messages(messages, [CsvRow(0, 3, "【A】「あ」", "")])
    assert (caught.value.ordinal, caught.value.text) == (1, "「い」")


def test_a_missing_name_row_claims_the_text_alone():
    # Rule 8 overturns the old refusal (it was `UnmatchedMessage`): no kind 2 row names 六花 anywhere.
    result = match_messages([message("【六花】「おはよう」R")], [CsvRow(5, 1, "「おはよう」", "")])
    assert (result.rows, result.nameless) == ([(5,)], {0})


def test_unclaimed_lists_text_rows_no_message_used():
    messages = parse_ss(SANA + "\n【麦】「ふぁぁ」R")
    rows = [
        CsvRow(0, 3, "【サナ】「さむっ…」", ""),
        CsvRow(1, 2, "麦", ""),
        CsvRow(2, 1, "「ふぁぁ」", ""),
        CsvRow(3, 1, "使われない行", ""),
        CsvRow(4, 2, "六花", ""),
        CsvRow(5, 3, "_00ef_ny", ""),
    ]
    result = match_messages(messages, rows)
    assert result.rows == [(0,), (1, 2)]
    assert result.unclaimed == [3, 4]


def test_a_whitespace_only_dialogue_row_is_not_unclaimed():
    result = match_messages([message(SANA)], [CsvRow(0, 3, "【サナ】「さむっ…」", ""), CsvRow(1, 1, " ", "")])
    assert result.rows == [(0,)]
    assert result.unclaimed == []


def test_rows_are_matched_in_index_order_not_file_order():
    messages = parse_ss("「あ」R\n「い」R")
    rows = [CsvRow(9, 1, "「い」", ""), CsvRow(2, 1, "「あ」", "")]
    assert match_messages(messages, rows).rows == [(2,), (9,)]


def test_a_macro_row_out_of_file_order_claims_the_message_row_not_the_asset_row():
    # File order is the reverse of index order, so a file position is not a rank in the index-ordered list.
    rows = [CsvRow(1, 3, "【サナ】「さむっ…」", ""), CsvRow(0, 3, "_00ef_ny", "")]
    result = match_messages(parse_ss(SANA), rows)
    assert result.rows == [(1,)]
    assert result.unclaimed == []


def test_out_of_file_order_a_macro_and_a_native_message_keep_their_own_rows():
    rows = [CsvRow(5, 1, "「あ」", ""), CsvRow(3, 3, "【A】「い」", "")]
    messages = parse_ss('「あ」R\n@T("【A】「い」")R')
    result = match_messages(messages, rows)
    assert result.rows == [(5,), (3,)]
    assert result.unclaimed == []


def test_out_of_file_order_unclaimed_reports_the_index_that_no_message_used():
    # File order is the reverse of index order, so a file position is not a rank in the index-ordered list: the row
    # at index 2 is unclaimed, and the row the message did claim (index 9) must not be reported.
    rows = [CsvRow(9, 1, "「あ」", ""), CsvRow(2, 1, "「い」", "")]
    result = match_messages(parse_ss("「あ」R"), rows)
    assert result.rows == [(9,)]
    assert result.unclaimed == [2]


def test_a_ruby_split_message_claims_every_row_of_its_run_and_its_speaker():
    [ruby] = parse_ss("【愛乃】「総羽愛乃（ふさばあいの）です」R")
    rows = [
        CsvRow(0, 2, "愛乃", ""),
        CsvRow(1, 1, "「", ""),
        CsvRow(2, 3, "ふさばあいの", ""),
        CsvRow(3, 1, "総羽愛乃", ""),
        CsvRow(4, 1, "です」", ""),
    ]
    result = match_messages([ruby], rows)
    assert result.rows == [(0, 1, 2, 3, 4)]  # the kind 3 ruby row between the dialogue rows is claimed too
    assert result.unclaimed == []


def test_a_ruby_message_also_matches_the_rows_holding_the_annotations():
    [ruby] = parse_ss("【愛乃】「総羽愛乃（ふさばあいの）です」R")
    rows = [
        CsvRow(0, 2, "愛乃", ""),
        CsvRow(1, 1, "「総羽愛乃（ふさばあいの）です」", ""),
    ]
    assert match_messages([ruby], rows).rows == [(0, 1)]


def test_a_split_speaker_name_matches_one_of_its_parts():
    rows = [CsvRow(3, 2, "少女", ""), CsvRow(4, 1, "「あ」", "")]
    assert match_messages([message("【スピカ／少女】「あ」R")], rows).rows == [(3, 4)]
    rows = [CsvRow(3, 2, "スピカ", ""), CsvRow(4, 1, "「あ」", "")]
    assert match_messages([message("【スピカ／少女】「あ」R")], rows).rows == [(3, 4)]


def test_the_speaker_row_is_the_nearest_one_above_its_run():
    messages = parse_ss("【麦】「あ」R\n【麦】「い」R")
    rows = [
        CsvRow(0, 2, "麦", ""),
        CsvRow(1, 1, "「あ」", ""),
        CsvRow(2, 2, "麦", ""),
        CsvRow(3, 1, "「い」", ""),
    ]
    assert match_messages(messages, rows).rows == [(0, 1), (2, 3)]


def test_a_hash_z_marker_on_either_side_still_matches():
    # Measured on Sana-chan: 470 of 471 rows keep the `#Z` the source body carries, one drops it.
    message = parse_ss('@T("#Z【A】「あ」")R')[0]
    assert message.text_raw == "「あ」"
    assert match_messages([message], [CsvRow(0, 3, "#Z【A】「あ」", "")]).rows == [(0,)]
    assert match_messages([message], [CsvRow(0, 3, "【A】「あ」", "")]).rows == [(0,)]


def test_a_hash_z_row_does_not_match_a_message_with_other_text():
    message = parse_ss('@T("#Z【A】「あ」")R')[0]
    with pytest.raises(UnmatchedMessage):
        match_messages([message], [CsvRow(0, 3, "#Z【A】「い」", "")])


def test_a_speaker_tag_with_a_voice_variant_suffix_matches_the_plain_name_row():
    # Measured on anemoi: the source tag `【六花＿２】` has no kind 2 row holding the suffix anywhere in either game;
    # the row holds `六花`. 31 messages in 5 names carry `＿N` or `＿回想`.
    rows = [CsvRow(3, 2, "六花", ""), CsvRow(4, 1, "「おはよう」", "")]
    assert match_messages([message("【六花＿２】「おはよう」R")], rows).rows == [(3, 4)]
    rows = [CsvRow(3, 2, "小詠", ""), CsvRow(4, 1, "「あ」", "")]
    assert match_messages([message("【小詠＿回想】「あ」R")], rows).rows == [(3, 4)]


def test_a_suffixed_row_matches_an_unsuffixed_tag():
    rows = [CsvRow(3, 2, "六花＿２", ""), CsvRow(4, 1, "「おはよう」", "")]
    assert match_messages([message("【六花】「おはよう」R")], rows).rows == [(3, 4)]


def test_a_suffix_is_not_removed_from_the_middle_of_a_name():
    # `六＿花` is not `六花`: it has no name row (rule 8), so the text is claimed alone and the `六花` row is not taken as
    # its speaker row (it is only marked as the alias row directly before the run, Task 7's R2).
    rows = [CsvRow(3, 2, "六花", ""), CsvRow(4, 1, "「あ」", "")]
    result = match_messages([message("【六＿花】「あ」R")], rows)
    assert (result.rows, result.nameless, result.unclaimed) == ([(4,)], {0}, [])


def test_the_cursor_never_moves_backwards():
    # `A,A,B,A,A,A` over rows A@0..A@4 and B@9 (the review's repro): the third message jumps forward to row 9, and the
    # next two walk down from there. A cursor reset to `position + 1` on the backwards hit drags it back, so the last
    # message re-claims row 4 while row 2 stays unused.
    messages = parse_ss("\n".join([SANA, SANA, 'KOE(1,1)@T("【A】「い」")R'] + [SANA] * 3))
    rows = [CsvRow(i, 3, "【サナ】「さむっ…」", "") for i in range(5)] + [CsvRow(9, 3, "【A】「い」", "")]
    result = match_messages(messages, rows)
    assert result.rows == [(0,), (1,), (9,), (4,), (3,), (2,)]
    assert sorted(index for claim in result.rows for index in claim) == [0, 1, 2, 3, 4, 9]


CHOICE_SCENE = (
    "@選択肢 = selbtn(\r\n生意気盛りの１０歳,\r\n優しい人\r\n)@選択肢終了\r\n"
    "【麦】「あ」R\r\n"
)
CHOICE_ROWS = [
    CsvRow(0, 3, "選択肢", ""),
    CsvRow(1, 3, "生意気盛りの１０歳", ""),
    CsvRow(2, 3, "優しい人", ""),
    CsvRow(3, 2, "麦", ""),
    CsvRow(4, 1, "「あ」", ""),
]


def test_a_choice_claims_the_asset_row_holding_its_text():
    messages = parse_ss(CHOICE_SCENE)
    result = match_messages(messages, CHOICE_ROWS)
    assert result.rows == [(1,), (2,), (3, 4)]
    assert result.unclaimed == []


def test_a_choice_with_no_asset_row_is_unmatched():
    messages = parse_ss(CHOICE_SCENE)
    rows = [row for row in CHOICE_ROWS if row.index != 2]
    with pytest.raises(UnmatchedMessage) as caught:
        match_messages(messages, rows)
    assert caught.value.ordinal == 1


def test_a_choice_text_that_is_only_a_dialogue_row_is_unmatched():
    messages = parse_ss("selbtn(あ, い)\r\n")
    with pytest.raises(UnmatchedMessage):
        match_messages(messages, [CsvRow(0, 3, "あ", ""), CsvRow(1, 1, "い", "")])


# Rule 8: a speaker no kind 2 row names. anemoi `KOE(…)【有村さん】「妹にチャイナ服を…」R`: row 111 holds the text and no
# row of the scene holds `有村さん`. Rows 109-110 are invented (a neighbouring line by a speaker that has a row).
NAMELESS = "KOE(000100020,001)【有村さん】「妹にチャイナ服を…」R"


def test_a_speaker_with_no_name_row_claims_its_text_run_alone():
    rows = [CsvRow(109, 2, "麦", ""), CsvRow(110, 1, "「あ」", ""), CsvRow(111, 1, "「妹にチャイナ服を…」", "")]
    result = match_messages(parse_ss("【麦】「あ」R\n" + NAMELESS), rows)
    assert result.rows == [(109, 110), (111,)]
    assert result.nameless == {1}
    assert result.unclaimed == []


def test_a_speaker_whose_name_row_is_anywhere_in_the_scene_is_not_nameless():
    # The name row sits below the run: the speaker has a row, so today's refusal stays (the layout is not understood).
    rows = [CsvRow(0, 1, "「あ」", ""), CsvRow(1, 2, "麦", "")]
    with pytest.raises(UnmatchedMessage):
        match_messages(parse_ss("【麦】「あ」R"), rows)


def test_a_nameless_speaker_still_needs_its_text_row():
    with pytest.raises(UnmatchedMessage):
        match_messages(parse_ss(NAMELESS), [CsvRow(0, 2, "麦", ""), CsvRow(1, 1, "「他」", "")])


def test_a_message_with_a_name_row_is_not_listed_nameless():
    rows = [CsvRow(4, 2, "六花", ""), CsvRow(5, 1, "「おはよう」", "")]
    assert match_messages([message("【六花】「おはよう」R")], rows).nameless == frozenset()


# Rule 9: a repeated string is merged into the row of its first occurrence.
def test_a_merged_narration_string_shares_the_earlier_row():
    result = match_messages(parse_ss("……R\n……R"), [CsvRow(0, 1, "……", "")])
    assert result.rows == [(0,), (0,)]


def test_a_merged_text_shared_with_a_speaker_whose_name_row_comes_after_it():
    # The string table lists a string where it first occurs: `「はい……」` first sits under 麦, and 愛's name first
    # occurs at her own line, which is after the shared text row. Before the fix this was an UnmatchedMessage, because
    # the speaker row was only looked for above the shared run. Invented layout (the measurement has only the count).
    rows = [CsvRow(0, 2, "麦", ""), CsvRow(1, 1, "「はい……」", ""), CsvRow(2, 2, "愛", "")]
    result = match_messages(parse_ss("【麦】「はい……」R\n【愛】「はい……」R"), rows)
    assert result.rows == [(0, 1), (2, 1)]
    assert result.unclaimed == []


def test_a_merged_narration_text_then_a_speaker_with_a_later_name_row():
    rows = [CsvRow(0, 1, "「はい……」", ""), CsvRow(1, 2, "麦", "")]
    result = match_messages(parse_ss("「はい……」R\n【麦】「はい……」R"), rows)
    assert result.rows == [(0,), (1, 0)]
    assert result.unclaimed == []


def test_an_unshared_run_with_its_name_row_only_after_it_is_still_unmatched():
    rows = [CsvRow(0, 1, "「あ」", ""), CsvRow(1, 1, "「い」", ""), CsvRow(2, 2, "麦", "")]
    with pytest.raises(UnmatchedMessage):
        match_messages(parse_ss("【麦】「い」R"), rows)


# Rule 10: a line break splits the run. Rows 969-973 are the spec's example, with its ruby at 971/972; the texts are
# invented around the spec's `旅の途中で。nl　この先の七竈町`.
NL_RUBY = '【麦】「俺たちは旅の途中で。nl　この先のruby("ななかまど")七竈rubyの町は…」R'
NL_RUBY_ROWS = [
    CsvRow(968, 2, "麦", ""),
    CsvRow(969, 1, "「俺たちは旅の途中で。", ""),
    CsvRow(970, 1, "　この先の", ""),
    CsvRow(971, 3, "ななかまど", ""),
    CsvRow(972, 1, "七竈", ""),
    CsvRow(973, 1, "の町は…」", ""),
]


def test_a_native_message_with_a_break_and_ruby_claims_the_whole_split_run():
    result = match_messages(parse_ss(NL_RUBY), NL_RUBY_ROWS)
    assert result.rows == [(968, 969, 970, 971, 972, 973)]
    assert result.unclaimed == []


def test_an_nl_break_splits_the_run_into_rows():
    rows = [CsvRow(0, 2, "麦", ""), CsvRow(1, 1, "「あ", ""), CsvRow(2, 1, "い」", "")]
    assert match_messages(parse_ss("【麦】「あnlい」R"), rows).rows == [(0, 1, 2)]


def test_an_nli_break_splits_the_run_into_rows():
    # The spec's rows 347/348: `…なのでは……NLIなんかパズー…`; the speaker row is invented.
    rows = [CsvRow(346, 2, "麦", ""), CsvRow(347, 1, "「…なのでは……", ""), CsvRow(348, 1, "なんかパズー…」", "")]
    result = match_messages(parse_ss("【麦】「…なのでは……NLIなんかパズー…」R"), rows)
    assert result.rows == [(346, 347, 348)]
    assert result.unclaimed == []


def test_a_break_inside_one_row_still_matches_as_before():
    # The trial's layout: the row quotes `NLI` itself. The old keys come first, so this match does not move.
    rows = [CsvRow(0, 2, "麦", ""), CsvRow(1, 1, "「あNLIい」", "")]
    assert match_messages(parse_ss("【麦】「あNLIい」R"), rows).rows == [(0, 1)]


def test_a_ruby_reading_row_inside_a_run_is_claimed():
    # The spec's rows 80-83: `「` / kind 3 `りっか` / `六花` / `──」`.
    rows = [
        CsvRow(79, 2, "麦", ""),
        CsvRow(80, 1, "「", ""),
        CsvRow(81, 3, "りっか", ""),
        CsvRow(82, 1, "六花", ""),
        CsvRow(83, 1, "──」", ""),
    ]
    result = match_messages(parse_ss('【麦】「ruby("りっか")六花ruby──」R'), rows)
    assert result.rows == [(79, 80, 81, 82, 83)]
    assert result.unclaimed == []


def test_rows_that_do_not_join_to_the_text_stay_unmatched():
    rows = [CsvRow(0, 2, "麦", ""), CsvRow(1, 1, "「あ", ""), CsvRow(2, 1, "う」", "")]
    with pytest.raises(UnmatchedMessage):
        match_messages(parse_ss("【麦】「あnlい」R"), rows)


# Rule 7: the spec's four choices are kind 3 rows 246-249.
def test_four_choices_claim_the_kind_3_rows_246_to_249():
    scene = "@選択肢 = selbtn(\r\nい,\r\nろ,\r\nは,\r\nに\r\n)@選択肢終了\r\n"
    rows = [CsvRow(245, 3, "選択肢", "")] + [CsvRow(246 + n, 3, text, "") for n, text in enumerate("いろはに")]
    result = match_messages(parse_ss(scene), rows)
    assert result.rows == [(246,), (247,), (248,), (249,)]


def test_a_choice_whose_text_is_also_a_dialogue_row_claims_the_kind_3_row():
    rows = [CsvRow(0, 1, "あ", ""), CsvRow(1, 3, "あ", "")]
    result = match_messages(parse_ss("selbtn(あ)\r\n"), rows)
    assert result.rows == [(1,)]
    assert result.unclaimed == [0]  # the kind 1 row is no choice's: it stays for whatever message holds it


# Task 7, R2: a speaker alias row. `KOE(…)【有村さん】「妹にチャイナ服を…」R` compiles to the rows `110,2,町民女性１` and
# `111,1,「妹に…」`: the game names the speaker by another row, so the message is nameless but the row is its own.
def test_the_kind_2_row_directly_before_a_nameless_run_is_claimed_as_its_alias():
    rows = [CsvRow(110, 2, "町民女性１", ""), CsvRow(111, 1, "「妹にチャイナ服を…」", "")]
    result = match_messages(parse_ss(NAMELESS), rows)
    assert result.rows == [(111,)]  # the export writes no speaker into the alias row
    assert result.nameless == {0}
    assert result.unclaimed == []


def test_a_kind_2_row_that_is_not_directly_before_a_nameless_run_stays_unclaimed():
    rows = [CsvRow(100, 2, "町民女性１", ""), CsvRow(101, 1, "「あ」", ""), CsvRow(102, 1, "「妹にチャイナ服を…」", "")]
    result = match_messages(parse_ss(NAMELESS), rows)
    assert result.rows == [(102,)]
    assert result.unclaimed == [100, 101]


def test_a_nameless_run_after_an_asset_row_claims_the_alias_row_before_that_run():
    rows = [CsvRow(110, 2, "町民女性１", ""), CsvRow(111, 3, "none", ""), CsvRow(112, 1, "「妹にチャイナ服を…」", "")]
    result = match_messages(parse_ss(NAMELESS), rows)
    assert result.unclaimed == [110]  # the rank directly before the run is the asset row, not a name


# Task 7, R4: a whitespace-only dialogue row inside a run (made by an inline `@声リセット`) is claimed and adds nothing.
# The first line writes both tag names on their own, which is what lets the second line's fused `@大声うおおおおお` and
# `@声リセット……` keep their text; only the second line's message is matched.
INLINE_RESET = (
    "【河瀬】@大声 @声リセット 「あ」R\r\n"
    "KOE(203400047,010)【河瀬】「@大声うおおおおお@声リセット……おっ、おおおおおお！？」R\r\n"
)
INLINE_RESET_ROWS = [
    CsvRow(42, 2, "河瀬", ""),
    CsvRow(43, 1, "「", ""),
    CsvRow(44, 1, "うおおおおお", ""),
    CsvRow(45, 1, " ", ""),
    CsvRow(46, 1, "……おっ、おおおおおお！？」", ""),
]


def test_a_whitespace_only_row_inside_a_run_is_claimed_with_it():
    result = match_messages(parse_ss(INLINE_RESET)[1:], INLINE_RESET_ROWS)
    assert result.rows == [(42, 43, 44, 45, 46)]
    assert result.unclaimed == []


def test_a_whitespace_only_row_before_a_run_is_not_part_of_it():
    rows = [CsvRow(0, 2, "麦", ""), CsvRow(1, 1, " ", ""), CsvRow(2, 1, "「あ」", "")]
    assert match_messages(parse_ss("【麦】「あ」R"), rows).rows == [(0, 2)]


def test_a_run_that_ends_before_a_whitespace_only_row_leaves_it_out():
    rows = [CsvRow(0, 2, "麦", ""), CsvRow(1, 1, "「あ」", ""), CsvRow(2, 1, " ", "")]
    result = match_messages(parse_ss("【麦】「あ」R"), rows)
    assert result.rows == [(0, 1)]
    assert result.unclaimed == []  # a blank row is never reported


# Task 7, R5: the rows keep a native statement's leading and trailing U+3000, which the parser strips.
@pytest.mark.parametrize(
    ("source", "row"),
    [
        ("広美さんは？　文弥さんは？　R", "広美さんは？　文弥さんは？　"),
        ("\t　なんだか疎外感を感じる。R", "　なんだか疎外感を感じる。"),
    ],
)
def test_a_row_keeping_the_full_width_space_the_parser_stripped_still_matches(source, row):
    result = match_messages(parse_ss(source), [CsvRow(0, 1, row, "")])
    assert result.rows == [(0,)]


def test_a_full_width_space_inside_the_text_still_has_to_match():
    with pytest.raises(UnmatchedMessage):
        match_messages(parse_ss("広美さんは？　文弥さんは？R"), [CsvRow(0, 1, "広美さんは？文弥さんは？", "")])


def test_a_full_width_space_at_the_ends_of_a_split_run_is_ignored():
    rows = [CsvRow(0, 1, "　あ", ""), CsvRow(1, 1, "い　", "")]
    assert match_messages(parse_ss("あnlいR"), rows).rows == [(0, 1)]


# Task 7, R6: a break and a full-width ruby annotation in one message. The spec's rows 969-973.
BREAK_AND_ANNOTATION = (
    "【麦】「俺たちは旅の途中で。nl　この先の七竈町（ななかまどちょう）まで行く用事があったんですが……」R"
)


def test_a_break_and_a_full_width_ruby_annotation_in_one_message_claim_the_whole_run():
    rows = [
        CsvRow(968, 2, "麦", ""),
        CsvRow(969, 1, "「俺たちは旅の途中で。", ""),
        CsvRow(970, 1, "　この先の", ""),
        CsvRow(971, 3, "ななかまどちょう", ""),
        CsvRow(972, 1, "七竈町", ""),
        CsvRow(973, 1, "まで行く用事があったんですが……」", ""),
    ]
    result = match_messages(parse_ss(BREAK_AND_ANNOTATION), rows)
    assert result.rows == [(968, 969, 970, 971, 972, 973)]
    assert result.unclaimed == []


def test_a_break_and_an_annotation_still_need_every_row_to_join():
    rows = [CsvRow(0, 2, "麦", ""), CsvRow(1, 1, "「俺たちは旅の途中で。", ""), CsvRow(2, 1, "七竈町", "")]
    with pytest.raises(UnmatchedMessage):
        match_messages(parse_ss(BREAK_AND_ANNOTATION), rows)


# Task 7, R3 as the matcher sees it: the rows split at a half-width space and the space is in no row.
def test_a_message_split_at_a_half_width_space_claims_both_rows():
    rows = [CsvRow(0, 2, "スピカ", ""), CsvRow(1, 1, "「！？", ""), CsvRow(2, 1, "私のピザも不味いということに？」", "")]
    result = match_messages(parse_ss("【スピカ】「！？ 私のピザも不味いということに？」R"), rows)
    assert result.rows == [(0, 1, 2)]


# Task 8: a blank row is half-width whitespace only. A row of one U+3000 is text (`あnl　nlい` is three rows).
def test_a_row_of_one_wide_space_is_part_of_a_run_not_a_blank_row():
    rows = [CsvRow(0, 1, "あ", ""), CsvRow(1, 1, "　", ""), CsvRow(2, 1, "い", "")]
    result = match_messages(parse_ss("あnl　nlいR"), rows)
    assert (result.rows, result.unclaimed) == ([(0, 1, 2)], [])


def test_a_row_of_a_half_width_space_still_adds_nothing_to_the_join():
    rows = [CsvRow(0, 1, "あ", ""), CsvRow(1, 1, " ", ""), CsvRow(2, 1, "い", "")]
    assert match_messages(parse_ss("あいR"), rows).rows == [(0, 1, 2)]


def test_a_run_never_starts_at_a_blank_half_width_row():
    rows = [CsvRow(0, 1, " ", ""), CsvRow(1, 1, "あ", "")]
    assert match_messages(parse_ss("あR"), rows).rows == [(1,)]


# Task 8, R12: a speaker whose name has a kind 2 row elsewhere in the scene but none above the run (`【広美２５歳】`,
# `広美２５歳＿２` further down): the kind 2 row directly before the run is its alias row, as in R2.
ALIAS_ROWS = [
    CsvRow(0, 2, "広美", ""),
    CsvRow(1, 1, "「……？　どこかで会ったことがあるかしら」", ""),
    CsvRow(2, 2, "広美２５歳＿２", ""),
    CsvRow(3, 1, "「あ」", ""),
]
ALIAS_SCENE = "KOE(613700150,006)【広美２５歳】「……？　どこかで会ったことがあるかしら」R\n【広美２５歳＿２】「あ」R"


def test_the_kind_2_row_before_the_run_is_the_alias_of_a_speaker_named_only_further_down():
    result = match_messages(parse_ss(ALIAS_SCENE), ALIAS_ROWS)
    assert (result.rows, result.nameless, result.unclaimed) == ([(1,), (2, 3)], {0}, [])


def test_a_speaker_with_no_kind_2_row_directly_before_the_run_is_still_unmatched():
    rows = [CsvRow(0, 1, "「……？　どこかで会ったことがあるかしら」", ""), CsvRow(1, 2, "広美２５歳＿２", ""),
            CsvRow(2, 1, "「あ」", "")]
    with pytest.raises(UnmatchedMessage):
        match_messages(parse_ss(ALIAS_SCENE), rows)


def test_the_normal_speaker_lookup_runs_before_the_alias_rule():
    rows = [CsvRow(0, 2, "広美２５歳", ""), CsvRow(1, 1, "「あ」", "")]
    result = match_messages(parse_ss("【広美２５歳】「あ」R"), rows)
    assert (result.rows, result.nameless) == ([(0, 1)], frozenset())


# Task 9, D3/D4: the `.inc` dictionary names the speaker and joins a command's leftover text, so the matcher finds the
# rows by name instead of falling back to the alias rule.
from app.engines.siglus.inc_dict import parse_inc  # noqa: E402

DEFINES = parse_inc("#define\t\t【有村さん】\t\t\t【町民女性１】\r\n#define\t\t@揺れ\t\t@shake_round\r\n")
ARIMURA = "KOE(609300150,051)【有村さん】「妹にチャイナ服を着せていたらしいわよ」R"
ARIMURA_ROWS = [CsvRow(0, 2, "町民女性１", ""), CsvRow(1, 1, "「妹にチャイナ服を着せていたらしいわよ」", "")]


def test_a_speaker_no_row_names_but_the_game_defines_claims_the_define_values_row():  # D3 step 2
    result = match_messages(parse_ss(ARIMURA, dictionary=DEFINES), ARIMURA_ROWS)
    assert (result.rows, result.nameless, result.unclaimed) == ([(0, 1)], frozenset(), [])
    assert result.renamed == {0: "町民女性１"}  # the message is stored as the name the game shows


def test_the_same_scene_without_the_dictionary_takes_the_alias_rule():  # D3 step 3
    result = match_messages(parse_ss(ARIMURA), ARIMURA_ROWS)
    assert (result.rows, result.nameless, result.unclaimed, result.renamed) == ([(1,)], {0}, [], {})


def test_a_speaker_a_row_names_keeps_its_written_speaker_even_when_the_game_defines_it():  # D3 step 1 first
    inc = parse_inc("#define\t【スピカ／少女】\t【少女】\r\n")
    rows = [CsvRow(0, 2, "少女", ""), CsvRow(1, 1, "「踏んでるわよ」", "")]
    result = match_messages(parse_ss("【スピカ／少女】「踏んでるわよ」R", dictionary=inc), rows)
    assert (result.rows, result.nameless, result.renamed) == ([(0, 1)], frozenset(), {})


def test_a_define_whose_value_no_row_names_is_still_nameless_and_still_needs_its_text_row():  # D3 step 3
    result = match_messages(parse_ss(ARIMURA, dictionary=DEFINES), [CsvRow(0, 1, "「妹にチャイナ服を着せていたらしいわよ」", "")])
    assert (result.rows, result.nameless, result.renamed) == ([(0,)], {0}, {})
    with pytest.raises(UnmatchedMessage):
        match_messages(parse_ss(ARIMURA, dictionary=DEFINES), [CsvRow(0, 2, "町民女性１", "")])


def test_a_command_leftover_and_the_next_line_are_one_message_over_two_rows():  # D4 (rows 813-814 of 050_小詠0801)
    rows = [CsvRow(812, 3, "SE_back_pat_leave", ""), CsvRow(813, 1, "小", ""),
            CsvRow(814, 1, "雑に背中を叩いてきて、そのまま去っていった。", "")]
    source = "@揺れ小\r\n雑に背中を叩いてきて、そのまま去っていった。R"
    result = match_messages(parse_ss(source, dictionary=DEFINES), rows)
    assert (result.rows, result.unclaimed) == ([(813, 814)], [])
    assert match_messages(parse_ss(source), rows).unclaimed == [813]  # without the dictionary the row is left over
