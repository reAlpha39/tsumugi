from datetime import datetime, timezone

import pytest

from app.db.models import AiResponse, Job, JobEvent, Line, Project
from app.qc.rules import apply_qc
from app.translation import ladder
from app.translation.pipeline import run_pipeline, save_translation
from app.translation.runners import Reply, RunnerError, RunnerResult
from tests.fakes import FakeEscalateRunner, FakeFluencyRunner, FakeReviewRunner, FakeRunner
from tests.fixtures import SAMPLE_CONFIG

SPOT_FLAG = {"stage": "spot-check", "author": "owner", "note": "reads odd", "created_at": "2026-10-28T10:00:00Z"}
LONG = "word " * 60  # over the 46 x 3 box: a QC warning


def _accept_from(ctx, lines, start):
    with ctx.Session() as db:
        for line in lines[start:]:
            row = db.get(Line, line.id)
            row.status = "accepted"
            row.translation = "Accepted text"
            apply_qc(row, SAMPLE_CONFIG)
        db.commit()


def _drafted(ctx, line_id, text="Draft text.", flags=()):
    with ctx.Session() as db:
        line = db.get(Line, line_id)
        line.status, line.translation, line.flags = "drafted", text, [dict(f) for f in flags]
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()


def _job(make_job_ctx, ctx, **options):
    return make_job_ctx(ctx, stage="draft", options={"pipeline": True, **options})


class _KeepSecondPass(FakeReviewRunner):
    """Answers the first request from `actions`, every later one (the re-review) with keep, or with `second`."""

    def __init__(self, *args, second=None, on_second=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.second, self.on_second = second or {}, on_second

    def translate(self, req, on_retry=None):
        if not self.requests:
            return super().translate(req, on_retry)
        self.requests.append(req)
        if self.on_second:
            self.on_second()
        answers = {lid: self.second.get(lid, {}) for lid in req.line_ids}
        replies = {
            lid: Reply("", answer.get("note"), extra={"action": answer.get("action", "keep")})
            for lid, answer in answers.items()
        }
        return RunnerResult(replies, 100, 20, 5, self.model)


class _Unhelpful(FakeRunner):
    """An auto-fix runner that cannot shorten anything."""

    def translate(self, req, on_retry=None):
        self.requests.append(req)
        replies = {lid: Reply(LONG, "cannot shorten") for lid in req.line_ids}
        return RunnerResult(replies, 100, 20, 5, "fake-model")


# --- order ---------------------------------------------------------------------------------------------------


def test_stage_order_ends_with_escalate_and_the_accepted_note_is_last(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 4)  # lines 1, 2, 3 are drafted by the run
    one, two, three = (lines[i].id for i in (1, 2, 3))
    review = _KeepSecondPass(
        actions={
            one: {"action": "rewrite", "text": "overflow " * 30, "note": "make overflow"},
            three: {"action": "flag", "note": "unsure"},
        }
    )
    fluency = FakeFluencyRunner(actions={two: {"action": "rewrite", "text": "Polished line 2", "note": "polish"}})
    escalate = FakeEscalateRunner(actions={three: {"action": "keep", "note": "the scene settles it"}})

    job_id = _job(make_job_ctx, ctx)
    run_pipeline(
        ctx,
        job_id,
        FakeRunner(),
        autofix_runner=FakeRunner(),
        review_runner=review,
        fluency_runner=fluency,
        escalate_runner=escalate,
    )

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        stages = [e.stage for e in db.query(JobEvent).filter_by(job_id=job_id, kind="context").order_by(JobEvent.id)]
        assert stages == ["draft", "review", "fluency", "autofix", "review", "escalate"]
        assert [req.line_ids for req in escalate.requests] == [(three,)]
        assert job.summary["escalate"] == {"selected": 1, "kept": 1, "rewrote": 0, "flagged": 0, "blocked": 0}
        last = db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id.desc()).first()
        assert last.message == "Accepted 3 lines"
        assert [db.get(Line, i).status for i in (one, two, three)] == ["accepted"] * 3


def test_no_escalate_runner_equals_today_behavior(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)
    job_id = _job(make_job_ctx, ctx)

    run_pipeline(ctx, job_id, FakeRunner(), escalate_runner=None)

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert "escalate" not in job.summary
        assert job.summary["accepted"] == 2
        assert not any(e.stage == "escalate" for e in db.query(JobEvent).filter_by(job_id=job_id))


def test_a_flagged_line_stays_drafted_without_an_escalate_runner(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 2)
    _drafted(ctx, lines[1].id, flags=[{**SPOT_FLAG, "stage": "review"}])
    job_id = _job(make_job_ctx, ctx)

    run_pipeline(ctx, job_id, FakeRunner())

    with ctx.Session() as db:
        assert db.get(Line, lines[1].id).status == "drafted"


# --- what the stage sees -------------------------------------------------------------------------------------


def test_escalate_sees_a_flag_the_rereview_raised_and_a_qc_issue_autofix_could_not_repair(
    ctx_with_lines, make_job_ctx
):
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)
    dirty, polished = lines[1].id, lines[2].id  # `dirty` is already drafted with an overflow; line 2 is drafted
    _drafted(ctx, dirty, text=LONG)
    with ctx.Session() as db:  # this test is about Escalate seeing the flag; the re-review check would clear it
        db.get(Project, ctx.slug).check_rereview_restores = False
        db.commit()
    review = _KeepSecondPass(second={polished: {"action": "flag", "note": "the polish changed who speaks"}})
    fluency = FakeFluencyRunner(actions={polished: {"action": "rewrite", "text": "Polished.", "note": "p"}})
    escalate = FakeEscalateRunner(
        actions={dirty: {"action": "keep", "note": "fine"}, polished: {"action": "keep", "note": "fine"}}
    )

    job_id = _job(make_job_ctx, ctx)
    run_pipeline(
        ctx,
        job_id,
        FakeRunner(),
        autofix_runner=_Unhelpful(),
        review_runner=review,
        fluency_runner=fluency,
        escalate_runner=escalate,
    )

    with ctx.Session() as db:
        assert sorted(lid for req in escalate.requests for lid in req.line_ids) == sorted([dirty, polished])
        flagged_by_rereview = db.get(Line, polished)
        assert flagged_by_rereview.status == "accepted"  # its flag was cleared by the keep
        assert db.get(Line, dirty).status == "drafted"  # a keep cannot clear a QC issue
        assert db.get(Job, job_id).summary["escalate"]["selected"] == 2


# --- acceptance ----------------------------------------------------------------------------------------------


def test_a_keep_on_a_line_review_flagged_is_accepted_when_a_fluency_runner_ran(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)
    flagged, clean = lines[1].id, lines[2].id
    review = FakeReviewRunner(actions={flagged: {"action": "flag", "note": "unsure"}})
    escalate = FakeEscalateRunner(actions={flagged: {"action": "keep", "note": "the scene settles it"}})

    job_id = _job(make_job_ctx, ctx)
    run_pipeline(
        ctx,
        job_id,
        FakeRunner(),
        review_runner=review,
        fluency_runner=FakeFluencyRunner(),
        escalate_runner=escalate,
    )

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert [req.line_ids for req in review.requests] == [(flagged, clean)]  # no re-review for a keep
        line = db.get(Line, flagged)
        assert (line.status, line.flags) == ("accepted", [])
        assert db.get(Line, clean).status == "accepted"
        assert "unpolished" not in job.summary
        assert not any("awaiting polish" in e.message for e in db.query(JobEvent).filter_by(job_id=job_id))


@pytest.mark.parametrize(
    "answer",
    [{"action": "keep", "note": "the scene settles it"}, {"action": "rewrite", "text": "Fixed text.", "note": "fix"}],
    ids=["keep", "rewrite"],
)
def test_a_review_flagged_line_that_autofix_repaired_is_accepted_after_escalate_answers(
    ctx_with_lines, make_job_ctx, answer
):
    """Review flags the overflowing line, auto-fix repairs it (a revision newer than the only review answer, and
    the re-review skips flagged lines), Escalate answers: the line must end accepted, not clean and invisible."""
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 2)
    target = lines[1].id
    _drafted(ctx, target, text=LONG)
    review = FakeReviewRunner(actions={target: {"action": "flag", "note": "unsure who speaks"}})
    escalate = FakeEscalateRunner(actions={target: answer})

    job_id = _job(make_job_ctx, ctx)
    run_pipeline(
        ctx,
        job_id,
        FakeRunner(),
        autofix_runner=FakeRunner(),
        review_runner=review,
        fluency_runner=FakeFluencyRunner(),
        escalate_runner=escalate,
    )

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        line = db.get(Line, target)
        assert (line.status, line.qc_status, line.flags) == ("accepted", "clean", [])
        assert job.status == "done"
        assert job.summary["accepted"] == 1
        assert [r.stage for r in db.query(AiResponse).filter_by(line_id=target).order_by(AiResponse.id)] == [
            "review",
            "autofix",
            "escalate",
        ]


def test_without_an_escalate_runner_the_same_flagged_line_stays_drafted(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)
    flagged = lines[1].id
    review = FakeReviewRunner(actions={flagged: {"action": "flag", "note": "unsure"}})

    job_id = _job(make_job_ctx, ctx)
    run_pipeline(ctx, job_id, FakeRunner(), review_runner=review, fluency_runner=FakeFluencyRunner())

    with ctx.Session() as db:
        assert db.get(Line, flagged).status == "drafted"


def test_a_flag_answer_leaves_the_line_drafted_and_flagged(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 2)
    target = lines[1].id
    _drafted(ctx, target, flags=[{**SPOT_FLAG, "stage": "review"}])
    escalate = FakeEscalateRunner(actions={target: {"action": "flag", "note": "still ambiguous"}})

    job_id = _job(make_job_ctx, ctx)
    run_pipeline(ctx, job_id, FakeRunner(), escalate_runner=escalate)

    with ctx.Session() as db:
        line = db.get(Line, target)
        assert line.status == "drafted"
        assert [f["stage"] for f in line.flags] == ["escalate"]


def test_a_keep_on_a_line_holding_a_spot_check_flag_leaves_it_drafted_and_flagged(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 2)
    target = lines[1].id
    _drafted(ctx, target, flags=[SPOT_FLAG])
    escalate = FakeEscalateRunner(actions={target: {"action": "keep", "note": "fine as it is"}})

    job_id = _job(make_job_ctx, ctx)
    run_pipeline(ctx, job_id, FakeRunner(), escalate_runner=escalate)

    with ctx.Session() as db:
        line = db.get(Line, target)
        assert (line.status, [f["stage"] for f in line.flags]) == ("drafted", ["spot-check"])
        assert db.query(AiResponse).filter_by(line_id=target, stage="escalate", action="kept").count() == 1


def test_a_rewrite_is_not_re_reviewed_and_the_line_is_accepted(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)
    flagged = lines[1].id
    review = FakeReviewRunner(actions={flagged: {"action": "flag", "note": "wrong subject?"}})
    escalate = FakeEscalateRunner(actions={flagged: {"action": "rewrite", "text": "Fixed text.", "note": "subject"}})

    job_id = _job(make_job_ctx, ctx)
    run_pipeline(ctx, job_id, FakeRunner(), review_runner=review, escalate_runner=escalate)

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert len(review.requests) == 1  # the first pass only: nothing reviews a rewrite
        assert "rereview" not in job.summary
        line = db.get(Line, flagged)
        assert (line.translation, line.status) == ("Fixed text.", "accepted")
        assert job.summary["escalate"] == {"selected": 1, "kept": 0, "rewrote": 1, "flagged": 0, "blocked": 0}


# --- asking again --------------------------------------------------------------------------------------------


def _rewritten_once(ctx, lines, make_job_ctx):
    """Run one pipeline whose escalate rewrites a line that keeps a Spot-check flag, so it stays selectable."""
    _accept_from(ctx, lines, 1)
    target = lines[1].id
    _drafted(ctx, target, flags=[SPOT_FLAG])
    escalate = FakeEscalateRunner(actions={target: {"action": "rewrite", "text": "Rewritten.", "note": "n"}})
    run_pipeline(ctx, _job(make_job_ctx, ctx), FakeRunner(), escalate_runner=escalate)
    with ctx.Session() as db:
        line = db.get(Line, target)
        assert (line.translation, line.status, [f["stage"] for f in line.flags]) == (
            "Rewritten.",
            "drafted",
            ["spot-check"],
        )
    return target, escalate


def test_a_rewrite_that_leaves_the_line_selectable_is_not_asked_again_until_a_retranslate(
    ctx_with_lines, make_job_ctx
):
    ctx, lines = ctx_with_lines
    target, _ = _rewritten_once(ctx, lines, make_job_ctx)

    second = FakeEscalateRunner()
    second_job = _job(make_job_ctx, ctx)
    run_pipeline(ctx, second_job, FakeRunner(), escalate_runner=second)
    assert second.requests == []
    with ctx.Session() as db:
        assert db.get(Job, second_job).summary["escalate"] == {"selected": 0}

    with ctx.Session() as db:
        # Backdate the answer so the re-draft's revision (stamped now) is strictly newer whatever the clock tick.
        db.query(AiResponse).filter_by(line_id=target, stage="escalate").update(
            {"created_at": datetime(2020, 1, 1, tzinfo=timezone.utc)}
        )
        save_translation(
            db, db.get(Line, target), Reply("Fresh draft.", "n"), stage="draft", author="human", job_id=None,
            config=SAMPLE_CONFIG,
        )
        db.commit()
    third = FakeEscalateRunner(actions={target: {"action": "keep", "note": "fine"}})
    run_pipeline(ctx, _job(make_job_ctx, ctx), FakeRunner(), escalate_runner=third)
    assert [req.line_ids for req in third.requests] == [(target,)]


def test_escalate_again_asks_an_answered_line(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target, _ = _rewritten_once(ctx, lines, make_job_ctx)

    again = FakeEscalateRunner(actions={target: {"action": "keep", "note": "fine"}})
    run_pipeline(ctx, _job(make_job_ctx, ctx, escalate_again=True), FakeRunner(), escalate_runner=again)

    assert [req.line_ids for req in again.requests] == [(target,)]


# --- stop and halt -------------------------------------------------------------------------------------------


def _flagged_and_clean(ctx, lines):
    """Lines 1 and 2 hold a review flag; 3 and 4 are clean drafts that acceptance would take; 5 and 6 are accepted."""
    _accept_from(ctx, lines, 5)
    for i in (1, 2):
        _drafted(ctx, lines[i].id, flags=[{**SPOT_FLAG, "stage": "review"}])
    for i in (3, 4):
        _drafted(ctx, lines[i].id, text="Clean text")


def test_a_halt_in_the_stage_ends_failed_but_still_accepts_the_clean_drafts(ctx_with_lines, make_job_ctx, monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    ctx, lines = ctx_with_lines
    _flagged_and_clean(ctx, lines)

    class Halting(FakeEscalateRunner):
        def translate(self, req, on_retry=None):
            raise RunnerError("boom", reason="failed")

    job_id = _job(make_job_ctx, ctx)
    run_pipeline(ctx, job_id, FakeRunner(), escalate_runner=Halting())

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed"
        assert job.summary["accepted"] > 0
        assert [db.get(Line, lines[i].id).status for i in (3, 4)] == ["accepted", "accepted"]
        assert [db.get(Line, lines[i].id).status for i in (1, 2)] == ["drafted", "drafted"]
        stopped = db.query(JobEvent).filter_by(job_id=job_id, stage="escalate", kind="info")
        assert "Escalate stopped early. Finished lines are kept." in [e.message for e in stopped]
        assert not any("nothing was accepted" in e.message for e in db.query(JobEvent).filter_by(job_id=job_id))


def test_a_stop_sent_during_the_stage_ends_cancelled_and_accepts_nothing(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _flagged_and_clean(ctx, lines)
    job_id = _job(make_job_ctx, ctx)

    class Stopping(FakeEscalateRunner):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            with ctx.Session() as db:
                db.get(Job, job_id).status = "cancelled"
                db.commit()
            return result

    run_pipeline(ctx, job_id, FakeRunner(), escalate_runner=Stopping())

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "cancelled"
        assert "accepted" not in job.summary
        assert [db.get(Line, lines[i].id).status for i in (3, 4)] == ["drafted", "drafted"]
        assert any("nothing was accepted" in e.message for e in db.query(JobEvent).filter_by(job_id=job_id))


def test_a_stop_sent_during_the_rereview_ends_cancelled_and_escalate_makes_no_call(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)
    polished = lines[2].id
    job_id = _job(make_job_ctx, ctx)

    def stop():
        with ctx.Session() as db:
            db.get(Job, job_id).status = "cancelled"
            db.commit()

    review = _KeepSecondPass(on_second=stop)
    fluency = FakeFluencyRunner(actions={polished: {"action": "rewrite", "text": "Polished.", "note": "p"}})
    escalate = FakeEscalateRunner()

    run_pipeline(
        ctx, job_id, FakeRunner(), review_runner=review, fluency_runner=fluency, escalate_runner=escalate
    )

    with ctx.Session() as db:
        assert db.get(Job, job_id).status == "cancelled"
        assert len(review.requests) == 2
        assert escalate.requests == []
        assert not any(e.stage == "escalate" for e in db.query(JobEvent).filter_by(job_id=job_id))


def test_an_autofix_halt_ends_failed_with_no_escalate_event(ctx_with_lines, make_job_ctx, monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)
    for i in (1, 2):
        _drafted(ctx, lines[i].id, text=LONG)

    class Halting(FakeRunner):
        def translate(self, req, on_retry=None):
            raise RunnerError("boom", reason="failed")

    escalate = FakeEscalateRunner()
    job_id = _job(make_job_ctx, ctx)
    run_pipeline(ctx, job_id, FakeRunner(), autofix_runner=Halting(), escalate_runner=escalate)

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed"
        assert escalate.requests == []
        assert "escalate" not in job.summary
        assert not any(e.stage == "escalate" for e in db.query(JobEvent).filter_by(job_id=job_id))


def test_done_with_errors_from_the_stage_carries_over(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 2)
    _drafted(ctx, lines[1].id, flags=[{**SPOT_FLAG, "stage": "review"}])
    escalate = FakeEscalateRunner(fail=lambda req, n: "failed")

    job_id = _job(make_job_ctx, ctx)
    run_pipeline(ctx, job_id, FakeRunner(), escalate_runner=escalate)

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done_with_errors"
        assert "accepted" in job.summary  # the run still reached its acceptance pass


@pytest.mark.parametrize("chunk_size", [None, 30])
def test_escalate_groups_by_the_project_size_whatever_chunk_size_the_run_was_given(ctx_with_lines, make_job_ctx, chunk_size):
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)
    for i in (1, 2):
        _drafted(ctx, lines[i].id, flags=[{**SPOT_FLAG, "stage": "review"}])
    escalate = FakeEscalateRunner(actions={lines[i].id: {"action": "keep", "note": "fine"} for i in (1, 2)})

    kwargs = {} if chunk_size is None else {"chunk_size": chunk_size}
    run_pipeline(ctx, _job(make_job_ctx, ctx), FakeRunner(), escalate_runner=escalate, **kwargs)

    assert [req.line_ids for req in escalate.requests] == [(lines[1].id, lines[2].id)]  # one group of two
