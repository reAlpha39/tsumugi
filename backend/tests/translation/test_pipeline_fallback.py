import re
import threading
import time

import pytest

from app.db.models import Job, JobEvent, Line, Revision, ScriptFile
from app.translation import ladder, pipeline
from app.translation.events import stage_figures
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
    assert any("fb failed" in message and "boom 1" in message for message in _events(ctx, job_id, "warning"))
    assert len(runner.requests) == 3  # the first call, then ladder steps 1 and 2
    retries = _events(ctx, job_id, "retry")
    assert "with 4 lines of history" in retries[0] and "with no history" in retries[1]
    results, _ = _flatten(captured)
    assert [r.fallback for r in results] == [None]


def test_failed_then_blocked_retry_records_blocked_fallback(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "failed" if n == 1 else "blocked")
    fb = FB(fail=lambda req, n: None)
    _, _, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)
    results, _ = _flatten(captured)
    assert results[0].fallback == "blocked"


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


def test_partial_fallback_reply_fails_leftovers_without_resending(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "blocked" if n == 1 else None)
    fb = FB(fail=lambda req, n: None, drop={lines[2].id})

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done_with_errors"
    assert len(runner.requests) == 1  # the leftover never went back to the stage runner
    assert [len(req.line_ids) for req in fb.requests] == [6]
    assert not _events(ctx, job_id, "retry")
    results, failures = _flatten(captured)
    assert [(f.line_ids, f.error) for f in failures] == [([lines[2].id], MISSING_ERROR)]
    assert len(results) == 1 and results[0].fallback == "blocked"
    assert set(results[0].replies) == {line.id for line in lines[1:7]} - {lines[2].id}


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


def test_empty_fallback_response_is_one_diagnostic_attempt(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "failed")

    class EmptyFB(FB):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            return RunnerResult({}, 1, 1, 1, self.model, diagnostic_response="")

    fb = EmptyFB(fail=lambda req, n: None)
    _, _, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb, chunk_size=1)
    _, failures = _flatten(captured)
    assert failures
    for failure in failures:
        fallback_attempts = [a for a in failure.diagnostics["attempts"] if a["runner"] == fb.name]
        assert len(fallback_attempts) == 1
        assert fallback_attempts[0]["response"] == ""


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


def test_a_streak_halt_carries_the_tripping_call_as_details(ctx_with_lines, make_job_ctx, monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    ctx, _ = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "timeout")

    job_id, _, _ = _go(ctx, make_job_ctx, monkeypatch, runner, FB(fail=lambda req, n: None), chunk_size=2,
                       entry=run_pipeline)

    with ctx.Session() as db:
        (stopped,) = [e for e in db.query(JobEvent).filter_by(job_id=job_id, kind="failed")
                      if e.message.startswith("Run stopped: agy keeps failing")]
    (attempt,) = stopped.data["diagnostics"]["attempts"]
    assert attempt["runner"] == "fake" and attempt["reason"] == "boom 2"
    assert attempt["line_ids"] == list(runner.requests[1].line_ids)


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


# --- saving what the fallback answered ---------------------------------------------------------------------------

BLOCKED = "(Answered by fb: {} blocked the prompt.)"


def _fb_review(cls, actions=None):
    """A fallback of the same kind as the stage's runner, named fb."""

    class Fb(cls):
        author, name, model = "api:fb", "fb", "fb-model"

    return Fb(actions=actions)


def _blocked(cls):
    return cls(fail=lambda req, n: "blocked")


def _run_stage(ctx, make_job_ctx, runner, fb, stage, **kwargs):
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    gate = threading.Semaphore(fb.max_concurrency)
    outcome = run_job(ctx, job_id, runner, stage=stage, fallback=fb, fallback_gate=gate, sleep=lambda s: None, **kwargs)
    return job_id, outcome


def _drafted(ctx, texts):
    from app.qc.rules import apply_qc
    from tests.fixtures import SAMPLE_CONFIG

    with ctx.Session() as db:
        for lid, text in texts.items():
            line = db.get(Line, lid)
            line.status, line.translation = "drafted", text
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()


def _responses(ctx, line_id, stage):
    from app.db.models import AiResponse

    with ctx.Session() as db:
        return [(r.author, r.action, r.note) for r in db.query(AiResponse).filter_by(line_id=line_id, stage=stage)]


def _revision_authors(ctx, line_id, stage):
    with ctx.Session() as db:
        return [r.author for r in db.query(Revision).filter_by(line_id=line_id, stage=stage)]


def test_draft_from_the_fallback(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "blocked")
    fb = FB(fail=lambda req, n: None)

    _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    lid = lines[1].id
    assert _revision_authors(ctx, lid, "draft") == ["api:fb"]
    # FakeRunner's replies carry a note of their own: the sentence follows it
    assert _responses(ctx, lid, "draft") == [("api:fb", "translated", f"note {lid} " + BLOCKED.format("fake"))]


def test_a_note_less_draft_reply_gets_the_sentence_alone(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "blocked")

    class Bare(FB):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            return RunnerResult({i: Reply(r.text, None) for i, r in result.replies.items()}, 1, 1, 1, self.model)

    _go(ctx, make_job_ctx, monkeypatch, runner, Bare(fail=lambda req, n: None))

    assert _responses(ctx, lines[1].id, "draft") == [("api:fb", "translated", BLOCKED.format("fake"))]


def test_failed_sentence(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "failed")
    fb = FB(fail=lambda req, n: None)

    _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    (_, _, note) = _responses(ctx, lines[1].id, "draft")[0]
    assert note.endswith("(Answered by fb: fake failed.)")


def test_review_rewrite_from_the_fallback(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    lid = lines[1].id
    _drafted(ctx, {lid: "Original draft"})
    fb = _fb_review(FakeReviewRunner, {lid: {"action": "rewrite", "text": "Better", "note": "wrong subject"}})

    _run_stage(ctx, make_job_ctx, _blocked(FakeReviewRunner), fb, "review")

    assert _revision_authors(ctx, lid, "review") == ["api:fb"]
    assert _responses(ctx, lid, "review") == [("api:fb", "rewrote", "wrong subject " + BLOCKED.format("fake-review"))]


def test_review_flag_from_the_fallback_keeps_the_sentence_in_the_flag(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    lid = lines[1].id
    _drafted(ctx, {lid: "Original draft"})
    fb = _fb_review(FakeReviewRunner, {lid: {"action": "flag", "note": "unclear"}})

    _run_stage(ctx, make_job_ctx, _blocked(FakeReviewRunner), fb, "review")

    with ctx.Session() as db:
        (flag,) = db.get(Line, lid).flags
    assert (flag["author"], flag["note"]) == ("api:fb", "unclear " + BLOCKED.format("fake-review"))


def test_fluency_rewrite_from_the_fallback(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    lid = lines[1].id
    _drafted(ctx, {lid: "Original draft text."})
    fb = _fb_review(FakeFluencyRunner, {lid: {"action": "rewrite", "text": "Polished text.", "note": "smoother"}})

    _run_stage(ctx, make_job_ctx, _blocked(FakeFluencyRunner), fb, "fluency")

    assert _revision_authors(ctx, lid, "fluency") == ["api:fb"]
    assert _responses(ctx, lid, "fluency") == [("api:fb", "rewrote", "smoother " + BLOCKED.format("fake-fluency"))]


def test_fluency_guard_trip_from_the_fallback_keeps_the_sentence(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    lid = lines[1].id
    _drafted(ctx, {lid: "Good morning, Tanaka-san."})
    fb = _fb_review(FakeFluencyRunner, {lid: {"action": "rewrite", "text": "Good morning, Tanaka.", "note": "x"}})

    job_id, _ = _run_stage(ctx, make_job_ctx, _blocked(FakeFluencyRunner), fb, "fluency")

    sentence = BLOCKED.format("fake-fluency")
    with ctx.Session() as db:
        (flag,) = db.get(Line, lid).flags
        assert flag["author"] == "api:fb" and flag["note"].endswith(sentence) and "Tanaka-san" in flag["note"]
    (author, action, note) = _responses(ctx, lid, "fluency")[0]
    assert (author, action) == ("api:fb", "flagged") and note.endswith(sentence)


def test_autofix_repair_from_the_fallback(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    lid = lines[1].id
    _drafted(ctx, {lid: "word " * 60})  # overflows the box
    runner = FlakyRunner(fail=lambda req, n: "blocked")
    fb = FB(fail=lambda req, n: None)

    _run_stage(ctx, make_job_ctx, runner, fb, "autofix")

    assert _revision_authors(ctx, lid, "autofix") == ["api:fb"]
    ((author, action, note),) = _responses(ctx, lid, "autofix")
    assert (author, action) == ("api:fb", "fixed") and note.endswith(BLOCKED.format("fake"))


def test_escalate_noteless_reply_from_the_fallback(ctx_with_lines, make_job_ctx):
    from tests.translation.test_pipeline_escalate import _flag_lines

    ctx, lines = ctx_with_lines
    lid = lines[1].id
    _flag_lines(ctx, [lid])
    fb = _fb_review(FakeEscalateRunner)  # a keep with no note

    _run_stage(ctx, make_job_ctx, _blocked(FakeEscalateRunner), fb, "escalate")

    with ctx.Session() as db:
        (new_flag,) = db.get(Line, lid).flags
    sentence = BLOCKED.format("fake-escalate")
    assert new_flag["author"] == "api:fb" and "no reason" in new_flag["note"] and new_flag["note"].endswith(sentence)
    ((author, action, note),) = _responses(ctx, lid, "escalate")
    assert (author, action) == ("api:fb", "flagged") and note.endswith(sentence)


def test_summary_counts_fallback_lines(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    first = lines[1].id  # chunks of 3: the first is blocked, the second fails
    runner = FlakyRunner(fail=lambda req, n: "blocked" if req.line_ids[0] == first else "failed")
    fb = FB(fail=lambda req, n: None)

    job_id, _ = _run_stage(ctx, make_job_ctx, runner, fb, "draft", chunk_size=3)

    with ctx.Session() as db:
        assert db.get(Job, job_id).summary["fallback"] == {"answered": 6, "blocked": 3, "failed": 3, "quota": 0}


def test_summary_counts_a_blocked_chunk_and_a_failed_line(ctx_with_lines, make_job_ctx):
    from app.translation.pipeline import _count_fallback

    class FakeJob:
        summary = {"stage": "draft"}

    job = FakeJob()
    reply = Reply("x", None)
    _count_fallback(
        job,
        [
            RunnerResult({1: reply, 2: reply, 3: reply}, 1, 1, 1, "m", fallback="blocked"),
            RunnerResult({4: reply}, 1, 1, 1, "m", fallback="failed"),
            RunnerResult({5: reply}, 1, 1, 1, "m"),  # the stage runner's own
        ],
    )
    assert job.summary == {"stage": "draft", "fallback": {"answered": 4, "blocked": 3, "failed": 1, "quota": 0}}
    _count_fallback(job, [RunnerResult({6: reply}, 1, 1, 1, "m", fallback="failed")])  # a later chunk adds to it
    assert job.summary["fallback"] == {"answered": 5, "blocked": 3, "failed": 2, "quota": 0}
    _count_fallback(job, [RunnerResult({7: reply, 8: reply}, 1, 1, 1, "m", fallback="quota")])  # a quota reroute
    assert job.summary["fallback"] == {"answered": 7, "blocked": 3, "failed": 2, "quota": 2}


def test_no_fallback_answers_leaves_no_fallback_key(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    job_id, _, _ = _go(ctx, make_job_ctx, monkeypatch, FlakyRunner(fail=lambda req, n: None), FB(fail=lambda r, n: None))

    with ctx.Session() as db:
        assert "fallback" not in db.get(Job, job_id).summary


def _reply_events(ctx, job_id):
    with ctx.Session() as db:
        return [e.data for e in db.query(JobEvent).filter_by(job_id=job_id, kind="reply").order_by(JobEvent.id)]


def test_a_fallback_answer_is_recorded_as_fallback(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    runner = FlakyRunner(fail=lambda req, n: "blocked")
    fb = FB(fail=lambda req, n: None)

    job_id, _, _ = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    replies = _reply_events(ctx, job_id)
    assert replies and all(r.get("fallback") is True for r in replies)  # the stage runner answered nothing
    with ctx.Session() as db:
        assert set(stage_figures(db, job_id)) == {"fallback"}


def test_the_stage_runners_answer_is_not_marked_fallback(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines

    job_id, _, _ = _go(ctx, make_job_ctx, monkeypatch, FakeRunner(), FB(fail=lambda req, n: None))

    replies = _reply_events(ctx, job_id)
    assert replies and all("fallback" not in r for r in replies)


# --- lines the stage runner leaves out ----------------------------------------------------------------------------


def test_a_line_left_out_after_its_retry_goes_to_the_fallback(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    left = lines[2].id
    runner = FlakyRunner(fail=lambda req, n: None, drop={left})
    fb = FB(fail=lambda req, n: None)

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done"
    assert [list(req.line_ids) for req in runner.requests] == [[line.id for line in lines[1:7]], [left]]
    assert [list(req.line_ids) for req in fb.requests] == [[left]]
    (message,) = _events(ctx, job_id, "fallback")
    assert message == f"fake still failed on line #{left} ({MISSING_ERROR}). Sending them to fb"
    results, failures = _flatten(captured)
    assert failures == []
    assert [r.fallback for r in results] == [None, None, "failed"]
    assert results[2].replies[left].answered_with == "(Answered by fb: fake failed.)"
    assert results[2].replies[left].answered_by == "api:fb"


def test_lines_left_out_of_one_chunk_go_to_the_fallback_together(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    left = [lines[2].id, lines[5].id]
    runner = FlakyRunner(fail=lambda req, n: None, drop=set(left))
    fb = FB(fail=lambda req, n: None)

    _, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done"
    assert [list(req.line_ids) for req in fb.requests] == [left]
    _, failures = _flatten(captured)
    assert failures == []


def test_a_line_the_fallback_leaves_out_too_fails_as_missing(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    left = lines[2].id
    runner = FlakyRunner(fail=lambda req, n: None, drop={left})
    fb = FB(fail=lambda req, n: None, drop={left})

    _, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done_with_errors"
    assert len(fb.requests) == 1
    _, failures = _flatten(captured)
    assert [(f.line_ids, f.error) for f in failures] == [([left], f"{MISSING_ERROR} (fallback fb also failed: fb answered none of the asked lines)")]


def test_a_failing_fallback_names_both_errors(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    left = lines[2].id
    runner = FlakyRunner(fail=lambda req, n: None, drop={left})
    fb = FB(fail=lambda req, n: "failed")

    _, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done_with_errors"
    _, failures = _flatten(captured)
    assert [(f.line_ids, f.error) for f in failures] == [([left], f"{MISSING_ERROR} (fallback fb also failed: boom 1)")]
    assert failures[0].diagnostics["runner"] is None  # both runners' attempts are kept
    assert {a["runner"] for a in failures[0].diagnostics["attempts"]} == {"fake", "fb"}


def test_a_split_parts_left_out_line_never_reaches_the_fallback(ctx_with_lines, make_job_ctx, monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 10_000)
    ctx, lines = ctx_with_lines
    left = lines[2].id
    runner = FlakyRunner(fail=lambda req, n: "failed" if len(req.line_ids) == 6 else None, drop={left})
    fb = FB(fail=lambda req, n: "failed")

    _, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done_with_errors"
    assert [len(req.line_ids) for req in fb.requests] == [6]  # the whole piece once, never the split part's line
    _, failures = _flatten(captured)
    assert [(f.line_ids, f.error) for f in failures] == [([left], MISSING_ERROR)]


def test_a_ladder_steps_left_out_line_does_not_ask_the_fallback_again(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    left = lines[2].id
    runner = FlakyRunner(fail=lambda req, n: "blocked" if n == 1 else None, drop={left})
    fb = FB(fail=lambda req, n: "failed")

    _, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done_with_errors"
    assert len(fb.requests) == 1  # asked once for the blocked piece, not again for the left-out line
    _, failures = _flatten(captured)
    assert [(f.line_ids, f.error) for f in failures] == [([left], MISSING_ERROR)]


def test_a_left_out_line_without_a_fallback_is_unchanged(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    left = lines[2].id
    runner = FlakyRunner(fail=lambda req, n: None, drop={left})

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, None)

    assert outcome == "done_with_errors"
    assert len(runner.requests) == 2
    assert _events(ctx, job_id, "fallback") == []
    _, failures = _flatten(captured)
    assert [(f.line_ids, f.error) for f in failures] == [([left], MISSING_ERROR)]


def test_a_line_left_out_after_a_failed_retry_goes_to_the_fallback_once(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    left = lines[2].id
    runner = FlakyRunner(fail=lambda req, n: "failed" if n == 1 else None, drop={left})
    fb = FB(fail=lambda req, n: "failed")

    _, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done_with_errors"
    assert [list(req.line_ids) for req in fb.requests] == [[left]]  # not asked for the failed call, once for the line
    _, failures = _flatten(captured)
    assert [(f.line_ids, f.error) for f in failures] == [([left], f"{MISSING_ERROR} (fallback fb also failed: boom 1)")]


def test_one_blocked_line_in_thirty_takes_the_steps_only_on_the_first_piece_and_that_line(
    ctx_with_lines, make_job_ctx, monkeypatch
):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        script = ScriptFile(relative_path="thirty.ks", source_sha256="x")
        db.add(script)
        db.flush()
        rows = [
            Line(file_id=script.id, ordinal=i, line_type="narration", source_raw=f"行{i:02d}", source_hash=f"t{i}")
            for i in range(30)
        ]
        db.add_all(rows)
        db.commit()
        ids, bad = [r.id for r in rows], rows[7].id
    runner = FlakyRunner(fail=lambda req, n: "blocked" if bad in req.line_ids else None)

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, None)

    ours = [r for r in runner.requests if set(r.line_ids) & set(ids)]
    # 30 + 3 steps; 15, 8, 4, 2 and 1 blocked halves each one plain call (5); the clean halves 7, 4, 2, 1 and 15
    # one each (5); the single line's 3 steps: 4 + 5 + 5 + 3 = 17 (it was 29 with the steps on every blocked half)
    assert len(ours) == 17
    retries = [m for m in _events(ctx, job_id, "retry") if "blocked the prompt. Retrying" in m]
    assert len(retries) == 6  # 3 on the 30-line piece, 3 on the single line
    _, failures = _flatten(captured)
    assert [(f.line_ids, f.blocked) for f in failures] == [([bad], True)]
    with ctx.Session() as db:
        drafted = {l.id for l in db.query(Line).filter(Line.id.in_(ids), Line.status == "drafted")}
    assert drafted == set(ids) - {bad}
