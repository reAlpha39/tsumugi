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
    with pytest.raises(UnmatchedMessage):
        match_messages(
            [message("【六花】「おはよう」R")],
            [CsvRow(4, 2, "【六花】", ""), CsvRow(5, 1, "「おはよう」", "")],
        )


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


def test_a_missing_name_row_raises():
    with pytest.raises(UnmatchedMessage):
        match_messages([message("【六花】「おはよう」R")], [CsvRow(5, 1, "「おはよう」", "")])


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
    rows = [CsvRow(3, 2, "六花", ""), CsvRow(4, 1, "「あ」", "")]
    with pytest.raises(UnmatchedMessage):
        match_messages([message("【六＿花】「あ」R")], rows)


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
