from datetime import UTC, datetime
import re
import pytest

from app.db.models import AiResponse, Job, Line, Project, Revision
from app.importer import ORPHANED
from app.qc.rules import BOX_OVERFLOW, JP_PUNCTUATION, apply_qc
from app.translation.pipeline import save_translation
from app.translation.review import ReviewOutcome, apply_review
from app.translation.runners import Reply
from tests.fixtures import SAMPLE_CONFIG


def test_review_apply_keep_writes_ai_response_and_no_revision(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="review")
        db.add(job)
        db.flush()

        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Line 1 translation"
        db.commit()

        outcome = apply_review(
            db,
            line,
            Reply(text="", note="Looks good to me", extra={"action": "keep"}),
            selected="Line 1 translation",
            author="reviewer",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=False,
        )

        assert outcome == ReviewOutcome(
            action="kept",
            note="Looks good to me",
            before="Line 1 translation",
            after="Line 1 translation",
        )
        assert line.status == "drafted"
        assert line.translation == "Line 1 translation"

        # No revision created
        revisions = db.query(Revision).filter_by(line_id=line.id).all()
        assert len(revisions) == 0

        # AiResponse created
        responses = db.query(AiResponse).filter_by(line_id=line.id, stage="review").all()
        assert len(responses) == 1
        resp = responses[0]
        assert resp.action == "kept"
        assert resp.author == "reviewer"
        assert resp.job_id == job.id
        assert resp.note == "Looks good to me"
        assert resp.revision_id is None


def test_review_apply_rewrite_writes_revision_unmasked_text_and_runs_qc(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="review")
        db.add(job)
        db.flush()

        # line 0 has @voice storage="s01" which masks to [[T0]]
        line = db.get(Line, lines[0].id)
        line.status, line.translation = "drafted", "Old translation"
        line.qc_ignored = [JP_PUNCTUATION]
        db.commit()

        outcome = apply_review(
            db,
            line,
            Reply(text="[[T0]]Rewritten translation", note="Better style", extra={"action": "rewrite"}),
            selected="Old translation",
            author="reviewer",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=False,
        )

        assert outcome.action == "rewrote"
        assert outcome.note == "Better style"
        assert outcome.before == "Old translation"
        assert outcome.after == '[voice storage="s01"]Rewritten translation'

        assert line.status == "drafted"
        assert line.translation == outcome.after
        # qc_ignored preserved
        assert line.qc_ignored == [JP_PUNCTUATION]

        # Revision created
        revisions = db.query(Revision).filter_by(line_id=line.id, stage="review").all()
        assert len(revisions) == 1
        rev = revisions[0]
        assert rev.text == outcome.after
        assert rev.author == "reviewer"
        assert rev.job_id == job.id

        # AiResponse created
        responses = db.query(AiResponse).filter_by(line_id=line.id, stage="review").all()
        assert len(responses) == 1
        resp = responses[0]
        assert resp.action == "rewrote"
        assert resp.author == "reviewer"
        assert resp.job_id == job.id
        assert resp.note == "Better style"
        assert resp.revision_id == rev.id


def test_review_apply_rewrite_equal_to_current_is_treated_as_keep(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="review")
        db.add(job)
        db.flush()

        line = db.get(Line, lines[0].id)
        line.status, line.translation = "drafted", '[voice storage="s01"]Shirou, get down!'
        db.commit()

        outcome = apply_review(
            db,
            line,
            Reply(text="[[T0]]Shirou, get down!", note="Rewrote to same", extra={"action": "rewrite"}),
            selected='[voice storage="s01"]Shirou, get down!',
            author="reviewer",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=False,
        )

        assert outcome == ReviewOutcome(
            action="kept",
            note="Rewrote to same",
            before='[voice storage="s01"]Shirou, get down!',
            after='[voice storage="s01"]Shirou, get down!',
        )
        assert line.status == "drafted"
        assert line.translation == '[voice storage="s01"]Shirou, get down!'

        # No revision created
        revisions = db.query(Revision).filter_by(line_id=line.id, stage="review").all()
        assert len(revisions) == 0

        # AiResponse action is kept
        responses = db.query(AiResponse).filter_by(line_id=line.id, stage="review").all()
        assert len(responses) == 1
        assert responses[0].action == "kept"
        assert responses[0].revision_id is None


def test_review_apply_rewrite_dropping_tag_leaves_line_drafted_with_qc_error(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[0].id)
        line.status, line.translation = "drafted", '[voice storage="s01"]Old translation'
        db.commit()

        # Reply drops [[T0]] (the voice tag)
        outcome = apply_review(
            db,
            line,
            Reply(text="Dropped voice tag", note="Missed voice tag", extra={"action": "rewrite"}),
            selected='[voice storage="s01"]Old translation',
            author="reviewer",
            job_id=None,
            config=SAMPLE_CONFIG,
            include_accepted=False,
        )

        assert outcome.action == "rewrote"
        assert line.status == "drafted"
        assert line.qc_status == "error"
        assert any(issue.get("rule") == "TAG_PRESERVATION" for issue in (line.qc_issues or []))


def test_review_apply_flag_appends_to_flags_and_sets_drafted(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="review")
        db.add(job)
        db.flush()

        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Line 1 translation"
        line.flags = [
            {"stage": "spot-check", "author": "human", "note": "Check nuance", "created_at": "2026-10-27T00:00:00Z"}
        ]
        db.commit()

        outcome = apply_review(
            db,
            line,
            Reply(text="", note="Unclear speaker tone", extra={"action": "flag"}),
            selected="Line 1 translation",
            author="reviewer",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=False,
        )

        assert outcome == ReviewOutcome(
            action="flagged",
            note="Unclear speaker tone",
            before="Line 1 translation",
            after="Line 1 translation",
        )
        assert line.status == "drafted"
        assert len(line.flags) == 2
        assert line.flags[0]["stage"] == "spot-check"
        new_flag = line.flags[1]
        assert new_flag["stage"] == "review"
        assert new_flag["author"] == "reviewer"
        assert new_flag["note"] == "Unclear speaker tone"
        assert re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", new_flag["created_at"])

        # No revision created
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0

        # AiResponse action is flagged
        responses = db.query(AiResponse).filter_by(line_id=line.id, stage="review").all()
        assert len(responses) == 1
        assert responses[0].action == "flagged"
        assert responses[0].note == "Unclear speaker tone"
        assert responses[0].revision_id is None


def test_review_apply_accepted_line_handling(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        job = Job(stage="review")
        db.add(job)
        db.flush()

        line = db.get(Line, lines[0].id)
        line.status, line.translation = "accepted", '[voice storage="s01"]Accepted translation'
        db.commit()

        # Without include_accepted, returns None and writes nothing
        outcome_rejected = apply_review(
            db,
            line,
            Reply(text="[[T0]]Rewritten", note="Change", extra={"action": "rewrite"}),
            selected='[voice storage="s01"]Accepted translation',
            author="reviewer",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=False,
        )
        assert outcome_rejected is None
        assert line.status == "accepted"
        assert db.query(AiResponse).filter_by(line_id=line.id).count() == 0
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0

        # With include_accepted=True, keep keeps status as accepted
        outcome_keep = apply_review(
            db,
            line,
            Reply(text="", note="Good", extra={"action": "keep"}),
            selected='[voice storage="s01"]Accepted translation',
            author="reviewer",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=True,
        )
        assert outcome_keep.action == "kept"
        assert line.status == "accepted"

        # With include_accepted=True, rewrite changes status to drafted
        outcome_rewrite = apply_review(
            db,
            line,
            Reply(text="[[T0]]Rewritten translation", note="Updated", extra={"action": "rewrite"}),
            selected='[voice storage="s01"]Accepted translation',
            author="reviewer",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=True,
        )
        assert outcome_rewrite.action == "rewrote"
        assert line.status == "drafted"

        # Reset to accepted for flag test
        line.status = "accepted"
        line.translation = '[voice storage="s01"]Accepted translation'
        db.commit()

        outcome_flag = apply_review(
            db,
            line,
            Reply(text="", note="Needs human review", extra={"action": "flag"}),
            selected='[voice storage="s01"]Accepted translation',
            author="reviewer",
            job_id=job.id,
            config=SAMPLE_CONFIG,
            include_accepted=True,
        )
        assert outcome_flag.action == "flagged"
        assert line.status == "drafted"
        assert any(f.get("stage") == "review" for f in line.flags)


def test_review_apply_returns_none_on_edited_approved_orphaned_or_mismatched(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        # 1. Approved line returns None
        l_app = db.get(Line, lines[0].id)
        assert l_app.status == "approved"
        out = apply_review(
            db,
            l_app,
            Reply(text="Any", note="n", extra={"action": "keep"}),
            selected=l_app.translation,
            author="reviewer",
            job_id=None,
            config=SAMPLE_CONFIG,
            include_accepted=True,
        )
        assert out is None

        # 2. Reviewed line returns None
        l_rev = db.get(Line, lines[1].id)
        l_rev.status, l_rev.translation = "reviewed", "Rev"
        db.commit()
        out = apply_review(
            db,
            l_rev,
            Reply(text="Any", note="n", extra={"action": "keep"}),
            selected="Rev",
            author="reviewer",
            job_id=None,
            config=SAMPLE_CONFIG,
            include_accepted=True,
        )
        assert out is None

        # 3. Orphaned line returns None
        l_orph = db.get(Line, lines[2].id)
        l_orph.status, l_orph.translation = ORPHANED, "Orphaned text"
        db.commit()
        out = apply_review(
            db,
            l_orph,
            Reply(text="Any", note="n", extra={"action": "keep"}),
            selected="Orphaned text",
            author="reviewer",
            job_id=None,
            config=SAMPLE_CONFIG,
            include_accepted=True,
        )
        assert out is None

        # 4. Changed translation returns None
        l_diff = db.get(Line, lines[3].id)
        l_diff.status, l_diff.translation = "drafted", "Current text"
        db.commit()
        out = apply_review(
            db,
            l_diff,
            Reply(text="Any", note="n", extra={"action": "keep"}),
            selected="Old text before edit",
            author="reviewer",
            job_id=None,
            config=SAMPLE_CONFIG,
            include_accepted=True,
        )
        assert out is None

        # Ensure no revisions or responses were written
        assert db.query(Revision).filter(Revision.line_id.in_([l_app.id, l_rev.id, l_orph.id, l_diff.id])).count() == 0
        assert db.query(AiResponse).filter(AiResponse.line_id.in_([l_app.id, l_rev.id, l_orph.id, l_diff.id])).count() == 0


@pytest.mark.parametrize("reply", [Reply("Draft shaped", "note"), Reply("", None), Reply("x", None, {"action": "walk"})])
def test_review_apply_without_a_valid_action_writes_nothing(ctx_with_lines, reply):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Line 1 translation"
        db.commit()

        out = apply_review(
            db,
            line,
            reply,
            selected="Line 1 translation",
            author="reviewer",
            job_id=None,
            config=SAMPLE_CONFIG,
            include_accepted=False,
        )

        assert out is None
        assert line.translation == "Line 1 translation" and line.status == "drafted" and not line.flags
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0
        assert db.query(AiResponse).filter_by(line_id=line.id).count() == 0


def _changed_line(db, line, earlier="Earlier text"):
    line.status, line.translation = "drafted", "Changed text"
    db.add_all([
        Revision(line_id=line.id, stage="draft", author="draft", text=earlier,
                 created_at=datetime(2026, 1, 1, 0, 0, 1)),
        Revision(line_id=line.id, stage="fluency", author="polisher", text="Changed text",
                 created_at=datetime(2026, 1, 1, 0, 0, 2)),
    ])
    db.flush()


def _review(db, line, action, *, text="", note="Review note", selected="Changed text", **kwargs):
    return apply_review(db, line, Reply(text=text, note=note, extra={"action": action}),
                        selected=selected, author="reviewer", job_id=None,
                        config=SAMPLE_CONFIG, include_accepted=True, **kwargs)


def test_a_restore_writes_a_review_revision_and_puts_the_earlier_text_back(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        _changed_line(db, line, '[voice storage="s01"]Earlier text')
        outcome = _review(db, line, "restore")
        db.flush()
        revision = db.query(Revision).filter_by(line_id=line.id, stage="review").one()
        response = db.query(AiResponse).filter_by(line_id=line.id, stage="review").one()
        assert line.translation == revision.text == '[voice storage="s01"]Earlier text'
        assert line.status == "drafted"
        assert response.action == "restored" and response.revision_id == revision.id
        assert outcome.action == "restored" and outcome.changed_by == "Fluency"
        assert outcome.before == "Changed text" and outcome.after == revision.text


def test_a_restore_brings_back_the_qc_issue_of_the_earlier_text(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        _changed_line(db, line, "word " * 200)
        assert _review(db, line, "restore").action == "restored"
        assert line.status == "drafted" and line.qc_status != "clean"
        assert any(issue["rule"] == BOX_OVERFLOW for issue in line.qc_issues)


def test_a_restore_keeps_qc_ignored(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        _changed_line(db, line)
        line.qc_ignored = [JP_PUNCTUATION]
        assert _review(db, line, "restore").action == "restored"
        assert line.qc_ignored == [JP_PUNCTUATION]


def test_a_restore_on_a_line_with_no_earlier_text_writes_nothing(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Changed text"
        assert _review(db, line, "restore") is None
        assert db.query(Revision).filter_by(line_id=line.id).count() == 0
        assert db.query(AiResponse).filter_by(line_id=line.id).count() == 0


@pytest.mark.parametrize("status,selected", [("drafted", "Old selected"), ("reviewed", "Changed text"),
                                               ("approved", "Changed text")])
def test_a_restore_on_a_line_edited_meanwhile_writes_nothing(ctx_with_lines, status, selected):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        _changed_line(db, line)
        line.status = status
        assert _review(db, line, "restore", selected=selected) is None
        assert line.translation == "Changed text"
        assert db.query(Revision).filter_by(line_id=line.id).count() == 2
        assert db.query(AiResponse).filter_by(line_id=line.id).count() == 0


def test_a_rewrite_on_a_changed_line_becomes_a_flag_with_the_proposed_text(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        _changed_line(db, line)
        outcome = _review(db, line, "rewrite", text="Proposed text")
        assert line.translation == "Changed text" and line.status == "drafted"
        assert line.flags[-1]["stage"] == "review"
        assert line.flags[-1]["note"] == "Review note Proposed: Proposed text"
        assert outcome.action == "flagged" and outcome.note == line.flags[-1]["note"]
        assert db.query(AiResponse).filter_by(line_id=line.id, action="flagged").count() == 1
        assert db.query(Revision).filter_by(line_id=line.id).count() == 2


def test_a_rewrite_on_an_unchanged_line_still_applies(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Changed text"
        outcome = _review(db, line, "rewrite", text="Proposed text")
        assert outcome.action == "rewrote" and line.translation == "Proposed text"


def test_restore_respects_ignore_reviews(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        _changed_line(db, line)
        db.add(AiResponse(line_id=line.id, stage="review", author="reviewer", action="kept",
                          created_at=datetime(2026, 1, 1, 0, 0, 3)))
        db.flush()
        assert _review(db, line, "restore") is None
        assert _review(db, line, "restore", ignore_reviews=True).action == "restored"
