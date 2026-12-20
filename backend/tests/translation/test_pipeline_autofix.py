import pytest

from app.db.models import AiResponse, Job, JobEvent, Line, Revision
from app.qc.rules import apply_qc
from app.queries import needs_you_filter
from app.run_strip import strip_stages
from app.translation import ladder
from app.translation.pipeline import run_job, run_pipeline
from app.translation.runners import Reply, RunnerResult
from app.translation.speakers import SYSTEM_PREFIX
from tests.fakes import FakeRunner, FlakyRunner
from tests.fixtures import SAMPLE_CONFIG


def _flag_lines(ctx, line_ids, text="word " * 60):
    with ctx.Session() as db:
        for lid in line_ids:
            line = db.get(Line, lid)
            line.status = "drafted"
            line.translation = text
            apply_qc(line, SAMPLE_CONFIG)
            assert line.qc_status != "clean"
        db.commit()


def test_a_run_with_nothing_to_draft_repairs_flagged_lines_and_accepts_them(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    # Mark all lines drafted; lines 1 and 2 flagged with overflow, lines 3..6 clean
    with ctx.Session() as db:
        for line in lines[1:]:
            line.status = "drafted"
            line.translation = "Clean short text"
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()
    _flag_lines(ctx, [lines[1].id, lines[2].id])

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner())

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert job.summary.get("autofix") == {"selected": 2, "fixed": 2, "clean": 2, "kept": 0}
        assert db.get(Line, lines[1].id).status == "accepted"
        assert db.get(Line, lines[2].id).status == "accepted"

        info_events = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info")]
        assert "Auto-fix: 2 lines, 2 repaired (2 now clean), 0 kept as they were" in info_events
        assert any(m.startswith("Accepted ") for m in info_events)


def test_a_run_with_nothing_to_draft_or_repair_writes_no_autofix_event(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[1:]:
            line.status = "accepted"
            line.translation = "Clean text"
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner())

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        events = db.query(JobEvent).filter_by(job_id=job_id).all()
        for ev in events:
            assert ev.kind not in ("autofix_queued", "fixed", "flagged")
            assert not ev.message.startswith("Auto-fix:")


def test_the_stage_with_nothing_to_repair_writes_a_zero_count_and_no_stage(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    runner = FakeRunner()
    assert run_job(ctx, job_id, runner, stage="autofix") == "done"

    assert runner.requests == []
    with ctx.Session() as db:
        summary = db.get(Job, job_id).summary
        assert summary["autofix"] == {"selected": 0}
        assert "stage" not in summary


def test_a_run_with_nothing_to_draft_names_the_autofix_stage_and_leaves_no_draft_item(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[1:]:
            row = db.get(Line, line.id)
            row.status, row.translation = "drafted", "Clean short text"
            apply_qc(row, SAMPLE_CONFIG)
        db.commit()
    _flag_lines(ctx, [lines[1].id, lines[2].id])
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    captured = []

    class CaptureRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            if not req.system.startswith(SYSTEM_PREFIX):
                with ctx.Session() as db:
                    job = db.get(Job, job_id)
                    captured.append((job.summary.get("stage"), strip_stages(db, job)))
            return super().translate(req, on_retry)

    run_pipeline(ctx, job_id, CaptureRunner())

    stage, strip = captured[0]  # seen from inside the first auto-fix call
    assert stage == "autofix"
    assert [(s["key"], s["state"], s["done"], s["total"]) for s in strip] == [
        ("qc", "waiting", 0, None),
        ("autofix", "current", 0, 2),
    ]
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert job.summary["draft"] == {"selected": 0}
        assert job.summary["stage"] == "autofix"
        assert job.summary["autofix"]["selected"] == 2
        assert [(s["key"], s["state"]) for s in strip_stages(db, job)] == [("qc", "done"), ("autofix", "done")]


def test_the_stage_uses_the_autofix_runner_when_given(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _flag_lines(ctx, [lines[1].id])

    draft_runner = FakeRunner()
    autofix_runner = FakeRunner()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, draft_runner, autofix_runner=autofix_runner)

    assert len(autofix_runner.requests) > 0
    autofix_req_line_ids = {lid for req in autofix_runner.requests for lid in req.line_ids}
    assert lines[1].id in autofix_req_line_ids


def test_a_stop_during_the_stage_keeps_repairs_and_accepts_nothing(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _flag_lines(ctx, [lines[1].id, lines[2].id])

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    class StoppingRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            with ctx.Session() as db:
                job = db.get(Job, job_id)
                job.status = "cancelled"
                db.commit()
            return result

    run_pipeline(ctx, job_id, FakeRunner(), autofix_runner=StoppingRunner(), chunk_size=1)

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "cancelled"
        # Finished repairs are kept
        assert db.get(Line, lines[1].id).translation == f"EN{lines[1].id}"
        # Nothing accepted
        assert db.query(Line).filter_by(status="accepted").count() == 0
        info_events = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info")]
        assert any("nothing was accepted" in m for m in info_events)


def test_a_halt_inside_the_stage_ends_failed_but_still_accepts_clean_drafts(ctx_with_lines, make_job_ctx, monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    ctx, lines = ctx_with_lines
    # lines[1] is left untranslated for the draft stage (will be cleanly drafted by FakeRunner)
    # lines[2] is pre-flagged for autofix
    _flag_lines(ctx, [lines[2].id])

    draft_runner = FakeRunner()
    autofix_runner = FlakyRunner(fail=lambda req, call_no: "failed")

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, draft_runner, autofix_runner=autofix_runner)

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed"
        # Clean drafts are accepted
        assert db.get(Line, lines[1].id).status == "accepted"
        info_events = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info")]
        assert "Auto-fix stopped early. Finished repairs are kept." in info_events
        assert any("Accepted " in m for m in info_events)


def test_lines_left_unrepaired_stay_in_needs_you(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    # Mark lines[2..6] accepted so only line 1 is in question
    with ctx.Session() as db:
        for line in lines[2:]:
            line.status = "accepted"
            line.translation = "Clean text"
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()
    _flag_lines(ctx, [lines[1].id])

    class UnhelpfulRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            replies = {lid: Reply("word " * 60, "cannot shorten") for lid in req.line_ids}
            return RunnerResult(replies, 100, 20, 5, "fake-model")

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner(), autofix_runner=UnhelpfulRunner())

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert job.summary.get("autofix") == {"selected": 1, "fixed": 0, "clean": 0, "kept": 1}
        line1 = db.get(Line, lines[1].id)
        assert line1.status == "drafted"
        assert line1.qc_status != "clean"
        needs_you_ids = [l.id for l in db.query(Line).filter(needs_you_filter(db)).all()]
        assert lines[1].id in needs_you_ids
        flagged_ev = db.query(JobEvent).filter_by(job_id=job_id, kind="flagged").one()
        assert flagged_ev.decision is True
        assert flagged_ev.message == f"Kept #{lines[1].id} as it was"
        assert flagged_ev.data["note"] == "Kept the old text. Still open: Too long for box"
        info_events = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info")]
        assert "Auto-fix: 1 line, 0 repaired (0 now clean), 1 kept as they were" in info_events


def test_the_summary_is_an_autofix_event_and_counts_lines_left_untouched(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[3:]:
            line.status = "accepted"
            line.translation = "Clean text"
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()
    _flag_lines(ctx, [lines[1].id, lines[2].id])

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    autofix_runner = FakeRunner(drop={lines[2].id})  # its reply never comes: that line is neither repaired nor kept
    run_pipeline(ctx, job_id, FakeRunner(), autofix_runner=autofix_runner, chunk_size=1)

    with ctx.Session() as db:
        assert db.get(Job, job_id).status == "done_with_errors"
        info = db.query(JobEvent).filter_by(job_id=job_id, kind="info", stage="autofix").all()
        assert [e.message for e in info] == [
            "Auto-fix: 2 lines, 1 repaired (1 now clean), 0 kept as they were, 1 left untouched"
        ]


def test_the_summary_has_no_suffix_when_every_line_was_answered(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[2:]:
            line.status = "accepted"
            line.translation = "Clean text"
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()
    _flag_lines(ctx, [lines[1].id])

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner())

    with ctx.Session() as db:
        messages = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info", stage="autofix")]
        assert messages == ["Auto-fix: 1 line, 1 repaired (1 now clean), 0 kept as they were"]


def test_the_stopped_early_note_is_an_autofix_event(ctx_with_lines, make_job_ctx, monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    ctx, lines = ctx_with_lines
    _flag_lines(ctx, [lines[2].id])
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner(), autofix_runner=FlakyRunner(fail=lambda req, call_no: "failed"))

    with ctx.Session() as db:
        messages = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info", stage="autofix")]
        assert "Auto-fix stopped early. Finished repairs are kept." in messages


def test_a_draft_chunk_failure_still_ends_done_with_errors_when_the_stage_is_clean(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[3:]:
            line.status = "accepted"
            line.translation = "Clean text"
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()
    _flag_lines(ctx, [lines[2].id])  # the stage has work; lines[1] stays untranslated for the draft

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner(drop={lines[1].id}), autofix_runner=FakeRunner())

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.summary["autofix"] == {"selected": 1, "fixed": 1, "clean": 1, "kept": 0}
        assert [entry["line_ids"] for entry in job.log] == [[lines[1].id]]  # only the draft chunk failed
        assert job.status == "done_with_errors"


def test_a_line_autofix_already_kept_unchanged_is_left_out_and_logged(ctx_with_lines, make_job_ctx):
    from app.translation.autofix import kept_state

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[3:]:
            line.status = "accepted"
            line.translation = "Clean text"
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()
    _flag_lines(ctx, [lines[1].id, lines[2].id])
    with ctx.Session() as db:
        kept = db.get(Line, lines[1].id)
        db.add(AiResponse(line_id=kept.id, stage="autofix", author="r", action="flagged", note="Kept the old text.",
                          kept_state=kept_state(kept)))
        db.commit()

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    autofix_runner = FakeRunner()
    run_pipeline(ctx, job_id, FakeRunner(), autofix_runner=autofix_runner)

    with ctx.Session() as db:
        assert db.get(Job, job_id).summary["autofix"]["selected"] == 1
        assert db.get(Line, lines[1].id).translation == "word " * 60
        messages = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id)]
        assert any("left out 1 already kept with the same text and issues" in m for m in messages)
