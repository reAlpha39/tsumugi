import pytest

from app.translation import ladder
from app.translation.explicit import guard_error
from app.translation.runners import Reply, RunnerError, RunnerResult
from tests.fakes import FakeRunner
from tests.translation.test_pipeline_fallback import FB, _events, _flatten, _go


class Guarded(FakeRunner):
    """A CLI runner whose content guard keeps the calls `guard(req, n)` says from it."""

    def __init__(self, guard, **kw):
        super().__init__(**kw)
        self.guard = guard

    def translate(self, req, on_retry=None):
        if req.system.startswith("You name"):  # speaker naming: answer as FakeRunner does
            return super().translate(req, on_retry)
        self.requests.append(req)
        outcome = self.guard(req, len(self.requests))
        if outcome is True:
            raise guard_error("fake")
        if outcome:  # the CLI itself refused or failed the reduced prompt
            raise RunnerError(f"boom {len(self.requests)}", reason=outcome)
        return RunnerResult({i: Reply(f"EN{i}", None) for i in req.line_ids}, 100, 20, 5, "fake-model")


def test_guarded_context_word_is_answered_on_a_less_context_step(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    runner = Guarded(lambda req, n: n == 1)
    fb = FB(fail=lambda req, n: None)

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done"
    assert fb.requests == []
    assert len(runner.requests) == 2
    (retry,) = _events(ctx, job_id, "retry")
    assert retry.startswith("The content guard kept the prompt from fake. Retrying")
    results, failures = _flatten(captured)
    assert failures == [] and [r.fallback for r in results] == [None]


def test_guarded_chunk_goes_to_fallback_after_the_steps(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    runner = Guarded(lambda req, n: True)
    fb = FB(fail=lambda req, n: None)

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done"
    assert len(fb.requests) == 1 and len(runner.requests) > 1  # the steps ran before the hand-off
    assert fb.requests[0].user == runner.requests[0].user  # the full original prompt
    (message,) = _events(ctx, job_id, "fallback")
    assert message.startswith("The content guard kept the prompt from fake for ")
    results, _ = _flatten(captured)
    assert [r.fallback for r in results] == ["blocked"]
    assert {r.answered_with for r in results[0].replies.values()} == {
        "(Answered by fb: the content guard kept the prompt from fake.)"}


def test_guarded_blocks_do_not_halt_without_fallback(ctx_with_lines, make_job_ctx, monkeypatch):
    monkeypatch.setattr(ladder, "BLOCKED_LIMIT", 2)
    ctx, _ = ctx_with_lines
    runner = Guarded(lambda req, n: True)

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, None, chunk_size=1)

    assert outcome == "done_with_errors"
    _, failures = _flatten(captured)
    assert len(failures) == 6
    assert {f.error for f in failures} == {"Kept from fake by the content guard"}
    assert all(f.blocked for f in failures)
    assert not any("Run stopped" in f.error for f in failures)


@pytest.mark.parametrize("after", ["blocked", "failed"])
def test_guarded_chunk_still_reaches_the_fallback_when_a_step_is_refused_or_fails(ctx_with_lines, make_job_ctx, monkeypatch, after):
    ctx, _ = ctx_with_lines
    runner = Guarded(lambda req, n: True if n == 1 else after)
    fb = FB(fail=lambda req, n: None)

    job_id, outcome, captured = _go(ctx, make_job_ctx, monkeypatch, runner, fb)

    assert outcome == "done"
    assert len(fb.requests) == 1 and fb.requests[0].user == runner.requests[0].user
    (message,) = _events(ctx, job_id, "fallback")
    assert message.startswith("The content guard kept the prompt from fake for ")
    results, failures = _flatten(captured)
    assert failures == [] and [r.fallback for r in results] == ["blocked"]
