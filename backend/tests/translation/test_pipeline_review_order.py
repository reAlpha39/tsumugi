import json

import httpx
import pytest

from app.core.config import RunnerConfig
from app.db.models import AiResponse, Job, JobEvent, Line, Revision
from app.qc.rules import apply_qc
from app.queries import needs_review_filter
from app.translation import ladder, pipeline
from app.translation.autofix import select_autofix_lines
from app.translation.pipeline import accept_clean, run_pipeline
from app.translation.runners import ApiRunner, Reply, RunnerError, RunnerResult
from tests.fakes import FakeReviewRunner, FakeRunner
from tests.fixtures import SAMPLE_CONFIG


# --- Unit tests for accept_clean ---


def test_accept_clean_unit_require_reviewed(ctx_with_lines):
    ctx, lines = ctx_with_lines
    target = lines[1]

    with ctx.Session() as db:
        line = db.get(Line, target.id)
        line.status = "drafted"
        line.translation = "Clean draft"
        line.qc_status = "clean"
        line.flags = []
        db.commit()

        # Without require_reviewed: accepted immediately
        count = accept_clean(db, {}, require_reviewed=False)
        assert count == 1
        db.refresh(line)
        assert line.status == "accepted"

        # Reset to drafted with no review AiResponse
        line.status = "drafted"
        db.commit()

        # With require_reviewed=True: unreviewed line is NOT accepted
        count = accept_clean(db, {}, require_reviewed=True)
        assert count == 0
        db.refresh(line)
        assert line.status == "drafted"

        # Add a review AiResponse
        db.add(AiResponse(line_id=line.id, stage="review", author="agent", action="kept"))
        db.commit()

        # Now require_reviewed=True accepts the line
        count = accept_clean(db, {}, require_reviewed=True)
        assert count == 1
        db.refresh(line)
        assert line.status == "accepted"

        # Flagged line is not accepted even if reviewed
        line.status = "drafted"
        line.flags = [{"stage": "review", "author": "agent", "note": "ambiguous"}]
        db.commit()
        count = accept_clean(db, {}, require_reviewed=True)
        assert count == 0
        db.refresh(line)
        assert line.status == "drafted"

        # QC dirty line is not accepted even if reviewed
        line.flags = []
        line.qc_status = "warning"
        db.commit()
        count = accept_clean(db, {}, require_reviewed=True)
        assert count == 0
        db.refresh(line)
        assert line.status == "drafted"


# --- Pipeline integration tests ---


def test_pipeline_event_stage_order_draft_review_autofix_review(ctx_with_lines, make_job_ctx):
    """Event stage order is draft, review, autofix, review."""
    ctx, lines = ctx_with_lines

    # Keep only lines 1 and 2 untranslated; lines 3..6 accepted
    with ctx.Session() as db:
        for line in lines[3:]:
            l = db.get(Line, line.id)
            l.status = "accepted"
            l.translation = "Accepted text"
            apply_qc(l, SAMPLE_CONFIG)
        db.commit()

    draft_runner = FakeRunner()

    class OrderReviewRunner(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            if len(self.requests) > 1:
                # Second pass (re-review): keep the repaired line clean
                replies = {lid: Reply(text="", note=None, extra={"action": "keep"}) for lid in req.line_ids}
                return RunnerResult(replies, 100, 20, 5, "fake-review-model")
            return super().translate(req, on_retry)

    # Review rewrites line 2 in pass 1 to cause QC overflow
    review_runner = OrderReviewRunner(
        actions={lines[2].id: {"action": "rewrite", "text": "overflow " * 30, "note": "make overflow"}}
    )
    autofix_runner = FakeRunner()  # repairs line 2 with short clean text

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(
        ctx,
        job_id,
        draft_runner,
        autofix_runner=autofix_runner,
        review_runner=review_runner,
    )

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert db.get(Line, lines[1].id).status == "accepted"
        assert db.get(Line, lines[2].id).status == "accepted"

        # Every stage emits a 'context' event when translating its chunk
        stage_sequence = [
            ev.stage
            for ev in db.query(JobEvent).filter_by(job_id=job_id, kind="context").order_by(JobEvent.id).all()
        ]

        # We should see draft -> review -> autofix -> review
        assert stage_sequence == ["draft", "review", "autofix", "review"]

        info_events = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info").all()]
        assert "Review: 2 lines, 1 kept, 1 rewritten, 0 restored, 0 flagged" in info_events
        assert any(m.startswith("Auto-fix: 1 line") for m in info_events)
        assert "Re-review: 1 line, 1 kept, 0 rewritten, 0 restored, 0 flagged" in info_events
        assert any("Accepted 2 lines" in m for m in info_events)


def test_no_review_runner_equals_today_behavior(ctx_with_lines, make_job_ctx):
    """With no review_runner the events, summary keys and acceptance equal today's (Review Focus 4)."""
    ctx, lines = ctx_with_lines

    with ctx.Session() as db:
        for line in lines[3:]:
            l = db.get(Line, line.id)
            l.status = "accepted"
            l.translation = "Accepted text"
            apply_qc(l, SAMPLE_CONFIG)
        db.commit()

    draft_runner = FakeRunner()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, draft_runner, review_runner=None)

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert "review" not in job.summary
        assert "rereview" not in job.summary
        assert "unreviewed" not in job.summary
        assert job.summary.get("accepted") == 2

        events = db.query(JobEvent).filter_by(job_id=job_id).all()
        assert not any(e.stage == "review" for e in events)
        assert not any("awaiting review" in e.message for e in events)
        assert db.get(Line, lines[1].id).status == "accepted"
        assert db.get(Line, lines[2].id).status == "accepted"


def test_second_pass_requests_only_lines_autofix_repaired(ctx_with_lines, make_job_ctx):
    """The second pass requests only lines auto-fix repaired in the job."""
    ctx, lines = ctx_with_lines

    with ctx.Session() as db:
        for line in lines[4:]:
            l = db.get(Line, line.id)
            l.status = "accepted"
            l.translation = "Accepted text"
            apply_qc(l, SAMPLE_CONFIG)
        db.commit()

    # Lines 1, 2, 3 untranslated.
    # Review pass 1: line 1 kept, line 2 and line 3 rewritten to overflow.
    class SecondPassReviewRunner(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            if len(self.requests) > 1:
                return RunnerResult({lines[2].id: Reply(text="", note=None, extra={"action": "keep"})}, 100, 20, 5, "fake-review-model")
            return super().translate(req, on_retry)

    review_runner = SecondPassReviewRunner(
        actions={
            lines[2].id: {"action": "rewrite", "text": "overflow " * 30, "note": "n2"},
            lines[3].id: {"action": "rewrite", "text": "overflow " * 30, "note": "n3"},
        }
    )

    # Custom autofix runner: fixes line 2, but leaves line 3 as overflow (kept/flagged, not fixed)
    class CustomAutofixRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            replies = {
                lines[2].id: Reply(text="Clean repaired text", note="repaired"),
                lines[3].id: Reply(text="overflow " * 30, note="could not repair"),
            }
            return RunnerResult(replies, 100, 20, 5, "fake-model")

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(
        ctx,
        job_id,
        FakeRunner(),
        autofix_runner=CustomAutofixRunner(),
        review_runner=review_runner,
    )

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert job.summary.get("autofix", {}).get("fixed") == 1
        assert job.summary.get("rereview", {}).get("selected") == 1

        # Second pass request in review_runner should contain ONLY line 2
        # pass 1 requests had lines 1, 2, 3
        # pass 2 request is the last request
        pass2_req = review_runner.requests[-1]
        assert list(pass2_req.line_ids) == [lines[2].id]


def test_stop_sent_during_review_ends_cancelled_nothing_accepted(ctx_with_lines, make_job_ctx):
    """A Stop sent during review ends cancelled, no auto-fix event, nothing accepted (Review Focus 3)."""
    ctx, lines = ctx_with_lines

    with ctx.Session() as db:
        for line in lines[3:]:
            l = db.get(Line, line.id)
            l.status = "accepted"
            l.translation = "Accepted text"
            apply_qc(l, SAMPLE_CONFIG)
        db.commit()

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    class StoppingReviewRunner(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            with ctx.Session() as db:
                j = db.get(Job, job_id)
                j.status = "cancelled"
                db.commit()
            return result

    run_pipeline(ctx, job_id, FakeRunner(), review_runner=StoppingReviewRunner())

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "cancelled"
        # No lines accepted
        assert db.get(Line, lines[1].id).status != "accepted"
        assert db.get(Line, lines[2].id).status != "accepted"
        assert db.query(Line).filter_by(status="accepted").count() == len(lines[3:])
        # No autofix events
        events = db.query(JobEvent).filter_by(job_id=job_id).all()
        assert not any(e.stage == "autofix" for e in events)
        info_events = [e.message for e in events if e.kind == "info"]
        assert any("nothing was accepted" in m for m in info_events)


def test_halt_in_review_ends_failed_nothing_accepted(ctx_with_lines, make_job_ctx, monkeypatch):
    """A halt in review ends failed, nothing accepted."""
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    ctx, lines = ctx_with_lines

    with ctx.Session() as db:
        for line in lines[3:]:
            l = db.get(Line, line.id)
            l.status = "accepted"
            l.translation = "Accepted text"
            apply_qc(l, SAMPLE_CONFIG)
        db.commit()

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    class HaltingReviewRunner(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            raise RunnerError("boom", reason="failed")

    run_pipeline(ctx, job_id, FakeRunner(), review_runner=HaltingReviewRunner())

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed"
        # Nothing accepted
        assert db.get(Line, lines[1].id).status != "accepted"
        assert db.get(Line, lines[2].id).status != "accepted"
        assert db.query(Line).filter_by(status="accepted").count() == len(lines[3:])
        events = db.query(JobEvent).filter_by(job_id=job_id).all()
        assert not any(e.stage == "autofix" for e in events)
        info_events = [e.message for e in events if e.kind == "info"]
        assert any("nothing was accepted" in m for m in info_events)


def test_repaired_line_whose_second_review_failed_stays_drafted_and_unaccepted(ctx_with_lines, make_job_ctx):
    """A repaired line whose second review failed stays drafted and unaccepted,
    and summary["unreviewed"] plus an info event name the count."""
    ctx, lines = ctx_with_lines

    with ctx.Session() as db:
        for line in lines[3:]:
            l = db.get(Line, line.id)
            l.status = "accepted"
            l.translation = "Accepted text"
            apply_qc(l, SAMPLE_CONFIG)
        db.commit()

    target_repair_id = lines[2].id

    # Review pass 1: keep line 1, rewrite line 2 to overflow
    # Review pass 2 (re-review): drop line 2 so its chunk fails
    class FailingSecondPassReviewRunner(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            if len(self.requests) > 1:
                # Re-review call: omit target_repair_id from reply
                return RunnerResult({}, 100, 20, 5, "fake-review-model")
            return super().translate(req, on_retry)

    review_runner = FailingSecondPassReviewRunner(
        actions={target_repair_id: {"action": "rewrite", "text": "overflow " * 30, "note": "make overflow"}}
    )

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(
        ctx,
        job_id,
        FakeRunner(),
        autofix_runner=FakeRunner(),
        review_runner=review_runner,
    )

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done_with_errors"
        # Line 1 was reviewed and clean: accepted
        assert db.get(Line, lines[1].id).status == "accepted"
        # Line 2 was repaired, but second review failed: stays drafted!
        l2 = db.get(Line, lines[2].id)
        assert l2.status == "drafted"
        assert l2.qc_status == "clean"

        # summary["unreviewed"] recorded
        assert job.summary.get("unreviewed") == 1

        info_events = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info").all()]
        assert "1 line awaiting review" in info_events


def test_autofix_halt_still_accepts_reviewed_clean_lines(ctx_with_lines, make_job_ctx, monkeypatch):
    """An auto-fix halt still accepts the reviewed clean lines."""
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    ctx, lines = ctx_with_lines

    with ctx.Session() as db:
        for line in lines[3:]:
            l = db.get(Line, line.id)
            l.status = "accepted"
            l.translation = "Accepted text"
            apply_qc(l, SAMPLE_CONFIG)
        db.commit()

    # Line 1: drafted clean, reviewed kept -> clean
    # Line 2: drafted clean, review rewrites to overflow -> needs autofix
    review_runner = FakeReviewRunner(
        actions={lines[2].id: {"action": "rewrite", "text": "overflow " * 30, "note": "make overflow"}}
    )

    class HaltingAutofixRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            raise RunnerError("autofix boom", reason="failed")

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(
        ctx,
        job_id,
        FakeRunner(),
        autofix_runner=HaltingAutofixRunner(),
        review_runner=review_runner,
    )

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed"
        # Reviewed clean line 1 is accepted!
        assert db.get(Line, lines[1].id).status == "accepted"
        # Line 2 was in autofix and halted: stays drafted
        assert db.get(Line, lines[2].id).status == "drafted"
        assert job.summary.get("accepted") == 1


def test_a_draft_shaped_review_reply_is_missing_not_kept(ctx_with_lines, make_job_ctx):
    """A review runner that goes through the real parse_reply and answers every line draft-shaped (no action) gets
    individual missing-id retries, then `Review failed:`; the lines stay drafted, are not accepted and are not counted kept."""
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[3:]:
            l = db.get(Line, line.id)
            l.status = "accepted"
            l.translation = "Accepted text"
            apply_qc(l, SAMPLE_CONFIG)
        db.commit()

    ids = [lines[1].id, lines[2].id]
    content = json.dumps({str(i): {"text": f"Reviewed {i}", "note": "looks fine"} for i in ids})
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    config = RunnerConfig(name="review", base_url="http://l/v1", model="m")
    review_runner = ApiRunner(config, None, httpx.MockTransport(handler))
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner(), review_runner=review_runner)

    assert len(calls) == 3  # the chunk, then each missing line alone
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done_with_errors"
        failed = db.query(JobEvent).filter_by(job_id=job_id, stage="review", kind="failed").all()
        assert failed and all(e.message.split(": ", 1)[1].startswith("Review failed:") for e in failed)
        assert sorted(i for e in failed for i in e.line_ids) == sorted(ids)
        assert job.summary["review"]["kept"] == 0
        assert db.query(AiResponse).filter_by(stage="review").count() == 0
        for i in ids:
            line = db.get(Line, i)
            assert line.status == "drafted"
            assert line.translation == f"EN{i}"  # not rewritten either
        assert job.summary["unreviewed"] == 2


def _accept_from(ctx, lines, start):
    with ctx.Session() as db:
        for line in lines[start:]:
            l = db.get(Line, line.id)
            l.status = "accepted"
            l.translation = "Accepted text"
            apply_qc(l, SAMPLE_CONFIG)
        db.commit()


def test_autofix_halt_does_not_accept_a_clean_line_whose_review_failed(ctx_with_lines, make_job_ctx, monkeypatch):
    """The halt still accepts what was reviewed, but a clean line whose review chunk failed stays drafted, and the
    info event and summary["unreviewed"] count it."""
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)

    # Line 1 is clean but its review reply is missing (its chunk fails); line 2 is rewritten into an overflow,
    # so auto-fix runs, and halts.
    review_runner = FakeReviewRunner(
        actions={lines[2].id: {"action": "rewrite", "text": "overflow " * 30, "note": "make overflow"}},
        drop={lines[1].id},
    )

    class HaltingAutofixRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            raise RunnerError("autofix boom", reason="failed")

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(
        ctx, job_id, FakeRunner(), autofix_runner=HaltingAutofixRunner(), review_runner=review_runner
    )

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed"
        l1 = db.get(Line, lines[1].id)
        assert (l1.status, l1.qc_status) == ("drafted", "clean")
        assert db.get(Line, lines[2].id).status == "drafted"
        assert job.summary["accepted"] == 0
        assert job.summary["unreviewed"] == 1
        info = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info")]
        assert "1 line awaiting review" in info


def test_a_stop_during_review_leaves_a_qc_dirty_line_for_the_next_run(ctx_with_lines, make_job_ctx):
    """With a Stop sent in the review stage, auto-fix is never queued, even though a dirty drafted line is waiting
    for it: the job ends cancelled and the line is untouched."""
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 4)
    dirty = "overflow " * 30
    with ctx.Session() as db:
        l3 = db.get(Line, lines[3].id)
        l3.status, l3.translation = "drafted", dirty
        apply_qc(l3, SAMPLE_CONFIG)
        db.commit()
        assert l3.qc_status != "clean" and l3.id in [x.id for x in select_autofix_lines(db, {})[0]]

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    class StoppingReviewRunner(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            with ctx.Session() as db:
                db.get(Job, job_id).status = "cancelled"
                db.commit()
            return result

    run_pipeline(ctx, job_id, FakeRunner(), autofix_runner=FakeRunner(), review_runner=StoppingReviewRunner())

    with ctx.Session() as db:
        assert db.get(Job, job_id).status == "cancelled"
        events = db.query(JobEvent).filter_by(job_id=job_id).all()
        assert not any(e.kind == "autofix_queued" or e.stage == "autofix" for e in events)
        l3 = db.get(Line, lines[3].id)
        assert (l3.status, l3.translation) == ("drafted", dirty)
        assert l3.qc_status != "clean"
        assert db.query(Revision).filter_by(line_id=l3.id, stage="autofix").count() == 0
        assert db.query(AiResponse).filter_by(stage="autofix").count() == 0


def test_a_stop_after_the_draft_stage_but_before_the_final_accept_accepts_nothing(
    ctx_with_lines, make_job_ctx, monkeypatch
):
    """No review runner and no QC issue, so nothing runs between the post-draft Stop check and the final accept.
    The runner cannot send the Stop there (its last call is the draft's), so the lookup of the auto-fix lines,
    the last thing run_pipeline does in that window, sets the job to cancelled once and then answers as it does."""
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    real = pipeline.select_autofix_lines

    def stop_then_select(db, scope):
        with ctx.Session() as other:
            other.get(Job, job_id).status = "cancelled"
            other.commit()
        return real(db, scope)

    monkeypatch.setattr(pipeline, "select_autofix_lines", stop_then_select)

    run_pipeline(ctx, job_id, FakeRunner())

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "cancelled"
        assert "accepted" not in job.summary
        assert db.get(Line, lines[1].id).status == "drafted"
        assert db.get(Line, lines[2].id).status == "drafted"
        assert db.query(Line).filter_by(status="accepted").count() == len(lines[3:])
        info = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info")]
        assert any("nothing was accepted" in m for m in info)
