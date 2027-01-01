"""A line whose source holds no text (a blank message box) is kept as it is, never sent to a runner."""

from app.api.jobs import job_out
from app.db.models import AiResponse, Job, JobEvent, Line, Revision
from app.run_strip import strip_stages
from app.translation.pipeline import run_job, run_pipeline
from tests.fakes import FakeRunner


def _add_blank(ctx, lines) -> int:
    with ctx.Session() as db:
        last = db.get(Line, lines[-1].id)
        blank = Line(file_id=last.file_id, ordinal=last.ordinal + 1, line_type="narration", source_raw="　",
                     source_hash="blank")
        db.add(blank)
        db.commit()
        return blank.id


def test_draft_keeps_a_blank_source_and_never_sends_it(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    blank_id = _add_blank(ctx, lines)
    runner = FakeRunner()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner)
    assert all(blank_id not in req.line_ids for req in runner.requests)
    with ctx.Session() as db:
        line = db.get(Line, blank_id)
        assert (line.translation, line.status, line.qc_status) == ("　", "accepted", "clean")
        rev = db.query(Revision).filter_by(line_id=blank_id).one()
        assert (rev.stage, rev.author, rev.text, rev.job_id) == ("draft", "rule", "　", job_id)
        resp = db.query(AiResponse).filter_by(line_id=blank_id).one()
        assert (resp.action, resp.revision_id, resp.job_id) == ("kept", rev.id, job_id)
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="failed").count() == 0
        # the line is part of the run's figures like any other: 6 drafted, 1 approved before, 1 kept
        assert job.summary["files"] == {"scenario/first.ks": 7} and job.summary["draft"]["selected"] == 7
        assert job.summary["accepted"] == db.query(Line).filter_by(status="accepted").count()
        assert [(f["total"], f["processed"]) for f in job_out(db, job, ctx.slug)["files"]] == [(7, 7)]
        assert [(s["done"], s["total"]) for s in strip_stages(db, job) if s["key"] == "draft"] == [(7, 7)]


def test_a_draft_of_only_blank_sources_makes_no_call(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    blank_id = _add_blank(ctx, lines)
    with ctx.Session() as db:
        db.query(Line).filter(Line.id != blank_id).update({"status": "approved", "translation": "X"})
        db.commit()
    runner = FakeRunner()
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, runner)
    assert runner.requests == []
    with ctx.Session() as db:
        assert db.get(Line, blank_id).status == "accepted"
        assert db.get(Job, job_id).status == "done"


def test_review_and_fluency_on_accepted_lines_leave_a_blank_source_out(ctx_with_lines, make_job_ctx):
    from app.translation.fluency import select_fluency_lines
    from app.translation.review import select_review_lines

    ctx, lines = ctx_with_lines
    blank_id = _add_blank(ctx, lines)
    run_pipeline(ctx, make_job_ctx(ctx, stage="draft", options={"pipeline": True}), FakeRunner())
    with ctx.Session() as db:
        assert db.get(Line, blank_id).status == "accepted"
        options = {"review_accepted": True, "review_again": True, "fluency_accepted": True, "fluency_again": True}
        review, review_skipped = select_review_lines(db, {}, options)
        fluency, fluency_skipped = select_fluency_lines(db, {}, options)
        assert review and fluency  # the other accepted lines are still there
        assert blank_id not in {l.id for l in review} | {l.id for l in fluency}
        assert (review_skipped, fluency_skipped) == (0, 0)  # not counted as needing a re-import


def test_a_redraft_does_not_keep_a_kept_blank_source_again(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    blank_id = _add_blank(ctx, lines)
    run_pipeline(ctx, make_job_ctx(ctx, stage="draft", options={"pipeline": True}), FakeRunner())
    runner = FakeRunner()
    run_pipeline(ctx, make_job_ctx(ctx, stage="draft", options={"pipeline": True, "include_drafted": True}), runner)
    assert all(blank_id not in req.line_ids for req in runner.requests)
    with ctx.Session() as db:
        assert db.query(Revision).filter_by(line_id=blank_id).count() == 1
        assert db.get(Line, blank_id).status == "accepted"
