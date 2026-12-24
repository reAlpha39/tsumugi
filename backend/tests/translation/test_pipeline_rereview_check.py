from datetime import datetime, timedelta

from app.db.models import AiResponse, Job, JobEvent, Line, Project, Revision
from app.translation.quota import QuotaGate
from app.qc.rules import apply_qc
from app.translation.pipeline import run_job, run_pipeline
from app.translation.rereview_check import CHECK_STAGE
from app.translation.runners import Reply, RunnerError, RunnerResult
from tests.fakes import FakeEscalateRunner, FakeFluencyRunner, FakeReviewRunner, FakeRunner
from tests.fixtures import SAMPLE_CONFIG

T0 = datetime(2026, 1, 1)
EARLIER, FLUENCY = "Earlier text.", "Fluency text."


class FakeCheckRunner(FakeReviewRunner):
    """Answers each check request per line id (default keep); `raises` fails the call, `answer_ids` picks the ids
    it answers (default: the asked one)."""

    name, model = "fake-check", "fake-check-model"

    def __init__(self, actions=None, *, raises=None, wrong_id=False):
        super().__init__(actions)
        self.raises, self.wrong_id = raises, wrong_id

    def translate(self, req, on_retry=None):
        if self.raises is not None:
            self.requests.append(req)
            raise self.raises
        if self.wrong_id:
            self.requests.append(req)
            return RunnerResult({-1: Reply("", None, {"action": "keep"})}, 10, 5, 5, self.model)
        return super().translate(req, on_retry)

    def check_requests(self):
        return [r for r in self.requests if "Line under review" in r.user]


def _fluent(ctx, line_id, job_id):
    """A drafted line Fluency rewrote in this job: the re-review selects it and `earlier_text` says Fluency."""
    with ctx.Session() as db:
        line = db.get(Line, line_id)
        line.status, line.translation = "drafted", FLUENCY
        db.add(Revision(line_id=line_id, stage="draft", author="t", text=EARLIER, created_at=T0))
        db.add(Revision(line_id=line_id, stage="fluency", author="t", text=FLUENCY, created_at=T0 + timedelta(seconds=1)))
        db.add(AiResponse(job_id=job_id, line_id=line_id, stage="fluency", author="t", action="rewrote"))
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()


def _setup(ctx, lines, make_job_ctx):
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    with ctx.Session() as db:
        for line in lines[2:]:
            row = db.get(Line, line.id)
            row.status, row.translation = "accepted", "Accepted text."
        db.commit()
    _fluent(ctx, lines[1].id, job_id)
    return job_id, lines[1].id


def _rereview(ctx, job_id, line_id, answer="restore", *, check=None, review=None):
    review = review or FakeReviewRunner({line_id: {"action": answer, "note": "lost a nuance"}})
    outcome = run_job(ctx, job_id, review, stage="review", repairs_only=True, check=check)
    return outcome, review


def _ai(ctx, line_id, stage, action):
    with ctx.Session() as db:
        return db.query(AiResponse).filter_by(line_id=line_id, stage=stage, action=action).all()


def test_check_keep_keeps_fluency_text(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id, lid = _setup(ctx, lines, make_job_ctx)
    check = FakeCheckRunner({lid: {"action": "keep", "note": "only a hedge"}})

    outcome, _ = _rereview(ctx, job_id, lid, check=check)

    assert outcome == "done"
    with ctx.Session() as db:
        assert db.get(Line, lid).translation == FLUENCY
        job = db.get(Job, job_id)
        assert job.summary["rereview_check"] == {"asked": 1, "kept_fluency": 1}
        assert job.summary["rereview"]["restored"] == 0 and job.summary["rereview"]["kept"] == 1
    [kept] = _ai(ctx, lid, "review", "kept")
    assert kept.note.startswith("Verify kept Fluency's rewrite:") and "only a hedge" in kept.note
    [row] = _ai(ctx, lid, CHECK_STAGE, "kept")
    assert row.author == "check:fake-check"
    assert len(check.check_requests()) == 1


def test_check_restore_confirms_rereview(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id, lid = _setup(ctx, lines, make_job_ctx)
    check = FakeCheckRunner({lid: {"action": "restore", "note": "meaning lost"}})

    _rereview(ctx, job_id, lid, check=check)

    with ctx.Session() as db:
        assert db.get(Line, lid).translation == EARLIER
        job = db.get(Job, job_id)
        assert job.summary["rereview_check"] == {"asked": 1, "confirmed": 1}
        assert job.summary["rereview"]["restored"] == 1
    assert len(_ai(ctx, lid, CHECK_STAGE, "confirmed")) == 1
    [restored] = _ai(ctx, lid, "review", "restored")
    assert "lost a nuance" in restored.note and "Verify agreed: meaning lost" in restored.note


def _assert_fell_back(ctx, job_id, lid):
    with ctx.Session() as db:
        assert db.get(Line, lid).translation == EARLIER
        assert db.get(Job, job_id).summary["rereview_check"] == {"asked": 1, "failed": 1}
        events = db.query(JobEvent).filter_by(job_id=job_id, stage=CHECK_STAGE, kind="fallback").all()
        assert len(events) == 1 and events[0].line_ids == [lid]
    assert len(_ai(ctx, lid, "review", "restored")) == 1
    assert len(_ai(ctx, lid, CHECK_STAGE, "failed")) == 1


def test_check_failure_falls_back_to_rereview(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id, lid = _setup(ctx, lines, make_job_ctx)
    check = FakeCheckRunner(raises=RunnerError("blocked by agy's prompt filter"))

    outcome, _ = _rereview(ctx, job_id, lid, check=check)

    assert outcome == "done"  # a failed check is no failed run: re-review's answer applies
    _assert_fell_back(ctx, job_id, lid)


def test_check_missing_entry_falls_back(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id, lid = _setup(ctx, lines, make_job_ctx)

    _rereview(ctx, job_id, lid, check=FakeCheckRunner(wrong_id=True))

    _assert_fell_back(ctx, job_id, lid)


def test_no_check_without_a_check_runner(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id, lid = _setup(ctx, lines, make_job_ctx)

    _rereview(ctx, job_id, lid)

    with ctx.Session() as db:
        assert db.get(Line, lid).translation == EARLIER
        assert "rereview_check" not in db.get(Job, job_id).summary


def test_check_rows_stay_out_of_the_rereview_summary(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id, lid = _setup(ctx, lines, make_job_ctx)

    _rereview(ctx, job_id, lid, check=FakeCheckRunner({lid: {"action": "restore", "note": "n"}}))

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.summary["rereview"] == {"selected": 1, "kept": 0, "rewrote": 0, "restored": 1, "flagged": 0}
        info = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info", stage="review")]
        assert "Re-review: 1 line, 0 kept, 0 rewritten, 1 restored, 0 flagged" in info


def _pipeline(ctx, make_job_ctx, lines, *, escalate, check_on=True):
    """Full run: Fluency rewrites line 1, re-review restores it, the escalate runner is the check runner."""
    one = lines[1].id
    with ctx.Session() as db:
        for line in lines[2:]:
            row = db.get(Line, line.id)
            row.status, row.translation = "accepted", "Accepted text."
        db.get(Project, ctx.slug).check_rereview_restores = check_on
        db.commit()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    review = _SecondPassRestore(one)
    run_pipeline(
        ctx, job_id, FakeRunner(), autofix_runner=FakeRunner(), review_runner=review,
        fluency_runner=FakeFluencyRunner({one: {"action": "rewrite", "text": FLUENCY, "note": "polish"}}),
        escalate_runner=escalate,
    )
    return job_id, one


class _SecondPassRestore(FakeReviewRunner):
    """First Review keeps; the re-review (a later request) restores the line."""

    def __init__(self, line_id):
        super().__init__()
        self.line_id = line_id

    def translate(self, req, on_retry=None):
        first = not self.requests
        self.requests.append(req)
        action = {"action": "keep" if first else "restore"}
        replies = {i: Reply("", "lost a nuance", dict(action)) for i in req.line_ids}
        return RunnerResult(replies, 10, 5, 5, self.model)


def test_pipeline_checks_with_the_escalate_runner(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    check = FakeCheckRunner()
    job_id, one = _pipeline(ctx, make_job_ctx, lines, escalate=check)
    with ctx.Session() as db:
        assert db.get(Line, one).translation == FLUENCY
        assert db.get(Job, job_id).summary["rereview_check"] == {"asked": 1, "kept_fluency": 1}
    assert len(check.check_requests()) == 1


def test_no_check_when_option_off(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    check = FakeCheckRunner()
    job_id, one = _pipeline(ctx, make_job_ctx, lines, escalate=check, check_on=False)
    with ctx.Session() as db:
        assert "rereview_check" not in db.get(Job, job_id).summary
    assert check.check_requests() == []


def test_no_check_without_an_escalate_runner(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id, one = _pipeline(ctx, make_job_ctx, lines, escalate=None)
    with ctx.Session() as db:
        assert "rereview_check" not in db.get(Job, job_id).summary
        assert db.get(Line, one).translation == "EN2"  # the draft: re-review restored it unchecked


def test_first_review_leaves_lines_fluency_never_changed_unchecked(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    with ctx.Session() as db:
        for line in lines[1:]:
            row = db.get(Line, line.id)
            row.status, row.translation = "drafted", "Draft text."
            apply_qc(row, SAMPLE_CONFIG)
        db.commit()
    check = FakeCheckRunner()
    review = FakeReviewRunner({lines[1].id: {"action": "flag", "note": "n"}, lines[2].id: {"action": "restore", "note": "n"}})

    run_job(ctx, job_id, review, stage="review", check=check)

    assert check.requests == []
    with ctx.Session() as db:
        assert "rereview_check" not in db.get(Job, job_id).summary
        assert db.get(Line, lines[1].id).flags  # the first Review's flag stands, unchecked


def test_stop_skips_remaining_checks(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id, lid = _setup(ctx, lines, make_job_ctx)
    check = FakeCheckRunner()

    class StopsBeforeTheHook(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            with ctx.Session() as db:
                db.get(Job, job_id).status = "cancelled"
                db.commit()
            return result

    review = StopsBeforeTheHook({lid: {"action": "restore", "note": "n"}})
    _rereview(ctx, job_id, lid, check=check, review=review)

    assert check.requests == []
    with ctx.Session() as db:
        assert "rereview_check" not in db.get(Job, job_id).summary
        assert db.get(Line, lid).translation == FLUENCY  # unchecked restores are not applied


def _cancel(ctx, job_id):
    with ctx.Session() as db:
        db.get(Job, job_id).status = "cancelled"
        db.commit()


def _two_restores(ctx, lines, make_job_ctx):
    job_id, first = _setup(ctx, lines, make_job_ctx)
    second = lines[2].id
    _fluent(ctx, second, job_id)
    review = FakeReviewRunner({i: {"action": "restore", "note": "n"} for i in (first, second)})
    return job_id, first, second, review


def _assert_untouched_and_unrecorded(ctx, job_id, line_ids):
    with ctx.Session() as db:
        summary = db.get(Job, job_id).summary
        assert "rereview_check" not in summary
        assert [db.get(Line, i).translation for i in line_ids] == [FLUENCY] * len(line_ids)
        assert db.query(AiResponse).filter_by(stage=CHECK_STAGE, action="failed").count() == 0
        assert db.query(JobEvent).filter_by(job_id=job_id, stage=CHECK_STAGE, kind="fallback").count() == 0


def test_stop_between_checks_leaves_the_chunk_unrestored(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id, first, second, review = _two_restores(ctx, lines, make_job_ctx)

    class StopsAfterTheGroup(FakeCheckRunner):
        def translate(self, req, on_retry=None):
            self.drop = {second}  # the group leaves it out, so a one-line call is queued
            result = super().translate(req, on_retry)
            _cancel(ctx, job_id)
            return result

    check = StopsAfterTheGroup({first: {"action": "restore", "note": "n"}, second: {"action": "restore", "note": "n"}})
    _rereview(ctx, job_id, first, check=check, review=review)

    assert len(check.check_requests()) == 1
    _assert_untouched_and_unrecorded(ctx, job_id, [first, second])


def test_stop_killing_the_check_call_is_no_failed_check(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id, first, second, review = _two_restores(ctx, lines, make_job_ctx)

    class StopKillsTheCall(FakeCheckRunner):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            _cancel(ctx, job_id)
            raise RunnerError("agy was killed")

    check = StopKillsTheCall()
    _rereview(ctx, job_id, first, check=check, review=review)

    assert len(check.requests) == 1
    _assert_untouched_and_unrecorded(ctx, job_id, [first, second])


def _next_run(ctx, lines, make_job_ctx):
    """A line Fluency rewrote in a run that stopped, and the next run's job, whose first Review selects it."""
    _, lid = _setup(ctx, lines, make_job_ctx)
    return make_job_ctx(ctx, stage="draft", options={"pipeline": True}), lid


def test_first_review_of_the_next_run_checks_fluency_lines(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id, lid = _next_run(ctx, lines, make_job_ctx)
    check = FakeCheckRunner({lid: {"action": "keep", "note": "only a hedge"}})
    review = FakeReviewRunner({lid: {"action": "restore", "note": "lost a nuance"}})

    run_job(ctx, job_id, review, stage="review", check=check)

    assert len(check.check_requests()) == 1
    with ctx.Session() as db:
        assert db.get(Line, lid).translation == FLUENCY
        assert db.get(Job, job_id).summary["rereview_check"] == {"asked": 1, "kept_fluency": 1}


def test_a_resumed_pipeline_gives_first_review_the_check(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id, lid = _next_run(ctx, lines, make_job_ctx)
    check = FakeCheckRunner({lid: {"action": "keep", "note": "n"}})
    review = FakeReviewRunner({lid: {"action": "restore", "note": "n"}})

    run_pipeline(ctx, job_id, FakeRunner(), review_runner=review, escalate_runner=check)

    assert len(check.check_requests()) == 1
    with ctx.Session() as db:
        assert db.get(Line, lid).translation == FLUENCY


def test_no_quota_for_the_check_leaves_the_line_for_the_next_run(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id, lid = _next_run(ctx, lines, make_job_ctx)
    check = FakeCheckRunner(raises=RunnerError("out of quota", reason="quota"))
    review = FakeReviewRunner({lid: {"action": "restore", "note": "n"}})

    for gate in (None, QuotaGate("fallback", 60, datetime.now)):
        run_job(ctx, job_id, review, stage="review", check=check, quota=gate, finish=False)
        _assert_untouched_and_unrecorded(ctx, job_id, [lid])
    with ctx.Session() as db:
        assert db.query(AiResponse).filter_by(line_id=lid, stage="review").count() == 0  # still waits for a review
        [event, *_] = db.query(JobEvent).filter_by(job_id=job_id, stage=CHECK_STAGE, kind="info").all()
        assert "left for the next run" in event.message and event.line_ids == [lid]


def test_stop_keeps_the_answers_that_need_no_check(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id, lid = _next_run(ctx, lines, make_job_ctx)
    other = lines[2].id
    with ctx.Session() as db:
        db.get(Line, other).status = "drafted"
        db.commit()

    class StopsDuringReview(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            _cancel(ctx, job_id)
            return result

    review = StopsDuringReview({lid: {"action": "restore", "note": "n"}, other: {"action": "keep"}})
    run_job(ctx, job_id, review, stage="review", check=FakeCheckRunner())

    _assert_untouched_and_unrecorded(ctx, job_id, [lid])
    assert len(_ai(ctx, other, "review", "kept")) == 1
