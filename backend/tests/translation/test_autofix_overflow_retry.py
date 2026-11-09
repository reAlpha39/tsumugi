"""A rejected shortening gets one chance, without bypassing save/review guards."""
import pytest

from app.db.models import AiResponse, Job, JobEvent, Line, Project, Revision
from app.qc.rules import apply_qc
from app.translation.pipeline import run_job, run_pipeline
from app.translation.runners import Reply, RunnerError, RunnerResult
from tests.fakes import FakeRunner, FakeReviewRunner
from tests.fixtures import SAMPLE_CONFIG

OLD = "word " * 60
REJECTED = "long " * 50


def seed(ctx, ids):
    with ctx.Session() as db:
        for line in db.query(Line):
            line.status = "accepted"
        for lid in ids:
            line = db.get(Line, lid)
            line.status, line.translation = "drafted", OLD
            apply_qc(line, SAMPLE_CONFIG)
            assert {i["rule"] for i in line.qc_issues} == {"BOX_OVERFLOW"}
        db.commit()


class Shortener(FakeRunner):
    def __init__(self, first=REJECTED, second="Short text", during=None):
        super().__init__()
        self.first, self.second, self.during = first, second, during

    def translate(self, req, on_retry=None):
        self.requests.append(req)
        if self.during:
            self.during(len(self.requests))
        text = self.first if len(self.requests) == 1 else self.second
        if isinstance(text, Exception):
            raise text
        return RunnerResult({lid: Reply(text, None) for lid in req.line_ids}, 100, 20, 5, "fake")


def test_overflow_retry_saves_once_and_is_rereviewed(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    lid = lines[1].id
    seed(ctx, [lid])
    runner, reviewer = Shortener(), FakeReviewRunner()
    job = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job, runner, review_runner=reviewer)
    with ctx.Session() as db:
        line = db.get(Line, lid)
        assert line.translation == "Short text"
        assert line.status == "accepted" and line.qc_status == "clean"
        assert db.query(AiResponse).filter_by(job_id=job, stage="autofix").count() == 1
        assert db.query(Revision).filter_by(job_id=job, stage="autofix").count() == 1
        assert db.get(Job, job).summary["autofix"] == {"selected": 1, "fixed": 1, "clean": 1, "kept": 0}
        assert db.query(JobEvent).filter_by(job_id=job, stage="autofix", kind="reply").count() == 2
    assert reviewer.requests  # successful repair still passes through production re-review
    assert len(runner.requests) == 2
    assert "rejected_candidate" not in runner.requests[0].user
    assert REJECTED.strip() in runner.requests[1].user
    assert "Wraps to" in runner.requests[1].user


@pytest.mark.parametrize("second", [REJECTED, RunnerError("failed")])
def test_unsuitable_second_answer_keeps_baseline_without_loop(ctx_with_lines, make_job_ctx, second):
    ctx, lines = ctx_with_lines
    lid = lines[1].id
    seed(ctx, [lid])
    runner = Shortener(second=second)
    job = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job, runner, stage="autofix")
    with ctx.Session() as db:
        assert db.get(Line, lid).translation == OLD
        assert db.query(Revision).filter_by(job_id=job, stage="autofix").count() == 0
        assert db.query(AiResponse).filter_by(job_id=job, stage="autofix").count() == 1
    assert len(runner.requests) == 2


@pytest.mark.parametrize("change", ["translation", "approved", "ignored", "cancelled"])
def test_owner_changes_or_stop_skip_the_extra_call(ctx_with_lines, make_job_ctx, change):
    ctx, lines = ctx_with_lines
    lid = lines[1].id
    seed(ctx, [lid])
    job = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    def during(n):
        with ctx.Session() as db:
            line = db.get(Line, lid)
            if change == "translation":
                line.translation = "Owner text"
            elif change == "approved":
                line.status = "approved"
            elif change == "ignored":
                line.qc_ignored = ["BOX_OVERFLOW"]
                apply_qc(line, SAMPLE_CONFIG)
            else:
                db.get(Job, job).status = "cancelled"
            db.commit()

    runner = Shortener(during=during)
    run_job(ctx, job, runner, stage="autofix")
    assert len(runner.requests) == 1
    with ctx.Session() as db:
        assert db.get(Line, lid).translation == ("Owner text" if change == "translation" else OLD)


def test_new_qc_problem_does_not_get_an_overflow_retry(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    seed(ctx, [lines[1].id])
    runner = Shortener(first=REJECTED + "日本語")
    job = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job, runner, stage="autofix")
    assert len(runner.requests) == 1


def test_restored_candidate_does_not_get_another_attempt(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    lid = lines[1].id
    seed(ctx, [lid])
    with ctx.Session() as db:
        line = db.get(Line, lid)
        db.add(Revision(line_id=lid, stage="review", author="reviewer", text=OLD,
                        rejected_autofix={"source": line.source_raw, "candidate": REJECTED.strip()}))
        db.commit()
    runner = Shortener()
    job = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job, runner, stage="autofix")
    assert len(runner.requests) == 1
    with ctx.Session() as db:
        assert db.get(Line, lid).translation == OLD


def test_mixed_chunk_retries_only_overflow_and_masks_feedback(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    retry_id, done_id = lines[1].id, lines[2].id
    seed(ctx, [retry_id, done_id])
    with ctx.Session() as db:
        line = db.get(Line, retry_id)
        line.source_raw = "試し[l]続き"
        line.translation = OLD + "[l]"
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()
    placeholder = "[[T0]]"

    class Mixed(Shortener):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            text = REJECTED + placeholder if len(self.requests) == 1 else "Short " + placeholder
            return RunnerResult({lid: Reply(text if lid == retry_id else "Already fits", None)
                                 for lid in req.line_ids}, 100, 20, 5, "fake")

    runner = Mixed()
    job = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job, runner, stage="autofix")
    assert len(runner.requests) == 2
    assert runner.requests[1].line_ids == (retry_id,)
    feedback = runner.requests[1].user.split("rejected_candidate", 1)[1]
    assert "[l]" not in feedback and placeholder in feedback
    with ctx.Session() as db:
        assert db.get(Line, retry_id).translation == "Short [l]"
        assert db.get(Line, done_id).translation == "Already fits"
        assert db.query(AiResponse).filter_by(job_id=job, stage="autofix", action="fixed").count() == 2


@pytest.mark.parametrize("provenance", ["answered_by", "answered_with"])
def test_fallback_or_reduced_context_answer_is_not_retried(ctx_with_lines, make_job_ctx, provenance):
    ctx, lines = ctx_with_lines
    seed(ctx, [lines[1].id])

    class Reduced(Shortener):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            return RunnerResult({lid: Reply(REJECTED, None, **{provenance: "fallback"})
                                 for lid in req.line_ids}, 100, 20, 5, "fake")

    runner = Reduced()
    job = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job, runner, stage="autofix")
    assert len(runner.requests) == 1


@pytest.mark.parametrize("change", ["source", "box"])
def test_changes_during_retry_preserve_baseline(ctx_with_lines, make_job_ctx, change):
    ctx, lines = ctx_with_lines
    lid = lines[1].id
    seed(ctx, [lid])

    def during(n):
        if n == 2:
            with ctx.Session() as db:
                if change == "source":
                    db.get(Line, lid).source_raw = "別の意味"
                else:
                    db.query(Project).one().chars_per_line = 2
                db.commit()

    runner = Shortener(during=during)
    job = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job, runner, stage="autofix")
    with ctx.Session() as db:
        assert db.get(Line, lid).translation == OLD


def test_real_blocked_ladder_answer_does_not_restart_at_full_context(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    lid = lines[1].id
    seed(ctx, [lid])

    class BlockedThenOverflow(Shortener):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            if len(self.requests) == 1:
                raise RunnerError("blocked", reason="blocked")
            return RunnerResult({lid: Reply(REJECTED, None) for lid in req.line_ids}, 100, 20, 5, "fake")

    runner = BlockedThenOverflow()
    job = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job, runner, stage="autofix")
    assert len(runner.requests) == 2
    with ctx.Session() as db:
        assert db.get(Line, lid).translation == OLD
