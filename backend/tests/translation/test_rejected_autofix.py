import pytest

from app.db.models import AiResponse, GlossaryEntry, Line, Revision
from app.qc.rules import apply_qc, qc_env
from app.translation.autofix import apply_fix
from app.translation.review import apply_review
from app.translation.runners import Reply
from tests.fixtures import SAMPLE_CONFIG


BASELINE = "My aunt is here."
CANDIDATE = "Oba-san is here."


def restored_line(db, lid, stage="autofix", combined=False):
    line = db.get(Line, lid)
    line.source_raw, line.translation, line.status = "叔母さんです", BASELINE, "drafted"
    db.add(GlossaryEntry(source_term="叔母さん", target_term="Oba-san"))
    db.add(Revision(line_id=lid, stage="draft", author="test", text=BASELINE))
    db.flush()
    apply_qc(line, SAMPLE_CONFIG, qc_env(db))
    if combined:
        db.add(Revision(line_id=lid, stage="fluency", author="test", text="My aunt has come."))
        line.translation = "My aunt has come."
        db.flush()
    if stage == "autofix":
        assert apply_fix(db, line, Reply(CANDIDATE, None), author="test", job_id=None, config=SAMPLE_CONFIG).action == "fixed"
    else:
        db.add(Revision(line_id=lid, stage=stage, author="test", text=CANDIDATE))
        line.translation = CANDIDATE
    db.flush()
    outcome = apply_review(db, line, Reply("", note="Use the descriptive noun.", extra={"action": "restore"}),
                           selected=CANDIDATE, author="reviewer", job_id=None, config=SAMPLE_CONFIG, include_accepted=False)
    assert outcome.action == "restored"
    db.flush()
    return line


def test_exact_rejected_autofix_keeps_baseline_and_open_qc(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = restored_line(db, lines[1].id)
        outcome = apply_fix(db, line, Reply(CANDIDATE, None), author="test", job_id=None, config=SAMPLE_CONFIG)
        assert outcome.action == "kept"
        assert line.translation == BASELINE and line.qc_status == "warning"
        assert "Review already restored" in outcome.note
        db.flush()
        response = db.query(AiResponse).filter_by(line_id=line.id, stage="autofix").order_by(AiResponse.id.desc()).first()
        assert response.action == "flagged" and "Review already restored" in response.note


def test_restore_of_fluency_then_autofix_also_blocks_repetition(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = restored_line(db, lines[1].id, combined=True)
        outcome = apply_fix(db, line, Reply(CANDIDATE, None), author="test", job_id=None, config=SAMPLE_CONFIG)
        assert outcome.action == "kept"
        assert line.translation == BASELINE


@pytest.mark.parametrize("change", ["candidate", "source", "baseline", "human", "draft", "fluency_only"])
def test_different_repairs_and_new_decisions_remain_eligible(ctx_with_lines, change):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = restored_line(db, lines[1].id, stage="fluency" if change == "fluency_only" else "autofix")
        candidate = CANDIDATE
        if change == "candidate":
            candidate = "Oba-san has arrived."
        elif change == "source":
            line.source_raw = "叔母さんが来た"
        elif change == "baseline":
            line.translation = "My aunt arrived."
        elif change in ("human", "draft"):
            db.add(Revision(line_id=line.id, stage=change, author="test", text=BASELINE))
        db.flush()
        apply_qc(line, SAMPLE_CONFIG, qc_env(db))
        outcome = apply_fix(db, line, Reply(candidate, None), author="test", job_id=None, config=SAMPLE_CONFIG)
        assert outcome.action == "fixed"
        assert line.translation == candidate


def test_old_revision_gains_nullable_rejection_evidence(tmp_path):
    import sqlite3
    from app.db.session import open_db
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE revision (id INTEGER PRIMARY KEY, line_id INTEGER, stage TEXT, author TEXT, job_id INTEGER, text TEXT, created_at DATETIME)")
        db.execute("INSERT INTO revision VALUES (1, 1, 'review', 'test', NULL, 'old English', '2026-11-09 00:00:00')")
    with open_db(path)() as db:
        revision = db.get(Revision, 1)
        assert revision.rejected_autofix is None
        assert revision.text == "old English"
