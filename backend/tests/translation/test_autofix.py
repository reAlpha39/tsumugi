import json
from dataclasses import replace

import pytest

from app.db.models import AiResponse, GlossaryEntry, Line, Project, PromptTemplate, Revision, ScriptFile
from app.engines.kirikiri.ks_parser import ParseError, ParserConfig
from app.engines.kirikiri.tags import mask, unmask
from app.qc.rules import (
    BOX_OVERFLOW,
    GLOSSARY_CONSISTENCY,
    JP_PUNCTUATION,
    MISSING_SYMBOL,
    TAG_PRESERVATION,
    apply_qc,
    qc_env,
)
from app.translation.autofix import (
    BEFORE_LINES,
    FixOutcome,
    apply_fix,
    build_autofix_request,
    fix_note,
    is_progress,
    issue_ids,
    overflow_feedback,
    select_autofix_lines,
)
from app.translation.earlier import RESTORE_BLOCK_INTRO, restore_block
from app.translation.prompt import TemplateText
from app.translation.runners import Reply
from app.wrap import visible_len
from tests.fixtures import SAMPLE_CONFIG
from tests.translation.test_rejected_autofix import restored_line


# --- Selection tests ---


def test_select_takes_only_drafted_lines_with_open_issues(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        # line 0: approved (from fixture)
        # line 1: untranslated
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "untranslated", None
        # line 2: accepted
        l2 = db.get(Line, lines[2].id)
        l2.status, l2.translation = "accepted", "Accepted line"
        apply_qc(l2, config)
        # line 3: reviewed
        l3 = db.get(Line, lines[3].id)
        l3.status, l3.translation = "reviewed", "Reviewed line"
        apply_qc(l3, config)
        # line 4: approved
        l4 = db.get(Line, lines[4].id)
        l4.status, l4.translation = "approved", "Approved line"
        apply_qc(l4, config)
        # line 5: clean-drafted
        l5 = db.get(Line, lines[5].id)
        l5.status, l5.translation = "drafted", "Clean drafted line"
        apply_qc(l5, config)
        assert l5.qc_status == "clean"
        # line 6: issue-drafted
        l6 = db.get(Line, lines[6].id)
        l6.status, l6.translation = "drafted", "Line with punctuation …"
        apply_qc(l6, config)
        assert l6.qc_status != "clean"

        db.commit()

        selected, skipped = select_autofix_lines(db, {})
        assert [line.id for line in selected] == [lines[6].id]
        assert skipped == 0


def test_select_skips_a_dismissed_rule(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        line = db.get(Line, lines[6].id)
        line.status, line.translation = "drafted", "Line with punctuation …"
        apply_qc(line, config)
        assert line.qc_status != "clean"

        # Dismiss the rule
        line.qc_ignored = [JP_PUNCTUATION]
        apply_qc(line, config)
        assert line.qc_status == "clean"
        db.commit()

        selected, skipped = select_autofix_lines(db, {})
        assert line.id not in [l.id for l in selected]
        assert skipped == 0


def test_select_respects_the_file_scope(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        # Create a second script file and line
        script2 = ScriptFile(relative_path="other.ks", source_sha256="s2")
        db.add(script2)
        db.flush()

        line_other = Line(
            file_id=script2.id,
            ordinal=0,
            line_type="narration",
            source_raw="他の行",
            source_hash="oh1",
            status="drafted",
            translation="Other line …",
        )
        db.add(line_other)
        apply_qc(line_other, config)

        line_first = db.get(Line, lines[6].id)
        line_first.status, line_first.translation = "drafted", "First file …"
        apply_qc(line_first, config)
        db.commit()

        selected_scope, _ = select_autofix_lines(db, {"file_ids": [lines[6].file_id]})
        selected_ids = [l.id for l in selected_scope]
        assert lines[6].id in selected_ids
        assert line_other.id not in selected_ids

        selected_all, _ = select_autofix_lines(db, {})
        all_ids = [l.id for l in selected_all]
        assert lines[6].id in all_ids
        assert line_other.id in all_ids


def test_select_skips_and_counts_an_unparseable_source(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[6].id)
        line.status, line.translation = "drafted", "Some text"
        line.qc_status = "error"
        # Make source_raw fail parsing
        line.source_raw = "[bad_tag"
        db.commit()

        selected, skipped = select_autofix_lines(db, {})
        assert line.id not in [l.id for l in selected]
        assert skipped == 1


# --- Guard tests ---


def test_is_progress_for_a_strict_subset_and_for_none_left():
    old = [
        {"rule": BOX_OVERFLOW, "key": "", "message": "Wraps to 4 lines, the box holds 3"},
        {"rule": GLOSSARY_CONSISTENCY, "key": "秤事", "message": "Glossary: 秤事 should be Hyouji"},
    ]
    partial = [{"rule": BOX_OVERFLOW, "key": "", "message": "Wraps to 4 lines, the box holds 3"}]
    none_left: list[dict] = []

    assert is_progress(old, partial) is True
    assert is_progress(old, none_left) is True


def test_is_progress_is_false_when_equal_or_when_an_issue_is_added():
    old = [
        {"rule": BOX_OVERFLOW, "key": "", "message": "Wraps to 4 lines, the box holds 3"},
    ]
    same = [
        {"rule": BOX_OVERFLOW, "key": "", "message": "Wraps to 4 lines, the box holds 3"},
    ]
    added = [
        {"rule": BOX_OVERFLOW, "key": "", "message": "Wraps to 4 lines, the box holds 3"},
        {"rule": JP_PUNCTUATION, "key": "", "message": "Non-ASCII punctuation: …"},
    ]
    different = [
        {"rule": JP_PUNCTUATION, "key": "", "message": "Non-ASCII punctuation: …"},
    ]

    assert is_progress(old, same) is False
    assert is_progress(old, added) is False
    assert is_progress(old, different) is False
    assert is_progress([], []) is False


def test_clearing_one_of_two_tag_problems_is_progress():
    old = [
        {"rule": TAG_PRESERVATION, "key": "", "message": "Missing tag [ruby]"},
        {"rule": TAG_PRESERVATION, "key": "", "message": "Extra tag [font]"},
    ]
    new = [
        {"rule": TAG_PRESERVATION, "key": "", "message": "Missing tag [ruby]"},
    ]
    assert is_progress(old, new) is True


def test_a_shrinking_overflow_is_not_progress():
    old = [{"rule": BOX_OVERFLOW, "key": "", "message": "Wraps to 5 lines, the box holds 3"}]
    new = [{"rule": BOX_OVERFLOW, "key": "", "message": "Wraps to 4 lines, the box holds 3"}]
    assert is_progress(old, new) is False


# --- Request tests ---


def test_request_carries_issues_masked_draft_two_before_lines_box_and_glossary(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.chars_per_line, project.lines_per_box = 46, 3

        # Add glossary entry matching target line source ("戦う")
        db.add(GlossaryEntry(source_term="戦う", target_term="Fight"))

        # Setup line 0, 1 as before lines in the same file
        l0 = db.get(Line, lines[0].id)
        l0.status, l0.translation = "drafted", "Before one"
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Before two"

        # Setup line 2 as the autofix line
        target = db.get(Line, lines[2].id)
        target.status = "drafted"
        # Translation that wraps to 4 lines at 46 chars (each row ~40-45 chars with spaces)
        # Includes "Fight" so GLOSSARY_CONSISTENCY is satisfied and only BOX_OVERFLOW is flagged
        target.translation = "This is the first row of dialogue to Fight in.\nThis is the second row of dialogue to fit in.\nThis is the third row of dialogue to fit in.\nThis is the fourth row of dialogue to fit."
        apply_qc(target, config, env=qc_env(db))
        assert target.qc_status != "clean"
        assert [i["message"] for i in target.qc_issues] == ["Wraps to 4 lines, the box holds 3"]
        db.commit()

        # Re-fetch lines
        req = build_autofix_request(db, project, [target], config)

        assert "46 characters per row, 3 rows" in req.user
        assert "戦う → Fight" in req.user

        # Extract lines array from user prompt
        # The prompt has: "Lines:\n{{lines}}\n\nReply with..."
        lines_marker = "Lines:\n"
        after_lines = req.user.split(lines_marker)[1]
        lines_json_str = after_lines.split("\n\nReply with")[0].strip()
        data = json.loads(lines_json_str)

        assert len(data) == 1
        item = data[0]
        assert item["id"] == str(target.id)
        assert item["issues"] == ["Wraps to 4 lines, the box holds 3"]
        assert len(item["before"]) == 2
        assert item["before"][0]["translation"] == "Before one"
        assert item["before"][1]["translation"] == "Before two"
        assert "speaker" in item["before"][0]
        assert "text" in item["before"][0]


# --- Save / apply_fix tests ---


def test_a_clearing_reply_saves_revision_and_response_and_keeps_qc_ignored(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        line = db.get(Line, lines[6].id)
        line.status, line.translation = "drafted", '"Line with punctuation …"'
        line.qc_ignored = ["SOME_RULE"]
        apply_qc(line, config, env=qc_env(db))
        assert line.qc_status != "clean"
        db.commit()

        outcome = apply_fix(
            db,
            line,
            Reply(text='"Line with punctuation..."', note="Changed ellipsis to dots"),
            author="fake_runner",
            job_id=None,
            config=config,
        )
        db.commit()

        assert outcome.action == "fixed"
        assert outcome.note == "Changed ellipsis to dots"
        assert outcome.cleared == ["Punctuation"]
        assert outcome.remaining == []
        assert outcome.before == '"Line with punctuation …"'
        assert outcome.after == '"Line with punctuation..."'

        assert line.translation == '"Line with punctuation..."'
        assert line.status == "drafted"
        assert line.qc_ignored == ["SOME_RULE"]
        assert line.qc_status == "clean"
        assert line.qc_issues == []

        rev = db.query(Revision).filter_by(line_id=line.id, stage="autofix").one()
        assert rev.text == '"Line with punctuation..."'
        assert rev.author == "fake_runner"
        assert rev.job_id is None

        resp = db.query(AiResponse).filter_by(line_id=line.id, stage="autofix").one()
        assert resp.action == "fixed"
        assert resp.note == "Changed ellipsis to dots"
        assert resp.revision_id == rev.id


def test_a_partial_fix_is_saved_and_the_line_stays_flagged(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.chars_per_line, project.lines_per_box = 10, 2
        line = db.get(Line, lines[6].id)
        line.status = "drafted"
        # Two issues: punctuation (…), box overflow (> 2 rows)
        line.translation = "First row… Second row… Third row…"
        apply_qc(line, config, env=qc_env(db))
        assert len(line.qc_issues) == 2
        db.commit()

        # Fix punctuation, keep box overflow
        outcome = apply_fix(
            db,
            line,
            Reply(text="First row. Second row. Third row.", note="Fixed dots"),
            author="fake_runner",
            job_id=None,
            config=config,
        )
        db.commit()

        assert outcome.action == "fixed"
        assert outcome.cleared == ["Punctuation"]
        assert outcome.remaining == ["Too long for box"]
        assert line.status == "drafted"
        assert line.qc_status == "warning"
        assert len(line.qc_issues) == 1


LONG = "First row of text second row of text third row of text"
FITTING = "First row of text"


def _fix_overflow(ctx, lines, reply):
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.chars_per_line, project.lines_per_box = 10, 2
        line = db.get(Line, lines[6].id)
        line.status, line.translation = "drafted", LONG
        apply_qc(line, SAMPLE_CONFIG, env=qc_env(db))
        assert [i["rule"] for i in line.qc_issues] == [BOX_OVERFLOW]
        db.commit()
        outcome = apply_fix(db, line, reply, author="fake_runner", job_id=None, config=SAMPLE_CONFIG)
        db.commit()
        saved = db.query(AiResponse).filter_by(line_id=line.id, action="fixed").one()
        return outcome, saved.note


def test_fix_note_names_what_was_cleared_and_the_lengths():
    assert fix_note("a" * 144, "a" * 125, ["Too long for box"]) == "Cleared Too long for box: 144 to 125 characters."
    assert fix_note("x", "y", []) == "Fewer QC issues: 1 to 1 characters."


@pytest.mark.parametrize("note", [None, "", "   "])
def test_an_empty_fix_note_is_replaced_by_the_built_note(ctx_with_lines, note):
    ctx, lines = ctx_with_lines
    outcome, saved = _fix_overflow(ctx, lines, Reply(text=FITTING, note=note))
    assert outcome.action == "fixed"
    expected = fix_note(LONG, outcome.after, ["Too long for box"])
    assert expected == f"Cleared Too long for box: {visible_len(LONG)} to {visible_len(outcome.after)} characters."
    assert saved == outcome.note == expected


def test_a_model_note_is_kept_unchanged(ctx_with_lines):
    ctx, lines = ctx_with_lines
    outcome, saved = _fix_overflow(ctx, lines, Reply(text=FITTING, note="Trimmed the aside."))
    assert saved == outcome.note == "Trimmed the aside."


def test_the_built_note_keeps_the_answered_sentence(ctx_with_lines):
    ctx, lines = ctx_with_lines
    answered = "(Answered by fb: primary failed.)"
    outcome, saved = _fix_overflow(ctx, lines, Reply(text=FITTING, note=None, answered_with=answered))
    assert saved == outcome.note == fix_note(LONG, outcome.after, ["Too long for box"]) + " " + answered


def test_a_reply_that_drops_a_placeholder_is_kept(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.chars_per_line, project.lines_per_box = 10, 2
        # Line 0 has a voice tag, masked as [[T0]]
        line = db.get(Line, lines[0].id)
        line.status = "drafted"
        masked = mask(line.source_raw, config)
        line.translation = unmask("[[T0]] Row one row two row three", masked)
        apply_qc(line, config, env=qc_env(db))
        assert line.qc_status != "clean"
        assert [i["rule"] for i in line.qc_issues] == [BOX_OVERFLOW]
        orig_translation = line.translation
        db.commit()

        # Reply clears box overflow but drops [[T0]] placeholder
        outcome = apply_fix(
            db,
            line,
            Reply(text="Short row", note="Shortened"),
            author="fake_runner",
            job_id=None,
            config=config,
        )
        db.commit()

        assert outcome.action == "kept"
        assert outcome.before == orig_translation
        assert outcome.after == orig_translation
        assert "Still open: Too long for box" in outcome.note
        assert "The rewrite also added:" in outcome.note
        assert line.translation == orig_translation

        # No revision created
        assert db.query(Revision).filter_by(line_id=line.id, stage="autofix").first() is None

        # AiResponse has action flagged
        resp = db.query(AiResponse).filter_by(line_id=line.id, stage="autofix").one()
        assert resp.action == "flagged"
        assert resp.revision_id is None


def test_an_empty_or_identical_reply_is_kept_and_writes_no_revision(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        line = db.get(Line, lines[6].id)
        line.status, line.translation = "drafted", "Line with punctuation …"
        apply_qc(line, config, env=qc_env(db))
        db.commit()

        # Identical reply
        outcome1 = apply_fix(
            db,
            line,
            Reply(text="Line with punctuation …", note="No change"),
            author="fake_runner",
            job_id=None,
            config=config,
        )
        assert outcome1.action == "kept"
        assert db.query(Revision).filter_by(line_id=line.id, stage="autofix").first() is None

        # Empty reply
        outcome2 = apply_fix(
            db,
            line,
            Reply(text="", note="Empty"),
            author="fake_runner",
            job_id=None,
            config=config,
        )
        assert outcome2.action == "kept"
        assert db.query(Revision).filter_by(line_id=line.id, stage="autofix").first() is None


def test_a_kept_attempt_adds_no_flag(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        line = db.get(Line, lines[6].id)
        line.status, line.translation = "drafted", "Line with punctuation …"
        line.flags = []
        apply_qc(line, config, env=qc_env(db))
        db.commit()

        outcome = apply_fix(
            db,
            line,
            Reply(text="Line with punctuation …", note="Same"),
            author="fake_runner",
            job_id=1,
            config=config,
        )
        assert outcome.action == "kept"
        assert line.flags == []


def test_a_fix_on_an_approved_line_sets_it_drafted_and_a_kept_one_does_not(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        line = db.get(Line, lines[6].id)
        line.status, line.translation = "approved", "Approved line with punctuation …"
        apply_qc(line, config, env=qc_env(db))
        # Keep status as approved despite QC issue (e.g. approved before QC was re-checked)
        line.status = "approved"
        db.commit()

        # Kept attempt
        outcome_kept = apply_fix(
            db,
            line,
            Reply(text="Approved line with punctuation …", note="Same"),
            author="fake_runner",
            job_id=None,
            config=config,
        )
        assert outcome_kept.action == "kept"
        assert line.status == "approved"

        # Fixed attempt
        outcome_fixed = apply_fix(
            db,
            line,
            Reply(text="Approved line with punctuation...", note="Fixed dots"),
            author="fake_runner",
            job_id=None,
            config=config,
        )
        assert outcome_fixed.action == "fixed"
        assert line.status == "drafted"


def test_a_database_with_two_active_autofix_templates_still_builds_a_request(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        first = db.query(PromptTemplate).filter_by(stage="autofix", is_active=True).one()
        db.add(
            PromptTemplate(
                stage="autofix",
                name="Duplicate",
                system_prompt="duplicate system",
                user_prompt_template=first.user_prompt_template,
                is_active=True,
            )
        )
        target = db.get(Line, lines[6].id)
        target.status, target.translation = "drafted", "Line with punctuation …"
        apply_qc(target, SAMPLE_CONFIG, env=qc_env(db))
        db.commit()

        req = build_autofix_request(db, db.query(Project).one(), [target], SAMPLE_CONFIG)

        assert req.system != "duplicate system"  # the oldest row wins
        assert req.line_ids == (target.id,)


def test_clearing_one_of_two_identical_tag_problems_is_progress_but_not_clearing_none():
    one = {"rule": TAG_PRESERVATION, "key": "", "message": "Missing tag [l]"}
    assert is_progress([one, one], [one]) is True
    assert is_progress([one, one], []) is True
    assert is_progress([one], [one]) is False
    assert is_progress([one], [one, one]) is False
    assert issue_ids([one, one])[("TAG_PRESERVATION", "", "Missing tag [l]")] == 2


def test_a_fix_that_clears_one_of_two_identical_tag_problems_is_saved_and_names_it(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        line = db.get(Line, lines[6].id)
        line.source_raw = "テスト[l]もう一度[l]終わり[p]"
        line.status, line.translation = "drafted", "Test again end."
        apply_qc(line, config, env=qc_env(db))
        assert [i["message"] for i in line.qc_issues] == ["Missing tag [l]", "Missing tag [l]", "Missing tag [p]"]
        db.commit()

        outcome = apply_fix(
            db,
            line,
            Reply(text="Test[[T0]] again end[[T2]]", note=None),
            author="fake_runner",
            job_id=None,
            config=config,
        )
        db.commit()

        assert outcome.action == "fixed"
        assert outcome.cleared == ["Missing l tag", "Missing p tag"]
        assert outcome.remaining == ["Missing l tag"]
        assert [i["message"] for i in line.qc_issues] == ["Missing tag [l]"]


def test_an_identical_reply_is_kept_even_when_the_stored_issues_are_stale(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        line = db.get(Line, lines[6].id)
        line.status, line.translation = "drafted", '"Clean short text"'
        apply_qc(line, config, env=qc_env(db))
        assert line.qc_issues == []
        # a glossary entry deleted since the last check leaves an issue QC would no longer find
        line.qc_status = "warning"
        line.qc_issues = [{"rule": GLOSSARY_CONSISTENCY, "key": "戦う", "message": "Glossary: 戦う should be Fight"}]
        db.commit()

        outcome = apply_fix(
            db,
            line,
            Reply(text='"Clean short text"', note="Same"),
            author="fake_runner",
            job_id=None,
            config=config,
        )
        db.commit()

        assert outcome.action == "kept"
        assert line.translation == '"Clean short text"'
        assert db.query(Revision).filter_by(line_id=line.id, stage="autofix").count() == 0
        resp = db.query(AiResponse).filter_by(line_id=line.id, stage="autofix").one()
        assert resp.action == "flagged"


# --- Restore block ---


def _restore_chunk(db, lines):
    restored = restored_line(db, lines[1].id)
    plain = db.get(Line, lines[2].id)
    plain.status, plain.translation = "drafted", "A plain line."
    db.flush()
    return restored, plain


def test_autofix_request_carries_the_restore_block_only_for_restored_lines(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        restored, plain = _restore_chunk(db, lines)
        chunk = [restored, plain]
        request = build_autofix_request(db, db.query(Project).one(), chunk, SAMPLE_CONFIG)
        block = restore_block(db, chunk, SAMPLE_CONFIG)
        assert block and request.user.endswith(block)
        entries = json.loads(block[len(RESTORE_BLOCK_INTRO):])
        assert {e["id"] for e in entries} == {str(restored.id)}


def test_autofix_request_without_restores_is_unchanged(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        plain = db.get(Line, lines[2].id)
        plain.status, plain.translation = "drafted", "A plain line."
        request = build_autofix_request(db, db.query(Project).one(), [plain], SAMPLE_CONFIG)
        assert RESTORE_BLOCK_INTRO not in request.user


def test_autofix_retry_feedback_follows_the_restore_block(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        restored, plain = _restore_chunk(db, lines)
        request = build_autofix_request(
            db, db.query(Project).one(), [restored, plain], SAMPLE_CONFIG,
            feedback={restored.id: {"rejected": "x"}},
        )
        retry = "One retry after a rejected shortening attempt"
        assert request.user.index(RESTORE_BLOCK_INTRO) < request.user.index(retry)


def test_an_edited_autofix_template_still_gets_the_block(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        restored, _ = _restore_chunk(db, lines)
        request = build_autofix_request(
            db, db.query(Project).one(), [restored], SAMPLE_CONFIG,
            template=TemplateText(system="S", user="U {{lines}}"),
        )
        assert RESTORE_BLOCK_INTRO in request.user


def test_acceptance_judges_a_sized_line_against_its_own_box(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = replace(SAMPLE_CONFIG, bgi_default_font_size=36)
    sixteen = " ".join(["aaaa"] * 16)  # fits 48 x 3, wraps to 3 rows at 38 x 2
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.chars_per_line, project.lines_per_box = 48, 3
        line = db.get(Line, lines[6].id)
        line.status, line.translation, line.font_size = "drafted", LONG * 4, 45
        apply_qc(line, config, env=qc_env(db))
        assert [i["rule"] for i in line.qc_issues] == [BOX_OVERFLOW]
        db.commit()
        outcome = apply_fix(db, line, Reply(text=sixteen, note=""), author="fake_runner", job_id=None, config=config)
        assert outcome.action == "kept"
        assert line.translation == LONG * 4


def _kept_once(db, line_id):
    line = db.get(Line, line_id)
    line.status, line.translation = "drafted", "Line with punctuation …"
    apply_qc(line, SAMPLE_CONFIG, env=qc_env(db))
    db.commit()
    outcome = apply_fix(
        db, line, Reply(text="Line with punctuation …", note="Same"), author="fake_runner", job_id=None, config=SAMPLE_CONFIG
    )
    assert outcome.action == "kept"
    db.commit()
    return line


def test_select_skips_a_line_autofix_kept_with_the_same_text_and_issues(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = _kept_once(db, lines[6].id)
        assert line.qc_status != "clean"

        selected, skipped = select_autofix_lines(db, {})
        assert line.id not in [l.id for l in selected]
        assert skipped == 0
        retried, _ = select_autofix_lines(db, {}, retry_tried=True)
        assert line.id in [l.id for l in retried]


def test_select_takes_a_kept_line_again_once_its_text_changes(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = _kept_once(db, lines[6].id)
        line.translation = "Line with other punctuation …"
        apply_qc(line, SAMPLE_CONFIG, env=qc_env(db))
        assert line.qc_status != "clean"
        db.commit()

        assert line.id in [l.id for l in select_autofix_lines(db, {})[0]]


def test_select_takes_a_kept_line_again_once_its_issues_change(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = _kept_once(db, lines[6].id)
        line.qc_issues = [*line.qc_issues, {"rule": BOX_OVERFLOW, "key": "", "message": "Too long", "severity": "warning"}]
        db.commit()

        assert line.id in [l.id for l in select_autofix_lines(db, {})[0]]


def test_autofix_accepts_a_held_you_line(ctx_with_lines):
    from tests.fixtures import held_you_scene

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        held_you_scene(db, line, db.get(Line, lines[0].id))
        line.status, line.translation = "drafted", '"In his room."'
        apply_qc(line, SAMPLE_CONFIG)
        assert line.qc_status != "clean"
        db.commit()

        outcome = apply_fix(db, line, Reply(text='"In your room."', note=""), author="fixer", job_id=None, config=SAMPLE_CONFIG)

        assert outcome.action == "fixed"
        assert line.translation == '"In your room."' and line.qc_status == "clean"


def test_autofix_puts_lost_hearts_back(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.source_raw, line.status, line.translation = "「あぁ……❤　んっ❤」", "accepted", '"Aah... Mm."'
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()
        assert line.status == "drafted"  # sent back, so Auto-fix takes it
        assert line.id in {taken.id for taken in select_autofix_lines(db, {})[0]}

        def fix(text):
            return apply_fix(db, line, Reply(text=text, note=None), author="x", job_id=None, config=SAMPLE_CONFIG)

        assert fix('"Aah...❤ Mm."').action == "kept"  # one of two is still a lost heart
        fixed = fix('"Aah...❤ Mm❤"')
        assert (fixed.action, fixed.cleared, line.qc_status) == ("fixed", ["Missing symbol"], "clean")


def _issue(rule, severity="warning"):
    return {"rule": rule, "key": "", "message": rule, "severity": severity}


def test_a_lost_heart_does_not_hold_back_a_fix_that_clears_the_last_error():
    """An error keeps the whole line Japanese in the game; a lost heart does not."""
    error, heart = _issue(BOX_OVERFLOW, "error"), _issue(MISSING_SYMBOL)
    assert is_progress([error], [heart])
    assert not is_progress([_issue(BOX_OVERFLOW)], [heart])  # one warning for another
    assert not is_progress([error], [error, heart])
    assert not is_progress([error, _issue(TAG_PRESERVATION, "error")], [error, heart])  # still not in the game
    assert not is_progress([error], [heart, _issue(JP_PUNCTUATION)])  # only a heart is let through


def test_a_shorter_line_without_its_heart_is_saved_where_overflow_stops_the_game(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.engine, project.chars_per_line, project.lines_per_box = "nscripter2", 20, 1
        line = db.get(Line, lines[1].id)
        line.source_raw, line.status, line.translation = "あぁ……すごい♥", "drafted", "Aah... that is so amazing♥"
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()
        assert (line.qc_status, [i["rule"] for i in line.qc_issues]) == ("error", [BOX_OVERFLOW])

        # 19 of 20 cells: the heart, two cells wide here, would overflow again, so it is not put back.
        fixed = apply_fix(db, line, Reply(text="Aah... amazing now!", note=None), author="x", job_id=None, config=SAMPLE_CONFIG)

        assert line.translation == "Aah... amazing now!"
        assert (fixed.action, fixed.cleared, fixed.remaining) == ("fixed", ["Too long for box"], ["Missing symbol"])
        assert line.qc_status == "warning"  # the heart is still reported


def test_a_shortening_that_also_drops_a_heart_keeps_its_second_try(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.chars_per_line, project.lines_per_box = 10, 2
        line = db.get(Line, lines[1].id)
        line.source_raw, line.status, line.translation = "あっ♥　すごい", "drafted", LONG + "♥"
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()

        feedback = overflow_feedback(db, line, Reply(text="First row of text second row of", note=None), SAMPLE_CONFIG)

        assert [m.split(":")[0] for m in feedback["failed_qc"]] == ["Missing ♥", "Wraps to 4 lines, the box holds 2"]
        # It fits and only the heart is gone: no overflow remains, so the shortening prompt has nothing to ask.
        assert overflow_feedback(db, line, Reply(text=FITTING, note=None), SAMPLE_CONFIG) is None
