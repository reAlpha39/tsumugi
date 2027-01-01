"""Every stage puts a dropped heart back when it saves, and a run repairs older lines before it asks a model."""

import sqlite3
from contextlib import closing

import pytest

from app.db.models import AiResponse, Job, JobEvent, Line, Revision, ScriptFile
from app.qc import repair
from app.qc.rules import apply_qc
from app.translation import pipeline
from app.translation.autofix import apply_fix, repair_hearts
from app.translation.escalate_apply import apply_escalate
from app.translation.fluency import apply_fluency
from app.translation.pipeline import run_pipeline, save_translation
from app.translation.review import apply_review
from app.translation.runners import Reply
from tests.fakes import FakeReviewRunner, FakeRunner
from tests.fixtures import SAMPLE_CONFIG

SOURCE = "「あぁ、すごい……❤」"


def _prepared(db, line_id, text, *, source=SOURCE, status="drafted"):
    line = db.get(Line, line_id)
    line.source_raw, line.translation, line.status, line.flags, line.qc_ignored = source, text, status, [], []
    apply_qc(line, SAMPLE_CONFIG)
    line.status = status
    db.commit()
    return line


def _draft(db, line, reply):
    save_translation(db, line, reply, stage="draft", author="x", job_id=None, config=SAMPLE_CONFIG)


def _review(db, line, reply):
    apply_review(db, line, reply, selected=line.translation, author="x", job_id=None, config=SAMPLE_CONFIG,
                 include_accepted=False)


def _fluency(db, line, reply):
    apply_fluency(db, line, reply, selected=line.translation, author="x", job_id=None, config=SAMPLE_CONFIG,
                  include_accepted=False, glossary_targets=(), standalone_honorifics=True)


def _escalate(db, line, reply):
    apply_escalate(db, line, reply, selected=line.translation, author="x", job_id=None, config=SAMPLE_CONFIG)


def _autofix(db, line, reply):
    apply_fix(db, line, reply, author="x", job_id=None, config=SAMPLE_CONFIG)


@pytest.mark.parametrize(("save", "before"), [
    (_draft, None),
    (_review, '"Aah, great...❤"'),
    (_fluency, '"Aah, great...❤"'),
    (_escalate, '"Aah, great...❤"'),
    (_autofix, '"Aah、 great...❤"'),
])
def test_every_stage_puts_the_heart_back(ctx_with_lines, save, before):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = _prepared(db, lines[1].id, before, status="drafted" if before else "untranslated")
        save(db, line, Reply('"Aah, amazing..."', "Why.", {"action": "rewrite"}))
        assert (line.translation, line.qc_status) == ('"Aah, amazing...❤"', "clean")
        assert db.query(Revision).filter_by(line_id=line.id).one().text == line.translation


def test_a_run_repairs_older_lines_before_it_asks_a_model(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    by_code, by_model, person = (lines[i].id for i in (1, 2, 3))
    with ctx.Session() as db:
        for line in lines[1:]:
            _prepared(db, line.id, "Fine.", source="はい。", status="accepted")
        _prepared(db, by_code, '"Aah, great..."')
        db.add(AiResponse(line_id=by_code, stage="review", author="x", action="kept"))
        _prepared(db, by_model, '"Ah, no."', source="「あっ❤　だめ」")
        _prepared(db, person, '"Aah."', status="reviewed")
    runner, reviewer = FakeRunner(), FakeReviewRunner()

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner, review_runner=reviewer)

    with ctx.Session() as db:
        line = db.get(Line, by_code)
        assert line.translation == '"Aah, great...❤"'
        revision = db.query(Revision).filter_by(line_id=by_code).one()
        assert (revision.stage, revision.author, revision.job_id) == ("qc", "rule", job_id)
        why = db.query(AiResponse).filter_by(line_id=by_code, revision_id=revision.id).one()
        assert (why.stage, why.author, why.action, why.note) == ("qc", "rule", "fixed", "Put back the hearts of the Japanese")
        assert db.get(Line, person).translation == '"Aah."'
        assert [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, stage="qc") if "heart" in e.message] == [
            "Put the lost hearts back in 1 line"]
        assert db.get(Job, job_id).summary["autofix"]["selected"] == 1
    assert [i for request in runner.requests for i in request.line_ids] == [by_model]
    assert by_code not in [i for request in reviewer.requests for i in request.line_ids]  # no Re-review for a heart


def _files(client, slug, job_id):
    return [(f["total"], f["processed"]) for f in client.get(f"/api/projects/{slug}/jobs/{job_id}").json()["files"]]


@pytest.mark.parametrize(("model_lines", "expected"), [(0, [(2, 2)]), (1, [(3, 3)])])
def test_repaired_lines_count_in_the_runs_files(client, ctx_with_lines, make_job_ctx, model_lines, expected):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[1:]:
            _prepared(db, line.id, "Fine.", source="はい。", status="accepted")
        for line in lines[1:3]:
            _prepared(db, line.id, '"Aah, great..."')
        for line in lines[3:3 + model_lines]:
            _prepared(db, line.id, '"Ah, no."', source="「あっ❤　だめ」")
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner())
    assert _files(client, ctx.slug, job_id) == expected


def test_a_continued_run_does_not_count_a_repaired_line_twice(client, ctx_with_lines, make_job_ctx):
    """Auto-fix counted its three lines when it first started, before the stop."""
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[1:]:
            _prepared(db, line.id, "Fine.", source="はい。", status="accepted")
        for line in lines[1:3]:
            _prepared(db, line.id, '"Aah, great..."')
        _prepared(db, lines[3].id, '"Ah, no."', source="「あっ❤　だめ」")
        path = db.get(ScriptFile, lines[1].file_id).relative_path
    job_id = make_job_ctx(ctx, stage="autofix", options={"pipeline": True})
    with ctx.Session() as db:
        db.get(Job, job_id).summary = {
            "files": {path: 3}, "autofix": {"selected": 3}, "continue_from": "autofix", "stage_starts": {"autofix": 0}}
        db.commit()
    run_pipeline(ctx, job_id, FakeRunner())
    assert _files(client, ctx.slug, job_id) == [(3, 3)]


def test_a_repair_keeps_flags_and_stays_in_the_scope_of_the_run(ctx_with_lines):
    ctx, lines = ctx_with_lines
    flag = {"stage": "review", "author": "x", "note": "who speaks?", "created_at": "2027-01-01T10:00:00Z"}
    with ctx.Session() as db:
        line = _prepared(db, lines[1].id, '"Aah, great..."')
        line.flags = [flag]
        db.commit()
        assert repair_hearts(db, {"file_ids": [line.file_id + 1]}, None) == []
        assert repair_hearts(db, {"file_ids": [line.file_id]}, None) == [line]
        assert (line.status, line.flags, line.qc_status) == ("drafted", [flag], "clean")


def test_a_repair_reads_the_project_once_for_all_lines(ctx_with_lines, monkeypatch):
    """It holds the write lock meanwhile."""
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[1:4]:
            _prepared(db, line.id, '"Aah, great..."')
        monkeypatch.setattr(repair, "qc_env", lambda db: pytest.fail("built again for one line"))
        assert len(repair_hearts(db, {}, None)) == 3


def test_a_new_draft_is_not_judged_by_what_was_dismissed_on_the_old_one(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = _prepared(db, lines[1].id, '"Aah."')
        line.qc_ignored = ["MISSING_SYMBOL"]
        db.commit()
        _draft(db, line, Reply('"Aah, amazing..."', None))
        assert (line.translation, line.qc_status) == ('"Aah, amazing...❤"', "clean")


def test_a_run_with_no_lost_heart_says_nothing(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[1:]:
            _prepared(db, line.id, "Fine.", source="はい。", status="accepted")
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner())
    with ctx.Session() as db:
        assert not [e for e in db.query(JobEvent).filter_by(job_id=job_id) if "heart" in e.message]


def test_no_approval_lands_between_reading_a_line_and_putting_its_heart_back(ctx_with_lines, make_job_ctx, monkeypatch):
    """A line a person approved meanwhile would be overwritten."""
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[1:]:
            _prepared(db, line.id, "Fine.", source="はい。", status="accepted")
        _prepared(db, lines[1].id, '"Aah, great..."')
        path = db.get_bind().url.database
    refused = []

    def approve_first(db, scope, job_id):
        with closing(sqlite3.connect(path, timeout=0)) as other:
            try:
                other.execute("update line set status = 'approved' where id = ?", (lines[1].id,))
            except sqlite3.OperationalError as e:
                refused.append(str(e))
        return repair_hearts(db, scope, job_id)

    monkeypatch.setattr(pipeline, "repair_hearts", approve_first)
    run_pipeline(ctx, make_job_ctx(ctx, stage="draft", options={"pipeline": True}), FakeRunner())
    assert refused == ["database is locked"]
