from datetime import datetime, timezone
import json
from sqlalchemy import select

from app.db.models import AiResponse, Character, GlossaryEntry, Job, Line, Project, PromptTemplate, Revision, ScriptFile
from app.queries import needs_polish_filter, needs_review_filter
from app.translation.pipeline import accept_clean
from app.translation.review import build_review_request, select_review_lines
from tests.fixtures import SAMPLE_CONFIG


# --- needs_review_filter predicate unit tests ---


def test_needs_review_filter_predicate(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    with ctx.Session() as db:
        # line 1: no revision, no review response -> needs review
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Line 1"

        # line 2: no revision, review response exists -> does not need review
        l2 = db.get(Line, lines[2].id)
        l2.status, l2.translation = "drafted", "Line 2"
        db.add(AiResponse(line_id=l2.id, stage="review", author="agy", action="kept", created_at=t0))

        # line 3: draft revision at t0, review response at t1 -> does not need review
        l3 = db.get(Line, lines[3].id)
        l3.status, l3.translation = "drafted", "Line 3"
        db.add(Revision(line_id=l3.id, stage="draft", author="agy", text="rev", created_at=t0))
        db.add(AiResponse(line_id=l3.id, stage="review", author="agy", action="kept", created_at=t1))

        # line 4: draft revision at t0, review at t1, newer draft revision at t2 -> needs review
        l4 = db.get(Line, lines[4].id)
        l4.status, l4.translation = "drafted", "Line 4"
        db.add(Revision(line_id=l4.id, stage="draft", author="agy", text="rev1", created_at=t0))
        db.add(AiResponse(line_id=l4.id, stage="review", author="agy", action="kept", created_at=t1))
        db.add(Revision(line_id=l4.id, stage="draft", author="agy", text="rev2", created_at=t2))

        # line 5: draft revision at t0, review at t1, newer autofix revision at t2 -> needs review
        l5 = db.get(Line, lines[5].id)
        l5.status, l5.translation = "drafted", "Line 5"
        db.add(Revision(line_id=l5.id, stage="draft", author="agy", text="rev1", created_at=t0))
        db.add(AiResponse(line_id=l5.id, stage="review", author="agy", action="kept", created_at=t1))
        db.add(Revision(line_id=l5.id, stage="autofix", author="agy", text="rev2", created_at=t2))

        # line 6: draft revision at t0, review at t1, newer human revision at t2 -> does not need review
        l6 = db.get(Line, lines[6].id)
        l6.status, l6.translation = "drafted", "Line 6"
        db.add(Revision(line_id=l6.id, stage="draft", author="agy", text="rev1", created_at=t0))
        db.add(AiResponse(line_id=l6.id, stage="review", author="agy", action="kept", created_at=t1))
        db.add(Revision(line_id=l6.id, stage="human", author="user", text="rev2", created_at=t2))

        db.commit()

        matched_ids = set(
            db.scalars(
                select(Line.id).where(
                    Line.id.in_([l1.id, l2.id, l3.id, l4.id, l5.id, l6.id]),
                    needs_review_filter(),
                )
            ).all()
        )
        assert matched_ids == {l1.id, l4.id, l5.id}


def test_a_copy_written_after_the_review_answer_needs_review_again(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Copied"
        db.add(AiResponse(line_id=line.id, stage="review", author="agy", action="kept", created_at=t0))
        db.add(Revision(line_id=line.id, stage="tm", author="rule", text="Copied", created_at=t1))
        db.commit()

        assert db.scalar(select(Line.id).where(Line.id == line.id, needs_review_filter())) == line.id


def test_a_review_rewrite_does_not_make_the_line_need_review_again(ctx_with_lines):
    """The rewrite's own revision (stage "review") is newer than the draft; only draft and autofix revisions count."""
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation, l1.qc_status, l1.flags = "drafted", "Rewritten", "clean", []
        db.add(Revision(line_id=l1.id, stage="draft", author="agy", text="Draft", created_at=t0))
        rewrite = Revision(line_id=l1.id, stage="review", author="agy", text="Rewritten", created_at=t1)
        db.add(rewrite)
        db.flush()
        db.add(AiResponse(
            line_id=l1.id, stage="review", author="agy", action="rewrote", revision_id=rewrite.id, created_at=t1,
        ))
        db.commit()

        assert db.scalar(select(Line.id).where(Line.id == l1.id, needs_review_filter())) is None
        selected, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]
        assert accept_clean(db, {"file_ids": [l1.file_id]}, require_reviewed=True) == 1
        db.refresh(l1)
        assert l1.status == "accepted"


def test_a_review_result_at_the_same_instant_as_the_draft_still_needs_review(ctx_with_lines):
    """Only a review strictly newer than the newest draft or autofix revision counts."""
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Drafted translation"
        db.add(Revision(line_id=l1.id, stage="draft", author="agy", text="Draft", created_at=t0))
        db.add(AiResponse(line_id=l1.id, stage="review", author="agy", action="kept", created_at=t0))
        db.commit()

        assert db.scalar(select(Line.id).where(Line.id == l1.id, needs_review_filter())) == l1.id
        selected, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id in [line.id for line in selected]


# --- an escalate answer satisfies the review gate (M3c) ---


def _escalate_review_ids(ctx, lines, setups):
    """setups: one callable(db, line_id) per line from lines[1]; returns (ids, ids that still need review)."""
    with ctx.Session() as db:
        ids = []
        for i, setup in enumerate(setups, start=1):
            line = db.get(Line, lines[i].id)
            line.status, line.translation = "drafted", f"Line {i}"
            setup(db, line.id)
            ids.append(line.id)
        db.commit()
        matched = set(db.scalars(select(Line.id).where(Line.id.in_(ids), needs_review_filter())).all())
        return ids, matched


def test_an_escalate_answer_satisfies_the_review_gate_only_when_it_kept_or_rewrote_and_is_newer(ctx_with_lines):
    """Review flagged the line, auto-fix repaired it (a revision newer than the only review answer), and
    Escalate read the current text: its keep or rewrite is the review answer the line was missing."""
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    t3 = datetime(2026, 1, 1, 13, 0, 0, tzinfo=timezone.utc)

    def autofixed_then(action, at=t2):
        def setup(db, line_id):
            db.add(Revision(line_id=line_id, stage="draft", author="agy", text="rev", created_at=t0))
            db.add(Revision(line_id=line_id, stage="autofix", author="agy", text="rev2", created_at=t1))
            db.add(AiResponse(line_id=line_id, stage="escalate", author="agy", action=action, created_at=at))

        return setup

    def kept_then_newer_autofix(db, line_id):
        autofixed_then("kept")(db, line_id)
        db.add(Revision(line_id=line_id, stage="autofix", author="agy", text="rev3", created_at=t3))

    def kept_then_newer_fluency(db, line_id):
        autofixed_then("rewrote")(db, line_id)
        db.add(Revision(line_id=line_id, stage="fluency", author="agy", text="rev3", created_at=t3))

    ids, matched = _escalate_review_ids(
        ctx,
        lines,
        [
            autofixed_then("kept"),  # 1: satisfied
            autofixed_then("rewrote"),  # 2: satisfied
            autofixed_then("flagged"),  # 3: a flag does not satisfy it
            autofixed_then("kept", at=t1),  # 4: same instant as the autofix revision, not newer
            kept_then_newer_autofix,  # 5: a later autofix makes the answer stale
            kept_then_newer_fluency,  # 6: a later fluency revision makes the answer stale
        ],
    )
    l1, l2, l3, l4, l5, l6 = ids
    assert matched == {l3, l4, l5, l6}


def test_an_escalate_answer_newer_than_a_fluency_revision_satisfies_the_review_gate_and_no_answer_does_not(
    ctx_with_lines,
):
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    def escalate_after_fluency(db, line_id):
        db.add(Revision(line_id=line_id, stage="draft", author="agy", text="rev", created_at=t0))
        db.add(Revision(line_id=line_id, stage="fluency", author="agy", text="rev2", created_at=t1))
        db.add(AiResponse(line_id=line_id, stage="escalate", author="agy", action="kept", created_at=t2))

    def no_escalate_at_all(db, line_id):
        db.add(Revision(line_id=line_id, stage="draft", author="agy", text="rev", created_at=t0))
        db.add(Revision(line_id=line_id, stage="autofix", author="agy", text="rev2", created_at=t1))

    def review_flag_then_autofix_then_escalate_flag(db, line_id):
        db.add(Revision(line_id=line_id, stage="draft", author="agy", text="rev", created_at=t0))
        db.add(AiResponse(line_id=line_id, stage="review", author="agy", action="flagged", created_at=t0))
        db.add(Revision(line_id=line_id, stage="autofix", author="agy", text="rev2", created_at=t1))
        db.add(AiResponse(line_id=line_id, stage="escalate", author="agy", action="flagged", created_at=t2))

    ids, matched = _escalate_review_ids(
        ctx, lines, [escalate_after_fluency, no_escalate_at_all, review_flag_then_autofix_then_escalate_flag]
    )
    _, no_answer, flags_only = ids
    assert matched == {no_answer, flags_only}


def test_an_escalate_kept_with_no_draft_revision_satisfies_the_review_gate(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)

    def kept_with_no_revision(db, line_id):
        db.add(AiResponse(line_id=line_id, stage="escalate", author="agy", action="kept", created_at=t1))

    _, matched = _escalate_review_ids(ctx, lines, [kept_with_no_revision])
    assert matched == set()


def test_a_line_escalate_kept_is_not_selected_for_review_until_a_newer_revision_exists(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    t3 = datetime(2026, 1, 1, 13, 0, 0, tzinfo=timezone.utc)
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Drafted translation"
        db.add(Revision(line_id=l1.id, stage="draft", author="agy", text="v1", created_at=t0))
        db.add(Revision(line_id=l1.id, stage="autofix", author="agy", text="v2", created_at=t1))
        db.add(AiResponse(line_id=l1.id, stage="escalate", author="agy", action="kept", created_at=t2))
        db.commit()
        scope = {"file_ids": [l1.file_id]}

        selected, _ = select_review_lines(db, scope, {})
        assert l1.id not in [line.id for line in selected]

        db.add(Revision(line_id=l1.id, stage="fluency", author="agy", text="v3", created_at=t3))
        db.commit()
        selected, _ = select_review_lines(db, scope, {})
        assert l1.id in [line.id for line in selected]


# --- Selection tests ---


def test_selects_drafted_line_with_translation_and_no_review(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        # Reset line 1 to drafted with translation, no revisions, no review response
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Drafted translation"
        db.commit()

        selected, skipped = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        selected_ids = [line.id for line in selected]
        assert l1.id in selected_ids
        assert skipped == 0


def test_skips_line_once_later_review_response_exists(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Drafted translation"
        db.add(Revision(line_id=l1.id, stage="draft", author="agy", text="rev", created_at=t0))
        db.add(AiResponse(line_id=l1.id, stage="review", author="agy", action="kept", created_at=t1))
        db.commit()

        selected, skipped = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        selected_ids = [line.id for line in selected]
        assert l1.id not in selected_ids
        assert skipped == 0


def test_selects_again_after_newer_draft_revision_and_after_newer_autofix_revision(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    t3 = datetime(2026, 1, 1, 13, 0, 0, tzinfo=timezone.utc)
    t4 = datetime(2026, 1, 1, 14, 0, 0, tzinfo=timezone.utc)

    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Drafted translation"
        db.add(Revision(line_id=l1.id, stage="draft", author="agy", text="v1", created_at=t0))
        db.add(AiResponse(line_id=l1.id, stage="review", author="agy", action="kept", created_at=t1))
        db.commit()

        # Step A: Review is newer than draft revision -> skipped
        selected, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]

        # Step B: Add newer draft revision -> selected again
        db.add(Revision(line_id=l1.id, stage="draft", author="agy", text="v2", created_at=t2))
        db.commit()
        selected, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id in [line.id for line in selected]

        # Step C: Add review response newer than the draft revision -> skipped
        db.add(AiResponse(line_id=l1.id, stage="review", author="agy", action="kept", created_at=t3))
        db.commit()
        selected, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]

        # Step D: Add newer autofix revision -> selected again
        db.add(Revision(line_id=l1.id, stage="autofix", author="agy", text="v3", created_at=t4))
        db.commit()
        selected, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id in [line.id for line in selected]


def test_a_fluency_revision_makes_the_line_need_review_again(ctx_with_lines):
    """A newer revision with stage 'fluency' resets review status so review runs over polished lines."""
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Drafted translation"
        db.add(Revision(line_id=l1.id, stage="draft", author="agy", text="v1", created_at=t0))
        db.add(AiResponse(line_id=l1.id, stage="review", author="agy", action="kept", created_at=t1))
        db.commit()

        # Review is newer than draft revision -> skipped
        selected, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]

        # Newer fluency revision -> needs review again
        db.add(Revision(line_id=l1.id, stage="fluency", author="agy", text="v2", created_at=t2))
        db.commit()

        assert db.scalar(select(Line.id).where(Line.id == l1.id, needs_review_filter())) == l1.id
        selected, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id in [line.id for line in selected]


def test_skips_flagged_line_also_with_review_again(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Drafted translation"
        l1.flags = [{"stage": "review", "author": "agy", "note": "ambiguous voice"}]
        db.commit()

        selected, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]

        # Also skipped when review_again option is True
        selected_again, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {"review_again": True})
        assert l1.id not in [line.id for line in selected_again]


def test_skips_reviewed_approved_orphaned_and_untranslated_lines(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        # line 0 is approved (from fixture)
        l0 = db.get(Line, lines[0].id)
        assert l0.status == "approved"

        # line 1: reviewed
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "reviewed", "Reviewed line"

        # line 2: orphaned with translation
        l2 = db.get(Line, lines[2].id)
        l2.status, l2.translation = "orphaned", "Orphaned line"

        # line 3: untranslated (None)
        l3 = db.get(Line, lines[3].id)
        l3.status, l3.translation = "untranslated", None

        # line 4: drafted with translation (control - should be selected)
        l4 = db.get(Line, lines[4].id)
        l4.status, l4.translation = "drafted", "Drafted control"

        db.commit()

        selected, _ = select_review_lines(db, {"file_ids": [l0.file_id]}, {})
        selected_ids = [line.id for line in selected]
        assert l0.id not in selected_ids
        assert l1.id not in selected_ids
        assert l2.id not in selected_ids
        assert l3.id not in selected_ids
        assert l4.id in selected_ids


def test_excludes_accepted_unless_review_accepted_option(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "accepted", "Accepted line"
        db.commit()

        # Without review_accepted -> excluded
        selected, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]

        # With review_accepted=False -> excluded
        selected_false, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {"review_accepted": False})
        assert l1.id not in [line.id for line in selected_false]

        # With review_accepted=True -> included
        selected_true, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {"review_accepted": True})
        assert l1.id in [line.id for line in selected_true]


def test_review_again_ignores_earlier_review_results(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Drafted translation"
        db.add(Revision(line_id=l1.id, stage="draft", author="agy", text="rev", created_at=t0))
        db.add(AiResponse(line_id=l1.id, stage="review", author="agy", action="kept", created_at=t1))
        db.commit()

        # Normal select skips it because review result exists
        selected, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]

        # review_again selects it anyway
        selected_again, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {"review_again": True})
        assert l1.id in [line.id for line in selected_again]


def test_scope_file_ids_limits(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        script2 = ScriptFile(relative_path="other_review.ks", source_sha256="sha2")
        db.add(script2)
        db.flush()

        line_other = Line(
            file_id=script2.id,
            ordinal=0,
            line_type="dialogue",
            source_raw="別の行",
            source_hash="hash2",
            status="drafted",
            translation="Other file translation",
        )
        db.add(line_other)

        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "File 1 translation"
        db.commit()

        # Scope limits to script2
        selected, _ = select_review_lines(db, {"file_ids": [script2.id]}, {})
        selected_ids = [line.id for line in selected]
        assert line_other.id in selected_ids
        assert l1.id not in selected_ids

        # Scope limits to lines[1].file_id
        selected1, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        selected1_ids = [line.id for line in selected1]
        assert l1.id in selected1_ids
        assert line_other.id not in selected1_ids


def test_unparseable_source_counted_in_skipped_not_returned(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Valid translation"
        l1.source_raw = "[bad_tag"  # Fails ParserConfig parsing
        db.commit()

        selected, skipped = select_review_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]
        assert skipped == 1


def test_repaired_in_job_returns_only_lines_fixed_in_job_that_need_review(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    job_target = 42
    job_other = 99

    with ctx.Session() as db:
        db.add(Job(id=job_target, stage="draft"))
        db.add(Job(id=job_other, stage="draft"))

        # Line 1: fixed in job 42 with Revision, still needs review -> returned
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Fixed text"
        db.add(Revision(line_id=l1.id, stage="autofix", job_id=job_target, author="agy", text="Fixed text", created_at=t0))
        db.add(AiResponse(line_id=l1.id, job_id=job_target, stage="autofix", action="fixed", author="agy", created_at=t0))

        # Line 2: fixed in job 42, but later reviewed at t1 -> does not need review -> not returned
        l2 = db.get(Line, lines[2].id)
        l2.status, l2.translation = "drafted", "Fixed and reviewed"
        db.add(Revision(line_id=l2.id, stage="autofix", job_id=job_target, author="agy", text="Fixed and reviewed", created_at=t0))
        db.add(AiResponse(line_id=l2.id, job_id=job_target, stage="autofix", action="fixed", author="agy", created_at=t0))
        db.add(AiResponse(line_id=l2.id, stage="review", action="kept", author="agy", created_at=t1))

        # Line 3: flagged in job 42 (action="flagged", not "fixed") -> not returned
        l3 = db.get(Line, lines[3].id)
        l3.status, l3.translation = "drafted", "Flagged text"
        db.add(AiResponse(line_id=l3.id, job_id=job_target, stage="autofix", action="flagged", author="agy", created_at=t0))

        # Line 4: fixed in job 99 (different job) -> not returned
        l4 = db.get(Line, lines[4].id)
        l4.status, l4.translation = "drafted", "Fixed in job 99"
        db.add(Revision(line_id=l4.id, stage="autofix", job_id=job_other, author="agy", text="Other job", created_at=t0))
        db.add(AiResponse(line_id=l4.id, job_id=job_other, stage="autofix", action="fixed", author="agy", created_at=t0))

        # Line 5: needs review, but had no autofix in job 42 -> not returned
        l5 = db.get(Line, lines[5].id)
        l5.status, l5.translation = "drafted", "No autofix"

        db.commit()

        selected, _ = select_review_lines(db, {"file_ids": [l1.file_id]}, {}, repaired_in_job=job_target)
        selected_ids = [line.id for line in selected]
        assert selected_ids == [l1.id]


# --- Request tests ---


def test_build_review_request(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.style_guide = "Always preserve honorifics."

        # Add glossary entry matching chunk line source ("戦う")
        db.add(GlossaryEntry(source_term="戦う", target_term="Fight", category="concept"))

        # Add character for speaker
        char = Character(name_jp="セイバー", name_en="Saber", speaker_en="Saber")
        db.add(char)
        db.flush()

        # Line 0: history line (ordinal 0)
        l0 = db.get(Line, lines[0].id)
        l0.status, l0.translation = "drafted", "Previous translation"

        # Line 1: chunk line (ordinal 1)
        l1 = db.get(Line, lines[1].id)
        l1.speaker_raw = "セイバー"
        l1.character_id = char.id
        l1.status, l1.translation = "drafted", "The holy grail war begins."

        # Line 2: chunk line (ordinal 2) with keep tags and glossary term
        l2 = db.get(Line, lines[2].id)
        l2.source_raw = "[link target=*a]戦う[endlink]"
        l2.status, l2.translation = "drafted", "[link target=*a]Fight[endlink]"

        db.commit()

        chunk = [l1, l2]
        req = build_review_request(db, project, chunk, config)

        # 1. line_ids match chunk
        assert req.line_ids == (l1.id, l2.id)

        # 2. Template text is present
        assert "Lines to review:" in req.user
        assert "Reply with only a JSON object mapping each line id" in req.user
        assert "Default to keep" in req.system

        # 3. Style guide is present
        assert "Always preserve honorifics." in req.user

        # 4. Characters block is present
        assert "Saber" in req.user

        # 5. Glossary entry of the chunk is present
        assert "戦う → Fight" in req.user

        # 6. History lines are present in user prompt
        assert "Previous translation" in req.user

        # 7. Lines JSON holds masked draft in each line's "draft" field
        lines_marker = "Lines to review:\n"
        after_lines = req.user.split(lines_marker)[1]
        lines_json_str = after_lines.split("\n\nUpcoming lines")[0].strip()
        data = json.loads(lines_json_str)

        assert len(data) == 2
        assert data[0]["id"] == str(l1.id)
        assert data[0]["speaker"] == "セイバー"
        assert data[0]["draft"] == "The holy grail war begins."
        assert data[1]["id"] == str(l2.id)
        assert "[[T0]]" in data[1]["draft"]  # [link] was masked to placeholder
        assert "Fight" in data[1]["draft"]

        # 8. history_lines=0 shortens it like draft's ladder step (empty history)
        req_no_hist = build_review_request(db, project, chunk, config, history_lines=0)
        assert "Previous translation" not in req_no_hist.user

        # 9. characters=False shortens it like draft's ladder step (empty characters)
        req_no_chars = build_review_request(db, project, chunk, config, characters=False)
        assert "Saber" not in req_no_chars.user
        chars_marker = "Characters:\n"
        chars_content = req_no_chars.user.split(chars_marker)[1].split("\n\nGlossary:")[0].strip()
        assert chars_content == "(none)"


def test_a_blocked_escalate_answer_stands_in_for_no_review_or_polish(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Draft"
        db.add(Revision(line_id=line.id, stage="draft", author="agy", text="Draft"))
        db.flush()
        db.add(AiResponse(line_id=line.id, stage="escalate", author="agy", action="blocked"))
        db.commit()
        assert db.scalar(select(Line.id).where(Line.id == line.id, needs_review_filter())) == line.id
        assert db.scalar(select(Line.id).where(Line.id == line.id, needs_polish_filter())) == line.id
