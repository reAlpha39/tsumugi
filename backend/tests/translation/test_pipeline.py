import threading
import time

import pytest

from app.core.config import RunnerConfig, Settings
from app.characters import resolve_speakers
from app.db.models import AiResponse, Character, GlossaryEntry, Job, JobEvent, Line, Project, Revision, ScriptFile
from app.translation import pipeline as pipeline_module
from app.translation.agy_runner import AgyRunner
from app.translation.events import stage_figures
from app.translation.pipeline import run_job, run_pipeline, runner_for, save_translation
from app.translation.runners import Reply, RunnerError, RunnerResult
from app.translation.speakers import SYSTEM_PREFIX
from tests.fakes import FakeReviewRunner, FakeRunner, FlakyRunner
from tests.fixtures import SAMPLE_CONFIG


def kinds(db, job_id):
    return [e.kind for e in db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id)]


def test_run_job_drafts_untranslated_and_skips_locked(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines  # 7 sample lines; line 0 approved with translation "X"
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, FakeRunner())
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done" and job.finished_at is not None and job.chunks_done == job.chunks_total == 1
        assert db.get(Line, lines[0].id).translation == "X"
        drafted = db.query(Line).filter_by(status="drafted").all()
        assert len(drafted) == 6 and all(db.query(Revision).filter_by(line_id=l.id, job_id=job_id).count() == 1 for l in drafted)
        resp = db.query(AiResponse).filter_by(line_id=drafted[0].id, job_id=job_id).one()
        assert resp.action == "translated" and resp.note == f"note {drafted[0].id}"
        assert resp.revision_id == db.query(Revision).filter_by(line_id=drafted[0].id).one().id
        assert job.summary["files"] == {"scenario/first.ks": 6}


def test_chunk_events_in_order_with_tokens(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, FakeRunner(retries=1))
    with ctx.Session() as db:
        assert kinds(db, job_id) == ["info", "chunk_sent", "context", "retry", "reply", "info", "qc"]
        by_kind = {e.kind: e for e in db.query(JobEvent).filter_by(job_id=job_id)}
        assert by_kind["chunk_sent"].message == "Chunk 1 of 1 sent: scenario/first.ks, lines 1 to 6, fake (fake-model)"
        assert by_kind["retry"].message == "fake returned 429. Retry 1 of 4 in 1 s"
        reply = by_kind["reply"]
        assert reply.data["tokens_in"] == 100 and "100 tokens in" in reply.message and not reply.decision


def test_chunk_sent_visible_while_waiting(ctx_with_lines, make_job_ctx):  # spec 3: events are written as they happen
    ctx, _ = ctx_with_lines; seen = []
    class Peek(FakeRunner):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db: seen.extend(e.kind for e in db.query(JobEvent).order_by(JobEvent.id))
            return super().translate(req, on_retry)
    run_job(ctx, make_job_ctx(ctx, stage="draft", options={}), Peek())
    assert seen == ["info", "chunk_sent", "context"]


def test_missing_ids_retried_once_then_failed_event(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    runner = FakeRunner(drop={lines[3].id})
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, runner)
    error = "Invalid reply: no valid entry after one retry"
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done_with_errors" and job.log == [{"line_ids": [lines[3].id], "error": error}]
        assert db.get(Line, lines[3].id).status == "untranslated"
        failed = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").one()
        assert failed.decision and failed.line_ids == [lines[3].id] and failed.data["note"] == error
    assert runner.requests[1].line_ids == (lines[3].id,)


def test_resume_skips_lines_written_by_same_job(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"include_drafted": True})
    run_job(ctx, job_id, FakeRunner()); second = FakeRunner()
    with ctx.Session() as db: db.get(Job, job_id).status = "queued"; db.commit()
    run_job(ctx, job_id, second)
    assert second.requests == []


def test_resume_retries_lines_that_failed(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, FakeRunner(drop={lines[3].id})); second = FakeRunner()
    with ctx.Session() as db: db.get(Job, job_id).status = "queued"; db.commit()
    run_job(ctx, job_id, second)
    assert second.requests[0].line_ids == (lines[3].id,)


def test_pause_waits_then_resumes(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={}, status="paused")
    def fake_sleep(_):
        with ctx.Session() as db: db.get(Job, job_id).status = "running"; db.commit()
    run_job(ctx, job_id, FakeRunner(), sleep=fake_sleep)
    with ctx.Session() as db:
        ks = kinds(db, job_id)
        assert ks[:2] == ["info", "info"] and db.get(Job, job_id).status == "done"
        assert [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info")][1:3] == ["Paused", "Resumed"]


def test_prompt_contains_masked_lines_and_style_guide(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines; runner = FakeRunner()
    with ctx.Session() as db: db.query(Project).one().style_guide = "Keep honorifics (-san, -kun)."; db.commit()
    run_job(ctx, make_job_ctx(ctx, stage="draft", options={}), runner)
    assert '"text": "夜の聖《せい》杯戦争が始まる。もう戻れない。"' in runner.requests[0].user
    assert "Keep honorifics (-san, -kun)." in runner.requests[0].user


def test_a_draft_request_carries_the_characters_and_glossary(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines  # the sample speakers are セイバー and リン; 聖杯 sits inside a ruby hint
    bare = FakeRunner()
    run_job(ctx, make_job_ctx(ctx, stage="draft", options={}), bare)
    assert bare.requests[0].user.count("(none)") == 2

    with ctx.Session() as db:
        db.add(Character(name_jp="凛", aliases=["リン"], name_en="Rin"))
        db.add(GlossaryEntry(source_term="聖杯", target_term="Holy Grail"))
        resolve_speakers(db)
        db.commit()
    runner = FakeRunner()
    run_job(ctx, make_job_ctx(ctx, stage="draft", options={"include_drafted": True}), runner)
    user = runner.requests[0].user
    assert "- 凛 → Rin" in user and "聖杯 → Holy Grail" in user and "(none)" not in user


def test_pipeline_auto_accepts_clean_lines_only(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines  # line 0 (the voice-tag line) is approved "X"
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner())
    with ctx.Session() as db:
        assert db.get(Line, lines[0].id).status == "approved"  # locked line untouched
        clean = [l for l in db.query(Line) if l.status == "accepted"]
        assert len(clean) == 6 and all(l.qc_status == "clean" and not l.flags for l in clean)
        job = db.get(Job, job_id)
        assert job.summary["accepted"] == 6 and job.status == "done" and job.finished_at is not None
        assert db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id.desc()).first().message == "Accepted 6 lines"


def test_stopped_pipeline_accepts_nothing(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="cancelled")
    run_pipeline(ctx, job_id, FakeRunner())
    with ctx.Session() as db:
        assert db.query(Line).filter_by(status="accepted").count() == 0
        job = db.get(Job, job_id)
        assert job.status == "cancelled" and job.finished_at is not None
        assert "nothing was accepted" in db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id.desc()).first().message


@pytest.mark.parametrize("stage", ["draft", "autofix"])
def test_a_stopped_job_with_nothing_to_select_is_cancelled_not_done(ctx_with_lines, make_job_ctx, stage):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        for line in db.query(Line):
            line.status, line.translation = "accepted", "Clean text"
        db.commit()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="cancelled")
    assert run_job(ctx, job_id, FakeRunner(), finish=False, stage=stage) == "cancelled"


def test_a_draft_chunk_builds_its_context_once(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    calls = []
    real = pipeline_module.build_context
    monkeypatch.setattr(pipeline_module, "build_context", lambda *args, **kwargs: calls.append(1) or real(*args, **kwargs))
    assert run_job(ctx, make_job_ctx(ctx, stage="draft", options={}), FakeRunner()) == "done"
    assert len(calls) == 1  # the one chunk: the request and the Context event share the context


def test_standalone_draft_job_accepts_nothing(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    run_job(ctx, make_job_ctx(ctx, stage="draft", options={}), FakeRunner())
    with ctx.Session() as db:
        assert db.query(Line).filter_by(status="accepted").count() == 0


# Rulings from earlier tasks (lock invariant, failures, unmask, parser changes, concurrency) and runner_for.


def test_line_locked_while_its_chunk_is_out_is_not_overwritten(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    class HumanEdits(FakeRunner):  # a person edits a selected line while the runner works on it
        def translate(self, req, on_retry=None):
            with ctx.Session() as db:
                line = db.get(Line, lines[2].id)
                line.status, line.translation = "reviewed", "Mine"
                db.commit()
            return super().translate(req, on_retry)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, HumanEdits())
    with ctx.Session() as db:
        assert db.get(Line, lines[2].id).translation == "Mine"
        assert db.query(Revision).filter_by(line_id=lines[2].id).count() == 0
        assert db.query(AiResponse).filter_by(line_id=lines[2].id).count() == 0
        assert db.query(Line).filter_by(status="drafted").count() == 5


def test_runner_error_fails_its_chunk_and_the_job_goes_on(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    class FailsFirst(FakeRunner):
        def translate(self, req, on_retry=None):
            if not self.requests:
                self.requests.append(req)
                raise RunnerError("HTTP 401: bad key")
            return super().translate(req, on_retry)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    assert run_job(ctx, job_id, FailsFirst(), chunk_size=3) == "done_with_errors"
    error = "Runner error: HTTP 401: bad key"
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.log == [{"line_ids": [l.id for l in lines[1:4]], "error": error}] and job.chunks_done == 2
        assert kinds(db, job_id)[:4] == ["info", "chunk_sent", "context", "failed"]
        assert db.query(AiResponse).filter(AiResponse.line_id.in_([l.id for l in lines[1:4]])).count() == 0
        assert {l.id for l in db.query(Line).filter_by(status="drafted")} == {l.id for l in lines[4:]}


def test_reply_text_is_cleaned_and_unmasked_before_saving(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    class Messy(FakeRunner):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            return RunnerResult({i: Reply("Night [r]  falls [x", None) for i in req.line_ids}, None, None, 5, "m")
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, Messy())
    with ctx.Session() as db:
        assert db.get(Line, lines[1].id).translation == "Night falls [[x"
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="reply").one().message == "Reply in 0.0 s: 6 lines"


def test_parser_change_mid_run_fails_the_chunk_instead_of_the_job(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={}, status="paused")
    def change_settings(_):  # after selection, a skip block that never closes makes the ruby line unparsable
        with ctx.Session() as db:
            db.query(Project).one().parser_config = {**SAMPLE_CONFIG.to_dict(), "skip_blocks": [["ruby", "endruby"]]}
            db.get(Job, job_id).status = "running"
            db.commit()
    runner = FakeRunner()
    assert run_job(ctx, job_id, runner, sleep=change_settings) == "done_with_errors"
    with ctx.Session() as db:
        (entry,) = db.get(Job, job_id).log
        assert entry["line_ids"] == [l.id for l in lines[1:]] and entry["error"].startswith("Re-import needed:")
    assert runner.requests == []


def add_second_file(ctx) -> Line:
    with ctx.Session() as db:
        second = ScriptFile(relative_path="scenario/second.ks", source_sha256="x")
        db.add(second); db.flush()
        line = Line(file_id=second.id, ordinal=0, line_type="narration", source_raw="二つ目", source_hash="h")
        db.add(line); db.commit()
    return line


def test_files_run_in_parallel_without_losing_progress_or_errors(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    other = add_second_file(ctx)
    barrier = threading.Barrier(2, timeout=5)
    class Together(FakeRunner):  # both files' chunks are with the runner at the same time
        def translate(self, req, on_retry=None):
            barrier.wait()
            return super().translate(req, on_retry)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, Together(drop={lines[3].id, other.id}))
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.chunks_done == job.chunks_total == 2
        assert sorted(e["line_ids"] for e in job.log) == sorted([[lines[3].id], [other.id]])


@pytest.mark.parametrize("entry", [run_job, run_pipeline])
def test_unexpected_error_fails_the_job_and_stops_the_run(ctx_with_lines, make_job_ctx, entry):
    ctx, _ = ctx_with_lines
    add_second_file(ctx)  # the only worker reaches it after the first file crashed
    class Broken(FakeRunner):
        max_concurrency = 1
        def translate(self, req, on_retry=None):
            if req.system.startswith(SYSTEM_PREFIX):  # run_pipeline names the speakers first; the bug is in a chunk
                return super().translate(req, on_retry)
            self.requests.append(req)
            raise ValueError("boom")
    runner = Broken()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    with pytest.raises(ValueError, match="boom"):
        entry(ctx, job_id, runner)
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed" and job.finished_at is not None
        assert "figures" in job.summary
        assert job.log == [{"line_ids": [], "error": "Internal error: ValueError: boom"}]
        last = db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id.desc()).first()
        assert (last.kind, last.decision, last.data["note"]) == ("failed", True, "Internal error: ValueError: boom")
        (trace,) = last.data["diagnostics"]["attempts"]
        assert trace["title"] == "Traceback" and trace["reason"] == "Internal error: ValueError: boom"
        assert "in translate" in trace["response"] and trace["response"].endswith("ValueError: boom")
    assert len(runner.requests) == 1  # the second file was never sent


@pytest.mark.parametrize("entry", [run_job, run_pipeline])
def test_crash_after_a_stop_keeps_the_job_cancelled(ctx_with_lines, make_job_ctx, entry):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    class StoppedThenBroken(FakeRunner):  # the person pressed Stop, then the worker hit a bug
        def translate(self, req, on_retry=None):
            if req.system.startswith(SYSTEM_PREFIX):  # run_pipeline names the speakers first; the Stop lands in a chunk
                return super().translate(req, on_retry)
            with ctx.Session() as db: db.get(Job, job_id).status = "cancelled"; db.commit()
            raise KeyError("x")
    with pytest.raises(KeyError):
        entry(ctx, job_id, StoppedThenBroken())
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "cancelled" and job.finished_at is not None
        assert job.log == [{"line_ids": [], "error": "Internal error: KeyError: 'x'"}]
        last = db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id.desc()).first()
        assert (last.kind, last.message) == ("failed", "Run failed: Internal error: KeyError: 'x'")


def test_a_crash_ends_a_worker_waiting_out_a_pause(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    add_second_file(ctx)
    waiting, second_out = threading.Event(), threading.Event()
    class PausesThenCrashes(FakeRunner):  # first file: Pause lands; second file: a bug once the first one waits
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            if len(req.line_ids) == 1:  # the second file's only line
                second_out.set()
                assert waiting.wait(5)
                raise ValueError("boom")
            assert second_out.wait(5)  # a call not out before the Pause would wait it out too
            with ctx.Session() as db: db.get(Job, job_id).status = "paused"; db.commit()
            return RunnerResult({i: Reply(f"EN{i}", None) for i in req.line_ids}, None, None, 5, "m")
    sleeps = []
    def sleep(_):  # the paused worker; it gives up after a while so a regression fails instead of hanging
        waiting.set(); sleeps.append(1); time.sleep(0.01)
        if len(sleeps) == 500:
            with ctx.Session() as db: db.get(Job, job_id).status = "running"; db.commit()
    job_id = make_job_ctx(ctx, stage="draft", options={})
    runner = PausesThenCrashes()
    with pytest.raises(ValueError, match="boom"):
        run_job(ctx, job_id, runner, chunk_size=3, sleep=sleep)
    with ctx.Session() as db:
        assert db.get(Job, job_id).status == "failed"
    assert len(runner.requests) == 2 and len(sleeps) < 500  # the first file's second chunk was never sent


def test_lines_that_no_longer_parse_are_reported_as_skipped(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:  # a skip block that never closes makes the ruby line unparsable
        db.query(Project).one().parser_config = {**SAMPLE_CONFIG.to_dict(), "skip_blocks": [["ruby", "endruby"]]}
        db.commit()
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, FakeRunner())
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.summary["skipped"] == 1 and job.summary["files"] == {"scenario/first.ks": 5}
        message = "Skipped 1 line whose source no longer parses with the parser settings — re-import needed"
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="info", message=message).count() == 1
    with ctx.Session() as db:
        db.query(Project).one().parser_config = SAMPLE_CONFIG.to_dict()
        db.commit()
    again = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, again, FakeRunner())
    with ctx.Session() as db:  # nothing skipped, nothing said
        assert "skipped" not in db.get(Job, again).summary
        assert db.query(JobEvent).filter(JobEvent.job_id == again, JobEvent.message.startswith("Skipped")).count() == 0


def test_stop_after_the_last_chunk_still_skips_acceptance(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    def run_then_stop(*args, **kwargs):  # Stop lands after run_job returned, before acceptance
        outcome = run_job(*args, **kwargs)
        with ctx.Session() as db: db.get(Job, job_id).status = "cancelled"; db.commit()
        return outcome
    monkeypatch.setattr("app.translation.pipeline.run_job", run_then_stop)
    run_pipeline(ctx, job_id, FakeRunner())
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "cancelled" and job.finished_at is not None and "accepted" not in job.summary
        assert db.query(Line).filter_by(status="accepted").count() == 0
        assert "nothing was accepted" in db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id.desc()).first().message


def test_runner_for_needs_a_configured_runner(ctx_with_lines):
    ctx, _ = ctx_with_lines
    settings = Settings(runners=[RunnerConfig(name="local", base_url="http://x/v1", model="m", max_concurrency=3)])
    with ctx.Session() as db:
        project = db.query(Project).one()
        with pytest.raises(LookupError, match="no runner set for draft stage"):
            runner_for(settings, project, "draft")
        project.stage_runners = {"draft": "gone"}
        with pytest.raises(LookupError):
            runner_for(settings, project, "draft")
        project.stage_runners = {"draft": "local"}
        runner = runner_for(settings, project, "draft")
    assert (runner.name, runner.model, runner.max_concurrency) == ("local", "m", 3)


def test_runner_for_autofix_falls_back_to_the_draft_runner(ctx_with_lines):
    ctx, _ = ctx_with_lines
    settings = Settings(runners=[RunnerConfig(name="local", base_url="http://x/v1", model="m", max_concurrency=3)])
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.stage_runners = {"draft": "local"}
        runner = runner_for(settings, project, "autofix")
        assert runner.name == "local"
        project.stage_runners = {"draft": "local", "autofix": ""}
        runner = runner_for(settings, project, "autofix")
        assert runner.name == "local"


def test_runner_for_falls_back_to_the_draft_runner_for_the_autofix_stage_only(ctx_with_lines):
    ctx, _ = ctx_with_lines
    settings = Settings(runners=[RunnerConfig(name="local", base_url="http://x/v1", model="m", max_concurrency=3)])
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.stage_runners = {"draft": "local"}
        with pytest.raises(LookupError, match="no runner set for review stage"):
            runner_for(settings, project, "review")
        project.stage_runners = {"draft": "local", "review": ""}
        with pytest.raises(LookupError, match="no runner set for review stage"):
            runner_for(settings, project, "review")


def test_runner_for_autofix_uses_its_own_name_when_set(ctx_with_lines):
    ctx, _ = ctx_with_lines
    settings = Settings(
        runners=[
            RunnerConfig(name="local", base_url="http://x/v1", model="m", max_concurrency=3),
            RunnerConfig(name="fixer", base_url="http://x/v1", model="fix-m", max_concurrency=1),
        ]
    )
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.stage_runners = {"draft": "local", "autofix": "fixer"}
        runner = runner_for(settings, project, "autofix")
        assert runner.name == "fixer" and runner.model == "fix-m"


def test_runner_for_returns_an_agy_runner_for_an_agy_config(ctx_with_lines, monkeypatch):
    ctx, _ = ctx_with_lines
    config = RunnerConfig(name="agy", type="agy", model="gemini-3.8-flash-medium", max_concurrency=1)
    settings = Settings(runners=[config], agy_path="agy")

    def no_key(*args):
        raise AssertionError("an agy runner has no key")

    monkeypatch.setattr("app.translation.pipeline.get_key", no_key)
    monkeypatch.setattr("app.translation.pipeline.resolve_agy", lambda path: f"/resolved/{path}")
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.stage_runners = {"draft": "agy"}
        runner = runner_for(settings, project, "draft")
    assert isinstance(runner, AgyRunner)
    assert (runner.author, runner.max_concurrency) == ("agy:gemini-3.8-flash-medium", 1)
    assert runner.command("p")[0] == "/resolved/agy"


@pytest.mark.parametrize("agy_path", [None, "/no/such/agy"], ids=["unset", "does not resolve"])
def test_runner_for_refuses_an_agy_config_whose_agy_path_does_not_resolve(ctx_with_lines, agy_path):
    ctx, _ = ctx_with_lines
    config = RunnerConfig(name="agy", type="agy", model="gemini-3.8-flash-medium")
    settings = Settings(runners=[config], agy_path=agy_path)
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.stage_runners = {"draft": "agy"}
        with pytest.raises(LookupError, match="^set the agy path in Settings$"):
            runner_for(settings, project, "draft")


# Naming the speakers no character holds, before the first chunk (spec 2.9). The selected sample lines have one
# speaker tag, リン on lines[4]; the tests that need a name for it call it 少女 as the brief does.


def rename_speaker(ctx, lines, tag="少女"):
    with ctx.Session() as db:
        db.get(Line, lines[4].id).speaker_raw = tag
        db.commit()


def messages(db, job_id):
    return [e.message for e in db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id)]


def add_speakers(ctx, count) -> None:
    """A second file whose `count` lines each have their own speaker tag."""
    with ctx.Session() as db:
        second = ScriptFile(relative_path="scenario/crowd.ks", source_sha256="x")
        db.add(second); db.flush()
        db.add_all(
            Line(file_id=second.id, ordinal=i, line_type="dialogue", speaker_raw=f"人{i:02d}", source_raw="x", source_hash=f"c{i}")
            for i in range(count)
        )
        db.commit()


def test_nothing_to_name_makes_no_extra_call(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        db.add(Character(name_jp="リン", name_en="Rin"))
        resolve_speakers(db)
        db.commit()
    runner = FakeRunner(names={1: "Nobody"})
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner)
    with ctx.Session() as db:
        assert runner.naming_requests == [] and len(runner.requests) == db.get(Job, job_id).chunks_total == 1
        assert not any(m.startswith(("Naming", "Named", "Could not")) for m in messages(db, job_id))
        assert db.query(Character).count() == 1


def test_a_run_attaches_a_name_part_speaker_with_no_naming_call(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        db.add(Character(name_jp="リン・カグラ", name_en="Rin Kagura", aliases=[], user_edited_fields=[]))
        db.commit()
    runner = FakeRunner(names={1: "Nobody"})
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner)
    with ctx.Session() as db:
        rin = db.query(Character).one()
        assert runner.naming_requests == [] and rin.aliases == ["リン"]
        log = messages(db, job_id)
        assert log[1] == 'Attached "リン" to リン・カグラ (part of the name)'
        assert not any(m.startswith(("Naming", "Named", "Could not")) for m in log)
        job = db.get(Job, job_id)
        assert job.status == "done" and job.summary["name_part_aliases"] == 1


def test_a_naming_step_with_nothing_left_to_ask_drafts_on(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    monkeypatch.setattr(pipeline_module, "name_speakers", lambda *args, **kwargs: None)  # every tag attached meanwhile
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner())
    with ctx.Session() as db:
        assert messages(db, job_id)[1:3] == ["Naming 1 speaker", "Draft: 6 lines, 1 chunk"]
        assert db.get(Job, job_id).status == "done"


def test_a_run_names_unplaced_speakers_before_drafting(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    rename_speaker(ctx, lines)
    runner = FakeRunner(names={1: "Girl"})
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner)
    assert len(runner.naming_requests) == 1 and "- 少女 → Girl" in runner.requests[0].user
    with ctx.Session() as db:
        girl = db.query(Character).one()
        assert (girl.name_jp, girl.name_en, girl.given_en, girl.auto_named) == ("少女", "Girl", "Girl", True)
        assert db.get(Line, lines[4].id).character_id == girl.id
        assert messages(db, job_id)[:5] == [
            "Run started", "Naming 1 speaker", "Named 1 speaker: 少女 → Girl", "Reply in 0.0 s: speaker names", "Draft: 6 lines, 1 chunk"
        ]
        (named,) = db.query(JobEvent).filter(JobEvent.message.startswith("Named"))
        assert (named.kind, named.stage, named.decision) == ("info", "draft", False)
        assert named.data == {"names": {"少女": "Girl"}, "tokens_in": 100, "tokens_out": 20}
        job = db.get(Job, job_id)
        assert job.status == "done" and job.summary["accepted"] == 6


def test_naming_in_a_run_records_a_naming_reply(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    rename_speaker(ctx, lines)
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner(names={1: "Girl"}, naming_cost=0.002))
    with ctx.Session() as db:
        (reply,) = [e for e in db.query(JobEvent).filter_by(job_id=job_id, kind="reply") if e.data.get("naming")]
        assert reply.stage == "draft" and reply.data == {
            "tokens_in": 100, "tokens_out": 20, "latency_ms": 5, "naming": True, "cost": 0.002
        }
        assert stage_figures(db, job_id)["names"]["calls"] == 1
        assert stage_figures(db, job_id)["names"]["cost"] == 0.002


def test_a_naming_call_that_names_nobody_still_records_its_reply(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner())
    with ctx.Session() as db:
        assert len([e for e in db.query(JobEvent).filter_by(job_id=job_id, kind="reply") if e.data.get("naming")]) == 1


def test_a_failed_naming_call_records_no_reply(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, NamingFails(RunnerError("boom")))
    with ctx.Session() as db:
        assert not [e for e in db.query(JobEvent).filter_by(job_id=job_id) if e.data.get("naming")]


def test_the_naming_event_is_visible_while_the_runner_works(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines; seen = []
    class Peek(FakeRunner):
        def translate(self, req, on_retry=None):
            if req.system.startswith(SYSTEM_PREFIX):
                with ctx.Session() as db: seen.extend(messages(db, job_id))
            return super().translate(req, on_retry)
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, Peek())
    assert seen == ["Run started", "Naming 1 speaker"]


def test_a_glossary_named_tag_and_a_refused_guess_are_logged(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    rename_speaker(ctx, lines, "創眞")
    with ctx.Session() as db:
        db.add(GlossaryEntry(source_term="創眞さん", target_term="Souma-san"))
        db.commit()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner(names={1: "Soma"}))
    with ctx.Session() as db:
        log = messages(db, job_id)
        assert 'Left "創眞" unnamed: name reading conflicts with 創眞さん = Souma-san' in log
        assert "Could not name 1 speaker (no usable reply). Drafting goes on." not in log
        assert db.query(Character).count() == 0


def test_a_call_that_names_nobody_says_so_and_drafting_goes_on(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner())  # no reply to the naming call
    with ctx.Session() as db:
        assert messages(db, job_id)[1:3] == ["Naming 1 speaker", "Could not name 1 speaker (no usable reply). Drafting goes on."]
        assert db.query(Character).count() == 0
        assert db.get(Job, job_id).status == "done" and db.query(Line).filter_by(status="accepted").count() == 6


class NamingFails(FakeRunner):
    def __init__(self, error):
        super().__init__()
        self.error = error

    def translate(self, req, on_retry=None):
        if req.system.startswith(SYSTEM_PREFIX):
            self.naming_requests.append(req)
            raise self.error
        return super().translate(req, on_retry)


def test_a_runner_error_leaves_the_draft_going(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    runner = NamingFails(RunnerError("boom"))
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner)
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done" and job.log == [] and job.chunks_done == job.chunks_total == 1
        assert db.query(Line).filter_by(status="accepted").count() == 6 and db.query(Character).count() == 0
        assert messages(db, job_id)[1:3] == ["Naming 1 speaker", "Could not name 1 speaker (boom). Drafting goes on."]
    assert len(runner.requests) == 1


def test_a_long_runner_error_is_cut_in_the_log(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, NamingFails(RunnerError("x" * 300)))
    with ctx.Session() as db:
        assert messages(db, job_id)[2] == f"Could not name 1 speaker ({'x' * 200}). Drafting goes on."


def test_an_unexpected_error_in_the_naming_call_fails_the_run(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    runner = NamingFails(ValueError("bug"))
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    with pytest.raises(ValueError, match="bug"):
        run_pipeline(ctx, job_id, runner)
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed" and job.log == [{"line_ids": [], "error": "Internal error: ValueError: bug"}]
    assert runner.requests == []


def test_a_stopped_job_makes_no_naming_call(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    runner = FakeRunner(names={1: "Rin"})
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="cancelled")
    run_pipeline(ctx, job_id, runner)
    with ctx.Session() as db:
        assert runner.naming_requests == [] and db.query(Character).count() == 0
        assert messages(db, job_id) == ["Run started", "Draft: 6 lines, 1 chunk", "Stopped. Finished lines are kept; nothing was accepted."]


def test_direct_job_runs_do_not_name_speakers(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    runner = FakeRunner(names={1: "Rin"})
    run_job(ctx, make_job_ctx(ctx, stage="draft", options={}), runner)
    with ctx.Session() as db:
        assert runner.naming_requests == [] and db.query(Character).count() == 0


def test_speakers_beyond_the_cap_are_named_in_a_second_call(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    add_speakers(ctx, 41)  # with リン, 42 tags
    runner = FakeRunner(names={i: f"P{i}" for i in range(1, 41)})
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner)
    with ctx.Session() as db:
        log = messages(db, job_id)
        assert log[1] == "Naming 40 speakers" and log[2].startswith("Named 40 speakers: リン → P1, 人00 → P2, ")
        assert log[3] == "Reply in 0.0 s: speaker names"
        assert log[4] == "Naming 2 speakers" and log[5].startswith("Named 2 speakers: ")
        assert db.query(Character).count() == 42
    assert [len(r.line_ids) for r in runner.naming_requests] == [40, 2]


def test_the_job_is_running_while_the_naming_call_works(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines; seen = []  # the API lets Pause and Stop through only for a running job
    class Peek(FakeRunner):
        def translate(self, req, on_retry=None):
            if req.system.startswith(SYSTEM_PREFIX):
                with ctx.Session() as db: seen.append(db.get(Job, job_id).status)
            return super().translate(req, on_retry)
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, Peek())
    assert seen == ["running"]


def test_a_pause_sent_during_the_naming_call_is_kept(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines; order = []
    class PausedWhileNaming(FakeRunner):
        def translate(self, req, on_retry=None):
            if req.system.startswith(SYSTEM_PREFIX):
                with ctx.Session() as db: db.get(Job, job_id).status = "paused"; db.commit()
            else:
                order.append("chunk")
            return super().translate(req, on_retry)
    def resume(_):
        order.append("resume")
        with ctx.Session() as db: db.get(Job, job_id).status = "running"; db.commit()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, PausedWhileNaming(), sleep=resume)
    assert order == ["resume", "chunk"]  # no chunk goes out before the resume
    with ctx.Session() as db:
        assert db.get(Job, job_id).status == "done" and db.query(Line).filter_by(status="accepted").count() == 6


def test_a_stop_sent_during_the_naming_call_is_kept(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    class StoppedWhileNaming(FakeRunner):
        def translate(self, req, on_retry=None):
            if req.system.startswith(SYSTEM_PREFIX):
                with ctx.Session() as db: db.get(Job, job_id).status = "cancelled"; db.commit()
            return super().translate(req, on_retry)
    runner = StoppedWhileNaming(names={1: "Rin"})
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner)
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "cancelled" and job.finished_at is not None and "accepted" not in job.summary
        assert db.query(Line).filter_by(status="accepted").count() == 0
    assert runner.requests == []  # no chunk was drafted


def test_a_stop_during_a_later_naming_call_keeps_the_earlier_batch(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    add_speakers(ctx, 41)  # with リン, 42 tags
    calls = []
    class StoppedInBatchTwo(FakeRunner):
        def translate(self, req, on_retry=None):
            if req.system.startswith(SYSTEM_PREFIX):
                calls.append(1)
                if len(calls) == 2:
                    with ctx.Session() as db: db.get(Job, job_id).status = "cancelled"; db.commit()
            return super().translate(req, on_retry)
    runner = StoppedInBatchTwo(names={i: f"P{i}" for i in range(1, 41)})
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner)
    with ctx.Session() as db:
        assert db.get(Job, job_id).status == "cancelled" and db.query(Character).count() == 40
    assert runner.requests == []


def test_a_run_with_nothing_to_name_stays_queued_until_it_starts(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines; seen = []
    with ctx.Session() as db:
        db.add(Character(name_jp="リン", name_en="Rin"))
        resolve_speakers(db)
        db.commit()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    def peek(*args, **kwargs):  # the status as run_job takes over
        with ctx.Session() as db: seen.append(db.get(Job, job_id).status)
        return run_job(*args, **kwargs)
    monkeypatch.setattr("app.translation.pipeline.run_job", peek)
    run_pipeline(ctx, job_id, FakeRunner())
    assert seen == ["queued"]


def test_the_cap_line_is_written_when_the_call_fails(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    add_speakers(ctx, 44)  # with リン, 45 tags
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, NamingFails(RunnerError("boom")))
    with ctx.Session() as db:
        assert messages(db, job_id)[1:4] == [
            "Naming 40 speakers", "Could not name 40 speakers (boom). Drafting goes on.", "5 more speakers have no character; add them on Reference."
        ]


def test_one_speaker_left_by_a_failed_call_is_said_in_the_singular(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    add_speakers(ctx, 40)  # with リン, 41 tags
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, NamingFails(RunnerError("boom")))
    with ctx.Session() as db:
        assert messages(db, job_id)[3] == "1 more speaker has no character; add it on Reference."


def test_a_tag_no_call_names_is_asked_only_once(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    add_speakers(ctx, 40)  # with リン, 41 tags; the calls name nobody
    runner = FakeRunner()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner)
    with ctx.Session() as db:
        assert messages(db, job_id)[1:7] == [
            "Naming 40 speakers",
            "Could not name 40 speakers (no usable reply). Drafting goes on.",
            "Reply in 0.0 s: speaker names",
            "Naming 1 speaker",
            "Could not name 1 speaker (no usable reply). Drafting goes on.",
            "Reply in 0.0 s: speaker names",
        ]
    assert [len(r.line_ids) for r in runner.naming_requests] == [40, 1]


def test_a_retry_of_the_naming_call_is_logged_while_it_waits(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines; seen = []
    class Peek(FakeRunner):
        def translate(self, req, on_retry=None):
            if req.system.startswith(SYSTEM_PREFIX):
                result = super().translate(req, on_retry)
                with ctx.Session() as db: seen.extend(messages(db, job_id))  # the retry is committed at once
                return result
            return super().translate(req, on_retry)
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, Peek(retries=1, names={1: "Girl"}))
    assert seen == ["Run started", "Naming 1 speaker", "fake returned 429. Retry 1 of 4 in 1 s"]
    with ctx.Session() as db:
        retry = db.query(JobEvent).filter_by(job_id=job_id, kind="retry").order_by(JobEvent.id).first()
        assert (retry.stage, retry.data) == ("draft", {"attempt": 1, "wait": 1, "reason": "429"})


def test_the_context_event_states_estimated_prompt_tokens(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    runner = FakeRunner()
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, runner)
    with ctx.Session() as db:
        event = db.query(JobEvent).filter_by(job_id=job_id, kind="context").one()
        chars = runner.requests[0].prompt_chars
        assert event.message.endswith(f"prompt ~{runner.requests[0].estimated_prompt_tokens:,} tokens")
        assert event.data["prompt_chars"] == chars
        assert event.data["prompt_tokens_estimate"] == runner.requests[0].estimated_prompt_tokens


def test_the_missing_id_retry_is_logged_as_a_retry_event(ctx_with_lines, make_job_ctx):
    from app.api.jobs import _stats
    ctx, lines = ctx_with_lines
    runner = FakeRunner(drop={lines[3].id})
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, runner)
    with ctx.Session() as db:
        retries = db.query(JobEvent).filter_by(job_id=job_id, kind="retry").all()
        assert len(retries) == 1
        retry = retries[0]
        assert retry.line_ids == [lines[3].id]
        assert retry.message.startswith("fake left line #")
        assert retry.message.endswith("characters")
        assert retry.data["reason"] == "missing ids"
        assert _stats(db, job_id)["retries"] == 1


def test_a_failure_keeps_its_detail_in_the_event_not_the_job_log(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    class Failing(FakeRunner):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            raise RunnerError("short", detail="d" * 2000)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, Failing())
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.log[0]["error"] == "Runner error: short"
        assert "detail" not in job.log[0]
        failed = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").one()
        assert failed.data["detail"] == "d" * 2000


def test_a_failed_call_is_retried_once_unchanged(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, call_no: "failed" if call_no == 1 else None)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    assert run_job(ctx, job_id, runner) == "done"
    assert len(runner.requests) == 2
    assert runner.requests[0] == runner.requests[1]
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.log == []
        assert db.query(Line).filter_by(status="drafted").count() == 6
        retries = db.query(JobEvent).filter_by(job_id=job_id, kind="retry").all()
        assert len(retries) == 1
        assert "Retrying 6 lines" in retries[0].message and "unchanged" in retries[0].message


def test_a_chunk_that_keeps_failing_is_split_to_single_lines(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, call_no: "failed" if len(req.line_ids) > 1 else None)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    assert run_job(ctx, job_id, runner) == "done"
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        assert db.query(Line).filter_by(status="drafted").count() == 6
    sizes = {len(r.line_ids) for r in runner.requests}
    assert {6, 3, 1}.issubset(sizes)


def test_a_timeout_splits_without_a_retry(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, call_no: "timeout" if call_no == 1 else None)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    assert run_job(ctx, job_id, runner) == "done"
    assert runner.requests[1].line_ids == tuple(l.id for l in lines[1:4])


def test_a_too_long_prompt_splits_at_once(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, call_no: "too_long" if call_no == 1 else None)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    assert run_job(ctx, job_id, runner) == "done"
    assert runner.requests[1].line_ids == tuple(l.id for l in lines[1:4])


def test_a_line_that_fails_alone_is_given_up_with_its_reason(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target_id = lines[3].id
    runner = FlakyRunner(fail=lambda req, call_no: "failed" if req.line_ids == (target_id,) else None)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    assert run_job(ctx, job_id, runner, chunk_size=1) == "done_with_errors"
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert len(job.log) == 1
        assert job.log[0]["line_ids"] == [target_id]
        assert job.log[0]["error"].startswith("Runner error: boom ")
        assert db.get(Line, target_id).status == "untranslated"
        assert db.query(Line).filter_by(status="drafted").count() == 5
        failed = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").one()
        assert failed.data["detail"] == "raw text"


def test_an_error_with_no_reason_fails_the_chunk_as_before(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    class FailsNoReason(FakeRunner):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            raise RunnerError("HTTP 401: bad key")
    runner = FailsNoReason()
    job_id = make_job_ctx(ctx, stage="draft", options={})
    assert run_job(ctx, job_id, runner) == "done_with_errors"
    assert len(runner.requests) == 1
    with ctx.Session() as db:
        assert "retry" not in kinds(db, job_id)
        job = db.get(Job, job_id)
        assert job.log == [{"line_ids": [l.id for l in lines[1:]], "error": "Runner error: HTTP 401: bad key"}]


def test_a_stop_during_a_step_ends_the_chunk_quietly(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={})
    def fail(req, call_no):
        with ctx.Session() as db:
            db.get(Job, job_id).status = "cancelled"
            db.commit()
        return "failed"
    runner = FlakyRunner(fail=fail)
    assert run_job(ctx, job_id, runner) == "cancelled"
    assert len(runner.requests) == 1
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.log == []
        assert job.chunks_done == 1
        assert "failed" not in kinds(db, job_id)
        assert db.query(Line).filter_by(status="drafted").count() == 0


def test_a_pause_during_a_step_waits_before_the_next_call(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={})
    def fail(req, call_no):
        if call_no == 1:
            with ctx.Session() as db:
                db.get(Job, job_id).status = "paused"
                db.commit()
            return "failed"
        return None
    def fake_sleep(_):
        with ctx.Session() as db:
            db.get(Job, job_id).status = "running"
            db.commit()
    runner = FlakyRunner(fail=fail)
    assert run_job(ctx, job_id, runner, sleep=fake_sleep) == "done"
    assert len(runner.requests) == 2
    with ctx.Session() as db:
        events = db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id).all()
        messages = [e.message for e in events]
        assert "Paused" in messages
        assert "Resumed" in messages
        p_idx = messages.index("Paused")
        r_idx = messages.index("Resumed")
        assert p_idx < r_idx
        retry_events = [e for e in events if e.kind == "retry"]
        assert len(retry_events) == 1
        assert r_idx < events.index(retry_events[0])
        assert db.query(Line).filter_by(status="drafted").count() == 6


def test_a_line_reviewed_during_a_split_keeps_the_persons_text(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    target = lines[5]
    def fail(req, call_no):
        if call_no == 1:
            return "timeout"
        if target.id in req.line_ids:
            with ctx.Session() as db:
                l = db.get(Line, target.id)
                l.status = "reviewed"
                l.translation = "Mine"
                db.commit()
        return None
    runner = FlakyRunner(fail=fail)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    assert run_job(ctx, job_id, runner) == "done"
    with ctx.Session() as db:
        l = db.get(Line, target.id)
        assert l.translation == "Mine"
        assert l.status == "reviewed"
        assert db.query(Revision).filter_by(line_id=target.id).count() == 0
        assert db.query(AiResponse).filter_by(line_id=target.id).count() == 0


def test_a_blocked_prompt_is_never_sent_unchanged(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for l in lines[:5]:
            line = db.get(Line, l.id)
            line.status = "approved"
            line.translation = "done"
        db.commit()
    runner = FlakyRunner(fail=lambda req, call_no: "blocked" if call_no == 1 else None)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    assert run_job(ctx, job_id, runner) == "done"
    assert len(runner.requests) == 2
    assert runner.requests[1] != runner.requests[0]
    with ctx.Session() as db:
        retries = db.query(JobEvent).filter_by(job_id=job_id, kind="retry").all()
        assert len(retries) == 1
        assert retries[0].data["reason"] == "blocked"
        assert "with 4 lines of history" in retries[0].message
        assert db.query(Line).filter_by(status="drafted").count() == 2


def test_blocked_steps_run_in_order_then_split(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, call_no: "blocked" if len(req.line_ids) > 1 else None)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    assert run_job(ctx, job_id, runner) == "done"
    with ctx.Session() as db:
        assert db.query(Line).filter_by(status="drafted").count() == 6
        events = db.query(JobEvent).filter_by(job_id=job_id, kind="retry").order_by(JobEvent.id).all()
        messages = [e.message for e in events]
        idx1 = next(i for i, m in enumerate(messages) if "with 4 lines of history" in m)
        idx2 = next(i for i, m in enumerate(messages) if "with no history" in m and "no characters" not in m)
        idx3 = next(i for i, m in enumerate(messages) if "with no history and no characters block" in m)
        idx4 = next(i for i, m in enumerate(messages) if "Splitting" in m)
        assert idx1 < idx2 < idx3 < idx4


def test_the_characters_block_is_dropped_in_the_last_step(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        db.add(Character(name_jp="凛", aliases=["リン"], name_en="Rin"))
        db.add(GlossaryEntry(source_term="聖杯", target_term="Holy Grail"))
        resolve_speakers(db)
        db.commit()
    runner = FlakyRunner(fail=lambda req, call_no: "blocked" if call_no <= 3 else None)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    assert run_job(ctx, job_id, runner) == "done"
    assert len(runner.requests) == 4
    assert "- 凛 → Rin" in runner.requests[0].user
    assert "- 凛 → Rin" not in runner.requests[3].user
    assert "聖杯 → Holy Grail" in runner.requests[0].user
    assert "聖杯 → Holy Grail" in runner.requests[3].user


def test_the_no_history_step_sends_no_history(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, call_no: "blocked" if call_no in (2, 3) else None)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    assert run_job(ctx, job_id, runner, chunk_size=3) == "done"
    chunk1_source = lines[2].source_raw
    assert chunk1_source in runner.requests[1].user
    assert chunk1_source not in runner.requests[3].user


def test_a_line_blocked_to_the_end_reaches_needs_you(ctx_with_lines, make_job_ctx):
    from app.queries import needs_you_filter

    ctx, lines = ctx_with_lines
    target = lines[3]
    runner = FlakyRunner(fail=lambda req, call_no: "blocked" if target.id in req.line_ids else None)
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    assert run_job(ctx, job_id, runner) == "done_with_errors"
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.log == [{"line_ids": [target.id], "error": "Runner error: blocked by agy's prompt filter"}]
        assert db.get(Line, target.id).status == "untranslated"
        failed = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").one()
        assert failed.data["detail"] == "raw text"
        needs_you_lines = db.query(Line).filter(needs_you_filter(db)).all()
        assert target.id in [l.id for l in needs_you_lines]


def test_lines_translated_with_less_context_are_named_in_the_retry_event(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, call_no: "blocked" if call_no == 1 else None)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    assert run_job(ctx, job_id, runner) == "done"
    with ctx.Session() as db:
        retry_event = db.query(JobEvent).filter_by(job_id=job_id, kind="retry").one()
        assert retry_event.line_ids == [l.id for l in lines[1:]]


def test_a_run_that_keeps_failing_stops_as_failed(ctx_with_lines, make_job_ctx, monkeypatch):
    from app.queries import needs_you_filter
    from app.translation import ladder

    monkeypatch.setattr(ladder, "FAILED_LIMIT", 3)
    ctx, lines = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, call_no: "failed")
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner, chunk_size=2)
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed"
        sent_messages = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="chunk_sent")]
        assert not any("Chunk 3" in m for m in sent_messages)
        chunk_lines = [lines[1].id, lines[2].id]
        chunk_failures = [
            entry for entry in job.log if entry["line_ids"] and set(entry["line_ids"]).issubset(set(chunk_lines))
        ]
        assert len(chunk_failures) == 2
        assert all(f["error"].startswith("Run stopped: agy keeps failing: boom") for f in chunk_failures)
        failed_events = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").all()
        assert any(e.message.startswith("Run stopped: agy keeps failing") for e in failed_events)
        needs_you_lines = db.query(Line).filter(needs_you_filter(db)).all()
        for lid in chunk_lines:
            assert lid in [l.id for l in needs_you_lines]


def test_a_stopped_run_accepts_nothing_and_keeps_finished_lines(ctx_with_lines, make_job_ctx, monkeypatch):
    from app.translation import ladder

    monkeypatch.setattr(ladder, "FAILED_LIMIT", 3)
    ctx, lines = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, call_no: None if call_no == 1 else "failed")
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner, chunk_size=2)
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed"
        assert db.get(Line, lines[1].id).status == "drafted"
        assert db.get(Line, lines[2].id).status == "drafted"
        assert "accepted" not in job.summary


def test_a_blocked_run_stops_at_the_blocked_limit(ctx_with_lines, make_job_ctx, monkeypatch):
    from app.translation import ladder

    monkeypatch.setattr(ladder, "BLOCKED_LIMIT", 4)
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, call_no: "blocked")
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner, chunk_size=2)
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed"
        failed_events = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").all()
        assert any(e.message.startswith("Run stopped: agy blocks every prompt") for e in failed_events)


def test_a_run_that_recovers_is_not_halted(ctx_with_lines, make_job_ctx, monkeypatch):
    from app.translation import ladder

    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, call_no: "failed" if call_no % 2 == 1 else None)
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner, chunk_size=2)
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"


def test_agy_calls_are_tagged_with_the_job(ctx_with_lines, make_job_ctx):
    from app.core import proc as procs

    ctx, _ = ctx_with_lines
    seen = {}

    class OwnerRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            key = "naming" if req.system.startswith(SYSTEM_PREFIX) else "chunk"
            seen[key] = procs.current_owner.get()
            return super().translate(req, on_retry)

    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, OwnerRunner())
    assert seen == {"naming": (ctx.slug, job_id), "chunk": (ctx.slug, job_id)}


def test_a_kill_during_the_naming_call_ends_quietly(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines

    class KilledNamingRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            if req.system.startswith(SYSTEM_PREFIX):
                with ctx.Session() as db:
                    db.get(Job, job_id).status = "cancelled"
                    db.commit()
                raise RunnerError("agy exited with code -9", reason="failed")
            return super().translate(req, on_retry)

    runner = KilledNamingRunner()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner)
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "cancelled"
        msgs = messages(db, job_id)
        assert not any(m.startswith("Could not name") for m in msgs)
    assert runner.requests == []


def test_a_call_is_not_started_for_a_cancelled_job(ctx_with_lines, make_job_ctx, monkeypatch):
    from app.translation import pipeline

    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={})
    runner = FakeRunner()
    orig_announce = pipeline._announce

    def cancel_and_announce(db, run, project, index, chunk, request, context=None):
        db.get(Job, job_id).status = "cancelled"
        db.commit()
        return orig_announce(db, run, project, index, chunk, request, context)

    monkeypatch.setattr(pipeline, "_announce", cancel_and_announce)
    outcome = run_job(ctx, job_id, runner)
    assert outcome == "cancelled"
    assert runner.requests == []
    with ctx.Session() as db:
        assert kinds(db, job_id).count("failed") == 0
        assert db.query(Line).filter_by(status="drafted").count() == 0


def test_a_naming_error_without_a_stop_still_says_so(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    runner = NamingFails(RunnerError("agy exited with code -9", reason="failed"))
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner)
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done"
        msgs = messages(db, job_id)
        assert any(m.startswith("Could not name") for m in msgs)
    assert len(runner.requests) == 1


def test_every_chunk_event_carries_its_chunk_index(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, FakeRunner(retries=1), chunk_size=2)
    with ctx.Session() as db:
        events = db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id).all()
        actual = [(e.kind, e.data.get("chunk_index")) for e in events]
        expected = [
            (kind, i)
            for i in (1, 2, 3)
            for kind in ("chunk_sent", "context", "retry", "reply", "info", "qc")
        ]
        assert actual == [("info", None), *expected]


def test_ladder_events_carry_the_chunk_index(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "failed" if len(req.line_ids) > 1 else None)
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, runner, chunk_size=3)
    with ctx.Session() as db:
        events = db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id).all()
        chunks = {
            e.data["chunk_index"]: (e.data["first_ordinal"], e.data["last_ordinal"])
            for e in events
            if e.kind == "chunk_sent"
        }
        assert chunks == {1: (1, 3), 2: (4, 6)}
        line_ordinals = {l.id: l.ordinal for l in lines}
        retries = [e for e in events if e.kind == "retry"]
        assert retries
        indexes_seen = set()
        for e in retries:
            ci = e.data.get("chunk_index")
            indexes_seen.add(ci)
            first_ord, last_ord = chunks[ci]
            assert all(first_ord <= line_ordinals[lid] <= last_ord for lid in e.line_ids)
        assert indexes_seen == {1, 2}


def test_a_failed_chunk_and_its_retry_share_an_index(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, FakeRunner(drop={lines[3].id}), chunk_size=2)
    with ctx.Session() as db:
        events = db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id).all()
        retry = [e for e in events if e.kind == "retry" and e.data.get("reason") == "missing ids"]
        assert len(retry) == 1
        assert retry[0].data.get("chunk_index") == 2
        failed = [e for e in events if e.kind == "failed"]
        assert len(failed) == 1
        assert failed[0].data.get("chunk_index") == 2
        reply_indexes = [e.data.get("chunk_index") for e in events if e.kind == "reply"]
        assert reply_indexes == [1, 2, 2, 3]


def test_a_chunk_that_no_longer_parses_fails_with_its_index(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={}, status="paused")

    def change_settings(_):
        with ctx.Session() as db:
            db.query(Project).one().parser_config = {**SAMPLE_CONFIG.to_dict(), "skip_blocks": [["ruby", "endruby"]]}
            db.get(Job, job_id).status = "running"
            db.commit()

    runner = FakeRunner()
    run_job(ctx, job_id, runner, sleep=change_settings)
    with ctx.Session() as db:
        failed = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").one()
        assert failed.data.get("chunk_index") == 1
        assert failed.data.get("note", "").startswith("Re-import needed:")


def test_parallel_workers_never_mix_chunk_indexes(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    other = add_second_file(ctx)
    barrier = threading.Barrier(2, timeout=5)

    class Together(FakeRunner):
        def translate(self, req, on_retry=None):
            barrier.wait()
            return super().translate(req, on_retry)

    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, Together(drop={lines[3].id, other.id}))
    with ctx.Session() as db:
        events = db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id).all()
        file_to_chunk = {e.data["file"]: e.data["chunk_index"] for e in events if e.kind == "chunk_sent"}
        for e in events:
            if e.kind in ("retry", "failed"):
                target_file = "scenario/first.ks" if e.line_ids[0] == lines[3].id else "scenario/second.ks"
                assert e.data.get("chunk_index") == file_to_chunk[target_file]
        reply_indexes = [e.data.get("chunk_index") for e in events if e.kind == "reply"]
        assert sorted(reply_indexes) == [1, 1, 2, 2]


def test_run_level_events_carry_no_chunk_index(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner())
    with ctx.Session() as db:
        events = db.query(JobEvent).filter_by(job_id=job_id).all()
        run_level = [
            e for e in events
            if e.message == "Run started" or e.message.startswith("Accepted ")
        ]
        assert run_level
        for e in run_level:
            assert "chunk_index" not in e.data


def test_a_finished_run_saves_its_figures_in_the_summary(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, FakeRunner(retries=1))
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.summary["figures"] == {
            "retries": 1,
            "tokens_in": 100,
            "tokens_out": 20,
            "avg_latency_ms": 5,
            "cost": None,
            "batch_cost": None,
            "cost_partial": True,
            "by_stage": {"draft": {"calls": 1, "tokens_in": 100, "tokens_out": 20, "cost": None}},
        }


def test_a_run_that_stops_early_saves_its_figures_too(ctx_with_lines, make_job_ctx, monkeypatch):
    from app.translation import ladder

    monkeypatch.setattr(ladder, "FAILED_LIMIT", 3)
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, call_no: "failed")
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, runner, chunk_size=2)
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed"
        assert set(job.summary["figures"]) == {
            "retries", "tokens_in", "tokens_out", "avg_latency_ms", "cost", "batch_cost", "cost_partial", "by_stage"
        }
        assert set(job.summary["figures"]["by_stage"]) == {"names"}  # nothing was drafted, only the naming call answered
        assert job.summary["figures"]["tokens_in"] == 100  # the naming call's tokens, no draft tokens


def test_save_translation_clears_qc_ignored(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.qc_ignored = ["JP_PUNCTUATION"]
        db.commit()
        config = SAMPLE_CONFIG
        save_translation(
            db, line, Reply(text="Hello", note="note"), stage="draft", author="fake", job_id=None, config=config
        )
        db.commit()
        assert line.qc_ignored == []


def test_a_draft_reply_with_term_notes_stores_them(ctx_with_lines):
    from app.db.models import GlossaryEntry
    from app.glossary_forms import note_for

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        entry = GlossaryEntry(source_term="あたし", target_term="Atashi", kind="flexible")
        db.add(entry)
        db.flush()
        save_translation(db, line, Reply(text="Hello", note=None, extra={"term_notes": {str(entry.id): "a boast"}}),
                         stage="draft", author="fake", job_id=None, config=SAMPLE_CONFIG)
        db.commit()
        assert note_for(db, entry.id, line.id) == "a boast"


def test_a_redraft_replaces_the_lines_notes(ctx_with_lines):
    from app.db.models import GlossaryEntry
    from app.glossary_forms import note_for

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        entry = GlossaryEntry(source_term="あたし", target_term="Atashi", kind="flexible")
        db.add(entry)
        db.flush()
        save_translation(db, line, Reply(text="Hello", note=None, extra={"term_notes": {str(entry.id): "a boast"}}),
                         stage="draft", author="fake", job_id=None, config=SAMPLE_CONFIG)
        save_translation(db, line, Reply(text="Hi", note=None), stage="draft", author="fake", job_id=None,
                         config=SAMPLE_CONFIG)
        db.commit()
        assert note_for(db, entry.id, line.id) is None


def test_save_translation_removes_review_flags_and_keeps_spot_check_flags(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.flags = [
            {"stage": "review", "author": "rev", "note": "Rev flag", "created_at": "2026-10-27T00:00:00Z"},
            {"stage": "spot-check", "author": "human", "note": "Spot flag", "created_at": "2026-10-27T00:00:00Z"},
        ]
        db.commit()
        config = SAMPLE_CONFIG
        save_translation(
            db, line, Reply(text="Hello", note="note"), stage="draft", author="fake", job_id=None, config=config
        )
        db.commit()
        assert len(line.flags) == 1
        assert line.flags[0]["stage"] == "spot-check"





def test_each_stage_chunks_by_its_own_runner(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    draft, review = FakeRunner(), FakeReviewRunner()
    draft.chunk_size, review.chunk_size = 2, 3
    run_pipeline(ctx, make_job_ctx(ctx, stage="draft", options={}), draft, review_runner=review)
    assert [len(req.line_ids) for req in draft.requests] == [2, 2, 2]
    assert [len(req.line_ids) for req in review.requests] == [3, 3]


def test_draft_logs_its_stage_line(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        db.get(Line, lines[1].id).status = "approved"
        db.commit()
    runner = FakeRunner()
    runner.chunk_size = 2
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, runner)
    with ctx.Session() as db:
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="info", message="Draft: 5 lines, 3 chunks of up to 2 lines").count() == 1


def test_queued_stage_line_names_the_size(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[1:4]:
            db.get(Line, line.id).status = "approved"
        db.commit()
    review = FakeReviewRunner()
    review.chunk_size = 2
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_pipeline(ctx, job_id, FakeRunner(), review_runner=review)
    with ctx.Session() as db:
        event = db.query(JobEvent).filter_by(job_id=job_id, kind="review_queued").one()
        assert event.message == "Review: 3 lines, 2 chunks of up to 2 lines"


def test_chunk_size_argument_still_overrides(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    runner = FakeRunner()
    run_job(ctx, make_job_ctx(ctx, stage="draft", options={}), runner, chunk_size=1)
    assert [len(req.line_ids) for req in runner.requests] == [1] * 6


def test_runner_chunk_size_is_respected(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={})
    runner = FakeRunner()
    runner.chunk_size = 2
    run_job(ctx, job_id, runner)
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.chunks_done == job.chunks_total == 3
    assert len(runner.requests) == 3
    for req in runner.requests:
        assert len(req.line_ids) == 2


def test_draft_ignores_out_of_range_term_note_ids_when_saving(ctx_with_lines):
    from app.db.models import GlossaryEntry
    from app.glossary_forms import note_for

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        entry = GlossaryEntry(source_term="あたし", target_term="Atashi", kind="flexible")
        db.add(entry)
        db.flush()
        notes = {str(2**63): "bad", str(-(2**63)-1): "bad", str(entry.id): "valid"}
        save_translation(db, line, Reply(text="Hello", note=None, extra={"term_notes": notes}),
                         stage="draft", author="fake", job_id=None, config=SAMPLE_CONFIG)
        db.commit()
        assert note_for(db, entry.id, line.id) == "valid"


def test_a_draft_of_a_speech_keeps_its_quote_marks(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.source_raw = "「ね？　大丈夫なのよ」"
        save_translation(db, line, Reply(text="See? You'll be fine.", note=None),
                         stage="draft", author="fake", job_id=None, config=SAMPLE_CONFIG)
        db.commit()
        assert line.translation == '"See? You\'ll be fine."'
        assert db.query(Revision).filter_by(line_id=line.id).order_by(Revision.id.desc()).first().text == line.translation


def test_draft_history_shows_the_earlier_lines_japanese_but_not_their_english(ctx_with_lines):
    # An earlier Draft slip was copied into later lines through its English in Draft's history
    # (docs/records/2026-11-30-draft-attrib-results.md); Review and later stages still read the neighbours' English.
    from app.projects import parser_config
    from app.translation.review import build_review_request
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        lines = db.query(Line).order_by(Line.ordinal).all()
        for line in lines[:4]:
            line.translation = f"EN {line.id}"
        db.commit()
        project = db.query(Project).one()
        config = parser_config(project)
        draft = pipeline_module._build_draft_request(db, project, lines[4:], config, None, True)
        review = build_review_request(db, project, lines[4:], config)
    history = draft.user.split("Previous lines (context only, do not translate):")[1].split("Translate these lines:")[0]
    assert history.strip() and "EN " not in draft.user
    assert not any(row.startswith("→ ") for row in history.split("\n"))
    assert any(row.startswith("→ EN ") for row in review.user.split("\n"))
