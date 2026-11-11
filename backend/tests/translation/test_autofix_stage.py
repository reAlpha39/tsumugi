import json

import pytest

from app.characters import resolve_speakers
from app.db.models import AiResponse, Character, Job, JobEvent, Line, Project, Revision, ScriptFile
from app.qc.rules import apply_qc
from app.translation.pipeline import run_job
from app.translation.runners import Reply, RunnerError, RunnerResult
from tests.fakes import FakeRunner, FlakyRunner
from tests.fixtures import SAMPLE_CONFIG


def kinds(db, job_id, stage=None):
    query = db.query(JobEvent).filter_by(job_id=job_id)
    if stage:
        query = query.filter_by(stage=stage)
    return [e.kind for e in query.order_by(JobEvent.id)]


def _lines_of(req):
    """The lines JSON of an autofix prompt."""
    return json.loads(req.user.split("Lines:\n")[1].split("\n\nReply with")[0])


def _flag_lines(ctx, line_ids, text="Too long text …"):
    with ctx.Session() as db:
        for lid in line_ids:
            line = db.get(Line, lid)
            line.status = "drafted"
            line.translation = text
            apply_qc(line, SAMPLE_CONFIG)
            assert line.qc_status != "clean"
        db.commit()


def test_the_stage_repairs_flagged_lines_and_writes_its_events(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    _flag_lines(ctx, [lines[1].id, lines[2].id])
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    runner = FakeRunner()
    run_job(ctx, job_id, runner, stage="autofix")

    with ctx.Session() as db:
        autofix_kinds = kinds(db, job_id, stage="autofix")
        assert autofix_kinds == ["autofix_queued", "chunk_sent", "context", "reply", "fixed", "fixed"]
        assert kinds(db, job_id) == ["autofix_queued", "chunk_sent", "context", "reply", "fixed", "fixed", "qc"]
        context = db.query(JobEvent).filter_by(job_id=job_id, kind="context").one()
        assert context.message.endswith(f"prompt ~{runner.requests[0].estimated_prompt_tokens:,} tokens")
        assert context.data["prompt_tokens_estimate"] == runner.requests[0].estimated_prompt_tokens

        fixed_events = db.query(JobEvent).filter_by(job_id=job_id, kind="fixed").order_by(JobEvent.id).all()
        assert len(fixed_events) == 2
        for ev in fixed_events:
            assert ev.decision is True
            assert "diff" in ev.data
            assert ev.data["diff"]["before"] == "Too long text …"
            assert ev.data["diff"]["after"].startswith("EN")
            assert "cleared" in ev.data

        revs = db.query(Revision).filter(Revision.line_id.in_([lines[1].id, lines[2].id])).all()
        assert len(revs) == 2
        assert all(r.stage == "autofix" for r in revs)

        qc_event = db.query(JobEvent).filter_by(job_id=job_id, kind="qc").one()
        assert qc_event.stage == "qc"
        assert qc_event.message == "Checked 2 repaired lines: 2 clean, 0 still with issues"


def test_chunk_numbers_continue_after_the_draft(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    # Run draft first (finish=False keeps job open)
    run_job(ctx, job_id, FakeRunner(), finish=False, stage="draft")

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.chunks_total == 1

    # Flag a line so autofix has work
    _flag_lines(ctx, [lines[1].id])

    # Run autofix stage
    run_job(ctx, job_id, FakeRunner(), stage="autofix")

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
    _flag_lines(ctx, [target_id])

    class HumanApproves(FakeRunner):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db:
                line = db.get(Line, target_id)
                line.status = "approved"
                db.commit()
            return super().translate(req, on_retry)

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job_id, HumanApproves(), stage="autofix")

    with ctx.Session() as db:
        line = db.get(Line, target_id)
        assert line.status == "approved"
        assert line.translation == "Too long text …"
        assert db.query(Revision).filter_by(line_id=target_id, stage="autofix").count() == 0
        assert db.query(AiResponse).filter_by(line_id=target_id, stage="autofix").count() == 0
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="fixed").count() == 0


def test_a_line_edited_while_its_chunk_is_out_is_untouched(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _flag_lines(ctx, [target_id])

    class HumanEdits(FakeRunner):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db:
                line = db.get(Line, target_id)
                line.translation = "Manual human edit"
                db.commit()
            return super().translate(req, on_retry)

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job_id, HumanEdits(), stage="autofix")

    with ctx.Session() as db:
        line = db.get(Line, target_id)
        assert line.translation == "Manual human edit"
        assert db.query(Revision).filter_by(line_id=target_id, stage="autofix").count() == 0
        assert db.query(AiResponse).filter_by(line_id=target_id, stage="autofix").count() == 0
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="fixed").count() == 0


def test_an_identical_reply_is_kept_with_a_flagged_event(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _flag_lines(ctx, [target_id], text="Old text …")

    class IdenticalRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            return RunnerResult(
                {lid: Reply(text="Old text …", note="cannot fix") for lid in req.line_ids},
                100,
                20,
                5,
                "fake-model",
            )

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job_id, IdenticalRunner(), stage="autofix")

    with ctx.Session() as db:
        line = db.get(Line, target_id)
        assert line.translation == "Old text …"
        assert db.query(Revision).filter_by(line_id=target_id, stage="autofix").count() == 0
        resp = db.query(AiResponse).filter_by(line_id=target_id, stage="autofix").one()
        assert resp.action == "flagged"
        flagged_event = db.query(JobEvent).filter_by(job_id=job_id, kind="flagged").one()
        assert flagged_event.decision is True
        assert flagged_event.message == f"Kept #{target_id} as it was"
        assert flagged_event.data["note"] == "Kept the old text. Still open: Punctuation"
        # No lines were repaired, so no qc event
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="qc").count() == 0


def test_a_missing_id_is_retried_once_then_a_failure_event(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _flag_lines(ctx, [target_id])

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    runner = FakeRunner(drop={target_id})
    run_job(ctx, job_id, runner, stage="autofix")

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert any(entry.get("line_ids") == [target_id] for entry in job.log)
        retry_event = db.query(JobEvent).filter_by(job_id=job_id, kind="retry").one()
        assert retry_event.data["reason"] == "missing ids"
        fail_event = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").one()
        assert fail_event.line_ids == [target_id]


def test_a_runner_error_fails_its_chunk_and_the_line_keeps_its_text(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[1].id
    _flag_lines(ctx, [target_id], text="Original text …")

    class BrokenRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            raise RunnerError("failed")

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job_id, BrokenRunner(), stage="autofix")

    with ctx.Session() as db:
        line = db.get(Line, target_id)
        assert line.translation == "Original text …"
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="failed").count() == 1


def test_a_stage_with_no_selectable_lines_makes_no_call(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    # lines have no QC issues
    runner = FakeRunner()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    outcome = run_job(ctx, job_id, runner, stage="autofix")
    assert outcome == "done"
    assert len(runner.requests) == 0

    with ctx.Session() as db:
        assert db.query(JobEvent).filter_by(job_id=job_id, stage="autofix").count() == 0


def test_the_stage_adds_unselected_lines_to_the_file_totals(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        # Create a second file with a line
        f2 = ScriptFile(relative_path="scenario/second.ks", source_sha256="abc")
        db.add(f2)
        db.flush()
        l_f2 = Line(
            file_id=f2.id,
            ordinal=1,
            line_type="dialogue",
            source_raw="テキスト[p]",
            source_hash="hash123",
            status="drafted",
            translation="Punctuation …",
        )
        db.add(l_f2)
        apply_qc(l_f2, SAMPLE_CONFIG)
        assert l_f2.qc_status != "clean"
        db.commit()

    # Draft job that drafts only lines in file 1
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job_id, FakeRunner(), finish=False, stage="draft")

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert "scenario/first.ks" in job.summary["files"]
        assert "scenario/second.ks" not in job.summary["files"]

    # Run autofix stage
    run_job(ctx, job_id, FakeRunner(), stage="autofix")

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert "scenario/second.ks" in job.summary["files"]
        assert job.summary["files"]["scenario/second.ks"] == 1
        assert job.summary["autofix"]["selected"] == 1


def test_a_blocked_prompt_is_sent_shorter_at_each_ladder_step(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        db.add(Character(name_jp="凛", aliases=["リン"], name_en="Rin"))
        resolve_speakers(db)
        db.commit()
    _flag_lines(ctx, [line.id for line in lines[1:]])
    runner = FlakyRunner(fail=lambda req, call_no: "blocked" if call_no <= 3 else None)
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    assert run_job(ctx, job_id, runner, stage="autofix") == "done"

    first, history1, no_history, no_characters = runner.requests[:4]
    assert "- 凛 → Rin" in first.user and "- 凛 → Rin" in history1.user and "- 凛 → Rin" in no_history.user
    assert "- 凛 → Rin" not in no_characters.user
    # each step differs from the one before it, and is shorter
    assert first.prompt_chars > history1.prompt_chars > no_history.prompt_chars > no_characters.prompt_chars
    assert max(len(item["before"]) for item in _lines_of(first)) == 2
    assert max(len(item["before"]) for item in _lines_of(history1)) == 1
    assert max(len(item["before"]) for item in _lines_of(no_history)) == 0
    assert max(len(item["before"]) for item in _lines_of(no_characters)) == 0
    with ctx.Session() as db:
        sizes = [e.data["prompt_chars"] for e in db.query(JobEvent).filter_by(job_id=job_id, kind="retry").order_by(JobEvent.id)]
    assert sizes == [req.prompt_chars for req in runner.requests[1:4]]


def test_a_chunk_whose_source_stops_parsing_before_it_runs_is_a_reimport_failure(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    ruby_id, other_id = lines[1].id, lines[2].id  # the ruby line is the one a never-closing skip block breaks
    _flag_lines(ctx, [ruby_id, other_id])
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="paused")

    def change_settings(_):  # after selection, as in the draft stage's parser-change test
        with ctx.Session() as db:
            db.query(Project).one().parser_config = {**SAMPLE_CONFIG.to_dict(), "skip_blocks": [["ruby", "endruby"]]}
            db.get(Job, job_id).status = "running"
            db.commit()

    runner = FakeRunner()
    outcome = run_job(ctx, job_id, runner, stage="autofix", chunk_size=1, sleep=change_settings)

    assert outcome == "done_with_errors"
    assert [req.line_ids for req in runner.requests] == [(other_id,)]  # the ruby chunk never reached the runner
    with ctx.Session() as db:
        ruby = db.get(Line, ruby_id)
        assert ruby.translation == "Too long text …" and ruby.status == "drafted"
        assert db.query(AiResponse).filter_by(line_id=ruby_id, stage="autofix").count() == 0
        assert db.query(Revision).filter_by(line_id=ruby_id, stage="autofix").count() == 0
        assert db.get(Line, other_id).translation == f"EN{other_id}"
        (entry,) = db.get(Job, job_id).log
        assert entry["line_ids"] == [ruby_id] and entry["error"].startswith("Re-import needed:")
        failed = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").one()
        assert failed.stage == "autofix" and failed.line_ids == [ruby_id]
        assert failed.data["note"] == entry["error"]
        assert failed.data["chunk_index"] == 1
