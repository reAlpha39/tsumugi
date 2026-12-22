from copy import deepcopy
from types import SimpleNamespace

import pytest

from app.db.models import JobEvent
from app.translation.events import BULKY_KINDS, event_figures, figures_with_stages, prune_old_runs, record, runner_record, stage_figures

NO_COST = {"cost": None, "batch_cost": None, "cost_partial": False}
UNPRICED = {**NO_COST, "cost_partial": True}  # replies with tokens and no cost
ALL = ("chunk_sent", "context", "reply", "info", "retry", "failed", "qc")


def kinds_of(db, job) -> set[str]:
    return {e.kind for e in db.query(JobEvent).filter_by(job_id=job.id)}


def test_record_adds_the_chunk_index_to_data(db, make_job):
    j = make_job(stage="draft", options={"pipeline": True})
    assert record(db, j.id, "draft", "retry", "m", data={"attempt": 1}, chunk_index=3).data == {
        "attempt": 1,
        "chunk_index": 3,
    }
    assert record(db, j.id, "draft", "info", "m").data == {}
    assert record(db, j.id, "draft", "info", "m", data={"a": 1}).data == {"a": 1}


def test_event_figures_sum_the_replies_and_count_the_retries(db, make_job):
    j = make_job(stage="draft", options={"pipeline": True})
    record(db, j.id, "draft", "reply", "m", data={"latency_ms": 4000, "tokens_in": 100, "tokens_out": 20, "lines": 3})
    record(db, j.id, "draft", "reply", "m", data={"latency_ms": 6000, "tokens_in": 50, "tokens_out": 10, "lines": 3})
    for _ in range(3):
        record(db, j.id, "draft", "retry", "m")
    record(db, j.id, "draft", "info", "m")

    assert event_figures(db, j.id) == {"retries": 3, "tokens_in": 150, "tokens_out": 30, "avg_latency_ms": 5000, **UNPRICED}


def test_cached_tokens_are_summed_and_absent_when_no_reply_reports_them(db, make_job):
    j = make_job(stage="draft", options={"pipeline": True})
    record(db, j.id, "draft", "reply", "m", data={"tokens_in": 100, "tokens_out": 20, "tokens_cached": 60})
    record(db, j.id, "review", "reply", "m", data={"tokens_in": 50, "tokens_out": 10})

    assert event_figures(db, j.id)["tokens_cached"] == 60
    by_stage = stage_figures(db, j.id)
    assert by_stage["draft"]["tokens_cached"] == 60 and "tokens_cached" not in by_stage["review"]


def test_event_figures_of_a_run_with_no_events(db, make_job):
    j = make_job(stage="draft", options={"pipeline": True})
    other = make_job(stage="draft", options={"pipeline": True})
    record(db, other.id, "draft", "reply", "m", data={"latency_ms": 4000, "tokens_in": 100, "tokens_out": 20, "lines": 3})

    assert event_figures(db, j.id) == {"retries": 0, "tokens_in": None, "tokens_out": None, "avg_latency_ms": None, **NO_COST}


def test_prune_deletes_only_the_bulky_events_of_older_runs(db, make_job):
    jobs = [make_job(stage="draft", options={"pipeline": True}) for _ in range(7)]
    for j in jobs:
        for kind in ALL:
            record(db, j.id, "draft", kind, f"{kind} of {j.id}")

    prune_old_runs(db, keep=5)

    expected_kept = set(ALL) - set(BULKY_KINDS)
    for j in jobs[:2]:
        assert kinds_of(db, j) == expected_kept
    for j in jobs[2:]:
        assert kinds_of(db, j) == set(ALL)
        assert "trimmed" not in j.summary


def test_prune_leaves_jobs_that_are_not_pipeline_runs_alone(db, make_job):
    plain = make_job(stage="draft", options={})
    pipeline_jobs = [make_job(stage="draft", options={"pipeline": True}) for _ in range(6)]
    all_jobs = [plain, *pipeline_jobs]
    for j in all_jobs:
        for kind in ALL:
            record(db, j.id, "draft", kind, f"{kind} of {j.id}")

    prune_old_runs(db, keep=5)

    # plain job was created first, but is not a pipeline job, so it is untouched
    assert kinds_of(db, plain) == set(ALL)
    assert "trimmed" not in plain.summary
    # the oldest pipeline job lost its bulky events
    expected_kept = set(ALL) - set(BULKY_KINDS)
    assert kinds_of(db, pipeline_jobs[0]) == expected_kept
    # the 5 newest pipeline jobs kept everything
    for j in pipeline_jobs[1:]:
        assert kinds_of(db, j) == set(ALL)
        assert "trimmed" not in j.summary


def test_prune_saves_the_figures_before_it_deletes_the_replies(db, make_job):
    jobs = [make_job(stage="draft", options={"pipeline": True}) for _ in range(6)]
    oldest = jobs[0]
    record(db, oldest.id, "draft", "reply", "m", data={"latency_ms": 4000, "tokens_in": 100, "tokens_out": 20, "lines": 3})
    record(db, oldest.id, "draft", "reply", "m", data={"latency_ms": 6000, "tokens_in": 50, "tokens_out": 10, "lines": 3})
    for _ in range(3):
        record(db, oldest.id, "draft", "retry", "m")
    record(db, oldest.id, "draft", "info", "m")

    for j in jobs[1:]:
        record(db, j.id, "draft", "info", "m")

    prune_old_runs(db, keep=5)

    assert oldest.summary["figures"] == {
        "retries": 3, "tokens_in": 150, "tokens_out": 30, "avg_latency_ms": 5000, **UNPRICED,
        "by_stage": {"draft": {"calls": 2, "tokens_in": 150, "tokens_out": 30, "cost": None}},
    }
    assert oldest.summary["trimmed"] is True
    assert "reply" not in kinds_of(db, oldest)


def test_prune_keeps_figures_a_finished_run_already_saved(db, make_job):
    jobs = [make_job(stage="draft", options={"pipeline": True}) for _ in range(6)]
    oldest = jobs[0]
    preset_figures = {"retries": 9, "tokens_in": 1, "tokens_out": 2, "avg_latency_ms": 3, **NO_COST}
    oldest.summary = {"figures": preset_figures}
    record(db, oldest.id, "draft", "reply", "m", data={"latency_ms": 4000, "tokens_in": 100, "tokens_out": 20, "lines": 3})
    record(db, oldest.id, "draft", "retry", "m")

    for j in jobs[1:]:
        record(db, j.id, "draft", "info", "m")

    prune_old_runs(db, keep=5)

    assert oldest.summary["figures"] == preset_figures
    assert oldest.summary["trimmed"] is True


def test_prune_twice_changes_nothing_and_marks_only_trimmed_runs(db, make_job):
    jobs = [make_job(stage="draft", options={"pipeline": True}) for _ in range(7)]
    # oldest job has bulky events
    for kind in ALL:
        record(db, jobs[0].id, "draft", kind, "m")
    # second oldest job has only info
    record(db, jobs[1].id, "draft", "info", "m")
    # the other 5 jobs (kept)
    for j in jobs[2:]:
        record(db, j.id, "draft", "reply", "m")

    prune_old_runs(db, keep=5)

    # Snapshot of summaries after first prune
    summaries_after_first = {j.id: deepcopy(j.summary) for j in jobs}

    prune_old_runs(db, keep=5)

    summaries_after_second = {j.id: deepcopy(j.summary) for j in jobs}
    assert summaries_after_first == summaries_after_second

    # an old job whose only event is an info has neither trimmed nor figures
    assert "trimmed" not in jobs[1].summary
    assert "figures" not in jobs[1].summary


def test_restored_is_a_decision_kind(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    assert record(db, job.id, "review", "restored", "Restored").decision is True


def _reply(db, job, **data):
    record(db, job.id, "draft", "reply", "m", data={"latency_ms": 1, "lines": 1, **data})


def test_figures_sum_cost(db, make_job):
    j = make_job(stage="draft", options={"pipeline": True})
    _reply(db, j, tokens_in=1, tokens_out=1, cost=0.01)
    _reply(db, j, tokens_in=1, tokens_out=1, cost=0.02)

    figures = event_figures(db, j.id)
    assert figures["cost"] == pytest.approx(0.03)
    assert figures["batch_cost"] is None and figures["cost_partial"] is False


def test_figures_batch_cost_counted_once(db, make_job):
    j = make_job(stage="draft", options={"pipeline": True})
    _reply(db, j, tokens_in=1, tokens_out=1, cost=0.01, batch=True)
    _reply(db, j, tokens_in=1, tokens_out=1, cost=0.02, batch=True)
    record(db, j.id, "draft", "batch_done", "m", data={"cost": 0.03, "counted": False})

    figures = event_figures(db, j.id)
    assert figures["cost"] == pytest.approx(0.03) and figures["batch_cost"] == pytest.approx(0.03)

    k = make_job(stage="draft", options={"pipeline": True})
    _reply(db, k, tokens_in=1, tokens_out=1, batch=True)
    record(db, k.id, "draft", "batch_done", "m", data={"cost": 0.05, "counted": True})

    figures = event_figures(db, k.id)
    assert figures["cost"] == pytest.approx(0.05) and figures["batch_cost"] == pytest.approx(0.05)
    assert figures["cost_partial"] is False  # a batch reply without a cost is not partial


def test_figures_partial_with_agy(db, make_job):
    j = make_job(stage="draft", options={"pipeline": True})
    _reply(db, j, tokens_in=10, tokens_out=1)
    _reply(db, j, tokens_in=10, tokens_out=1, cost=0.02)

    figures = event_figures(db, j.id)
    assert figures["cost"] == pytest.approx(0.02) and figures["cost_partial"] is True


def test_figures_no_cost_is_none(db, make_job):
    j = make_job(stage="draft", options={"pipeline": True})
    _reply(db, j, tokens_in=10, tokens_out=1)

    figures = event_figures(db, j.id)
    assert figures["cost"] is None and figures["cost_partial"] is True


def test_prune_keeps_cost(db, make_job):
    oldest = make_job(stage="draft", options={"pipeline": True})
    _reply(db, oldest, tokens_in=1, tokens_out=1, cost=0.01, batch=True)
    _reply(db, oldest, tokens_in=1, tokens_out=1)
    for _ in range(5):
        make_job(stage="draft", options={"pipeline": True})
    db.commit()

    prune_old_runs(db, keep=5)

    figures = oldest.summary["figures"]
    assert figures["cost"] == pytest.approx(0.01) and figures["batch_cost"] == pytest.approx(0.01)
    assert figures["cost_partial"] is True


def reply(db, job, stage, tokens_in, tokens_out, **extra):
    record(db, job.id, stage, "reply", "m", data={"tokens_in": tokens_in, "tokens_out": tokens_out, **extra})


def test_stage_figures_group_replies_by_stage_fallback_and_naming(db, make_job):
    j = make_job(stage="draft", options={"pipeline": True})
    reply(db, j, "draft", 100, 20, cost=0.01)
    reply(db, j, "draft", 100, 20, cost=0.01)
    reply(db, j, "review", 50, 10)
    reply(db, j, "draft", 7, 3, fallback=True)
    reply(db, j, "draft", 5, 2, naming=True)
    record(db, j.id, "draft", "batch_done", "m", data={"counted": True, "cost": 0.5})
    record(db, j.id, "draft", "batch_done", "m", data={"cost": 9.0})  # not counted: its replies carry the cost

    assert stage_figures(db, j.id) == {
        "draft": {"calls": 2, "tokens_in": 200, "tokens_out": 40, "cost": pytest.approx(0.52)},
        "review": {"calls": 1, "tokens_in": 50, "tokens_out": 10, "cost": None},
        "fallback": {"calls": 1, "tokens_in": 7, "tokens_out": 3, "cost": None},
        "names": {"calls": 1, "tokens_in": 5, "tokens_out": 2, "cost": None},
    }


def test_stage_figures_keep_a_counted_batch_cost_with_no_reply(db, make_job):
    j = make_job(stage="draft", options={"pipeline": True})
    record(db, j.id, "draft", "batch_done", "m", data={"counted": True, "cost": 0.5})

    assert stage_figures(db, j.id) == {"draft": {"calls": 0, "tokens_in": None, "tokens_out": None, "cost": 0.5}}


def test_stage_figures_of_a_job_with_no_replies_is_empty(db, make_job):
    j = make_job(stage="draft", options={"pipeline": True})
    other = make_job(stage="draft", options={"pipeline": True})
    reply(db, other, "draft", 1, 1)
    record(db, j.id, "draft", "info", "m")

    assert stage_figures(db, j.id) == {}


def test_figures_with_stages_adds_by_stage_to_the_event_figures(db, make_job):
    j = make_job(stage="draft", options={"pipeline": True})
    reply(db, j, "draft", 100, 20)

    figures = figures_with_stages(db, j.id)

    assert figures == {**event_figures(db, j.id), "by_stage": stage_figures(db, j.id)}
    assert figures["by_stage"]["draft"]["calls"] == 1


def test_pruning_saves_by_stage_with_the_figures(db, make_job):
    jobs = [make_job(stage="draft", options={"pipeline": True}) for _ in range(6)]
    reply(db, jobs[0], "draft", 100, 20)
    reply(db, jobs[0], "review", 5, 1)
    for j in jobs[1:]:
        record(db, j.id, "draft", "info", "m")

    prune_old_runs(db, keep=5)

    assert jobs[0].summary["trimmed"] is True
    assert jobs[0].summary["figures"]["by_stage"] == {
        "draft": {"calls": 1, "tokens_in": 100, "tokens_out": 20, "cost": None},
        "review": {"calls": 1, "tokens_in": 5, "tokens_out": 1, "cost": None},
    }


def test_runner_record_names_the_runner_and_its_kind():
    api = SimpleNamespace(name="deepseek", author="api:deepseek-v4")
    agy = SimpleNamespace(name="agy-gemini-low", author="agy:gemini-3.8-flash-low")

    assert runner_record(api) == {"name": "deepseek", "kind": "api"}
    assert runner_record(agy) == {"name": "agy-gemini-low", "kind": "agy"}
