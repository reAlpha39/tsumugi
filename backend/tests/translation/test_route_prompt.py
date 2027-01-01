"""Route review's texts, how a run is cut into messages and sessions, and how an answer is read."""
import json
from hashlib import sha256

import pytest

from app.translation.route_prompt import (
    TERMS_NOTE,
    Row,
    SameText,
    closing_text,
    instructions_text,
    message_text,
    parse_answer,
    parse_closing,
    plan_sessions,
    start_text,
    story_text,
    tokens,
    worth_it,
)
from app.translation.runners import InvalidReply, Reply

PLACEHOLDERS = " Keep every [[T0]] placeholder unchanged in a sensible position."
GAPS = (
    ' A row with null in place of its id is only there to be read: do not answer it. "(12 lines left out)" stands where'
    " lines are missing."
)


def digest(text):
    return sha256(text.encode()).hexdigest()


def without(text, addition):
    assert text.count(addition) == 1
    return text.replace(addition, "")


def script(n, first=1, ask=True):
    return [Row(i, "あい", "Ai", f"日本語{i}", f"English {i}.", ask, False) for i in range(first, first + n)]


def hidden(rows):
    return [row._replace(out=True) for row in rows]


def idle(rows):
    return [row._replace(ask=False) for row in rows]


def shape(sessions):
    return [[(m.script, m.first_row, len(m.rows)) for m in session] for session in sessions]


# --- the texts ---


def test_the_texts_are_the_tested_ones_but_for_what_the_design_adds():
    instructions = without(without(instructions_text(44, 3), PLACEHOLDERS), GAPS)
    assert digest(instructions) == "ea488c5d7f108d443c384aee1abc46717e4cf7412dbc3552d358c2d73ada9c07"
    closing = without(closing_text([], 44, 3).removesuffix("[]"), PLACEHOLDERS)
    assert digest(closing) == "0687faec0b0d3a82761a5cf7f8e031da45d9d0e17e2c95d3853d90e1749ac9ad"
    assert digest(TERMS_NOTE) == "7d302b5e52b580e972f25fb63edbe1a50f5bfb2ecf581d427fc368e6a1b55ce6"


def test_the_box_is_the_projects():
    assert "holds 4 rows of 52 characters" in instructions_text(52, 4)
    assert "within 4 rows of 52 characters" in closing_text([], 52, 4)


def test_the_start_holds_the_story_only_when_there_is_one():
    start = start_text("Keep honorifics.", "- 愛: Ai", "- 桜: Sakura", "")
    assert start == (
        "Style guide:\nKeep honorifics.\n\nCharacters:\n- 愛: Ai\n\nGlossary:\n- 桜: Sakura\n" + TERMS_NOTE
    )
    assert start_text("Keep honorifics.", "- 愛: Ai", "- 桜: Sakura", "## a.ks\nHi.") == (
        start + "\n\nThe story before this route, in English:\n\n## a.ks\nHi."
    )


def test_tokens_are_a_quarter_of_the_ascii_and_every_other_character():
    assert tokens("abcdefgh") == 2
    assert tokens("abcdefghi") == 3
    assert tokens("abcd日本語") == 4
    assert tokens("") == 0


# --- one message ---


def test_a_message_names_its_script_and_lists_its_rows():
    [[first, second]] = plan_sessions([("a.ks", script(200))])
    assert message_text(first).startswith('File a.ks:\n[[1, "あい", "日本語1", "English 1."],\n[2, ')
    assert message_text(second).startswith('File a.ks, from line 101:\n[[101, "あい", "日本語101", "English 101."],\n')


def test_a_row_not_asked_about_has_no_id_and_a_row_kept_out_no_text():
    rows = [*script(1), *idle(script(1, 2)), *hidden(script(12, 3)), *script(1, 15), *hidden(script(1, 16))]
    [[message]] = plan_sessions([("a.ks", rows)])
    head, _, body = message_text(message).partition("\n")
    assert head == "File a.ks:"
    assert json.loads(body) == [
        [1, "あい", "日本語1", "English 1."],
        [None, "あい", "日本語2", "English 2."],
        "(12 lines left out)",
        [15, "あい", "日本語15", "English 15."],
        "(1 line left out)",
    ]


def test_the_story_in_between_stands_before_the_head():
    scripts = [("a.ks", script(1)), ("b.ks", idle(script(2, 2))), ("c.ks", script(1, 4))]
    [[_, message]] = plan_sessions(scripts)
    assert message_text(message) == (
        "The story in between, in English:\n\n## b.ks\nAi: English 2.\nAi: English 3.\n\n"
        'File c.ks:\n[[4, "あい", "日本語4", "English 4."]]'
    )


def test_a_closing_message_says_what_stopped_each_line():
    row = Row(7, None, None, "[[T0]]雨。", "[[T0]]Rain.", True, False)
    text = closing_text([(row, "Glossary: 雨 should be rain"), (row._replace(id=8, speaker="あい"), "Who?")], 44, 3)
    assert json.loads(text[text.index("\n[") + 1:]) == [
        [7, None, "[[T0]]雨。", "[[T0]]Rain.", "Glossary: 雨 should be rain"],
        [8, "あい", "[[T0]]雨。", "[[T0]]Rain.", "Who?"],
    ]


def test_a_closing_message_leaves_out_rows_kept_from_codex():
    shown, kept = Row(7, None, None, "雨。", "Rain.", True, False), Row(8, None, None, "胸。", "Her breasts.", True, True)
    text = closing_text([(kept, "Too long"), (shown, "Who?")], 44, 3)
    assert json.loads(text[text.index("\n[") + 1:]) == [[7, None, "雨。", "Rain.", "Who?"]]


# --- planning ---


def test_a_script_is_cut_into_messages_of_about_90_rows():
    assert shape(plan_sessions([("a.ks", script(200))])) == [[("a.ks", 1, 100), ("a.ks", 101, 100)]]
    assert shape(plan_sessions([("a.ks", script(20))])) == [[("a.ks", 1, 20)]]


def test_no_message_spans_two_scripts():
    assert shape(plan_sessions([("a.ks", script(20)), ("b.ks", script(20, 21))])) == [
        [("a.ks", 1, 20), ("b.ks", 1, 20)]
    ]


def test_rows_kept_out_are_not_counted_and_stay_with_the_rows_before_them():
    rows = [*script(100), *hidden(script(50, 101)), *script(100, 151)]
    [[first, second]] = plan_sessions([("a.ks", rows)])
    assert (len(first.rows), first.rows[-1].id) == (150, 150)
    assert (second.first_row, len(second.rows)) == (151, 100)


def test_a_piece_with_nothing_to_ask_joins_the_next_one():
    rows = [*idle(script(90)), *script(90, 91)]
    [[message]] = plan_sessions([("a.ks", rows)])
    assert (message.first_row, len(message.rows), message.lead) == (1, 180, "")


def test_the_unasked_end_of_a_script_goes_along_in_english_with_the_next_message():
    rows = [*script(90), *idle(script(90, 91))]
    [[first, second]] = plan_sessions([("a.ks", rows), ("b.ks", script(1, 181))])
    assert len(first.rows) == 90
    assert second.lead.startswith("## a.ks\nAi: English 91.\n")
    assert second.lead.endswith("\nAi: English 180.")


def test_what_no_message_follows_is_dropped():
    assert shape(plan_sessions([("a.ks", script(1)), ("b.ks", idle(script(5, 2)))])) == [[("a.ks", 1, 1)]]
    assert plan_sessions([("a.ks", idle(script(200)))]) == []
    assert plan_sessions([("a.ks", hidden(script(200)))]) == []
    assert plan_sessions([("a.ks", [])]) == []


def test_a_script_kept_out_as_a_whole_leaves_only_its_mark():
    scripts = [("a.ks", script(1)), ("a_h01.ks", hidden(script(120, 2))), ("b.ks", script(1, 122))]
    [[_, message]] = plan_sessions(scripts)
    assert message.lead == "## a_h01.ks\n(120 lines left out)"


def test_a_session_is_split_between_scripts():
    sessions = plan_sessions([("a.ks", script(1000)), ("b.ks", script(700, 1001)), ("c.ks", script(300, 1701))])
    assert [sum(len(m.rows) for m in session) for session in sessions] == [1700, 300]
    assert {m.script for m in sessions[0]} == {"a.ks", "b.ks"}


@pytest.mark.parametrize("last, sizes", [(300, [1000, 800, 300]), (301, [1000, 800, 301])])
def test_with_a_leftover_a_session_may_hold_300_rows_more(last, sizes):
    scripts = [("a.ks", script(1000)), ("b.ks", script(800, 1001)), ("c.ks", script(last, 1801))]
    assert len(plan_sessions(scripts)) == 2
    sessions = plan_sessions(scripts, with_leftover=True)
    assert len(sessions) == (1 if last == 300 else 2)
    assert sum(len(m.rows) for session in sessions for m in session) == sum(sizes)


def test_a_script_too_long_for_one_session_is_cut_between_its_messages():
    sessions = plan_sessions([("a.ks", script(2200))])
    sizes = [[len(m.rows) for m in session] for session in sessions]
    assert len(sizes) == 2 and max(map(sum, sizes)) <= 1800 and max(map(max, sizes)) <= 92
    rows = [row.id for session in sessions for m in session for row in m.rows]
    assert rows == list(range(1, 2201))


def test_the_english_in_between_counts_and_a_new_session_does_not_repeat_it():
    scripts = [("a.ks", script(900)), ("b.ks", idle(script(100, 901))), ("c.ks", script(800, 1001))]
    [session] = plan_sessions(scripts)
    assert session[-9].script == "c.ks" and session[-9].lead.startswith("## b.ks\n")
    _, second = plan_sessions([scripts[0], scripts[1], ("c.ks", script(801, 1001))])
    assert (second[0].script, second[0].first_row, second[0].lead) == ("c.ks", 1, "")


def test_a_session_never_begins_with_the_story_before_it():
    [[message]] = plan_sessions([("a.ks", idle(script(5))), ("b.ks", script(1, 6))])
    assert (message.script, message.lead) == ("b.ks", "")


def test_unasked_rows_too_many_for_a_session_are_left_to_its_story():
    [[message]] = plan_sessions([("a.ks", [*idle(script(1890)), *script(90, 1891)])])
    assert (message.first_row, len(message.rows)) == (1891, 90)
    rows = [*script(90), *idle(script(1890, 91)), *script(90, 1981)]
    assert shape(plan_sessions([("a.ks", rows)])) == [[("a.ks", 1, 90)], [("a.ks", 1981, 90)]]


def test_a_session_has_to_be_worth_its_start():
    assert not worth_it(89, 0)
    assert worth_it(90, 30_000)
    assert not worth_it(90, 30_001)


# --- the story ---


def test_the_story_is_english_only():
    rows = [
        Row(1, "あい", "Ai", "一", "Hello.", False, False),
        Row(2, "？？？", None, "二", "Who's there?", False, False),
        Row(3, None, None, "三", "It rained.", True, False),
        Row(4, None, None, "四", None, True, False),
        *hidden(script(2, 5)),
        Row(7, None, None, "七", "It stopped.", False, False),
    ]
    assert story_text([("a.ks", rows), ("b.ks", [rows[3]]), ("c.ks", rows[:1])], 1000) == (
        "## a.ks\nAi: Hello.\n？？？: Who's there?\nIt rained.\n(2 lines left out)\nIt stopped.\n\n## c.ks\nAi: Hello."
    )


def test_a_story_over_the_limit_loses_its_furthest_scripts_first():
    scripts = [("a.ks", script(2)), ("b.ks", script(50, 3)), ("c.ks", script(2, 53))]
    whole = story_text(scripts, 10_000)
    last = story_text(scripts[2:], 10_000)
    assert whole.count("## ") == 3 and last.count("## ") == 1
    assert story_text(scripts, tokens(whole)) == whole
    assert story_text(scripts, tokens(whole) - 1) == story_text(scripts[1:], 10_000)
    assert story_text(scripts, tokens(last)) == last  # a.ks would fit, but the story must have no hole
    assert story_text(scripts, tokens(last) - 1) == ""


# --- the answers ---


READ = Reply("", "Read-through: nothing to change.", {"action": "keep"})


def change(kind="meaning", text="She left.", note="wrong person"):
    return {"kind": kind, "text": text, "note": note}


@pytest.mark.parametrize("reply", ["{}", " { }\n", "```json\n{}\n```", "```\n{}\n```"])
def test_an_empty_object_alone_keeps_every_line(reply):
    assert parse_answer(reply, (1, 2)) == {1: READ, 2: READ}


def test_a_change_is_a_rewrite_and_the_rest_was_read():
    reply = json.dumps({"1": change(), "2": change(kind="term"), "3": change(kind=None)})
    rewrite = Reply("She left.", "wrong person", {"action": "rewrite"})
    assert parse_answer(reply, (1, 2, 3, 4)) == {1: rewrite, 2: rewrite, 3: rewrite, 4: READ}


@pytest.mark.parametrize("text, shown", [(" She left.", " Suggested: She left."), ("", ""), (None, "")])
def test_a_wording_change_is_not_used(text, shown):
    reply = json.dumps({"1": change(kind="wording", text=text, note="closer to the Japanese")})
    assert parse_answer(reply, (1,)) == {
        1: Reply("", f"Read-through: style suggestion, not used. closer to the Japanese.{shown}", {"action": "keep"})}


@pytest.mark.parametrize("entry", [change(text=" "), change(text=None), {"kind": "meaning"}, {}, None, "Hm", ["x"]])
def test_an_entry_without_a_text_is_a_flag_with_a_note(entry):
    reply = parse_answer(json.dumps({"1": entry}), (1,))[1]
    assert reply.extra == {"action": "flag"}
    assert reply.note.startswith("Read-through wanted a change but gave no new text.")


def test_a_flag_keeps_the_reason():
    assert "wrong person" in parse_answer(json.dumps({"1": change(text="")}), (1,))[1].note


@pytest.mark.parametrize("note", ["", " ", None, 3])
def test_a_change_without_a_reason_says_so(note):
    replies = parse_answer(json.dumps({"1": change(note=note), "2": change(kind="wording", note=note)}), (1, 2))
    assert (replies[1].text, replies[1].note) == ("She left.", "Read-through gave no reason.")
    assert replies[2].note == "Read-through: style suggestion, not used. Suggested: She left."


def test_ids_of_other_messages_are_ignored_beside_one_of_this_message():
    replies = parse_answer(json.dumps({"9": change(), "1": change()}), (1, 2))
    assert replies == {1: Reply("She left.", "wrong person", {"action": "rewrite"}), 2: READ}


@pytest.mark.parametrize("parse", [parse_answer, parse_closing])
def test_a_reply_about_other_messages_only_is_refused(parse):
    with pytest.raises(InvalidReply, match="^no usable answer$"):
        parse(json.dumps({"9": change()}), (1, 2, 3))


KEEPS = ["keep", "Keep.", " KEEP "]


@pytest.mark.parametrize("word", KEEPS)
def test_the_word_keep_never_becomes_the_english(word):
    assert parse_answer(json.dumps({"1": change(text=word), "2": word}), (1, 2)) == {1: READ, 2: READ}
    keep = Reply("", None, {"action": "keep"})
    assert parse_closing(json.dumps({"1": {"text": word}, "2": word}), (1, 2)) == {1: keep, 2: keep}


def test_a_text_that_only_begins_with_keep_is_a_text():
    reply = json.dumps({"1": change(text="Keep going.")})
    assert parse_answer(reply, (1,))[1].text == parse_closing(reply, (1,))[1].text == "Keep going."


def test_text_around_the_entries_is_fine():
    reply = f"Two lines were wrong.\n```json\n{json.dumps({'1': change()})}\n```\nThe rest is right."
    assert parse_answer(reply, (1,))[1].text == "She left."


@pytest.mark.parametrize(
    "reply",
    [
        "", "Nothing to change.", "I can't help with that. {}", "{}\nI stopped at line 40.", "[]", "} {",
        '{"error": "too long"}', '{"kind": "meaning", "text": "She left."}',
        # cut off: a line after the cut may be wrong too
        '{"1": {"kind": "meaning", "text": "She left.", "note": "x"}, "2": {"kind": "mea',
        '{"1": {"kind": "meaning", "text": "She left.", "note": "x"}',
    ],
)
@pytest.mark.parametrize("parse", [parse_answer, parse_closing])
def test_a_reply_without_a_usable_answer_is_refused(parse, reply):
    with pytest.raises(InvalidReply, match="^no usable answer$"):
        parse(reply, (1, 2, 3))


def test_a_closing_answer_is_a_text_or_keep():
    reply = json.dumps({"1": {"text": "She left."}, "2": "keep", "3": {"text": "Keep"}, "9": "keep"})
    keep = Reply("", None, {"action": "keep"})
    assert parse_closing(f"Done.\n{reply}", (1, 2, 3)) == {
        1: Reply("She left.", None, {"action": "rewrite"}), 2: keep, 3: keep
    }


def test_a_closing_answer_leaves_out_lines_it_did_not_settle():
    reply = json.dumps({"1": "keep", "2": {"text": " "}, "3": None, "4": "She left.", "5": {"text": 3}})
    assert set(parse_closing(reply, (1, 2, 3, 4, 5, 6))) == {1}


@pytest.mark.parametrize("reply", ["{}", '{"1": {"text": ""}}', '{"9": "keep"}'])
def test_a_closing_answer_that_settles_nothing_is_refused(reply):
    with pytest.raises(InvalidReply, match="^no usable answer$"):
        parse_closing(reply, (1,))


# --- the same text twice ---


def test_the_same_text_for_a_line_with_other_japanese_clashes_with_the_first():
    seen = SameText()
    assert seen.clash(1, "Sure.", "正臣と話す") is None
    assert seen.clash(2, "Sure.", "彼と話す") is None  # alike enough for the same English
    assert seen.clash(3, "Sure.", "かきくけこ") == 1
    assert seen.clash(4, "No.", "かきくけこ") is None


@pytest.mark.parametrize("saved, reply", [
    ('"Sure."', "Sure."), ('"Sure."', '"Sure.'), ('[[T0]]"Sure."[[T1]]', "[[T0]]Sure.[[T1]]"),
    ("\"He said 'no' to me.\"", 'He said "no" to me.'),
])
def test_the_quotes_that_saving_a_speech_adds_do_not_hide_a_clash(saved, reply):
    seen = SameText()
    assert seen.clash(1, saved, "「正臣と話す」") is None
    assert seen.clash(2, reply, "「かきくけこ」") == 1


def test_a_heart_that_saving_puts_back_does_not_hide_a_clash():
    seen = SameText()
    assert seen.clash(1, '"Sure.❤"', "「正臣と話す❤」") is None
    assert seen.clash(2, "Sure.", "「かきくけこ」") == 1


def test_an_apostrophe_tells_two_texts_apart():
    seen = SameText()
    assert seen.clash(1, "Well.", "正臣と話す") is None
    assert seen.clash(2, "We'll.", "かきくけこ") is None


def test_a_line_asked_twice_does_not_clash_with_itself():
    seen = SameText()
    assert seen.clash(1, "Sure.", "正臣と話す") is None
    assert seen.clash(1, "Sure.", "かきくけこ") is None
