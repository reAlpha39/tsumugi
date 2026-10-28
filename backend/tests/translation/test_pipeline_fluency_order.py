from app.db.models import AiResponse, Job, JobEvent, Line, Revision
from app.qc.rules import apply_qc
from app.queries import needs_polish_filter
from app.translation import ladder
from app.translation.pipeline import accept_clean, run_pipeline
from app.translation.runners import Reply, RunnerError, RunnerResult
from tests.fakes import FakeFluencyRunner, FakeReviewRunner, FakeRunner
from tests.fixtures import SAMPLE_CONFIG


def _accept_from(ctx, lines, start):
    with ctx.Session() as db:
        for line in lines[start:]:
            l = db.get(Line, line.id)
            l.status = "accepted"
            l.translation = "Accepted text"
            apply_qc(l, SAMPLE_CONFIG)
        db.commit()


# --- Unit tests for accept_clean with require_polished ---


def test_accept_clean_unit_require_polished(ctx_with_lines):
    """accept_clean with require_polished gates acceptance on having a fluency response."""
    ctx, lines = ctx_with_lines
    target = lines[1]

    with ctx.Session() as db:
        line = db.get(Line, target.id)
        line.status = "drafted"
        line.translation = "Clean draft"
        line.qc_status = "clean"
        line.flags = []
        db.commit()

        # Without require_polished: accepted immediately
        count = accept_clean(db, {}, require_polished=False)
        assert count == 1
        db.refresh(line)
        assert line.status == "accepted"

        # Reset to drafted with no fluency AiResponse
        line.status = "drafted"
        db.commit()

        # With require_polished=True: unpolished line is NOT accepted
        count = accept_clean(db, {}, require_polished=True)
        assert count == 0
        db.refresh(line)
        assert line.status == "drafted"

        # Add a fluency AiResponse
        db.add(AiResponse(line_id=line.id, stage="fluency", author="agent", action="kept"))
        db.commit()

        # Now require_polished=True accepts the line
        count = accept_clean(db, {}, require_polished=True)
        assert count == 1
        db.refresh(line)
        assert line.status == "accepted"

        # Flagged line is not accepted even if polished
        line.status = "drafted"
        line.flags = [{"stage": "fluency", "author": "agent", "note": "ambiguous"}]
        db.commit()
        count = accept_clean(db, {}, require_polished=True)
        assert count == 0
        db.refresh(line)
        assert line.status == "drafted"

        # QC dirty line is not accepted even if polished
        line.flags = []
        line.qc_status = "warning"
        db.commit()
        count = accept_clean(db, {}, require_polished=True)
        assert count == 0
        db.refresh(line)
        assert line.status == "drafted"


# --- Pipeline integration tests ---


def test_pipeline_event_stage_order_draft_review_fluency_autofix_rereview(ctx_with_lines, make_job_ctx):
    """Event stage order is draft, review, fluency, autofix, rereview."""
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)

    draft_runner = FakeRunner()

    # Review pass 1 rewrites line 2 to cause QC overflow
    class OrderReviewRunner(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            if len(self.requests) > 1:
                # Re-review pass: keep lines
                replies = {lid: Reply(text="", note=None, extra={"action": "keep"}) for lid in req.line_ids}
                return RunnerResult(replies, 100, 20, 5, "fake-review-model")
            return super().translate(req, on_retry)

    review_runner = OrderReviewRunner(
        actions={lines[2].id: {"action": "rewrite", "text": "overflow " * 30, "note": "make overflow"}}
    )

    # Fluency rewrites line 1 cleanly (no QC issue) and keeps line 2 as is
    fluency_runner = FakeFluencyRunner(
        actions={lines[1].id: {"action": "rewrite", "text": "Polished line 1", "note": "polished"}}
    )

    autofix_runner = FakeRunner()  # repairs line 2 with short clean text

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(
        ctx,
        job_id,
        draft_runner,
        autofix_runner=autofix_runner,
        review_runner=review_runner,
        fluency_runner=fluency_runner,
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

        # We should see draft -> review -> fluency -> autofix -> review
        assert stage_sequence == ["draft", "review", "fluency", "autofix", "review"]

        info_events = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info").all()]
        assert "Review: 2 lines, 1 kept, 1 rewritten, 0 restored, 0 flagged" in info_events
        assert "Fluency: 2 lines, 1 kept, 1 rewritten, 0 flagged" in info_events
        assert any(m.startswith("Auto-fix: 1 line") for m in info_events)
        assert "Re-review: 2 lines, 2 kept, 0 rewritten, 0 restored, 0 flagged" in info_events
        assert any("Accepted 2 lines" in m for m in info_events)


def test_no_fluency_runner_equals_today_behavior(ctx_with_lines, make_job_ctx):
    """With no fluency_runner the events, summary keys and acceptance equal today's behavior."""
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)

    draft_runner = FakeRunner()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, draft_runner, review_runner=None, fluency_runner=None)

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert "fluency" not in job.summary
        assert "unpolished" not in job.summary
        assert job.summary.get("accepted") == 2

        events = db.query(JobEvent).filter_by(job_id=job_id).all()
        assert not any(e.stage == "fluency" for e in events)
        assert not any("awaiting polish" in e.message for e in events)
        assert db.get(Line, lines[1].id).status == "accepted"
        assert db.get(Line, lines[2].id).status == "accepted"


def test_second_pass_runs_when_only_fluency_rewrote(ctx_with_lines, make_job_ctx):
    """The second pass runs when only fluency rewrote (no auto-fix repair) and takes just the lines fluency rewrote."""
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)

    class SecondPassReviewRunner(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            if len(self.requests) > 1:
                return RunnerResult(
                    {lines[2].id: Reply(text="", note=None, extra={"action": "keep"})},
                    100,
                    20,
                    5,
                    "fake-review-model",
                )
            return super().translate(req, on_retry)

    review_runner = SecondPassReviewRunner()  # pass 1 keeps both lines
    fluency_runner = FakeFluencyRunner(
        actions={lines[2].id: {"action": "rewrite", "text": "Polished text for line 2", "note": "polish"}}
    )

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(
        ctx,
        job_id,
        FakeRunner(),
        autofix_runner=FakeRunner(),
        review_runner=review_runner,
        fluency_runner=fluency_runner,
    )

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert job.summary.get("autofix") is None or job.summary.get("autofix", {}).get("fixed", 0) == 0
        assert job.summary.get("fluency", {}).get("rewrote") == 1
        assert job.summary.get("rereview", {}).get("selected") == 1

        # Second pass request in review_runner should contain ONLY line 2
        pass2_req = review_runner.requests[-1]
        assert list(pass2_req.line_ids) == [lines[2].id]

        assert db.get(Line, lines[1].id).status == "accepted"
        assert db.get(Line, lines[2].id).status == "accepted"


def test_no_review_runner_with_fluency_rewrites_no_crash_and_no_second_pass(ctx_with_lines, make_job_ctx):
    """With no review runner, fluency rewrites don't cause a second pass or crash."""
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)

    fluency_runner = FakeFluencyRunner(
        actions={lines[2].id: {"action": "rewrite", "text": "Polished text for line 2", "note": "polish"}}
    )

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(
        ctx,
        job_id,
        FakeRunner(),
        review_runner=None,
        fluency_runner=fluency_runner,
    )

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert "rereview" not in job.summary
        assert job.summary.get("fluency", {}).get("rewrote") == 1
        assert db.get(Line, lines[1].id).status == "accepted"
        assert db.get(Line, lines[2].id).status == "accepted"


def test_failed_fluency_chunk_leaves_line_unpolished_and_unaccepted(ctx_with_lines, make_job_ctx):
    """A fluency chunk that failed leaves its line unpolished and accept_clean(require_polished=True) skips it."""
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)

    fluency_runner = FakeFluencyRunner(drop={lines[2].id})

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(
        ctx,
        job_id,
        FakeRunner(),
        fluency_runner=fluency_runner,
    )

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done_with_errors"
        assert db.get(Line, lines[1].id).status == "accepted"

        l2 = db.get(Line, lines[2].id)
        assert l2.status == "drafted"
        assert l2.qc_status == "clean"

        assert job.summary.get("unpolished") == 1
        info_events = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info").all()]
        assert "1 line awaiting polish" in info_events


def test_autofix_halt_withholds_unpolished_line(ctx_with_lines, make_job_ctx, monkeypatch):
    """The auto-fix halt path also withholds the unpolished line."""
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)

    # Line 1 dropped by fluency (failed chunk).
    # Line 2 reviewed into overflow, kept by fluency, so autofix runs.
    review_runner = FakeReviewRunner(
        actions={lines[2].id: {"action": "rewrite", "text": "overflow " * 30, "note": "make overflow"}}
    )
    fluency_runner = FakeFluencyRunner(drop={lines[1].id})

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
        fluency_runner=fluency_runner,
    )

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed"
        l1 = db.get(Line, lines[1].id)
        assert (l1.status, l1.qc_status) == ("drafted", "clean")
        assert db.get(Line, lines[2].id).status == "drafted"
        assert job.summary["accepted"] == 0
        assert job.summary["unpolished"] == 1
        info = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info")]
        assert "1 line awaiting polish" in info


def test_stop_sent_during_fluency_ends_cancelled_nothing_accepted(ctx_with_lines, make_job_ctx):
    """A Stop sent during fluency ends cancelled with nothing accepted."""
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    class StoppingFluencyRunner(FakeFluencyRunner):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            with ctx.Session() as db:
                db.get(Job, job_id).status = "cancelled"
                db.commit()
            return result

    run_pipeline(ctx, job_id, FakeRunner(), fluency_runner=StoppingFluencyRunner())

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "cancelled"
        assert db.get(Line, lines[1].id).status != "accepted"
        assert db.get(Line, lines[2].id).status != "accepted"
        events = db.query(JobEvent).filter_by(job_id=job_id).all()
        assert not any(e.stage == "autofix" for e in events)
        info_events = [e.message for e in events if e.kind == "info"]
        assert any("nothing was accepted" in m for m in info_events)


def test_halt_in_fluency_ends_failed_nothing_accepted(ctx_with_lines, make_job_ctx, monkeypatch):
    """A halt in fluency ends failed with nothing accepted."""
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    class HaltingFluencyRunner(FakeFluencyRunner):
        def translate(self, req, on_retry=None):
            raise RunnerError("fluency boom", reason="failed")

    run_pipeline(ctx, job_id, FakeRunner(), fluency_runner=HaltingFluencyRunner())

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed"
        assert db.get(Line, lines[1].id).status != "accepted"
        assert db.get(Line, lines[2].id).status != "accepted"
        events = db.query(JobEvent).filter_by(job_id=job_id).all()
        assert not any(e.stage == "autofix" for e in events)
        info_events = [e.message for e in events if e.kind == "info"]
        assert any("nothing was accepted" in m for m in info_events)


def test_fluency_accepted_rewritten_goes_drafted_rereviewed_reaccepted_guard_tripped_stays_accepted(
    ctx_with_lines, make_job_ctx
):
    """Under fluency_accepted a rewritten accepted line goes drafted, is re-reviewed and accepted again,
    while a guard-tripped accepted line stays accepted throughout."""
    ctx, lines = ctx_with_lines
    _accept_from(ctx, lines, 3)

    with ctx.Session() as db:
        l1 = db.get(Line, lines[1].id)
        l1.status = "accepted"
        l1.translation = "Hello world"
        apply_qc(l1, SAMPLE_CONFIG)

        l2 = db.get(Line, lines[2].id)
        l2.status = "accepted"
        l2.translation = "Aya-san is here"
        apply_qc(l2, SAMPLE_CONFIG)
        db.commit()

    class RereviewReviewRunner(FakeReviewRunner):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            return RunnerResult(
                {lid: Reply(text="", note=None, extra={"action": "keep"}) for lid in req.line_ids},
                100,
                20,
                5,
                "fake-review-model",
            )

    review_runner = RereviewReviewRunner()

    fluency_runner = FakeFluencyRunner(
        actions={
            lines[1].id: {"action": "rewrite", "text": "Hello, world!", "note": "polish"},
            # line 2 drops -san -> guard trip
            lines[2].id: {"action": "rewrite", "text": "Aya is here", "note": "dropped san"},
        }
    )

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True, "fluency_accepted": True})
    run_pipeline(
        ctx,
        job_id,
        FakeRunner(),
        review_runner=review_runner,
        fluency_runner=fluency_runner,
    )

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"

        l1 = db.get(Line, lines[1].id)
        assert l1.status == "accepted"
        assert l1.translation == "Hello, world!"
        # Had a fluency revision
        assert db.query(Revision).filter_by(line_id=l1.id, stage="fluency").count() == 1

        l2 = db.get(Line, lines[2].id)
        assert l2.status == "accepted"
        assert l2.translation == "Aya-san is here"
        # No fluency revision because guard tripped on accepted line
        assert db.query(Revision).filter_by(line_id=l2.id, stage="fluency").count() == 0

        # Rereview was called for line 1
        assert len(review_runner.requests) == 1
        assert list(review_runner.requests[0].line_ids) == [lines[1].id]


def test_redraft_or_retranslate_makes_polished_line_unpolished_again(ctx_with_lines):
    """A re-draft or Re-translate creates a newer draft revision, making a polished line unpolished again."""
    ctx, lines = ctx_with_lines
    target = lines[1]

    with ctx.Session() as db:
        line = db.get(Line, target.id)
        line.status = "drafted"
        line.translation = "Initial draft"
        db.add(Revision(line_id=line.id, stage="draft", author="agent", text="Initial draft"))
        db.commit()

        # Add fluency response after the draft revision
        db.add(AiResponse(line_id=line.id, stage="fluency", author="agent", action="kept"))
        db.commit()

        # Query with needs_polish_filter -> line is already polished
        matches = db.query(Line).filter(Line.id == line.id, needs_polish_filter()).all()
        assert len(matches) == 0

        # Now simulate a re-draft or re-translate (newer Revision with stage="draft")
        db.add(Revision(line_id=line.id, stage="draft", author="agent", text="Re-drafted text"))
        db.commit()

        # Now needs_polish_filter -> line needs polish again!
        matches = db.query(Line).filter(Line.id == line.id, needs_polish_filter()).all()
        assert len(matches) == 1


def test_unpolished_count_takes_only_clean_lines_that_need_polish_not_those_withheld_for_review(
    ctx_with_lines, make_job_ctx
):
    """Three drafted lines: A fails its review, B fails its polish, C fails its polish and is stuck with a QC issue.
    Acceptance withholds all three, but only B is awaiting polish: A is polished, C is not clean."""
    ctx, lines = ctx_with_lines
    review_failed, polish_failed, dirty = (line.id for line in lines[1:4])
    with ctx.Session() as db:
        for line_id, text in [(review_failed, "Draft A"), (polish_failed, "Draft B"), (dirty, "overflow " * 30)]:
            line = db.get(Line, line_id)
            line.status, line.translation = "drafted", text
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()
    _accept_from(ctx, lines, 4)

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(
        ctx,
        job_id,
        FakeRunner(),
        autofix_runner=FakeRunner(drop={dirty}),  # cannot repair it
        review_runner=FakeReviewRunner(drop={review_failed}),
        fluency_runner=FakeFluencyRunner(drop={polish_failed, dirty}),
    )

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done_with_errors"
        rows = [db.get(Line, i) for i in (review_failed, polish_failed, dirty)]
        assert [(line.status, line.qc_status == "clean") for line in rows] == [
            ("drafted", True),
            ("drafted", True),
            ("drafted", False),
        ]
        assert job.summary["accepted"] == 0
        assert job.summary["unpolished"] == 1
        assert job.summary["unreviewed"] == 1
        info = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info")]
        assert "1 line awaiting polish" in info
        assert "1 line awaiting review" in info
