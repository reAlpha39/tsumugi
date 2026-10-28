from datetime import datetime, timezone

from sqlalchemy import select

from app.db.models import AiResponse, Line, Revision, ScriptFile
from app.queries import needs_escalation_filter
from app.translation.escalate import AGENT_FLAG_STAGES, select_escalate_lines

T0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
T1 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=timezone.utc)
T2 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
T3 = datetime(2026, 1, 1, 13, 0, 0, tzinfo=timezone.utc)

FLAG = [{"stage": "review", "author": "agy", "note": "who is he?"}]
ISSUE = [{"rule": "BOX_OVERFLOW", "severity": "warning", "message": "Too long for box"}]


def _draft(db, line_id, **fields):
    line = db.get(Line, line_id)
    line.status, line.translation = "drafted", fields.pop("translation", "Drafted translation")
    for name, value in fields.items():
        setattr(line, name, value)
    return line


def _rev(db, line_id, stage, at):
    db.add(Revision(line_id=line_id, stage=stage, author="agy", text="rev", created_at=at))


def _esc(db, line_id, at, action="kept"):
    db.add(AiResponse(line_id=line_id, stage="escalate", author="agy", action=action, created_at=at))


def _matches(db, ids):
    return set(db.scalars(select(Line.id).where(Line.id.in_(ids), needs_escalation_filter())).all())


def test_agent_flag_stages():
    assert AGENT_FLAG_STAGES == ("review", "fluency", "escalate")


# --- needs_escalation_filter predicate ---


def test_needs_escalation_filter_predicate(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        ids = [_draft(db, lines[i].id).id for i in range(1, 7)]
        l1, l2, l3, l4, l5, l6 = ids

        # l1: no escalate response -> needs escalation
        # l2: draft revision t0, escalate t1 -> answered
        _rev(db, l2, "draft", T0)
        _esc(db, l2, T1)
        # l3: same plus an escalate revision at t1 (the rewrite's own tick) -> still answered
        _rev(db, l3, "draft", T0)
        _rev(db, l3, "escalate", T1)
        _esc(db, l3, T1, "rewrote")
        # l4: no revision at all, escalate response -> answered
        _esc(db, l4, T1)
        # l5: a newer draft revision at t2 -> asked again
        _rev(db, l5, "draft", T0)
        _esc(db, l5, T1)
        _rev(db, l5, "draft", T2)
        # l6: only an escalate revision after an earlier escalate response is not a reason to ask again
        _esc(db, l6, T0)
        _rev(db, l6, "escalate", T1)
        db.commit()

        assert _matches(db, ids) == {l1, l5}


def test_a_newer_revision_of_any_other_stage_reopens_the_line(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for i, stage in enumerate(["draft", "autofix", "human", "review", "fluency"], start=1):
            line = _draft(db, lines[i].id)
            _rev(db, line.id, "draft", T0)
            _esc(db, line.id, T1)
            _rev(db, line.id, stage, T2)
        db.commit()
        ids = [lines[i].id for i in range(1, 6)]
        assert _matches(db, ids) == set(ids)


def test_an_escalate_answer_at_the_same_instant_as_the_revision_is_stale(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = _draft(db, lines[1].id)
        _rev(db, line.id, "draft", T1)
        _esc(db, line.id, T1)
        db.commit()
        assert _matches(db, [line.id]) == {line.id}


def test_a_spot_check_send_back_after_the_answer_reopens_the_line(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        after, before, approved, same_tick = (_draft(db, lines[i].id).id for i in range(1, 5))
        for line_id in (after, before, approved, same_tick):
            _rev(db, line_id, "draft", T0)
            _esc(db, line_id, T1)
        db.add(AiResponse(line_id=after, stage="spot-check", author="human", action="sent_back", created_at=T3))
        db.add(AiResponse(line_id=before, stage="spot-check", author="human", action="sent_back", created_at=T0))
        db.add(AiResponse(line_id=approved, stage="spot-check", author="human", action="approved", created_at=T3))
        db.add(AiResponse(line_id=same_tick, stage="spot-check", author="human", action="sent_back", created_at=T1))
        db.commit()

        assert _matches(db, [after, before, approved, same_tick]) == {after}


def test_a_send_back_without_any_escalate_answer_changes_nothing(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = _draft(db, lines[1].id)
        db.add(AiResponse(line_id=line.id, stage="spot-check", author="human", action="sent_back", created_at=T3))
        db.commit()
        assert _matches(db, [line.id]) == {line.id}


# --- select_escalate_lines ---


def _ids(selected):
    return [line.id for line in selected]


def test_selects_flagged_and_qc_failing_drafted_lines_in_file_then_ordinal_order(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        flagged = _draft(db, lines[3].id, flags=FLAG)
        failing = _draft(db, lines[1].id, qc_status="warning", qc_issues=ISSUE)
        script2 = ScriptFile(relative_path="other_escalate.ks", source_sha256="sha2")
        db.add(script2)
        db.flush()
        other = Line(
            file_id=script2.id,
            ordinal=0,
            line_type="dialogue",
            source_raw="別の行",
            source_hash="hash2",
            status="drafted",
            translation="Other file",
            flags=FLAG,
        )
        db.add(other)
        db.commit()

        selected, skipped = select_escalate_lines(db, {}, {})
        assert _ids(selected) == [failing.id, flagged.id, other.id]
        assert skipped == 0


def test_skips_clean_unflagged_and_non_drafted_lines(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        clean = _draft(db, lines[1].id)  # control: drafted, translated, nothing to settle
        accepted = _draft(db, lines[2].id, flags=FLAG, status="accepted")
        untranslated = _draft(db, lines[3].id, flags=FLAG, status="untranslated", translation=None)
        reviewed = _draft(db, lines[4].id, flags=FLAG, status="reviewed")
        orphaned = _draft(db, lines[5].id, flags=FLAG, status="orphaned")
        db.get(Line, lines[0].id).flags = FLAG  # approved
        no_text = _draft(db, lines[6].id, flags=FLAG, translation=None)
        db.commit()

        selected, _ = select_escalate_lines(db, {}, {})
        picked = set(_ids(selected))
        for line in (clean, accepted, untranslated, reviewed, orphaned, no_text):
            assert line.id not in picked
        assert lines[0].id not in picked
        assert picked == set()


def test_selects_a_drafted_line_holding_only_a_spot_check_flag(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = _draft(db, lines[1].id, flags=[{"stage": "spot-check", "author": "human", "note": "no"}])
        db.commit()
        selected, _ = select_escalate_lines(db, {}, {})
        assert _ids(selected) == [line.id]


def test_scope_file_ids_limits(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        script2 = ScriptFile(relative_path="other_escalate.ks", source_sha256="sha2")
        db.add(script2)
        db.flush()
        other = Line(
            file_id=script2.id,
            ordinal=0,
            line_type="dialogue",
            source_raw="別の行",
            source_hash="hash2",
            status="drafted",
            translation="Other",
            flags=FLAG,
        )
        db.add(other)
        mine = _draft(db, lines[1].id, flags=FLAG)
        db.commit()

        assert _ids(select_escalate_lines(db, {"file_ids": [script2.id]}, {})[0]) == [other.id]
        assert _ids(select_escalate_lines(db, {"file_ids": [mine.file_id]}, {})[0]) == [mine.id]
        assert _ids(select_escalate_lines(db, {"file_ids": []}, {})[0]) == []


def test_skips_a_line_with_a_current_escalate_answer_and_takes_it_back_after_a_new_revision(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = _draft(db, lines[1].id, flags=FLAG)
        _rev(db, line.id, "draft", T0)
        _esc(db, line.id, T1, "flagged")
        db.commit()
        assert _ids(select_escalate_lines(db, {}, {})[0]) == []

        _rev(db, line.id, "autofix", T2)
        db.commit()
        assert _ids(select_escalate_lines(db, {}, {})[0]) == [line.id]


def test_a_send_back_after_the_answer_selects_the_line_again(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = _draft(db, lines[1].id, flags=[{"stage": "spot-check", "author": "human", "note": "no"}])
        _rev(db, line.id, "draft", T0)
        _esc(db, line.id, T1, "kept")
        db.commit()
        assert _ids(select_escalate_lines(db, {}, {})[0]) == []

        db.add(AiResponse(line_id=line.id, stage="spot-check", author="human", action="sent_back", created_at=T3))
        db.commit()
        assert _ids(select_escalate_lines(db, {}, {})[0]) == [line.id]


def test_unparseable_source_is_counted_not_returned(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        bad = _draft(db, lines[1].id, flags=FLAG, source_raw="[bad_tag")
        good = _draft(db, lines[2].id, flags=FLAG)
        db.commit()

        selected, skipped = select_escalate_lines(db, {}, {})
        assert _ids(selected) == [good.id]
        assert bad.id not in _ids(selected)
        assert skipped == 1


def test_escalate_again_ignores_earlier_answers_but_not_the_cheap_rules(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        answered = _draft(db, lines[1].id, flags=FLAG)
        _rev(db, answered.id, "draft", T0)
        _esc(db, answered.id, T1)
        clean = _draft(db, lines[2].id)
        _rev(db, clean.id, "draft", T0)
        locked = _draft(db, lines[3].id, flags=FLAG, status="reviewed")
        accepted = _draft(db, lines[4].id, flags=FLAG, status="accepted")
        db.commit()

        assert _ids(select_escalate_lines(db, {}, {})[0]) == []
        selected, _ = select_escalate_lines(db, {}, {"escalate_again": True})
        assert _ids(selected) == [answered.id]
        assert clean.id not in _ids(selected)
        assert locked.id not in _ids(selected)
        assert accepted.id not in _ids(selected)
