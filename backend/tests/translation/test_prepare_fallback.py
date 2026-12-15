import threading
import time

import pytest

import app.core.proc as procs
from app.db.models import Job, JobEvent
from app.translation.events import stage_figures
from app.translation.runners import Reply, RunnerError
from tests.fakes import PrepareRunner
from tests.prepare_helpers import (
    by_kind,
    proposals,
    propose_all,
    rows_for,
    run_prepare_job,
    stop_running,
    term,
)


@pytest.fixture
def run(project_ctx):
    def go(rows, runner, fallback=None):
        return run_prepare_job(project_ctx, rows, runner, fallback=fallback)

    return go


def failing(msg="boom", reason="failed"):
    return PrepareRunner(lambda req: RunnerError(msg, reason=reason))


def named(answer, name="fb", max_concurrency=1):
    fb = PrepareRunner(answer, max_concurrency=max_concurrency)
    fb.name = name
    return fb


def errors(job):
    return [entry["error"] for entry in job.log]


def test_without_a_fallback_a_part_that_fails_twice_is_only_logged(project_ctx, run):
    runner = failing()
    job = run(rows_for(10), runner)
    assert len(runner.requests) == 3 and any("boom" in e for e in errors(job))
    with project_ctx.Session() as db:
        assert db.query(JobEvent).filter_by(kind="fallback").count() == 0


def test_a_blocked_batch_goes_to_the_fallback_with_full_samples_after_its_retry(project_ctx, run):
    counts = []

    def blocked(req):
        counts.append(req.user.count("\n   - "))
        return RunnerError("blocked", reason="blocked")

    fb = named(propose_all)
    job = run(rows_for(2), PrepareRunner(blocked), fb)
    assert counts == [10, 6]
    assert len(fb.requests) == 1 and fb.requests[0].user.count("\n   - ") == 10
    assert len(proposals(project_ctx)) == 2 and job.status == "done"


def test_only_the_failing_half_goes_to_the_fallback(project_ctx, run):
    calls = []

    def answer(req):
        calls.append(req)
        if len(calls) == 1 or term(0) in req.user:
            return RunnerError("boom", reason="failed")
        return propose_all(req)

    fb = named(propose_all)
    run(rows_for(10), PrepareRunner(answer), fb)
    assert len(fb.requests) == 1 and len(fb.requests[0].line_ids) == 5 and term(0) in fb.requests[0].user
    assert len(proposals(project_ctx)) == 10


def test_the_fallback_also_failing_is_logged_with_both_errors(project_ctx, run):
    fb = named(lambda req: RunnerError("bang", reason="failed"))
    job = run(rows_for(10), failing(), fb)
    assert len(job.log) == 2
    for error in errors(job):
        assert "boom" in error and "(fallback fb also failed: bang)" in error


def test_a_fallback_reply_where_nothing_parses_is_a_failure(project_ctx, run):
    fb = named(lambda req: {1: Reply("[]", "x")})
    job = run(rows_for(10), failing(), fb)
    assert all("(fallback fb also failed: unusable reply)" in e for e in errors(job))


def test_a_fallback_with_no_replies_is_logged_as_an_empty_reply(project_ctx, run):
    fb = named(lambda req: {})
    job = run(rows_for(10), failing(), fb)
    assert all("(fallback fb also failed: empty reply)" in e for e in errors(job))


def test_a_fallback_answer_resets_the_failed_streak(project_ctx, run):
    def answer(req):
        return propose_all(req) if term(20) in req.user else RunnerError("bang", reason="failed")

    job = run(rows_for(50), failing(), named(answer))
    assert job.status == "done_with_errors" and job.chunks_done == 6  # the Context line too


def test_every_batch_failing_on_both_still_halts_after_three(project_ctx, run):
    runner, fb = failing(), named(lambda req: RunnerError("bang", reason="failed"))
    job = run(rows_for(40), runner, fb)
    assert job.status == "failed" and len(runner.requests) == 9 and len(fb.requests) == 6


def test_a_fallback_named_like_the_reference_runner_is_not_used(project_ctx, run):
    fb = named(propose_all, name="fake")
    run(rows_for(10), failing(), fb)
    assert fb.requests == []


def test_stop_during_the_fallback_call_writes_nothing_of_that_batch(project_ctx, run):
    def answer(req):
        stop_running(project_ctx)
        return propose_all(req)

    job = run(rows_for(10), failing(), named(answer))
    assert job.status == "cancelled" and proposals(project_ctx) == {}


def test_the_fallback_call_runs_owned_by_the_job(project_ctx, run):
    owners = []

    def answer(req):
        owners.append(procs.current_owner.get())
        return propose_all(req)

    job = run(rows_for(10), failing(), named(answer))
    assert owners and all(owner == (project_ctx.slug, job.id) for owner in owners)


def test_fallback_calls_never_overlap_beyond_its_concurrency(project_ctx, run):
    lock, state = threading.Lock(), {"now": 0, "max": 0}

    def answer(req):
        with lock:
            state["now"] += 1
            state["max"] = max(state["max"], state["now"])
        time.sleep(0.05)
        with lock:
            state["now"] -= 1
        return propose_all(req)

    runner = PrepareRunner(lambda req: RunnerError("boom", reason="failed"), max_concurrency=3)
    run(rows_for(30), runner, named(answer, max_concurrency=1))
    assert state["max"] == 1


def events(ctx, kind):
    with ctx.Session() as db:
        rows = db.query(JobEvent).filter_by(kind=kind).order_by(JobEvent.id).all()
        return [(row.stage, row.message, row.data) for row in rows]


def test_a_blocked_part_logs_a_fallback_event_and_notes_the_proposals(project_ctx, run):
    run(rows_for(2), PrepareRunner(lambda req: RunnerError("blocked", reason="blocked")), named(propose_all))
    assert events(project_ctx, "fallback") == [
        (
            "prepare",
            "fake blocked the prompt for 2 glossary terms. Sending it to fb",
            {"kind": "blocked", "fallback": "fb"},
        )
    ]
    assert {p.note for p in proposals(project_ctx).values()} == {
        f"why {k} (Answered by fb: fake blocked the prompt.)" for k in (1, 2)
    }


def test_a_failed_part_logs_the_error_in_the_fallback_event(project_ctx, run):
    def answer(req):
        replies = propose_all(req)
        replies[1] = Reply("-", "skip")
        return replies

    run(rows_for(10), failing(), named(answer))
    found = events(project_ctx, "fallback")
    assert [(m, d) for _, m, d in found] == [
        ("fake still failed on 5 glossary terms (boom). Sending it to fb", {"kind": "failed", "fallback": "fb"})
    ] * 2
    notes = {p.status: p.note for p in proposals(project_ctx).values()}
    assert notes["declined"] == "skip (Answered by fb: fake failed.)"


def test_an_unusable_reply_reads_as_unusable_in_the_fallback_event(project_ctx, run):
    run(rows_for(5), PrepareRunner(lambda req: {1: Reply("[]", "x")}), named(propose_all))
    assert "(unusable reply)" in events(project_ctx, "fallback")[0][1]


def test_a_fallback_reply_is_booked_under_fallback(project_ctx, run):
    fb = PrepareRunner(propose_all, cost=0.02)
    fb.name = "fb"
    job = run(rows_for(10), failing(), fb)
    _, *replies = [(m, d) for _, m, d in events(project_ctx, "reply")]  # the first is the Context line's
    assert len(replies) == len(fb.requests) and all(d["fallback"] is True and m.endswith("from fb") for m, d in replies)
    with project_ctx.Session() as db:
        assert stage_figures(db, job.id)["fallback"]["cost"] == pytest.approx(0.02 * len(fb.requests))


def test_a_failing_style_guide_goes_to_the_fallback_and_says_so(project_ctx, run):
    def style(req):
        return RunnerError("boom", reason="failed")

    fb = named(by_kind())
    run_prepare_job(project_ctx, rows_for(2), PrepareRunner(by_kind(style=style)), ask_style=True, fallback=fb)
    assert any("the style guide" in m for _, m, _ in events(project_ctx, "fallback"))
    stored = proposals(project_ctx, "style_guide")
    assert stored["style_guide"].note.endswith("(Answered by fb: fake failed.)")


def test_the_fallbacks_error_detail_is_kept_in_the_failed_event(project_ctx, run):
    fb = named(lambda req: RunnerError("bang", reason="failed", detail="why bang"))
    run(rows_for(1), PrepareRunner(lambda req: RunnerError("boom", reason="failed", detail="why boom")), fb)
    [(_, _, data)] = events(project_ctx, "failed")
    assert data["detail"] == "why boom" and data["fallback_detail"] == "why bang"


def test_a_worker_parked_on_the_fallback_gate_makes_no_call_after_stop(project_ctx, run, monkeypatch):
    import app.translation.prepare as prepare

    waiting, started, release, seen = [], threading.Event(), threading.Event(), {}

    class CountingGate(threading.Semaphore):
        def __enter__(self):  # `with gate:`; the thread pool's own semaphores never use it
            waiting.append(1)
            return super().acquire()

    def answer(req):
        started.set()
        release.wait(5)
        return propose_all(req)

    def stopper():
        try:
            seen["started"] = started.wait(5)
            deadline = time.monotonic() + 5
            while len(waiting) < 3 and time.monotonic() < deadline:
                time.sleep(0.005)  # polling for a parked worker; the asserts below carry the verdict
            seen["parked"] = len(waiting) >= 3
            stop_running(project_ctx)
        finally:
            release.set()

    monkeypatch.setattr(prepare.threading, "Semaphore", CountingGate)
    fb = named(answer)
    thread = threading.Thread(target=stopper, daemon=True)
    thread.start()
    job = run(rows_for(30), PrepareRunner(lambda req: RunnerError("boom", reason="failed"), max_concurrency=3), fb)
    thread.join(5)
    assert seen == {"started": True, "parked": True}
    assert job.status == "cancelled"
    assert len(fb.requests) == 1 and len(events(project_ctx, "fallback")) == 1


def test_a_reference_reply_that_parses_to_nothing_still_books_its_tokens(project_ctx, run):
    runner = PrepareRunner(lambda req: {1: Reply("[]", "x")})
    run(rows_for(1), runner)
    replies = events(project_ctx, "reply")
    assert runner.requests and len(replies) == len(runner.requests) + 1  # and the Context line
    assert all(d["tokens_in"] == 100 and "fallback" not in d for _, _, d in replies)


def test_a_fallback_reply_that_parses_to_nothing_is_booked_under_fallback(project_ctx, run):
    fb = named(lambda req: {1: Reply("[]", "x")})
    run(rows_for(1), failing(), fb)
    _, *replies = events(project_ctx, "reply")  # the first is the Context line's
    assert fb.requests and len(replies) == len(fb.requests)
    assert all(d["fallback"] is True for _, _, d in replies)


def test_a_failed_request_carries_both_runners_errors_as_details(project_ctx, run):
    fb = named(lambda req: RunnerError("bang", reason="failed", diagnostic_response="half a reply"))
    run(rows_for(1), PrepareRunner(lambda req: RunnerError("boom", reason="failed")), fb)
    [(_, _, data)] = events(project_ctx, "failed")
    assert data["diagnostics"] == {"runner": None, "attempts": [
        {"runner": "fake", "response": None, "reason": "boom"},
        {"title": "Fallback", "runner": "fb", "response": "half a reply", "reason": "bang"},
    ]}


def test_a_failed_request_without_a_fallback_names_its_runner(project_ctx, run):
    run(rows_for(1), PrepareRunner(lambda req: RunnerError("boom", reason="failed")), None)
    [(_, _, data)] = events(project_ctx, "failed")
    assert data["diagnostics"] == {"runner": "fake", "attempts": [{"runner": "fake", "response": None, "reason": "boom"}]}
