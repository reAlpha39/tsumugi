from datetime import datetime, timedelta

import pytest

from app.db.models import AiResponse, Line, Revision
from app.translation.earlier import Earlier, earlier_text


T0 = datetime(2026, 1, 1)


def history(db, line, revisions, answers=()):
    for tick, stage, text in revisions:
        db.add(Revision(line_id=line.id, stage=stage, author="test", text=text,
                        created_at=T0 + timedelta(seconds=tick)))
    for tick, stage, action in answers:
        db.add(AiResponse(line_id=line.id, stage=stage, author="test", action=action,
                          created_at=T0 + timedelta(seconds=tick)))
    db.flush()


def test_a_fluency_change_after_the_draft_gives_the_draft(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[0].id)
        line.translation = "B"
        history(db, line, [(1, "draft", "A"), (2, "fluency", "B")])
        assert earlier_text(db, line) == Earlier("A", "Fluency")


@pytest.mark.parametrize("stage,action", [("review", "kept"), ("review", "flagged"),
                                         ("escalate", "kept"), ("escalate", "rewrote")])
def test_a_review_answer_newer_than_the_change_gives_none(ctx_with_lines, stage, action):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[0].id)
        line.translation = "B"
        history(db, line, [(1, "draft", "A"), (2, "fluency", "B")], [(3, stage, action)])
        assert earlier_text(db, line) is None


def test_the_walk_stops_at_the_text_the_last_review_passed(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[0].id)
        line.translation = "C"
        history(db, line, [(1, "draft", "A"), (2, "fluency", "B"), (4, "autofix", "C")],
                [(3, "review", "kept")])
        assert earlier_text(db, line) == Earlier("B", "Auto-fix")
        assert earlier_text(db, line, ignore_reviews=True) == Earlier("A", "Fluency, then auto-fix")


@pytest.mark.parametrize("revisions,current,expected", [
    ([(1, "draft", "A"), (2, "fluency", "B"), (3, "human", "H"), (4, "autofix", "C")], "C", Earlier("H", "Auto-fix")),
    ([(1, "draft", "A"), (2, "fluency", "B"), (3, "human", "H")], "H", None),
])
def test_a_human_edit_stops_the_walk(ctx_with_lines, revisions, current, expected):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[0].id)
        line.translation = current
        history(db, line, revisions)
        assert earlier_text(db, line) == expected


def test_an_escalate_flag_does_not_count_as_a_review_answer(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[0].id)
        line.translation = "B"
        history(db, line, [(1, "draft", "A"), (2, "fluency", "B")], [(3, "escalate", "flagged")])
        assert earlier_text(db, line) == Earlier("A", "Fluency")


@pytest.mark.parametrize("revisions,current", [
    ([(1, "draft", "A"), (2, "fluency", "B"), (3, "autofix", "A")], "A"),
    ([(1, "fluency", "B")], "B"),
    ([], "B"),
])
def test_no_earlier_text_when_equal_or_missing(ctx_with_lines, revisions, current):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[0].id)
        line.translation = current
        history(db, line, revisions)
        assert earlier_text(db, line) is None


def test_same_timestamp_answer_stops_walk_and_revisions_use_id_order(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[0].id)
        line.translation = "C"
        history(db, line, [(1, "draft", "A"), (2, "fluency", "B"), (2, "autofix", "C")],
                [(2, "review", "kept")])
        assert earlier_text(db, line) is None
        assert earlier_text(db, line, ignore_reviews=True) == Earlier("A", "Fluency, then auto-fix")


def test_stages_are_deduplicated_in_oldest_first_order(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[0].id)
        line.translation = "D"
        history(db, line, [(1, "draft", "A"), (2, "autofix", "B"), (3, "fluency", "C"), (4, "autofix", "D")])
        assert earlier_text(db, line) == Earlier("A", "Auto-fix, then fluency")
