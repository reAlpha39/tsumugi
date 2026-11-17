"""Tests for the hibiki CP932 `.ks` parser and export writer.

Nothing here touches a real game: the scripts are hand-built strings in the
hibiki/CucumberEngine shape (`@nm`, `[np]`, `@exlink`, `[base'reading]`).
"""

import hashlib

import pytest

from app.engines.base import ExportMessage, StaleExport
from app.engines.hibiki.ks import parse_ks, rewrite_ks
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask, unmask


# --- speakers and line types -----------------------------------------------------------


def test_dialogue_with_a_quoted_speaker():
    text = '@nm t="愛子" s=aik_0122\nこんにちは[np]\n'
    (region,) = parse_ks(text)
    assert region.ordinal == 0
    assert region.line_type == "dialogue"
    assert region.speaker_raw == "愛子"
    assert region.speaker_span is not None
    s, e = region.speaker_span
    assert text[s:e] == "愛子"
    assert region.raw == "こんにちは"
    assert region.body_raw == "こんにちは"
    assert region.source_hash == hashlib.sha1(region.raw.encode("utf-8")).hexdigest()


def test_nm_underscore_is_dialogue_without_a_speaker():
    text = "@nm_主人公\nやあ[np]\n"
    (region,) = parse_ks(text)
    assert region.line_type == "dialogue"
    assert region.speaker_raw is None
    assert region.speaker_span is None


def test_text_without_nm_is_narration():
    text = "朝が来た。[np]\n"
    (region,) = parse_ks(text)
    assert region.line_type == "narration"
    assert region.speaker_raw is None


def test_single_quoted_and_bare_speakers():
    (a,) = parse_ks("@nm t='愛子'\nやあ[np]\n")
    assert a.speaker_raw == "愛子"
    assert a.line_type == "dialogue"
    (b,) = parse_ks("@nm t=愛子\nやあ[np]\n")
    assert b.speaker_raw == "愛子"


# --- message boundaries and pending-state resets ---------------------------------------


def test_multiline_message_joined_by_r_normalises_the_break():
    text = '@nm t="愛子"\r\nこんにちは[r]\r\n元気？[np]\r\n'
    (region,) = parse_ks(text)
    assert region.raw == "こんにちは[r]\r\n元気？"
    assert region.body_raw == "こんにちは[r]元気？"


def test_np_is_not_part_of_the_region():
    text = "本文[np]\n"
    (region,) = parse_ks(text)
    assert region.end == text.index("[np]")
    assert "[np]" not in region.raw


def test_a_jump_resets_the_pending_speaker():
    text = '@nm t="愛子"\n@jump target="*x"\nこれは[np]\n'
    (region,) = parse_ks(text)
    assert region.line_type == "narration"
    assert region.speaker_raw is None


def test_an_intervening_se_keeps_the_pending_speaker():
    text = '@nm t="愛子"\n@se 01\nこれは[np]\n'
    (region,) = parse_ks(text)
    assert region.line_type == "dialogue"
    assert region.speaker_raw == "愛子"


def test_an_intervening_wait_keeps_the_pending_speaker():
    text = '@nm t="愛子"\n@wait 500\nこれは[np]\n'
    (region,) = parse_ks(text)
    assert region.line_type == "dialogue"
    assert region.speaker_raw == "愛子"


def test_a_label_resets_the_pending_speaker():
    text = '@nm t="愛子"\n*label\nこれは[np]\n'
    (region,) = parse_ks(text)
    assert region.line_type == "narration"
    assert region.speaker_raw is None


def test_a_message_end_resets_the_pending_speaker():
    text = '@nm t="愛子"\none[np]\ntwo[np]\n'
    first, second = parse_ks(text)
    assert first.line_type == "dialogue"
    assert second.line_type == "narration"


def test_a_comment_between_nm_and_text_keeps_the_speaker():
    text = '@nm t="愛子"\n; note\nこれは[np]\n'
    (region,) = parse_ks(text)
    assert region.line_type == "dialogue"
    assert region.speaker_raw == "愛子"


def test_a_message_without_np_is_flushed_at_end_of_file():
    text = "@nm t=\"愛子\"\nまだ終わらない"
    (region,) = parse_ks(text)
    assert region.raw == "まだ終わらない"


# --- choices ---------------------------------------------------------------------------


def test_exlink_is_a_choice():
    text = '@exlink txt="何か買って行く" target="*branch_select1_1"\n'
    (region,) = parse_ks(text)
    assert region.line_type == "choice"
    assert region.speaker_raw is None
    assert region.body_raw == "何か買って行く"
    s = text.index("何か買って行く")
    assert (region.start, region.end) == (s, s + len("何か買って行く"))
    assert region.raw == "何か買って行く"


def test_choice_rewrite_is_not_wrapped():
    text = '@exlink txt="何か買って行く" target="*branch_select1_1"\n'
    (region,) = parse_ks(text)
    out = rewrite_ks(text, [ExportMessage(0, region.source_hash, None, "Buy something")], "a.ks")
    assert out == '@exlink txt="Buy something" target="*branch_select1_1"\n'


def test_choice_quotes_are_escaped():
    text = '@exlink txt="何か" target="*x"\n'
    (region,) = parse_ks(text)
    out = rewrite_ks(text, [ExportMessage(0, region.source_hash, None, 'Say "hi"')], "a.ks")
    assert 'txt="Say ”hi”"' in out


# --- ruby and inline tags --------------------------------------------------------------


def test_ruby_converts_on_import_and_is_stripped_on_export():
    text = "@nm t=\"愛子\"\n[力'ちから]だ[np]\n"
    (region,) = parse_ks(text)
    assert region.body_raw == "力《ちから》だ"
    out = rewrite_ks(text, [ExportMessage(0, region.source_hash, None, "Power")], "a.ks")
    assert out == '@nm t="愛子"\nPower[np]\n'


def test_inline_tags_survive_mask_and_unmask():
    text = '@nm t="愛子"\n[hint_text_start]これは[一人称]だ[se 01][np]\n'
    (region,) = parse_ks(text)
    assert region.body_raw == "[hint_text_start]これは[一人称]だ[se 01]"
    config = ParserConfig()
    masked = mask(region.body_raw, config)
    assert "[hint_text_start]" in masked.tags
    assert "[一人称]" in masked.tags
    assert "[se 01]" in masked.tags
    assert unmask(masked.view, masked) == region.body_raw


def test_r_is_dropped_by_mask():
    masked = mask("こんにちは[r]元気？", ParserConfig())
    assert "[r]" not in masked.view
    assert unmask(masked.view, masked) == "こんにちは元気？"


# --- comments, labels and empty files --------------------------------------------------


def test_a_standalone_tag_only_line_emits_no_region():
    text = '[se storage="他_マンションCL"]\n@hide\n@bg storage="x"\n'
    assert parse_ks(text) == []


def test_a_tag_only_body_with_visible_text_still_emits():
    (a,) = parse_ks("[font size=46]「……」[resetfont][np]\n")
    assert a.raw == "[font size=46]「……」[resetfont]"
    (b,) = parse_ks("[一人称]だよ[np]\n")
    assert b.raw == "[一人称]だよ"


def test_comments_and_labels_are_ignored():
    text = "; 《るび》 here\n// another 《x》\n*label\n[np]\n"
    assert parse_ks(text) == []


def test_empty_or_comment_only_is_empty():
    assert parse_ks("") == []
    assert parse_ks("; only a comment\n// another\n") == []


def test_blank_lines_are_skipped():
    text = "\n\n本文[np]\n\n"
    (region,) = parse_ks(text)
    assert region.raw == "本文"


# --- rewrite_ks ------------------------------------------------------------------------


def test_rewrite_updates_the_speaker_when_given():
    text = '@nm t="愛子" s=aik_0122\nこんにちは[np]\n'
    (region,) = parse_ks(text)
    out = rewrite_ks(text, [ExportMessage(0, region.source_hash, "Aiko", "Hello")], "a.ks")
    assert '@nm t="Aiko" s=aik_0122' in out
    assert "Hello[np]" in out


def test_rewrite_keeps_the_japanese_speaker_when_none():
    text = '@nm t="愛子" s=aik_0122\nこんにちは[np]\n'
    (region,) = parse_ks(text)
    out = rewrite_ks(text, [ExportMessage(0, region.source_hash, None, "Hello")], "a.ks")
    assert '@nm t="愛子" s=aik_0122' in out
    assert "Hello[np]" in out


def test_rewrite_leaves_untranslated_ordinals_alone():
    text = "A[np]\nB[np]\n"
    regions = parse_ks(text)
    out = rewrite_ks(text, [ExportMessage(1, regions[1].source_hash, None, "Bee")], "a.ks")
    assert out == "A[np]\nBee[np]\n"


def test_a_comment_line_is_not_swallowed_into_a_region():
    text = '@nm t="愛子"\n本文１\n; note\n本文２[np]\n'
    first, second = parse_ks(text)
    assert first.raw == "本文１"
    assert second.raw == "本文２"


def test_a_blank_line_does_not_split_a_message():
    text = "本文１\n\n本文２[np]\n"
    (region,) = parse_ks(text)
    assert region.raw == "本文１\n\n本文２"
    assert region.body_raw == "本文１\n\n本文２"


def test_rewrite_raises_on_a_hash_mismatch():
    with pytest.raises(StaleExport):
        rewrite_ks("こんにちは[np]\n", [ExportMessage(0, "deadbeef", None, "Hello")], "a.ks")


def test_rewrite_raises_on_a_missing_ordinal():
    (region,) = parse_ks("こんにちは[np]\n")
    with pytest.raises(StaleExport):
        rewrite_ks("こんにちは[np]\n", [ExportMessage(5, region.source_hash, None, "Hello")], "a.ks")


def test_ordinals_follow_file_order():
    text = '@nm t="A"\none[np]\n@exlink txt="two" target="*x"\nthree[np]\n'
    regions = parse_ks(text)
    assert [r.line_type for r in regions] == ["dialogue", "choice", "narration"]
    assert [r.ordinal for r in regions] == [0, 1, 2]


def test_rewrite_handles_multiple_edits():
    text = "@nm t=\"愛子\"\none[r]two[np]\n@nm t=\"妹\"\nthree[np]\n"
    first, second = parse_ks(text)
    out = rewrite_ks(
        text,
        [
            ExportMessage(0, first.source_hash, "Aiko", "Hello[r]there"),
            ExportMessage(1, second.source_hash, "Sister", "Hi"),
        ],
        "a.ks",
    )
    assert out == '@nm t="Aiko"\nHello[r]there[np]\n@nm t="Sister"\nHi[np]\n'


def test_rewrite_quotes_an_unquoted_speaker_with_spaces():
    text = "@nm t=愛子\nやあ[np]\n"
    (region,) = parse_ks(text)
    out = rewrite_ks(text, [ExportMessage(0, region.source_hash, "Aiko Tanaka", "Hi")], "a.ks")
    assert out == '@nm t="Aiko Tanaka"\nHi[np]\n'


@pytest.mark.parametrize("body,expected", [
    ("*smile*", "＊smile*"),
    (";note", "；note"),
    ("//note", "／/note"),
    ("@cmd", "＠cmd"),
    ("\t*smile*", "\t＊smile*"),
])
def test_rewrite_guards_a_line_start_marker(body, expected):
    text = '@nm t="愛子"\nこんにちは[np]\n'
    (region,) = parse_ks(text)
    out = rewrite_ks(text, [ExportMessage(0, region.source_hash, None, body)], "a.ks")
    assert out == f'@nm t="愛子"\n{expected}[np]\n'


def test_rewrite_leaves_a_marker_that_is_not_at_line_start():
    text = '@nm t="愛子"\nこんにちは[np]\n'
    (region,) = parse_ks(text)
    out = rewrite_ks(text, [ExportMessage(0, region.source_hash, None, "say *smile*")], "a.ks")
    assert out == '@nm t="愛子"\nsay *smile*[np]\n'


def test_rewrite_leaves_an_unchanged_body_verbatim():
    text = "smile *now*[np]\n"
    (region,) = parse_ks(text)
    out = rewrite_ks(text, [ExportMessage(0, region.source_hash, None, region.body_raw)], "a.ks")
    assert out == text
