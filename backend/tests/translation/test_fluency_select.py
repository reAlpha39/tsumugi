from datetime import datetime, timezone
from sqlalchemy import select

from app.db.models import AiResponse, Line, Revision, ScriptFile
from app.queries import needs_polish_filter
from app.translation.fluency import select_fluency_lines


# --- needs_polish_filter predicate unit tests ---


def test_needs_polish_filter_predicate(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    with ctx.Session() as db:
        # line 0: no revision, no fluency response -> needs polish
        l0 = db.get(Line, lines[0].id)
        l0.status, l0.translation = "drafted", "Line 0"

        # line 1: no revision, fluency response exists -> does not need polish
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Line 1"
        db.add(AiResponse(line_id=l1.id, stage="fluency", author="agy", action="kept", created_at=t0))

        # line 2: draft revision at t0, fluency response at t1 -> does not need polish
        l2 = db.get(Line, lines[2].id)
        l2.status, l2.translation = "drafted", "Line 2"
        db.add(Revision(line_id=l2.id, stage="draft", author="agy", text="rev", created_at=t0))
        db.add(AiResponse(line_id=l2.id, stage="fluency", author="agy", action="kept", created_at=t1))

        # line 3: draft revision at t0, fluency at t1, newer draft revision at t2 -> needs polish
        l3 = db.get(Line, lines[3].id)
        l3.status, l3.translation = "drafted", "Line 3"
        db.add(Revision(line_id=l3.id, stage="draft", author="agy", text="rev1", created_at=t0))
        db.add(AiResponse(line_id=l3.id, stage="fluency", author="agy", action="kept", created_at=t1))
        db.add(Revision(line_id=l3.id, stage="draft", author="agy", text="rev2", created_at=t2))

        # line 4: draft revision at t0, fluency at t1, newer autofix revision at t2 -> does NOT need polish
        l4 = db.get(Line, lines[4].id)
        l4.status, l4.translation = "drafted", "Line 4"
        db.add(Revision(line_id=l4.id, stage="draft", author="agy", text="rev1", created_at=t0))
        db.add(AiResponse(line_id=l4.id, stage="fluency", author="agy", action="kept", created_at=t1))
        db.add(Revision(line_id=l4.id, stage="autofix", author="agy", text="rev2", created_at=t2))

        # line 5: draft revision at t0, fluency at t1, newer review revision at t2 -> does NOT need polish
        l5 = db.get(Line, lines[5].id)
        l5.status, l5.translation = "drafted", "Line 5"
        db.add(Revision(line_id=l5.id, stage="draft", author="agy", text="rev1", created_at=t0))
        db.add(AiResponse(line_id=l5.id, stage="fluency", author="agy", action="kept", created_at=t1))
        db.add(Revision(line_id=l5.id, stage="review", author="agy", text="rev2", created_at=t2))

        # line 6: draft revision at t0, fluency at t1, newer human revision at t2 -> does NOT need polish
        l6 = db.get(Line, lines[6].id)
        l6.status, l6.translation = "drafted", "Line 6"
        db.add(Revision(line_id=l6.id, stage="draft", author="agy", text="rev1", created_at=t0))
        db.add(AiResponse(line_id=l6.id, stage="fluency", author="agy", action="kept", created_at=t1))
        db.add(Revision(line_id=l6.id, stage="human", author="user", text="rev2", created_at=t2))

        db.commit()

        matched_ids = set(
            db.scalars(
                select(Line.id).where(
                    Line.id.in_([l0.id, l1.id, l2.id, l3.id, l4.id, l5.id, l6.id]),
                    needs_polish_filter(),
                )
            ).all()
        )
        assert matched_ids == {l0.id, l3.id}


def test_a_fluency_result_at_the_same_instant_as_the_draft_still_needs_polish(ctx_with_lines):
    """Only a fluency strictly newer than the newest draft revision counts."""
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Drafted translation"
        db.add(Revision(line_id=l1.id, stage="draft", author="agy", text="Draft", created_at=t0))
        db.add(AiResponse(line_id=l1.id, stage="fluency", author="agy", action="kept", created_at=t0))
        db.commit()

        assert db.scalar(select(Line.id).where(Line.id == l1.id, needs_polish_filter())) == l1.id
        selected, _ = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id in [line.id for line in selected]


def test_a_copy_written_after_the_fluency_answer_needs_polish_again(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Copied"
        db.add(AiResponse(line_id=line.id, stage="fluency", author="agy", action="kept", created_at=t0))
        db.add(Revision(line_id=line.id, stage="tm", author="rule", text="Copied", created_at=t1))
        db.commit()

        assert db.scalar(select(Line.id).where(Line.id == line.id, needs_polish_filter())) == line.id


# --- Selection tests ---


def test_selects_drafted_line_with_translation_and_no_fluency(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Drafted translation"
        db.commit()

        selected, skipped = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {})
        selected_ids = [line.id for line in selected]
        assert l1.id in selected_ids
        assert skipped == 0


def test_skips_line_once_later_fluency_response_exists(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Drafted translation"
        db.add(Revision(line_id=l1.id, stage="draft", author="agy", text="rev", created_at=t0))
        db.add(AiResponse(line_id=l1.id, stage="fluency", author="agy", action="kept", created_at=t1))
        db.commit()

        selected, skipped = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {})
        selected_ids = [line.id for line in selected]
        assert l1.id not in selected_ids
        assert skipped == 0


def test_selects_again_after_newer_draft_revision_but_not_after_autofix_or_review_revision(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    t3 = datetime(2026, 1, 1, 13, 0, 0, tzinfo=timezone.utc)
    t4 = datetime(2026, 1, 1, 14, 0, 0, tzinfo=timezone.utc)
    t5 = datetime(2026, 1, 1, 15, 0, 0, tzinfo=timezone.utc)

    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Drafted translation"
        db.add(Revision(line_id=l1.id, stage="draft", author="agy", text="v1", created_at=t0))
        db.add(AiResponse(line_id=l1.id, stage="fluency", author="agy", action="kept", created_at=t1))
        db.commit()

        # Step A: Fluency is newer than draft revision -> skipped
        selected, _ = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]

        # Step B: Add newer draft revision -> selected again
        db.add(Revision(line_id=l1.id, stage="draft", author="agy", text="v2", created_at=t2))
        db.commit()
        selected, _ = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id in [line.id for line in selected]

        # Step C: Add fluency response newer than the draft revision -> skipped
        db.add(AiResponse(line_id=l1.id, stage="fluency", author="agy", action="kept", created_at=t3))
        db.commit()
        selected, _ = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]

        # Step D: Add newer autofix revision -> still skipped (autofix doesn't trigger polish)
        db.add(Revision(line_id=l1.id, stage="autofix", author="agy", text="v3", created_at=t4))
        db.commit()
        selected, _ = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]

        # Step E: Add newer review revision -> still skipped (review doesn't trigger polish)
        db.add(Revision(line_id=l1.id, stage="review", author="agy", text="v4", created_at=t5))
        db.commit()
        selected, _ = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]


def test_skips_flagged_line_also_with_fluency_again(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Drafted translation"
        l1.flags = [{"stage": "fluency", "author": "agy", "note": "guard tripped"}]
        db.commit()

        selected, _ = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]

        # Also skipped when fluency_again option is True
        selected_again, _ = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {"fluency_again": True})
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

        selected, _ = select_fluency_lines(db, {"file_ids": [l0.file_id]}, {})
        selected_ids = [line.id for line in selected]
        assert l0.id not in selected_ids
        assert l1.id not in selected_ids
        assert l2.id not in selected_ids
        assert l3.id not in selected_ids
        assert l4.id in selected_ids


def test_excludes_accepted_unless_fluency_accepted_option(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "accepted", "Accepted line"
        db.commit()

        # Without fluency_accepted -> excluded
        selected, _ = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]

        # With fluency_accepted=False -> excluded
        selected_false, _ = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {"fluency_accepted": False})
        assert l1.id not in [line.id for line in selected_false]

        # With fluency_accepted=True -> included
        selected_true, _ = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {"fluency_accepted": True})
        assert l1.id in [line.id for line in selected_true]


def test_fluency_again_ignores_earlier_fluency_results(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Drafted translation"
        db.add(Revision(line_id=l1.id, stage="draft", author="agy", text="rev", created_at=t0))
        db.add(AiResponse(line_id=l1.id, stage="fluency", author="agy", action="kept", created_at=t1))
        db.commit()

        # Normal select skips it because fluency result exists
        selected, _ = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]

        # fluency_again selects it anyway
        selected_again, _ = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {"fluency_again": True})
        assert l1.id in [line.id for line in selected_again]


def test_scope_file_ids_limits(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        script2 = ScriptFile(relative_path="other_fluency.ks", source_sha256="sha2")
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
        selected, _ = select_fluency_lines(db, {"file_ids": [script2.id]}, {})
        selected_ids = [line.id for line in selected]
        assert line_other.id in selected_ids
        assert l1.id not in selected_ids

        # Scope limits to lines[1].file_id
        selected1, _ = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {})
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

        selected, skipped = select_fluency_lines(db, {"file_ids": [l1.file_id]}, {})
        assert l1.id not in [line.id for line in selected]
        assert skipped == 1


# --- an escalate answer satisfies the polish gate (M3c) ---


def _escalate_polish_ids(ctx, lines, setups):
    """setups: one callable(db, line_id) per line from lines[1]; returns (ids, ids that still need polish)."""
    with ctx.Session() as db:
        ids = []
        for i, setup in enumerate(setups, start=1):
            line = db.get(Line, lines[i].id)
            line.status, line.translation = "drafted", f"Line {i}"
            setup(db, line.id)
            ids.append(line.id)
        db.commit()
        matched = set(db.scalars(select(Line.id).where(Line.id.in_(ids), needs_polish_filter())).all())
        return ids, matched


def test_an_escalate_answer_satisfies_the_polish_gate_only_when_it_kept_or_rewrote(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    def esc(action, at=t1):
        def setup(db, line_id):
            db.add(Revision(line_id=line_id, stage="draft", author="agy", text="rev", created_at=t0))
            db.add(AiResponse(line_id=line_id, stage="escalate", author="agy", action=action, created_at=at))

        return setup

    def kept_then_newer_draft(db, line_id):
        esc("kept")(db, line_id)
        db.add(Revision(line_id=line_id, stage="draft", author="agy", text="rev2", created_at=t2))

    def kept_then_newer_autofix(db, line_id):
        esc("kept")(db, line_id)
        db.add(Revision(line_id=line_id, stage="autofix", author="agy", text="rev2", created_at=t2))

    ids, matched = _escalate_polish_ids(
        ctx,
        lines,
        [
            esc("kept"),  # 1: satisfied
            esc("rewrote"),  # 2: satisfied
            esc("flagged"),  # 3: a flag does not satisfy it
            esc("kept", at=t0),  # 4: same instant as the draft, not newer
            kept_then_newer_draft,  # 5: a newer draft makes the answer stale
            kept_then_newer_autofix,  # 6: autofix does not touch a satisfied answer
        ],
    )
    l1, l2, l3, l4, l5, l6 = ids
    assert matched == {l3, l4, l5}


def test_an_escalate_kept_with_no_draft_revision_satisfies_the_polish_gate(ctx_with_lines):
    ctx, lines = ctx_with_lines
    t1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)

    def kept_with_no_draft_revision(db, line_id):
        db.add(AiResponse(line_id=line_id, stage="escalate", author="agy", action="kept", created_at=t1))

    _, matched = _escalate_polish_ids(ctx, lines, [kept_with_no_draft_revision])
    assert matched == set()
