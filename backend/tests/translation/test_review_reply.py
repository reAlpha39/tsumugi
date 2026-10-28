import pytest

from app.translation.runners import ChunkRequest, InvalidReply, Reply, parse_reply


def _review(content, ids):
    return parse_reply(content, ids, review=True)


def test_keep_and_flag_entries_have_no_text():
    content = '{"1": {"action": "keep"}, "2": {"action": "flag", "note": "who speaks?"}}'
    assert _review(content, (1, 2)) == {
        1: Reply("", None, {"action": "keep"}),
        2: Reply("", "who speaks?", {"action": "flag"}),
    }


def test_a_rewrite_carries_text_and_note():
    content = '{"1": {"action": "rewrite", "text": "Good morning, Sakura.", "note": "Clarified greeting"}}'
    assert _review(content, (1,)) == {
        1: Reply("Good morning, Sakura.", "Clarified greeting", {"action": "rewrite"}),
    }


def test_keep_drops_any_text_it_carries():
    assert _review('{"1": {"action": "keep", "text": "stray", "note": "fine"}}', (1,)) == {
        1: Reply("", "fine", {"action": "keep"}),
    }


def test_the_action_is_trimmed_and_lowercased():
    content = '{"1": {"action": "KEEP"}, "2": {"action": " Flag ", "note": "unsure"}, "3": {"action": "Rewrite", "text": "x"}}'
    assert _review(content, (1, 2, 3)) == {
        1: Reply("", None, {"action": "keep"}),
        2: Reply("", "unsure", {"action": "flag"}),
        3: Reply("x", None, {"action": "rewrite"}),
    }


def test_drop_unknown_action():
    content = '{"1": {"action": "merge", "text": "Merged text", "note": "Combined"}}'
    assert _review(content, (1,)) == {}


def test_drop_a_non_string_action():
    assert _review('{"1": {"action": 1, "text": "x"}, "2": {"action": null}, "3": {"action": ["keep"]}}', (1, 2, 3)) == {}


def test_drop_rewrite_without_text():
    assert _review('{"1": {"action": "rewrite", "note": "Fixed typo"}}', (1,)) == {}
    assert _review('{"1": {"action": "rewrite", "text": "   ", "note": "Fixed typo"}}', (1,)) == {}


def test_drop_flag_without_note_or_blank_note():
    assert _review('{"1": {"action": "flag"}}', (1,)) == {}
    assert _review('{"1": {"action": "flag", "note": ""}}', (1,)) == {}
    assert _review('{"1": {"action": "flag", "note": "   "}}', (1,)) == {}


def test_note_optional_lets_a_note_less_flag_through():
    got = parse_reply('{"1": {"action": "flag"}}', (1,), review=True, note_optional=True)
    assert got == {1: Reply("", None, {"action": "flag"})}
    blank = parse_reply('{"1": {"action": "flag", "note": "   "}}', (1,), review=True, note_optional=True)
    assert blank == {1: Reply("", None, {"action": "flag"})}
    assert parse_reply('{"1": {"action": "flag"}}', (1,), review=True) == {}


def test_note_optional_changes_nothing_for_keep_rewrite_and_invalid_entries():
    content = (
        '{"1": {"action": "keep"}, "2": {"action": "rewrite", "text": "x"}, "3": {"action": "rewrite"}, '
        '"4": {"action": "merge"}, "5": {"text": "draft-shaped"}, "6": {"action": "flag", "note": "n"}}'
    )
    ids = (1, 2, 3, 4, 5, 6)
    assert parse_reply(content, ids, review=True, note_optional=True) == parse_reply(content, ids, review=True)
    assert set(parse_reply(content, ids, review=True, note_optional=True)) == {1, 2, 6}


def test_note_optional_does_nothing_in_draft_mode():
    assert parse_reply('{"1": {"action": "flag"}}', (1,), note_optional=True) == {}


def test_review_drops_draft_shaped_and_bare_string_entries():
    content = '{"1": {"text": "Draft translation", "note": "note"}, "2": "Draft translation", "3": {"text": "x"}, "4": {}}'
    assert _review(content, (1, 2, 3, 4)) == {}


def test_draft_mode_parses_draft_shaped_entries():
    assert parse_reply('{"1": "Draft translation"}', (1,)) == {1: Reply("Draft translation", None)}
    assert parse_reply('{"1": {"text": "Draft translation", "note": "note"}}', (1,)) == {
        1: Reply("Draft translation", "note"),
    }


def test_draft_mode_behaves_as_on_main_for_action_keys():
    # on main an entry with no text is dropped, whatever else it holds, and an extra "action" key is just extra
    assert parse_reply('{"1": {"action": "keep"}}', (1,)) == {}
    assert parse_reply('{"1": {"action": "flag", "note": "n"}}', (1,)) == {}
    assert parse_reply('{"1": {"text": "Hello", "action": "walk"}}', (1,)) == {
        1: Reply("Hello", None, {"action": "walk"}),
    }
    assert parse_reply('{"1": {"text": "Hello", "action": "keep", "note": "n"}}', (1,)) == {
        1: Reply("Hello", "n", {"action": "keep"}),
    }


def test_id_outside_line_ids_is_ignored():
    content = '{"1": {"action": "keep"}, "99": {"action": "keep"}}'
    assert _review(content, (1,)) == {
        1: Reply("", None, {"action": "keep"}),
    }


def test_reply_no_json_raises_invalid_reply():
    with pytest.raises(InvalidReply):
        _review("no json", (1,))
    with pytest.raises(InvalidReply):
        parse_reply("no json", (1,))


def test_chunk_request_review_hint_defaults_to_off():
    assert ChunkRequest("s", "u", (1,)).review is False
    assert ChunkRequest("s", "u", (1,)).note_optional is False
    assert ChunkRequest("s", "u", (1,), review=True).review is True


def test_restore_is_accepted_only_when_the_request_allows_it():
    content = '{"1": {"action": "restore", "note": "Dropped the hedge"}}'
    assert parse_reply(content, (1,), review=True, restore=True) == {
        1: Reply("", "Dropped the hedge", {"action": "restore"})
    }
    assert parse_reply(content, (1,), review=True, restore=False) == {}


def test_a_restore_without_a_note_is_dropped():
    content = '{"1": {"action": "restore"}}'
    assert parse_reply(content, (1,), review=True, restore=True) == {}
    assert parse_reply(content, (1,), review=True, restore=True, note_optional=True) == {
        1: Reply("", None, {"action": "restore"})
    }


def test_text_sent_with_a_restore_is_ignored():
    content = '{"1": {"action": "restore", "text": "stray", "note": "n"}}'
    assert parse_reply(content, (1,), review=True, restore=True)[1].text == ""
