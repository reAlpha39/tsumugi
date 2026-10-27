import pytest

from app.translation.runners import InvalidReply, Reply, parse_reply


def test_keep_and_flag_entries_have_no_text():
    content = '{"1": {"action": "keep"}, "2": {"action": "flag", "note": "who speaks?"}}'
    assert parse_reply(content, (1, 2)) == {
        1: Reply("", None, {"action": "keep"}),
        2: Reply("", "who speaks?", {"action": "flag"}),
    }


def test_a_rewrite_carries_text_and_note():
    content = '{"1": {"action": "rewrite", "text": "Good morning, Sakura.", "note": "Clarified greeting"}}'
    assert parse_reply(content, (1,)) == {
        1: Reply("Good morning, Sakura.", "Clarified greeting", {"action": "rewrite"}),
    }


def test_drop_unknown_action():
    content = '{"1": {"action": "merge", "text": "Merged text", "note": "Combined"}}'
    assert parse_reply(content, (1,)) == {}


def test_drop_rewrite_without_text():
    assert parse_reply('{"1": {"action": "rewrite", "note": "Fixed typo"}}', (1,)) == {}
    assert parse_reply('{"1": {"action": "rewrite", "text": "   ", "note": "Fixed typo"}}', (1,)) == {}


def test_drop_flag_without_note_or_blank_note():
    assert parse_reply('{"1": {"action": "flag"}}', (1,)) == {}
    assert parse_reply('{"1": {"action": "flag", "note": ""}}', (1,)) == {}
    assert parse_reply('{"1": {"action": "flag", "note": "   "}}', (1,)) == {}


def test_non_dict_and_actionless_string_still_parses_as_draft_reply():
    assert parse_reply('{"1": "Draft translation"}', (1,)) == {
        1: Reply("Draft translation", None),
    }
    assert parse_reply('{"1": {"text": "Draft translation", "note": "note"}}', (1,)) == {
        1: Reply("Draft translation", "note"),
    }


def test_id_outside_line_ids_is_ignored():
    content = '{"1": {"action": "keep"}, "99": {"action": "keep"}}'
    assert parse_reply(content, (1,)) == {
        1: Reply("", None, {"action": "keep"}),
    }


def test_reply_no_json_raises_invalid_reply():
    with pytest.raises(InvalidReply):
        parse_reply("no json", (1,))
