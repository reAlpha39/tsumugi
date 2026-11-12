from datetime import datetime, timedelta
import json

import pytest

from app.db.models import AiResponse, Line, Revision
from app.qc.rules import apply_qc, qc_env
from app.translation.autofix import apply_fix
from app.translation.earlier import (
    RESTORE_BLOCK_INTRO, Earlier, Restore, earlier_text, restore_block, restores,
)
from app.translation.review import apply_review
from app.translation.runners import Reply
from tests.fixtures import SAMPLE_CONFIG
from tests.translation.test_rejected_autofix import BASELINE, CANDIDATE, restored_line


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


NOTE = "Use the descriptive noun."


def test_restores_finds_the_restore_that_put_the_current_text_in_place(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = restored_line(db, lines[1].id)
        assert restores(db, line) == [Restore(CANDIDATE, NOTE)]


def test_a_later_change_ends_the_restore(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = restored_line(db, lines[1].id)
        db.add(Revision(line_id=line.id, stage="fluency", author="test", text="My aunt arrived."))
        line.translation = "My aunt arrived."
        db.flush()
        assert restores(db, line) == []


@pytest.mark.parametrize("stage", ["draft", "human", "escalate"])
def test_a_newer_draft_human_or_escalate_revision_stops_the_walk(ctx_with_lines, stage):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = restored_line(db, lines[1].id)
        db.add(Revision(line_id=line.id, stage=stage, author="test", text=BASELINE))
        db.flush()
        assert restores(db, line) == []


def test_a_changed_source_drops_the_restore(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = restored_line(db, lines[1].id)
        line.source_raw = "叔母さんだよ"
        assert restores(db, line) == []


def test_a_fluency_only_restore_has_no_entry(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = restored_line(db, lines[1].id, stage="fluency")
        assert restores(db, line) == []


def test_two_restores_come_newest_first(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = restored_line(db, lines[1].id)
        assert apply_fix(db, line, Reply("Oba-san came.", None), author="test", job_id=None,
                         config=SAMPLE_CONFIG).action == "fixed"
        db.flush()
        outcome = apply_review(db, line, Reply("", note="Keep the noun.", extra={"action": "restore"}),
                               selected="Oba-san came.", author="reviewer", job_id=None,
                               config=SAMPLE_CONFIG, include_accepted=False)
        assert outcome.action == "restored"
        db.flush()
        found = restores(db, line)
        assert [r.candidate for r in found] == ["Oba-san came.", CANDIDATE]
        assert [r.note for r in found] == ["Keep the noun.", NOTE]


def test_an_empty_review_note_becomes_an_empty_string(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = restored_line(db, lines[1].id)
        db.query(AiResponse).filter_by(line_id=line.id, stage="review", action="restored").one().note = None
        db.flush()
        assert restores(db, line)[0].note == ""


def test_restore_block_is_empty_without_restores(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        assert restore_block(db, [line], SAMPLE_CONFIG) == ""


def test_restore_block_lists_each_restore_with_its_masked_candidate(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = restored_line(db, lines[1].id)
        block = restore_block(db, [line], SAMPLE_CONFIG)
        assert block.startswith(RESTORE_BLOCK_INTRO)
        assert json.loads(block[len(RESTORE_BLOCK_INTRO):]) == [
            {"id": str(line.id), "rejected_candidate": CANDIDATE, "review_note": NOTE}
        ]


def test_restore_block_masks_tags_in_the_candidate(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = restored_line(db, lines[1].id)
        line.source_raw = "叔母さん[l]です"
        revision = db.query(Revision).filter_by(line_id=line.id, stage="review").one()
        revision.rejected_autofix = {"source": line.source_raw, "candidate": "Oba-san[l] is here."}
        db.flush()
        entries = json.loads(restore_block(db, [line], SAMPLE_CONFIG)[len(RESTORE_BLOCK_INTRO):])
        assert entries[0]["rejected_candidate"] == "Oba-san[[T0]] is here."
