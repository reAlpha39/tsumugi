import threading

import pytest

from app.translation import pipeline
from app.translation.pipeline import run_pipeline
from tests.fakes import FakeEscalateRunner, FakeFluencyRunner, FakeReviewRunner, FakeRunner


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
