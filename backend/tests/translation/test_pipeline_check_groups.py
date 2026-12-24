"""The pipeline asks the re-review check about groups of lines, and asks again alone about what a group leaves open."""

import pytest

from app.db.models import Job, JobEvent, Line, PromptTemplate
from app.translation import rereview_check
from app.translation.pipeline import run_job
from app.translation.rereview_check import CHECK_GROUP_STAGE, CHECK_STAGE
from app.translation.runners import RunnerError
from tests.fakes import FakeReviewRunner
from tests.translation.test_pipeline_quota import World
from tests.translation.test_pipeline_rereview_check import EARLIER, FLUENCY, FakeCheckRunner, _cancel, _fluent

RESTORE, KEEP = {"action": "restore", "note": "n"}, {"action": "keep", "note": "n"}


def disputed(ctx, lines, job_id, n):
    """`n` lines Fluency rewrote, and a re-review that restores them all."""
    with ctx.Session() as db:
        for line in lines[2:]:
            row = db.get(Line, line.id)
            row.status, row.translation = "accepted", "Accepted text."
        db.commit()
    ids = [line.id for line in lines[1:n + 1]]
    for line_id in ids:
        _fluent(ctx, line_id, job_id)
    return ids, FakeReviewRunner({i: RESTORE for i in ids})


class Run:
    def __init__(self, ctx, lines, make_job_ctx, n):
        self.ctx = ctx
        self.job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
        self.ids, self.review = disputed(ctx, lines, self.job_id, n)

    def __call__(self, check):
        return run_job(self.ctx, self.job_id, self.review, stage="review", repairs_only=True, check=check)

    def rows(self, kind):
        with self.ctx.Session() as db:
            return db.query(JobEvent).filter_by(job_id=self.job_id, stage=CHECK_STAGE, kind=kind).order_by(JobEvent.id).all()

    def events(self, kind):
        return len(self.rows(kind))

    @property
    def info_messages(self):
        return [e.message for e in self.rows("info")]

    @property
    def texts(self):
        with self.ctx.Session() as db:
            return [db.get(Line, i).translation for i in self.ids]

    @property
    def summary(self):
        with self.ctx.Session() as db:
            return db.get(Job, self.job_id).summary


@pytest.fixture
def start(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    return lambda n: Run(ctx, lines, make_job_ctx, n)


def sizes(check):
    return [len(r.line_ids) for r in check.requests]


class GroupLoses(FakeCheckRunner):
    """Leaves `lost` out of a grouped reply only."""

    lost: frozenset[int] = frozenset()

    def translate(self, req, on_retry=None):
        self.drop = set(self.lost) if len(req.line_ids) > 1 else set()
        return super().translate(req, on_retry)


def test_four_disputed_lines_make_one_call(start):
    run = start(4)
    check = FakeCheckRunner(dict(zip(run.ids, [RESTORE, KEEP, RESTORE, KEEP])))

    run(check)

    assert sizes(check) == [4]
    assert run.texts == [EARLIER, FLUENCY, EARLIER, FLUENCY]
    assert run.summary["rereview_check"] == {"asked": 4, "confirmed": 2, "kept_fluency": 2}
    assert run.events("settled") == 4 and run.events("reply") == 1


def test_two_groups_settle_every_line_once(start, monkeypatch):
    monkeypatch.setattr(rereview_check, "CHECK_GROUP_MAX", 2)
    run = start(3)
    check = FakeCheckRunner()

    run(check)

    assert sizes(check) == [2, 1] and run.summary["rereview_check"]["asked"] == 3
    with run.ctx.Session() as db:
        first, second, third = (
            rereview_check._entry(db.get(Line, i), "(English not shown)", marker="   ") for i in run.ids
        )
    grouped, alone = (r.user for r in check.requests)
    assert third in grouped and f"[#{run.ids[2]}]" not in grouped  # disputed, but in the other group
    assert first in alone and second in alone


@pytest.mark.parametrize("reason", ["failed", "timeout", "blocked", "too_long"])
def test_a_failed_group_is_asked_line_by_line(start, reason):
    run = start(3)
    check = FakeCheckRunner()
    check.fail = lambda req, n: reason if len(req.line_ids) > 1 else None

    run(check)

    assert sizes(check) == [3, 1, 1, 1] and run.summary["rereview_check"]["asked"] == 3
    assert run.info_messages == ["Verify could not settle 3 of 3 lines together: boom 1. Asking them one at a time."]
    assert run.events("fallback") == 0


def test_a_line_left_out_is_asked_again_alone(start):
    run = start(3)
    check = GroupLoses()
    check.lost = frozenset({run.ids[1]})

    run(check)

    assert [r.line_ids for r in check.requests] == [tuple(run.ids), (run.ids[1],)]
    assert "1 of 3 lines together: no valid answer for these lines." in run.info_messages[0]
    assert run.summary["rereview_check"] == {"asked": 3, "kept_fluency": 3}


def test_an_empty_group_answer_is_asked_line_by_line(start):
    run = start(3)
    check = GroupLoses()
    check.lost = frozenset(run.ids)

    run(check)

    assert sizes(check) == [3, 1, 1, 1]


def test_a_line_that_also_fails_alone_takes_the_reviews_answer(start):
    run = start(2)

    run(FakeCheckRunner(raises=RunnerError("boom")))

    assert run.texts == [EARLIER] * 2 and run.events("fallback") == 2
    assert run.summary["rereview_check"] == {"asked": 2, "failed": 2}


def test_stop_killing_a_group_call_restores_nothing(start):
    run = start(3)

    class StopKillsTheCall(FakeCheckRunner):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            _cancel(run.ctx, run.job_id)
            raise RunnerError("agy was killed")

    check = StopKillsTheCall()
    run(check)

    assert sizes(check) == [3] and run.texts == [FLUENCY] * 3 and "rereview_check" not in run.summary


def test_a_group_that_completes_after_stop_is_applied(start):
    run = start(2)

    class StopsDuringTheCall(FakeCheckRunner):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            _cancel(run.ctx, run.job_id)
            return result

    run(StopsDuringTheCall({i: RESTORE for i in run.ids}))

    assert run.texts == [EARLIER] * 2 and run.summary["rereview_check"] == {"asked": 2, "confirmed": 2}


def test_no_quota_for_a_group_makes_no_single_calls(start):
    run = start(3)
    check = FakeCheckRunner()
    check.fail = lambda req, n: "quota"

    run(check)

    assert sizes(check) == [3] and run.texts == [FLUENCY] * 3
    assert "left for the next run" in run.info_messages[0]


def test_no_quota_on_the_retry_keeps_the_settled_lines(start):
    run = start(3)
    check = GroupLoses({i: RESTORE for i in run.ids})
    check.lost = frozenset({run.ids[2]})
    check.fail = lambda req, n: "quota" if len(req.line_ids) == 1 else None

    run(check)

    assert run.texts == [EARLIER, EARLIER, FLUENCY]
    assert run.summary["rereview_check"] == {"asked": 2, "confirmed": 2}


def test_a_quota_wait_resends_the_group_unchanged(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    w = World(ctx, make_job_ctx, monkeypatch)
    _, review = disputed(ctx, lines, w.job_id, 3)

    class OutOnce(FakeCheckRunner):
        def translate(self, req, on_retry=None):
            if not self.requests:
                self.requests.append(req)
                raise RunnerError("out of quota", reason="quota", reset_s=60)
            return super().translate(req, on_retry)

    check = OutOnce()
    w.run(review, stage="review", repairs_only=True, check=check)

    assert check.requests[0] == check.requests[1] and sizes(check) == [3, 3]


def test_each_call_uses_the_template_for_its_size(start, monkeypatch):
    monkeypatch.setattr(rereview_check, "CHECK_GROUP_MAX", 2)
    run = start(3)
    with run.ctx.Session() as db:
        for stage, system in ((CHECK_STAGE, "ONE"), (CHECK_GROUP_STAGE, "MANY")):
            db.query(PromptTemplate).filter_by(stage=stage, is_active=True).one().system_prompt = system
        db.commit()
    check = FakeCheckRunner()

    run(check)

    assert [r.system for r in check.requests] == ["MANY", "ONE"]


def test_an_owner_edit_during_a_group_call_is_kept(start):
    run = start(2)

    class OwnerEdits(FakeCheckRunner):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            with run.ctx.Session() as db:
                line = db.get(Line, run.ids[0])
                line.status, line.translation = "approved", "Owner."
                db.commit()
            return result

    run(OwnerEdits({i: RESTORE for i in run.ids}))

    assert run.texts == ["Owner.", EARLIER]
