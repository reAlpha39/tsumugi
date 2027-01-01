from datetime import datetime

import pytest
from sqlalchemy import func

from app.db.models import AiResponse, Job, JobEvent, Line, Project, Revision
from app.qc.rules import apply_qc
from app.run_strip import strip_stages
from app.translation.pipeline import run_job, run_pipeline
from app.translation.runners import Reply, RunnerResult
from app.translation.speakers import SYSTEM_PREFIX
from tests.fakes import FakeEscalateRunner, FakeFluencyRunner, FakeReviewRunner, FakeRunner
from tests.fixtures import SAMPLE_CONFIG


def _draft_lines(ctx, line_ids, text="Draft text"):
    with ctx.Session() as db:
        for lid in line_ids:
            line = db.get(Line, lid)
            line.status = "drafted"
            line.translation = text
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()


def test_review_events_rows_and_summary_for_keep_rewrite_flag(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    # Select 4 lines
    target_ids = [lines[1].id, lines[2].id, lines[3].id, lines[4].id]
    _draft_lines(ctx, target_ids, text="Original draft")

    # Mark remaining lines accepted so they are not selected
    with ctx.Session() as db:
        for line in lines[5:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    actions = {
        lines[1].id: {"action": "keep", "note": "accurate"},
        lines[2].id: {"action": "rewrite", "text": "Rewritten text", "note": "dropped meaning"},
        lines[3].id: {"action": "flag", "note": "ambiguous subject"},
        lines[4].id: {"action": "keep"},  # keep with no note
    }
    runner = FakeReviewRunner(actions=actions)
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    outcome = run_job(ctx, job_id, runner, stage="review")
    assert outcome == "done"

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        # Summary and info event
        assert job.summary.get("review") == {"selected": 4, "kept": 2, "rewrote": 1, "restored": 0, "flagged": 1}
        info_events = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info", stage="review")]
        assert "Review: 4 lines, 2 kept, 1 rewritten, 0 restored, 1 flagged" in info_events

        # Rows check
        # Line 1: kept
        l1 = db.get(Line, lines[1].id)
        assert l1.translation == "Original draft"
        assert l1.status == "drafted"
        assert db.query(Revision).filter_by(line_id=lines[1].id, stage="review").count() == 0
        r1 = db.query(AiResponse).filter_by(line_id=lines[1].id, stage="review").one()
        assert r1.action == "kept" and r1.note == "accurate" and r1.revision_id is None

        # Line 2: rewrote
        l2 = db.get(Line, lines[2].id)
        assert l2.translation == "Rewritten text"
        assert l2.status == "drafted"
        rev2 = db.query(Revision).filter_by(line_id=lines[2].id, stage="review").one()
        assert rev2.text == "Rewritten text"
        r2 = db.query(AiResponse).filter_by(line_id=lines[2].id, stage="review").one()
        assert r2.action == "rewrote" and r2.note == "dropped meaning" and r2.revision_id == rev2.id

        # Line 3: flagged
        l3 = db.get(Line, lines[3].id)
        assert l3.translation == "Original draft"
        assert l3.status == "drafted"
        assert any(f.get("stage") == "review" and f.get("note") == "ambiguous subject" for f in (l3.flags or []))
        assert db.query(Revision).filter_by(line_id=lines[3].id, stage="review").count() == 0
        r3 = db.query(AiResponse).filter_by(line_id=lines[3].id, stage="review").one()
        assert r3.action == "flagged" and r3.note == "ambiguous subject" and r3.revision_id is None

        # Line 4: kept with no note
        l4 = db.get(Line, lines[4].id)
        assert l4.translation == "Original draft"
        r4 = db.query(AiResponse).filter_by(line_id=lines[4].id, stage="review").one()
        assert r4.action == "kept" and r4.note is None

        # Events check
        rewrote_ev = db.query(JobEvent).filter_by(job_id=job_id, kind="rewrote").one()
        assert rewrote_ev.decision is True
        assert rewrote_ev.message == f"Rewrote #{lines[2].id}"
        assert rewrote_ev.line_ids == [lines[2].id]
        assert rewrote_ev.data["diff"] == {"before": "Original draft", "after": "Rewritten text"}
        assert rewrote_ev.data["note"] == "dropped meaning"

        flagged_ev = db.query(JobEvent).filter_by(job_id=job_id, kind="flagged").one()
        assert flagged_ev.decision is True
        assert flagged_ev.message == f"Flagged #{lines[3].id}"
        assert flagged_ev.line_ids == [lines[3].id]
        assert flagged_ev.data["note"] == "ambiguous subject"

        context_ev = db.query(JobEvent).filter_by(job_id=job_id, kind="context", stage="review").one()
        assert "lines before" in context_ev.message
        assert not context_ev.message.startswith("Context: 0 lines before, 0 after")


def test_repairs_only_writes_rereview_summary_and_info_event(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _draft_lines(ctx, [lines[1].id, lines[2].id], text="Repaired text")

    # Mark remaining lines accepted so they are not candidates
    with ctx.Session() as db:
        for line in lines[3:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    # Simulate autofix repairing line 1 in this job
    with ctx.Session() as db:
        db.add(AiResponse(job_id=job_id, line_id=lines[1].id, stage="autofix", author="test", action="fixed"))
        db.commit()

    actions = {lines[1].id: {"action": "keep", "note": "looks good"}}
    runner = FakeReviewRunner(actions=actions)

    outcome = run_job(ctx, job_id, runner, stage="review", repairs_only=True)
    assert outcome == "done"

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.summary.get("rereview") == {"selected": 1, "kept": 1, "rewrote": 0, "restored": 0, "flagged": 0}
        info_events = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info", stage="review")]
        assert "Re-review: 1 line, 1 kept, 0 rewritten, 0 restored, 0 flagged" in info_events

        # Only line 1 was requested, line 2 was not repaired in this job
        assert [req.line_ids for req in runner.requests] == [(lines[1].id,)]


def test_chunk_numbers_continue_the_jobs(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    # Run draft first (1 chunk)
    run_job(ctx, job_id, FakeRunner(), finish=False, stage="draft")

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.chunks_total == 1

    # Run review stage (chunk_size=6 covers the 6 drafted lines in 1 chunk)
    runner = FakeReviewRunner()
    run_job(ctx, job_id, runner, stage="review", chunk_size=10)

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.chunks_total == 2
        sent_events = db.query(JobEvent).filter_by(job_id=job_id, kind="chunk_sent").order_by(JobEvent.id).all()
        assert len(sent_events) == 2
        assert "Chunk 2 of 2 sent:" in sent_events[1].message
        assert sent_events[1].data["chunk_index"] == 2
        assert sent_events[1].data["chunks_total"] == 2


def test_a_line_approved_while_its_chunk_is_out_is_untouched(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _draft_lines(ctx, [target_id], text="Draft before approve")

    # Mark other lines accepted
    with ctx.Session() as db:
        for line in lines[2:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    class ApprovingRunner(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db:
                line = db.get(Line, target_id)
                line.status = "approved"
                db.commit()
            return super().translate(req, on_retry)

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    runner = ApprovingRunner(actions={target_id: {"action": "rewrite", "text": "Rewritten!", "note": "rewrite"}})

    run_job(ctx, job_id, runner, stage="review")

    with ctx.Session() as db:
        line = db.get(Line, target_id)
        assert line.status == "approved"
        assert line.translation == "Draft before approve"
        assert db.query(Revision).filter_by(line_id=target_id, stage="review").count() == 0
        assert db.query(AiResponse).filter_by(line_id=target_id, stage="review").count() == 0
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="rewrote").count() == 0


def test_a_line_edited_while_its_chunk_is_out_is_untouched(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _draft_lines(ctx, [target_id], text="Draft before edit")

    with ctx.Session() as db:
        for line in lines[2:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    class EditingRunner(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db:
                line = db.get(Line, target_id)
                line.translation = "Human hand edit"
                db.commit()
            return super().translate(req, on_retry)

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    runner = EditingRunner(actions={target_id: {"action": "rewrite", "text": "Rewritten!", "note": "rewrite"}})

    run_job(ctx, job_id, runner, stage="review")

    with ctx.Session() as db:
        line = db.get(Line, target_id)
        assert line.translation == "Human hand edit"
        assert db.query(Revision).filter_by(line_id=target_id, stage="review").count() == 0
        assert db.query(AiResponse).filter_by(line_id=target_id, stage="review").count() == 0
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="rewrote").count() == 0


def test_a_missing_id_is_retried_once_then_review_failed_in_event_and_log(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _draft_lines(ctx, [target_id])

    with ctx.Session() as db:
        for line in lines[2:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    runner = FakeReviewRunner(drop={target_id})
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    outcome = run_job(ctx, job_id, runner, stage="review")
    assert outcome == "done_with_errors"

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        # Retried once
        retry_events = db.query(JobEvent).filter_by(job_id=job_id, kind="retry").all()
        assert len(retry_events) == 1
        assert retry_events[0].data["reason"] == "missing ids"

        # Failed event and log entry start with "Review failed: "
        assert len(job.log) == 1
        assert job.log[0]["line_ids"] == [target_id]
        assert job.log[0]["error"].startswith("Review failed: ")

        fail_event = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").one()
        assert fail_event.line_ids == [target_id]
        assert fail_event.data["note"].startswith("Review failed: ")
        assert "Review failed: " in fail_event.message


def test_a_runner_error_fails_its_chunk_with_review_failed(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _draft_lines(ctx, [target_id], text="Original text")

    with ctx.Session() as db:
        for line in lines[2:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    runner = FakeReviewRunner(fail=lambda req, n: "failed")
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    outcome = run_job(ctx, job_id, runner, stage="review")
    assert outcome == "done_with_errors"

    with ctx.Session() as db:
        line = db.get(Line, target_id)
        assert line.translation == "Original text"
        job = db.get(Job, job_id)
        assert len(job.log) >= 1
        assert job.log[0]["line_ids"] == [target_id]
        assert job.log[0]["error"].startswith("Review failed: ")

        fail_event = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").one()
        assert fail_event.data["note"].startswith("Review failed: ")


def test_a_chunk_whose_source_stops_parsing_fails_as_reimport_needed_not_review_failed(
    ctx_with_lines, make_job_ctx
):
    ctx, lines = ctx_with_lines
    ruby_id, other_id = lines[1].id, lines[2].id
    _draft_lines(ctx, [ruby_id, other_id], text="Draft before parse error")

    with ctx.Session() as db:
        for line in lines[3:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="paused")

    def change_settings(_):
        with ctx.Session() as db:
            db.query(Project).one().parser_config = {**SAMPLE_CONFIG.to_dict(), "skip_blocks": [["ruby", "endruby"]]}
            db.get(Job, job_id).status = "running"
            db.commit()

    runner = FakeReviewRunner()
    outcome = run_job(ctx, job_id, runner, stage="review", chunk_size=1, sleep=change_settings)
    assert outcome == "done_with_errors"

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        # Ruby chunk failed with Re-import needed, NOT prefixed with Review failed:
        entry = next(e for e in job.log if ruby_id in e["line_ids"])
        assert entry["error"].startswith("Re-import needed:")
        assert not entry["error"].startswith("Review failed:")

        failed_events = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").all()
        failed = next(e for e in failed_events if ruby_id in e.line_ids)
        assert failed.data["note"].startswith("Re-import needed:")
        assert not failed.data["note"].startswith("Review failed:")


def test_nothing_selected_makes_no_call_and_no_event(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    # Mark all lines accepted
    with ctx.Session() as db:
        for line in lines:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    runner = FakeReviewRunner()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    outcome = run_job(ctx, job_id, runner, stage="review")
    assert outcome == "done"
    assert len(runner.requests) == 0

    with ctx.Session() as db:
        assert db.query(JobEvent).filter_by(job_id=job_id, stage="review").count() == 0
        job = db.get(Job, job_id)
        assert job.summary.get("review") == {"selected": 0}


def test_a_second_review_with_nothing_repaired_writes_a_zero_rereview_and_keeps_the_summary(
    ctx_with_lines, make_job_ctx
):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    kept = {"files": {"a.ks": 3}, "draft": {"selected": 3}, "stage": "autofix"}
    with ctx.Session() as db:
        db.get(Job, job_id).summary = kept
        db.commit()

    runner = FakeReviewRunner()
    run_job(ctx, job_id, runner, stage="review", repairs_only=True)

    assert runner.requests == []
    with ctx.Session() as db:
        summary = db.get(Job, job_id).summary
        assert summary.get("rereview") == {"selected": 0}
        assert "review" not in summary
        assert {key: summary[key] for key in kept} == kept


def test_a_review_that_selects_no_lines_leaves_no_review_item(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:  # everything accepted: nothing to draft, and review_accepted is off
        for line in lines:
            row = db.get(Line, line.id)
            row.status, row.translation = "accepted", "Accepted text"
        db.commit()

    review_runner = FakeReviewRunner()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True, "review": True})
    run_pipeline(ctx, job_id, FakeRunner(), review_runner=review_runner)

    assert review_runner.requests == []
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert job.summary["draft"] == {"selected": 0}
        assert job.summary["review"] == {"selected": 0}
        assert job.summary["stage"] == "draft"  # the stage never started, so the marker stays where it was
        assert "autofix" not in job.summary and "rereview" not in job.summary
        assert [s["key"] for s in strip_stages(db, job)] == ["qc"]  # no Draft 0 of 0 and no Review 0 of 0


def test_distinct_line_counting_in_files_summary_across_stages(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _draft_lines(ctx, [target_id])
    # Mark other lines accepted
    with ctx.Session() as db:
        for line in lines[2:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    # Run review stage on target_id
    runner = FakeReviewRunner(actions={target_id: {"action": "keep"}})
    run_job(ctx, job_id, runner, finish=False, stage="review")

    path = "scenario/first.ks"
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.summary["files"][path] == 1

    # Now flag target_id and run autofix in the same job
    with ctx.Session() as db:
        line = db.get(Line, target_id)
        line.translation = "Too long text " * 20
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()

    autofix_runner = FakeRunner()
    run_job(ctx, job_id, autofix_runner, finish=False, stage="autofix")

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        # target_id already has an AiResponse from review, so autofix must not double-count it
        assert job.summary["files"][path] == 1


def test_a_line_whose_review_failed_counts_once_when_escalate_takes_it(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target = lines[1].id
    with ctx.Session() as db:
        for line in db.query(Line).filter(Line.id != target):
            line.status, line.translation = "accepted", "Accepted text"
        line = db.get(Line, target)
        line.status, line.translation = "drafted", "Too long text " * 20
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    failing = FakeReviewRunner(fail=lambda request, n: "invalid")
    run_job(ctx, job_id, failing, finish=False, stage="review", sleep=lambda s: None)
    escalate = FakeEscalateRunner()
    run_job(ctx, job_id, escalate, finish=False, stage="escalate", sleep=lambda s: None)

    assert failing.requests and [i for request in escalate.requests for i in request.line_ids] == [target]
    with ctx.Session() as db:
        assert db.get(Job, job_id).summary["files"] == {"scenario/first.ks": 1}


def test_each_stage_records_its_lines_per_file_and_where_its_answers_start(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _draft_lines(ctx, [target_id])
    with ctx.Session() as db:
        for line in lines[2:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()
        before = db.query(func.max(AiResponse.id)).scalar() or 0

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job_id, FakeReviewRunner(actions={target_id: {"action": "keep"}}), finish=False, stage="review")

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.summary["stage_files"] == {"scenario/first.ks": 1}
        assert job.summary["stage_after"] == before
        assert job.summary["stage_starts"] == {"review": before}
        assert db.query(AiResponse).filter(AiResponse.job_id == job_id, AiResponse.id > before).count() == 1


@pytest.mark.parametrize(
    "fail",
    [
        lambda req, n: "blocked" if n <= 2 else None,  # the blocked-prompt ladder rebuilds the request
        lambda req, n: "failed" if len(req.line_ids) > 1 else None,  # the unchanged retry, then the split
    ],
    ids=["blocked ladder", "retry and split"],
)
def test_every_request_the_stage_builds_keeps_the_review_hint(ctx_with_lines, make_job_ctx, fail):
    ctx, lines = ctx_with_lines
    _draft_lines(ctx, [lines[1].id, lines[2].id])
    with ctx.Session() as db:
        for line in lines[3:]:
            line.status = "accepted"
            line.translation = "Accepted text"
        db.commit()

    runner = FakeReviewRunner(fail=fail)
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    run_job(ctx, job_id, runner, stage="review")

    assert len(runner.requests) > 2
    assert all(req.review for req in runner.requests)


def test_pipeline_records_stage_and_draft_selected_across_all_stages(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    # Target lines: lines[1] and lines[2]
    target_ids = [lines[1].id, lines[2].id]
    # Mark remaining lines accepted
    with ctx.Session() as db:
        for line in lines[3:]:
            l = db.get(Line, line.id)
            l.status = "accepted"
            l.translation = "Accepted text"
        db.commit()

    captured_stages = []
    captured_draft_summary = []

    def capture(stage_name, job_id):
        with ctx.Session() as db:
            j = db.get(Job, job_id)
            captured_stages.append((stage_name, j.summary.get("stage")))
            if stage_name == "draft":
                captured_draft_summary.append(j.summary.get("draft"))

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    class CustomDraftRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            if req.system.startswith(SYSTEM_PREFIX):
                return super().translate(req, on_retry)
            capture("draft", job_id)
            replies = {
                lines[1].id: Reply(text="overflow " * 30, note="draft 1"),
                lines[2].id: Reply(text="Clean text", note="draft 2"),
            }
            return RunnerResult(replies, 100, 20, 5, "fake-model")

    class CustomAutofixRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            capture("autofix", job_id)
            replies = {
                lines[1].id: Reply(text="Fixed clean text", note="fixed overflow"),
            }
            return RunnerResult(replies, 100, 20, 5, "fake-model")

    class CustomReviewRunner(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            if len(self.requests) == 0:
                capture("review", job_id)
            else:
                capture("rereview", job_id)
            return super().translate(req, on_retry)

    draft_runner = CustomDraftRunner()
    autofix_runner = CustomAutofixRunner()
    review_runner = CustomReviewRunner(
        actions={
            lines[1].id: {"action": "keep"},
            lines[2].id: {"action": "keep"},
        }
    )

    run_pipeline(
        ctx,
        job_id,
        draft_runner,
        autofix_runner=autofix_runner,
        review_runner=review_runner,
    )

    # Verify captured stages during each runner call
    assert captured_stages == [
        ("draft", "draft"),
        ("review", "review"),
        ("autofix", "autofix"),
        ("rereview", "rereview"),
    ]
    assert captured_draft_summary == [{"selected": 2}]

    # Verify Job.summary survives to the end of the run
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert job.summary.get("stage") == "rereview"
        assert job.summary.get("draft") == {"selected": 2}
        assert job.summary.get("review", {}).get("selected") == 2
        assert job.summary.get("autofix", {}).get("selected") == 1
        assert job.summary.get("rereview", {}).get("selected") == 1


def test_pipeline_draft_stage_summary_and_stage_survives(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[3:]:
            l = db.get(Line, line.id)
            l.status = "accepted"
            l.translation = "Accepted text"
        db.commit()

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    captured = []

    class StageCaptureRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            if req.system.startswith(SYSTEM_PREFIX):
                return super().translate(req, on_retry)
            with ctx.Session() as db:
                j = db.get(Job, job_id)
                captured.append((j.summary.get("stage"), j.summary.get("draft")))
            return super().translate(req, on_retry)

    run_pipeline(ctx, job_id, StageCaptureRunner())

    assert captured == [("draft", {"selected": 2})]

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert job.summary.get("stage") == "draft"
        assert job.summary.get("draft") == {"selected": 2}


def _run_restore_pipeline(ctx, lines, make_job_ctx, *, accepted=False, dirty=False):
    target = lines[1].id
    original = "日本語" if dirty else "Original meaning."
    _draft_lines(ctx, [target], text=original)
    with ctx.Session() as db:
        line = db.get(Line, target)
        line.status = "accepted" if accepted else "drafted"
        for other in lines[2:]:
            db.get(Line, other.id).status = "approved"
        db.add(Revision(
            line_id=target, stage="draft", author="test", text=original, created_at=datetime(2020, 1, 1)
        ))
        db.commit()

    class Fluency(FakeFluencyRunner):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db:
                for answer in db.query(AiResponse).filter_by(line_id=target, stage="review"):
                    answer.created_at = datetime(2020, 1, 2)
                db.commit()
            return super().translate(req, on_retry)

    class Review(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            if self.requests:
                with ctx.Session() as db:
                    for revision in db.query(Revision).filter_by(line_id=target, stage="fluency"):
                        revision.created_at = datetime(2020, 1, 3)
                    for answer in db.query(AiResponse).filter_by(line_id=target, stage="fluency"):
                        answer.created_at = datetime(2020, 1, 3)
                    db.commit()
                self.actions[target] = {"action": "restore", "note": "Meaning changed"}
            return super().translate(req, on_retry)

    options = {"pipeline": True}
    if accepted:
        options.update(fluency_accepted=True, review_accepted=True, review_again=True)
    job_id = make_job_ctx(ctx, stage="draft", options=options)
    fluency = Fluency(actions={target: {"action": "rewrite", "text": "Polished text.", "note": "polish"}})
    run_pipeline(ctx, job_id, FakeRunner(), review_runner=Review(), fluency_runner=fluency)
    return target, original, job_id


def test_a_fluency_change_the_rereview_restores_is_accepted(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target, original, job_id = _run_restore_pipeline(ctx, lines, make_job_ctx)
    with ctx.Session() as db:
        line = db.get(Line, target)
        assert (line.status, line.translation) == ("accepted", original)
        event = db.query(JobEvent).filter_by(job_id=job_id, kind="restored").one()
        assert event.decision is True
        assert event.message == f"Restored #{target} to the text from before Fluency"
        assert event.line_ids == [target]
        assert event.data["diff"] == {"before": "Polished text.", "after": original}
        assert event.data["note"] == "Meaning changed"
        assert db.get(Job, job_id).summary["rereview"]["restored"] == 1
        messages = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, stage="review", kind="info")]
        assert "Re-review: 1 line, 0 kept, 0 rewritten, 1 restored, 0 flagged" in messages


def test_a_restored_accepted_line_is_accepted_again(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target, original, job_id = _run_restore_pipeline(ctx, lines, make_job_ctx, accepted=True)
    with ctx.Session() as db:
        assert (db.get(Line, target).status, db.get(Line, target).translation) == ("accepted", original)
        assert db.get(Job, job_id).summary["rereview"]["restored"] == 1


def test_a_qc_dirty_restore_stays_drafted(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target, original, job_id = _run_restore_pipeline(ctx, lines, make_job_ctx, dirty=True)
    with ctx.Session() as db:
        line = db.get(Line, target)
        assert (line.status, line.translation) == ("drafted", original)
        assert line.qc_status != "clean"
        assert db.get(Job, job_id).summary["rereview"]["restored"] == 1


def test_review_again_reaches_the_request_and_the_save(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target = lines[1].id
    _draft_lines(ctx, [target], text="B")
    with ctx.Session() as db:
        db.get(Line, target).status = "accepted"
        for other in lines[2:]:
            db.get(Line, other.id).status = "approved"
        db.add(Revision(line_id=target, stage="draft", author="test", text="A", created_at=datetime(2020, 1, 1)))
        db.add(Revision(line_id=target, stage="fluency", author="test", text="B", created_at=datetime(2020, 1, 2)))
        db.add(AiResponse(
            line_id=target, stage="review", author="test", action="kept", note="ok", created_at=datetime(2020, 1, 3)
        ))
        db.commit()

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True, "review_accepted": True, "review_again": True})
    review = FakeReviewRunner(actions={target: {"action": "restore", "note": "Meaning changed"}})
    run_pipeline(ctx, job_id, FakeRunner(), review_runner=review)

    assert '"earlier": "A"' in review.requests[0].user
    with ctx.Session() as db:
        line = db.get(Line, target)
        assert (line.status, line.translation) == ("accepted", "A")
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="restored").count() == 1
