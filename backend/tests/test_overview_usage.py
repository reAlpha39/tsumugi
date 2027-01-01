from datetime import UTC, datetime, timedelta

import pytest

from app.db.models import AssistantMessage, JobEvent, Project
from app.overview_usage import usage

T = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
A, B = {"name": "a", "kind": "api"}, {"name": "b", "kind": "agy"}


def _stage(calls, tin, tout, cost=None):
    return {"calls": calls, "tokens_in": tin, "tokens_out": tout, "cost": cost}


def _finish(job, runners=None, by_stage=None, figures=None, **extra):
    figures = {**(figures or {}), **({"by_stage": by_stage} if by_stage is not None else {})}
    job.summary = {**({"runners": runners} if runners else {}), "figures": figures, **extra}
    job.status = "done"


def _reply(db, job, stage, tin, tout, cost=None, **data):
    db.add(JobEvent(job_id=job.id, stage=stage, kind="reply", message="r", data={"tokens_in": tin, "tokens_out": tout, "cost": cost, **data}))
    db.flush()


def _rows(db):
    return {r["id"]: r for r in usage(db)["rows"]}


def test_usage_groups_stages_by_the_runner_that_ran_them(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    _finish(job, {"draft": A, "review": B, "autofix": A},
            {"draft": _stage(3, 300, 30), "autofix": _stage(1, 100, 10), "review": _stage(2, 200, 20)})
    db.flush()
    u = usage(db)
    assert [r["id"] for r in u["rows"]] == ["runner:a:api", "runner:b:agy"]
    a, b = u["rows"]
    assert (a["label"], a["kind"], a["stages"], a["calls"], a["tokens_in"], a["tokens_out"]) == ("a", "api", ["draft", "autofix"], 4, 400, 40)
    assert (b["stages"], b["calls"], b["tokens_in"]) == (["review"], 2, 200)
    assert u["totals"]["tokens_in"] == 600 and u["totals"]["runs"] == 0  # the job never started


def test_route_review_counts_for_the_review_runner_that_reads_the_routes(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    _finish(job, {"draft": A, "review": B, "escalate": B}, {
        "draft": _stage(1, 10, 1), "escalate": _stage(1, 5, 1), "review": _stage(1, 10, 1),
        "route_review": _stage(4, 400, 40)})
    db.flush()
    b = _rows(db)["runner:b:agy"]
    assert (b["stages"], b["calls"], b["tokens_in"]) == (["review", "route_review", "escalate"], 6, 415)
    assert "earlier" not in _rows(db)


def test_the_check_of_the_rereview_counts_for_the_escalate_runner_that_does_it(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    _finish(job, {"review": A, "escalate": B}, {"review": _stage(2, 20, 2), "rereview_check": _stage(3, 300, 30)})
    db.flush()
    b = _rows(db)["runner:b:agy"]
    assert (b["stages"], b["calls"], b["tokens_in"]) == (["rereview_check"], 3, 300)
    assert "earlier" not in _rows(db)


def test_a_mixed_cost_run_reports_what_it_can_and_says_so(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    _finish(job, {"draft": A, "review": B}, {"draft": _stage(1, 10, 1, 0.4), "review": _stage(1, 10, 1)})
    db.flush()
    u = usage(db)
    a, b = u["rows"]
    assert a["cost"] == pytest.approx(0.4) and a["cost_label"] is None
    assert b["cost"] is None and b["cost_label"] == "subscription"
    assert u["totals"]["cost"] == pytest.approx(0.4) and u["totals"]["cost_complete"] is False


def test_an_api_row_without_cost_says_not_reported_and_a_priced_set_is_complete(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    _finish(job, {"draft": A, "review": {"name": "c", "kind": "api"}}, {"draft": _stage(1, 10, 1, 0.1), "review": _stage(1, 10, 1)})
    db.flush()
    assert _rows(db)["runner:c:api"]["cost_label"] == "not_reported"
    job.summary = {**job.summary, "figures": {"by_stage": {"draft": _stage(1, 10, 1, 0.1), "review": _stage(1, 10, 1, 0.2)}}}
    db.flush()
    u = usage(db)
    assert u["totals"]["cost_complete"] is True and u["totals"]["cost"] == pytest.approx(0.3)


def test_a_job_from_before_this_change_lands_in_earlier_runs(db, make_job, project):
    project.stage_runners = {"draft": "a"}
    job = make_job(stage="draft", options={"pipeline": True})
    _finish(job, figures={"tokens_in": 900, "tokens_out": 100}, trimmed=True)
    db.flush()
    u = usage(db)
    [row] = u["rows"]
    assert (row["id"], row["label"], row["calls"], row["tokens_in"], row["tokens_out"]) == (
        "earlier", "Earlier runs (runner not recorded)", None, 900, 100)
    assert row["stages"] == [] and row["kind"] is None and row["detail"] is None


def test_an_untrimmed_old_job_counts_its_calls_from_events(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    _finish(job, figures={"tokens_in": 15, "tokens_out": 3})  # stored, no by_stage, events still there
    _reply(db, job, "draft", 10, 2)
    _reply(db, job, "draft", 5, 1)
    [row] = usage(db)["rows"]
    assert (row["id"], row["calls"], row["tokens_in"], row["tokens_out"]) == ("earlier", 2, 15, 3)


def test_scan_and_naming_jobs_and_in_run_naming_have_their_own_rows(db, make_job):
    scan = make_job(stage="prepare", options={"prepare": True})
    _finish(scan, {"prepare": B}, {"prepare": _stage(4, 400, 40)})
    names = make_job(stage="names", options={"name_speakers": True})
    _finish(names, {"names": A}, {"names": _stage(1, 50, 5, 0.01)})
    run = make_job(stage="draft", options={"pipeline": True})
    _finish(run, {"draft": A, "names": B}, {"draft": _stage(1, 10, 1), "names": _stage(1, 7, 1)})  # names is also a runner key
    db.flush()
    rows = _rows(db)
    assert list(rows) == ["runner:a:api", "scan", "naming"]
    assert (rows["scan"]["label"], rows["scan"]["detail"], rows["scan"]["kind"], rows["scan"]["calls"]) == ("Reference", "b", "agy", 4)
    assert rows["scan"]["stages"] == []
    naming = rows["naming"]
    assert (naming["label"], naming["detail"], naming["kind"], naming["calls"], naming["tokens_in"]) == ("Speaker naming", "a, b", None, 2, 57)
    assert naming["cost"] == pytest.approx(0.01)


def test_a_trimmed_scan_job_without_by_stage_goes_to_scan(db, make_job):
    job = make_job(stage="prepare", options={"prepare": True})
    job.runner = {"name": "old", "model": "m"}
    _finish(job, figures={"tokens_in": 9, "tokens_out": 1}, trimmed=True)
    db.flush()
    [row] = usage(db)["rows"]
    assert (row["id"], row["detail"], row["calls"], row["tokens_in"]) == ("scan", "old", None, 9)


def test_a_fallback_stage_is_its_own_runner_row(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    _finish(job, {"draft": A, "fallback": B}, {"draft": _stage(5, 50, 5), "fallback": _stage(1, 9, 1)})
    db.flush()
    rows = _rows(db)
    assert list(rows) == ["runner:a:api", "runner:b:agy"]
    assert rows["runner:b:agy"]["stages"] == ["fallback"]


def test_a_stage_without_a_runner_record_goes_to_earlier_and_empty_rows_are_left_out(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    _finish(job, {"draft": A}, {"draft": _stage(0, 0, 0), "review": _stage(1, 4, 1)})
    db.flush()
    assert list(_rows(db)) == ["earlier"]


def test_assistant_row_counts_archived_and_live_usage(db, project):
    project.assistant_usage = {"calls": 2, "tokens_in": 100, "tokens_out": 10, "cost": 0.5, "models": ["m1"]}  # a cleared chat
    db.add(AssistantMessage(role="assistant", text="x", tokens_in=20, tokens_out=2, cost=0.25, model="m2"))
    db.flush()
    u = usage(db)
    [row] = u["rows"]
    assert (row["id"], row["label"], row["detail"], row["calls"], row["tokens_in"]) == ("assistant", "Assistant", "m1, m2", 3, 120)
    assert row["cost"] == pytest.approx(0.75) and u["totals"]["cost"] == pytest.approx(0.75)


def test_run_time_and_runs(db, make_job):
    one = make_job(stage="draft", options={"pipeline": True})
    one.started_at, one.finished_at = T, T + timedelta(seconds=90)
    two = make_job(stage="draft", options={"pipeline": True})
    two.started_at = T  # never finished: adds nothing
    ext = make_job(stage="extract", options={"extract": True, "pipeline": True})
    ext.started_at, ext.finished_at = T, T + timedelta(seconds=500)
    _finish(ext, {"draft": A}, {"draft": _stage(9, 999, 9)})
    scan = make_job(stage="prepare", options={"prepare": True})
    scan.started_at, scan.finished_at = T, T + timedelta(seconds=10)
    db.flush()
    t = usage(db)["totals"]
    assert t["runs"] == 3 and t["run_seconds"] == pytest.approx(100) and t["tokens_in"] == 0


def test_runs_are_the_jobs_the_time_is_about(db, make_job):
    single = make_job(stage="fluency", options={})
    single.started_at, single.finished_at = T, T + timedelta(seconds=10)
    make_job(stage="draft", options={"pipeline": True}, status="running").started_at = T  # counts, adds no time yet
    make_job(stage="draft", options={"pipeline": True})  # never started
    make_job(stage="assistant", options={"assistant": True}).started_at = T
    db.flush()
    totals = usage(db)["totals"]
    assert (totals["runs"], totals["run_seconds"]) == (2, pytest.approx(10))


def test_a_live_job_is_counted_from_its_events(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True}, status="running")
    job.summary = {"runners": {"draft": A}}
    _reply(db, job, "draft", 40, 4, 0.2)
    _reply(db, job, "draft", 10, 1, 0.1)
    [row] = usage(db)["rows"]
    assert (row["id"], row["calls"], row["tokens_in"], row["tokens_out"]) == ("runner:a:api", 2, 50, 5)
    assert row["cost"] == pytest.approx(0.3)


def test_no_jobs_means_empty_usage(db, project):
    u = usage(db)
    assert u["rows"] == [] and u["totals"] == {
        "runs": 0, "run_seconds": 0.0, "tokens_in": 0, "tokens_out": 0, "cost": None, "cost_complete": True}


def _trimmed(make_job, tin, cost=None):
    job = make_job(stage="draft", options={"pipeline": True})
    _finish(job, figures={"tokens_in": tin, "tokens_out": 0, **({"cost": cost} if cost is not None else {})}, trimmed=True)


def test_a_row_mixing_priced_and_unpriced_parts_is_not_cost_complete(db, make_job):
    _trimmed(make_job, 1000, 0.5)
    _trimmed(make_job, 9000)
    db.flush()
    u = usage(db)
    [row] = u["rows"]
    assert row["cost"] == pytest.approx(0.5) and row["cost_label"] is None
    assert u["totals"]["cost_complete"] is False


def test_a_row_with_an_unknown_calls_part_shows_no_call_count(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    _finish(job, by_stage={"review": _stage(1, 20, 2)})  # no runner record: earlier runs, calls known
    _trimmed(make_job, 100_000)  # earlier runs, calls unknown
    db.flush()
    [row] = usage(db)["rows"]
    assert (row["id"], row["calls"], row["tokens_in"]) == ("earlier", None, 100_020)


def test_a_row_with_only_a_cost_is_kept_and_counted(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    _finish(job, {"draft": A}, {"draft": _stage(0, 0, 0, 0.3)})
    db.flush()
    u = usage(db)
    assert [r["id"] for r in u["rows"]] == ["runner:a:api"] and u["totals"]["cost"] == pytest.approx(0.3)


def test_the_standing_assistant_job_is_not_counted_from_its_events(db, make_job):
    job = make_job(stage="assistant", options={"assistant": True})
    _reply(db, job, "assistant", 40, 4, 0.2)
    db.flush()
    assert usage(db)["rows"] == []


def test_an_unknown_stage_sorts_last_instead_of_failing(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    _finish(job, {"draft": A, "polish": A, "scribble": B}, {"draft": _stage(1, 5, 1), "polish": _stage(1, 5, 1), "scribble": _stage(1, 5, 1)})
    db.flush()
    rows = usage(db)["rows"]
    assert [r["id"] for r in rows] == ["runner:a:api", "runner:b:agy"]
    assert rows[0]["stages"] == ["draft", "polish"]


def test_overview_codex_cost_label_is_subscription(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    _finish(job, {"draft": {"name": "c", "kind": "codex"}}, {"draft": _stage(1, 10, 1)})
    db.flush()
    (row,) = usage(db)["rows"]
    assert row["cost"] is None and row["cost_label"] == "subscription"
