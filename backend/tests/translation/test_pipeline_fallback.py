import re
import threading
import time

import pytest

from app.db.models import Job, JobEvent, Line, Revision, ScriptFile
from app.translation import ladder, pipeline
from app.translation.ladder import describe_lines
from app.translation.pipeline import MISSING_ERROR, run_job, run_pipeline
from app.translation.runners import Reply, RunnerError, RunnerResult
from tests.fakes import FakeEscalateRunner, FakeFluencyRunner, FakeReviewRunner, FakeRunner, FlakyRunner


class FallbackRunner(FakeRunner):
    name, model = "fb", "fb-model"


def _recording_start(monkeypatch):
    seen = []
    real = pipeline._start

    def start(*args, **kwargs):
        result = real(*args, **kwargs)
        seen.append(result[0])
        return result

    monkeypatch.setattr(pipeline, "_start", start)
    return seen


def test_the_fallback_reaches_every_stage_run(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    seen = _recording_start(monkeypatch)
    fallback = FallbackRunner()

    run_pipeline(
        ctx,
        make_job_ctx(ctx, stage="draft", options={"pipeline": True}),
        FakeRunner(),
        review_runner=FakeReviewRunner(),
        fluency_runner=FakeFluencyRunner(),
        escalate_runner=FakeEscalateRunner(),
        fallback_runner=fallback,
    )

    assert {"draft", "review", "fluency", "escalate"} <= {run.stage for run in seen}
    assert all(run.fallback is fallback for run in seen)
    assert len({id(run.fallback_gate) for run in seen}) == 1  # one gate for the whole run
    assert isinstance(seen[0].fallback_gate, threading.Semaphore)


@pytest.mark.parametrize("stage", ["draft", "review", "fluency", "autofix", "escalate"])
def test_start_builds_every_stage_with_the_fallback(ctx_with_lines, make_job_ctx, stage):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})

    run, _, _ = pipeline._start(ctx, job_id, FakeRunner(), 30, lambda _: None, stage=stage, fallback=FallbackRunner())

    assert run.fallback.name == "fb"
    assert run.fallback_gate is not None


def test_no_fallback_for_the_same_runner(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    seen = _recording_start(monkeypatch)

    run_pipeline(
        ctx,
        make_job_ctx(ctx, stage="draft", options={"pipeline": True}),
        FakeRunner(),
        review_runner=FakeReviewRunner(),
        fallback_runner=FakeReviewRunner(),  # same name as the review runner
    )

    by_stage = {run.stage: run.fallback for run in seen}
    assert by_stage["review"] is None
    assert by_stage["draft"].name == "fake-review"


def test_no_fallback_means_none_on_every_run(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    seen = _recording_start(monkeypatch)

    run_pipeline(ctx, make_job_ctx(ctx, stage="draft", options={"pipeline": True}), FakeRunner())

    assert seen and all(run.fallback is None and run.fallback_gate is None for run in seen)


class FB(FlakyRunner):
    """A fallback runner that scripts its failures like FlakyRunner."""

    author, name, model = "api:fb", "fb", "fb-model"


def _go(ctx, make_job_ctx, monkeypatch, runner, fb, *, stage="draft", chunk_size=None, entry=run_job):
    """Runs one stage and returns (job id, outcome, what `_translate` returned for each chunk)."""
    captured = []
    real = pipeline._translate

    def spy(*args, **kwargs):
        out = real(*args, **kwargs)
        captured.append(out)
        return out

    monkeypatch.setattr(pipeline, "_translate", spy)
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    kwargs = {} if chunk_size is None else {"chunk_size": chunk_size}
    if entry is run_job:
        gate = threading.Semaphore(fb.max_concurrency) if fb else None
        outcome = run_job(
            ctx, job_id, runner, stage=stage, fallback=fb, fallback_gate=gate, sleep=lambda s: None, **kwargs
        )
    else:
        outcome = entry(ctx, job_id, runner, fallback_runner=fb, sleep=lambda s: None, **kwargs)
    return job_id, outcome, captured


def _events(ctx, job_id, kind):
    with ctx.Session() as db:
        return [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind=kind).order_by(JobEvent.id)]


def _flatten(captured):
    return [r for results, _ in captured for r in results], [f for _, failures in captured for f in failures]


def test_blocked_goes_to_the_fallback_with_the_same_request(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "blocked" if n == 1 else None)
    fb = FB(fail=lambda req, n: None)

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done"
    assert len(runner.requests) == 1 and len(fb.requests) == 1
    assert fb.requests[0].user == runner.requests[0].user
    assert _events(ctx, job_id, "retry") == []
    ids = fb.requests[0].line_ids
    assert _events(ctx, job_id, "fallback") == [
        f"fake blocked the prompt for {describe_lines(ids)}. "
        f"Sending it to fb with the full prompt, {fb.requests[0].prompt_chars:,} characters"
    ]
    results, failures = _flatten(captured)
    assert failures == [] and [r.fallback for r in results] == ["blocked"]
    assert {r.answered_by for r in results[0].replies.values()} == {"api:fb"}
    assert {r.answered_with for r in results[0].replies.values()} == {"(Answered by fb: fake blocked the prompt.)"}
    with ctx.Session() as db:
        assert db.query(Line).filter_by(status="drafted").count() == 6


def test_blocked_and_fallback_fails_runs_the_ladder(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "blocked" if n <= 2 else None)
    fb = FB(fail=lambda req, n: "failed")

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done"
    assert len(fb.requests) == 1
    assert len(runner.requests) == 3  # the first call, then ladder steps 1 and 2
    retries = _events(ctx, job_id, "retry")
    assert "with 4 lines of history" in retries[0] and "with no history" in retries[1]
    results, _ = _flatten(captured)
    assert [r.fallback for r in results] == [None]


def test_escalate_blocked_everywhere_still_marks_blocked(ctx_with_lines, make_job_ctx, monkeypatch):
    from tests.translation.test_pipeline_escalate import _flag_lines

    ctx, lines = ctx_with_lines
    _flag_lines(ctx, [lines[1].id])
    runner = FakeEscalateRunner(fail=lambda req, n: "blocked")

    class FBE(FakeEscalateRunner):
        author, name, model = "api:fb", "fb", "fb-model"

    fb = FBE(fail=lambda req, n: "failed")

    _, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb, stage="escalate")

    assert outcome == "done"
    assert len(fb.requests) == 1 and len(runner.requests) == 6
    _, failures = _flatten(captured)
    assert [f.blocked for f in failures] == [True]


def test_failed_goes_to_the_fallback_after_the_retry_before_the_split(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "failed" if len(req.line_ids) == 4 else None)
    fb = FB(fail=lambda req, n: None)

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb, chunk_size=4)

    assert outcome == "done"
    assert [len(req.line_ids) for req in fb.requests] == [4]
    assert len([r for r in runner.requests if len(r.line_ids) == 4]) == 2  # the call and its one retry
    assert not any("Splitting" in m for m in _events(ctx, job_id, "retry"))
    (message,) = _events(ctx, job_id, "fallback")
    assert message.startswith("fake still failed on 4 lines, #") and message.endswith("Sending them to fb")
    assert "(boom 2)" in message
    results, _ = _flatten(captured)
    assert [r.fallback for r in results] == ["failed", None]
    assert {r.answered_with for r in results[0].replies.values()} == {"(Answered by fb: fake failed.)"}


def test_failed_and_fallback_fails_splits_on_the_stage_runner(ctx_with_lines, make_job_ctx, monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 10_000)
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "failed")
    fb = FB(fail=lambda req, n: "failed")

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb, chunk_size=2)

    assert outcome == "done_with_errors"
    assert len(fb.requests) == 3  # once per chunk, never for the split parts
    _, failures = _flatten(captured)
    assert len(failures) == 6
    for failure in failures:
        assert re.fullmatch(r"Runner error: boom \d+ \(fallback fb also failed: boom \d+\)", failure.error), failure.error
    assert any("Splitting" in m for m in _events(ctx, job_id, "retry"))


def test_fallback_is_asked_once_per_piece(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "blocked" if len(req.line_ids) > 1 else None)
    fb = FB(fail=lambda req, n: "failed")

    job_id, outcome, _ = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done"
    assert len(fb.requests) == 1  # the split parts were blocked again and never went to the fallback
    assert any("Splitting" in m for m in _events(ctx, job_id, "retry"))


def test_a_reason_less_failure_goes_to_the_fallback_once_and_never_splits(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "")  # a RunnerError with no reason
    real = runner.translate

    def reasonless(req, on_retry=None):
        try:
            return real(req, on_retry)
        except RunnerError as e:
            raise RunnerError(str(e), reason=None)

    runner.translate = reasonless
    fb = FB(fail=lambda req, n: "failed")

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done_with_errors"
    assert len(fb.requests) == 1 and len(runner.requests) == 1
    _, failures = _flatten(captured)
    assert len(failures) == 1 and "(fallback fb also failed: boom 1)" in failures[0].error
    assert not any("Splitting" in m for m in _events(ctx, job_id, "retry"))


def test_partial_fallback_reply_retries_leftovers_on_the_fallback(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "blocked" if n == 1 else None)
    fb = FB(fail=lambda req, n: None, drop={lines[2].id})

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done_with_errors"
    assert len(runner.requests) == 1  # the leftover never went back to the stage runner
    assert [len(req.line_ids) for req in fb.requests] == [6, 1]
    assert "fb left line #" in _events(ctx, job_id, "retry")[0]
    results, failures = _flatten(captured)
    assert [(f.line_ids, f.error) for f in failures] == [([lines[2].id], MISSING_ERROR)]
    assert all(r.fallback == "blocked" for r in results)


def test_unasked_ids_and_empty_replies_are_missing(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "blocked" if n == 1 else None)

    class Strange(FB):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            return RunnerResult({999_999: Reply("x", None)}, 1, 1, 1, "fb-model")

    fb = Strange(fail=lambda req, n: None)

    _, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done"
    assert len(fb.requests) == 1
    assert len(runner.requests) == 2  # the first call, then ladder step 1
    results, _ = _flatten(captured)
    assert [r.fallback for r in results] == [None]
    assert all(r.answered_by is None for result in results for r in result.replies.values())


def test_stop_during_the_fallback_call_saves_nothing(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "blocked" if n == 1 else None)
    holder = {}

    class Stopper(FB):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db:
                db.get(Job, holder["job"]).status = "cancelled"
                db.commit()
            raise RunnerError("killed", reason="failed")  # a Stop kills the call, which then fails

    fb = Stopper(fail=lambda req, n: None)
    holder["job"] = job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    outcome = run_job(
        ctx, job_id, runner, fallback=fb, fallback_gate=threading.Semaphore(1), sleep=lambda s: None
    )

    assert outcome == "cancelled"
    with ctx.Session() as db:
        assert db.query(Revision).filter(Revision.job_id == job_id).count() == 0
        assert db.query(Line).filter_by(status="drafted").count() == 0


def test_halt_before_the_fallback_skips_it(ctx_with_lines, make_job_ctx, monkeypatch):
    monkeypatch.setattr(ladder, "BLOCKED_LIMIT", 1)
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "blocked")
    fb = FB(fail=lambda req, n: None)

    _, _, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert fb.requests == []
    _, failures = _flatten(captured)
    assert failures and all(f.error.startswith("Run stopped:") for f in failures)


def test_failed_streak_still_halts_with_a_working_fallback(ctx_with_lines, make_job_ctx, monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "timeout")
    fb = FB(fail=lambda req, n: None)

    job_id, _, _ = _go(ctx, make_job_ctx, monkeypatch, runner, fb, chunk_size=2, entry=run_pipeline)

    with ctx.Session() as db:
        assert db.get(Job, job_id).status == "failed"
    assert len(runner.requests) == 2  # chunk 3 was never sent
    assert len(fb.requests) == 1  # the second chunk's hand-off found the run halted
    assert any(m.startswith("Run stopped: agy keeps failing") for m in _events(ctx, job_id, "failed"))


def test_fallback_calls_respect_its_concurrency(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        for i in range(4):
            script = ScriptFile(relative_path=f"scenario/extra{i}.ks", source_sha256="x")
            db.add(script)
            db.flush()
            db.add(Line(file_id=script.id, ordinal=0, line_type="narration", source_raw="行", source_hash=f"h{i}"))
        db.commit()
    barrier = threading.Barrier(4, timeout=5)
    lock = threading.Lock()
    state = {"calls": 0, "active": 0, "peak": 0}

    class Together(FakeRunner):
        max_concurrency = 4

        def translate(self, req, on_retry=None):  # the first four calls are with the runner at once, then blocked
            with lock:
                state["calls"] += 1
                first = state["calls"] <= 4
            if first:
                barrier.wait()
                raise RunnerError("blocked", reason="blocked")
            return super().translate(req, on_retry)

    class Counting(FB):
        max_concurrency = 1

        def translate(self, req, on_retry=None):
            with lock:
                state["active"] += 1
                state["peak"] = max(state["peak"], state["active"])
            time.sleep(0.05)
            try:
                return super().translate(req, on_retry)
            finally:
                with lock:
                    state["active"] -= 1

    fb = Counting(fail=lambda req, n: None)

    _, outcome, _ = _go(ctx, make_job_ctx, monkeypatch, Together(), fb)

    assert outcome == "done"
    assert len(fb.requests) == 4 and state["peak"] == 1


def test_no_fallback_is_unchanged(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "blocked" if n == 1 else None)

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, None)

    assert outcome == "done"
    assert len(runner.requests) == 2
    assert _events(ctx, job_id, "fallback") == []
    assert "with 4 lines of history" in _events(ctx, job_id, "retry")[0]
    results, _ = _flatten(captured)
    assert all(r.fallback is None for r in results)
