import pytest

from app.core.config import RunnerConfig, Settings
from app.db.models import Job, Project
from app.queries import latest_prepare_job
from app.translation.prepare import prepare_runner_for
from app.translation.runners import Reply, RunnerError
from tests.fakes import PrepareRunner
from tests.prepare_helpers import (
    add_entry,
    proposals,
    propose_all,
    rows_for,
    run_prepare_job,
    set_status,
    stop_running,
    term,
)

_current_ctx = None


@pytest.fixture(autouse=True)
def _set_ctx(project_ctx):
    global _current_ctx
    _current_ctx = project_ctx
    yield
    _current_ctx = None


def run(rows, runner):
    return run_prepare_job(_current_ctx, rows, runner)


def test_proposals_declines_and_unusable_replies_are_stored_apart(project_ctx):
    def answer(req):  # number 1 proposed, 2 declined, 3 cleans to nothing, the rest not answered
        return {1: Reply("Hakarigoto", "why", {"category": "concept"}), 2: Reply("-", "ordinary"), 3: Reply("[]", "x")}

    job = run(rows_for(12), PrepareRunner(answer))
    assert job.status == "done" and job.summary["candidates"] == 12 and job.summary["asked"] == 12
    stored = proposals(project_ctx)
    assert stored[term(0)].status == "pending" and stored[term(1)].status == "declined" and term(2) not in stored
    p = stored[term(0)]
    assert p.payload["english"] == "Hakarigoto" and p.payload["evidence"]["term_lines"] == 5 and p.note == "why"
    assert len(p.payload["sample_line_ids"]) == 5 and stored[term(1)].payload == {}


def test_batches_hold_ten_and_run_in_order(project_ctx):
    runner = PrepareRunner(propose_all)
    job = run(rows_for(25), runner)
    assert [len(r.line_ids) for r in runner.requests] == [10, 10, 5] and job.chunks_total == 3 and job.chunks_done == 3


def test_a_run_with_no_candidates_makes_no_call(project_ctx):
    runner = PrepareRunner(propose_all)
    job = run([("a.ks", "短い話", None)] * 4, runner)  # four lines: below the floor
    assert runner.requests == [] and job.status == "done" and job.summary["candidates"] == 0


def test_running_again_replaces_pending_rows_and_skips_every_decided_key(project_ctx):
    run(rows_for(4), PrepareRunner(propose_all))
    set_status(project_ctx, term(0), "accepted")
    set_status(project_ctx, term(1), "rejected")
    runner = PrepareRunner(propose_all)
    run(rows_for(4), runner)
    assert [term(2), term(3)] == [t for t in (term(i) for i in range(4)) if t in runner.requests[0].user]
    assert {k: p.status for k, p in proposals(project_ctx).items()} == {
        term(0): "accepted",
        term(1): "rejected",
        term(2): "pending",
        term(3): "pending",
    }


def test_a_term_already_in_the_glossary_is_not_asked(project_ctx):
    add_entry(project_ctx, term(0))
    runner = PrepareRunner(propose_all)
    run(rows_for(2), runner)
    assert term(0) not in runner.requests[0].user and term(1) in runner.requests[0].user


def test_a_failed_batch_is_retried_once_as_two_halves(project_ctx):
    calls = []

    def answer(req):
        calls.append(len(req.line_ids))
        return RunnerError("empty", reason="failed") if len(calls) == 1 else propose_all(req)

    job = run(rows_for(10), PrepareRunner(answer))
    assert calls == [10, 5, 5] and job.status == "done" and len(proposals(project_ctx)) == 10


def test_an_empty_result_is_retried_as_halves_too(project_ctx):
    calls = []
    answer = lambda req: (calls.append(len(req.line_ids)) or ({} if len(calls) == 1 else propose_all(req)))
    run(rows_for(10), PrepareRunner(answer))
    assert calls == [10, 5, 5]


def test_a_blocked_batch_is_retried_once_with_three_samples(project_ctx):
    seen = []

    def answer(req):
        seen.append(req.user.count("\n   - "))
        return RunnerError("blocked", reason="blocked") if len(seen) == 1 else propose_all(req)

    run(rows_for(2), PrepareRunner(answer))
    assert len(seen) == 2 and seen[0] == 10 and seen[1] == 6  # 2 candidates x 5 samples, then x 3


def test_a_batch_that_still_fails_is_logged_and_the_other_batches_are_kept(project_ctx):
    def answer(req):  # the second batch (its first term is term(10)) always fails
        return RunnerError("boom", reason="failed") if term(10) in req.user else propose_all(req)

    job = run(rows_for(30), PrepareRunner(answer))
    assert job.status == "done_with_errors" and job.log and "boom" in job.log[0]["error"]
    kept = set(proposals(project_ctx))
    assert term(0) in kept and term(25) in kept and term(12) not in kept


def test_three_failed_batches_in_a_row_stop_the_job_failed(project_ctx):
    runner = PrepareRunner(lambda req: RunnerError("boom", reason="failed"))
    job = run(rows_for(40), runner)
    assert job.status == "failed" and len(runner.requests) == 9  # three batches x (first try + two halves)


def test_stop_during_a_batch_cancels_and_writes_nothing_from_it(project_ctx):
    def answer(req):
        stop_running(project_ctx)
        return propose_all(req)

    runner = PrepareRunner(answer)
    job = run(rows_for(20), runner)
    assert job.status == "cancelled" and proposals(project_ctx) == {} and len(runner.requests) == 1


def test_translated_lines_show_their_translation_in_the_samples(project_ctx):
    runner = PrepareRunner(propose_all)
    run(rows_for(1, translated=True), runner)
    assert " | T0" in runner.requests[0].user


def test_prepare_runner_for_picks_prepare_or_falls_back_to_draft():
    settings = Settings(
        runners=[
            RunnerConfig(name="draft_r", type="api", base_url="http://localhost", model="m"),
            RunnerConfig(name="prepare_r", type="api", base_url="http://localhost", model="m"),
        ]
    )
    proj_with_prepare = Project(id="p1", stage_runners={"prepare": "prepare_r", "draft": "draft_r"})
    proj_without_prepare = Project(id="p2", stage_runners={"draft": "draft_r"})

    r1 = prepare_runner_for(settings, proj_with_prepare)
    assert r1.name == "prepare_r"

    r2 = prepare_runner_for(settings, proj_without_prepare)
    assert r2.name == "draft_r"


def test_latest_prepare_job(project_ctx):
    with project_ctx.Session() as db:
        assert latest_prepare_job(db) is None
        j1 = Job(stage="draft", options={"pipeline": True})
        j2 = Job(stage="prepare", options={"prepare": True})
        db.add_all([j1, j2])
        db.commit()
        latest = latest_prepare_job(db)
        assert latest is not None and latest.id == j2.id
