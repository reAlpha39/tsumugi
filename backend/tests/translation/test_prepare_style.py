import pytest

from app.db.models import Project
from app.importer import ORPHANED
from app.translation.candidates import Sample
from app.translation.names import NOTES_CUT
from app.translation.prepare_style import (
    BASE_CONTEXT_MARK,
    BASE_STYLE_GUIDE,
    STYLE_GUIDE_CUT,
    STYLE_PREFIX,
    STYLE_SAMPLES,
    StyleReply,
    parse_style_reply,
    style_ask,
    style_guide_request,
    style_samples,
)
from app.translation.runners import Reply
from tests.fixtures import SAMPLE_CONFIG
from tests.prepare_helpers import add_speaker_lines


def test_request_carries_the_guide_the_languages_and_both_kinds_of_samples():
    project = Project(
        id="p",
        title="t",
        game_path="g",
        style_guide="Keep honorifics.",
        source_lang="ja",
        target_lang="en",
    )
    samples = {
        "dialogue": [Sample(1, "はい", "Yes")],
        "narration": [Sample(2, "夜だった", None)],
    }
    req = style_guide_request(project, samples, BASE_STYLE_GUIDE)
    assert req.system.startswith(STYLE_PREFIX) and req.line_ids == (1,)
    for part in (
        "Japanese",
        "English",
        "Current style guide:\nKeep honorifics.",
        "Dialogue samples:\n- はい | Yes",
        "Narration samples:\n- 夜だった",
    ):
        assert part in req.user
    assert "夜だった |" not in req.user


def test_an_empty_guide_starts_from_the_base_guide_and_a_missing_kind_has_no_heading():
    req = style_guide_request(
        Project(id="p", title="t", game_path="g", style_guide=""),
        {"dialogue": [Sample(1, "はい", None)], "narration": []},
        "Context: <x>\nOwner base.",
    )
    assert "The style guide is empty. Base style guide:\nContext: <x>\nOwner base." in req.user
    assert BASE_STYLE_GUIDE not in req.user
    assert "Current style guide:" not in req.user
    assert "Narration samples:" not in req.user
    assert "base guide" in req.system


def test_a_guide_the_owner_wrote_is_sent_without_the_base():
    req = style_guide_request(
        Project(id="p", title="t", game_path="g", style_guide="Keep honorifics."),
        {"dialogue": [], "narration": []},
        BASE_STYLE_GUIDE,
    )
    assert "Base style guide:" not in req.user


def test_the_base_guide_has_its_context_placeholder_and_leaves_room_under_the_cut():
    assert BASE_CONTEXT_MARK in BASE_STYLE_GUIDE
    assert len(BASE_STYLE_GUIDE) < STYLE_GUIDE_CUT - 1500


def test_a_reply_that_leaves_the_context_placeholder_is_unusable():
    reply = Reply(BASE_STYLE_GUIDE, "Kept the base.", {})
    assert parse_style_reply(reply, current="", rejected_text=None) is None
    filled = BASE_STYLE_GUIDE.replace(BASE_STYLE_GUIDE.split("> ", 1)[0] + ">", "Context: A school comedy.")
    parsed = parse_style_reply(Reply(filled, "Filled the context.", {}), current="", rejected_text=None)
    assert parsed is not None and parsed.text == filled.strip()


def test_the_largest_request_fits_the_agy_limit():
    project = Project(id="p", title="t", game_path="g", style_guide="あ" * STYLE_GUIDE_CUT)
    samples = {
        k: [Sample(1, "あ" * 70, "x" * 70)] * STYLE_SAMPLES
        for k in ("dialogue", "narration")
    }
    assert style_guide_request(project, samples, BASE_STYLE_GUIDE).prompt_chars < 30_000


def test_the_ask_splits_lines_by_type_and_skips_orphaned_and_choice_lines(db):
    lines = add_speaker_lines(db, "少女", 3) + add_speaker_lines(db, None, 2)
    lines[0].status = ORPHANED
    lines[1].line_type = "choice"
    ask = style_ask(lines, "old")
    assert (ask.dialogue.count, ask.narration.count, ask.rejected_text) == (1, 2, "old")
    assert style_ask([]) is None


def test_the_ask_returns_ask_when_only_one_kind_exists(db):
    dialogue_only = add_speaker_lines(db, "少女", 2)
    ask_diag = style_ask(dialogue_only)
    assert ask_diag is not None
    assert ask_diag.dialogue.count == 2
    assert ask_diag.narration.count == 0

    narration_only = add_speaker_lines(db, None, 2)
    ask_narr = style_ask(narration_only)
    assert ask_narr is not None
    assert ask_narr.dialogue.count == 0
    assert ask_narr.narration.count == 2


def test_samples_take_ten_of_each_kind_and_three_when_blocked(db):
    lines = add_speaker_lines(db, "少女", 12) + add_speaker_lines(db, None, 12)
    ask = style_ask(lines)
    by_id = {l.id: l for l in lines}
    assert [len(v) for v in style_samples(ask, by_id, SAMPLE_CONFIG).values()] == [10, 10]
    assert [len(v) for v in style_samples(ask, by_id, SAMPLE_CONFIG, blocked=True).values()] == [3, 3]


def test_parse_a_proposed_guide_keeps_its_line_breaks():
    r = parse_style_reply(
        Reply("Rule one.\nRule two.\n", "Added tense.", {}),
        current="Rule one.",
        rejected_text=None,
    )
    assert r == StyleReply("Rule one.\nRule two.", "Added tense.")


def test_nothing_to_add_is_a_reply_without_text():
    for text in ("-", "Same guide.\n"):
        assert (
            parse_style_reply(
                Reply(text, "covered", {}), current="Same guide.", rejected_text=None
            ).text
            is None
        )
    assert (
        parse_style_reply(
            Reply("Guide A", "x", {}), current="Other", rejected_text="Guide A"
        ).text
        is None
    )


def test_a_missing_reply_and_a_guide_over_the_cut_are_unusable():
    assert parse_style_reply(None, current="", rejected_text=None) is None
    assert (
        parse_style_reply(
            Reply("x" * (STYLE_GUIDE_CUT + 1), "n", {}),
            current="",
            rejected_text=None,
        )
        is None
    )


def test_note_is_flattened_and_cut_and_empty_reply_is_unusable():
    r = parse_style_reply(
        Reply("New guide", "Line 1\n  line 2  " + "x" * 400, {}),
        current="Old",
        rejected_text=None,
    )
    assert r is not None
    assert r.text == "New guide"
    assert "\n" not in r.note
    assert len(r.note) <= NOTES_CUT

    assert parse_style_reply(Reply("   ", "note", {}), current="Old", rejected_text=None) is None


@pytest.mark.parametrize("text", ["N/A", "n/a", "None", "TBD", "–", "...", " null\n"])
def test_a_placeholder_guide_is_unusable_and_only_a_dash_means_nothing_to_add(text):
    assert parse_style_reply(Reply(text, "x", {}), current="Old", rejected_text=None) is None
    assert parse_style_reply(Reply("-", "x", {}), current="Old", rejected_text=None).text is None
