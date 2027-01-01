from datetime import UTC, datetime

import pytest
from sqlalchemy import func

from app import run_strip
from app.db.models import AiResponse, Job, Line, ScriptFile
from app.db.session import _fail_interrupted_jobs
from app.run_strip import strip_stages
from app.translation.pipeline import PIPELINE_ORDER


def test_old_job_empty_summary_gives_draft_and_qc_only_with_draft_total_from_files(db):
    job = Job(stage="draft", status="running", summary={"files": {"scene1.ks": 15, "scene2.ks": 25}})
    db.add(job)
    db.flush()

    stages = strip_stages(db, job)
    assert stages == [
        {"key": "draft", "label": "Draft", "state": "current", "done": 0, "total": 40},
        {"key": "qc", "label": "QC", "state": "waiting", "done": 0, "total": None},
    ]


def test_old_job_completely_empty_summary_gives_draft_and_qc(db):
    job = Job(stage="draft", status="running", summary={})
    db.add(job)
    db.flush()

    stages = strip_stages(db, job)
    assert stages == [
        {"key": "draft", "label": "Draft", "state": "current", "done": 0, "total": 0},
        {"key": "qc", "label": "QC", "state": "waiting", "done": 0, "total": None},
    ]


def test_review_run_lists_draft_review_qc(db):
    # Enabled via options["review"]
    job1 = Job(
        stage="draft",
        status="running",
        options={"review": True},
        summary={"draft": {"selected": 20}},
    )
    db.add(job1)
    db.flush()

    stages1 = strip_stages(db, job1)
    assert [s["key"] for s in stages1] == ["draft", "review", "qc"]
    assert stages1[0] == {"key": "draft", "label": "Draft", "state": "current", "done": 0, "total": 20}
    assert stages1[1] == {"key": "review", "label": "Review", "state": "waiting", "done": 0, "total": None}
    assert stages1[2] == {"key": "qc", "label": "QC", "state": "waiting", "done": 0, "total": None}

    # Or enabled via summary["review"]
    job2 = Job(
        stage="draft",
        status="running",
        options={},
        summary={"draft": {"selected": 20}, "review": {"selected": 18}},
    )
    db.add(job2)
    db.flush()

    stages2 = strip_stages(db, job2)
    assert [s["key"] for s in stages2] == ["draft", "review", "qc"]
    assert stages2[1]["total"] == 18


def test_run_with_draft_selected_zero_omits_draft(db):
    job = Job(
        stage="draft",
        status="running",
        options={"review": True},
        summary={"draft": {"selected": 0}, "stage": "review", "review": {"selected": 15}},
    )
    db.add(job)
    db.flush()

    stages = strip_stages(db, job)
    assert [s["key"] for s in stages] == ["review", "qc"]
    assert stages[0] == {"key": "review", "label": "Review", "state": "current", "done": 0, "total": 15}
    assert stages[1] == {"key": "qc", "label": "QC", "state": "waiting", "done": 0, "total": None}


def test_autofix_and_rereview_appear_when_in_summary(db):
    # Auto-fix appears once summary["autofix"] exists
    job1 = Job(
        stage="draft",
        status="running",
        summary={"draft": {"selected": 10}, "autofix": {"selected": 3}},
    )
    db.add(job1)
    db.flush()
    assert [s["key"] for s in strip_stages(db, job1)] == ["draft", "qc", "autofix"]

    # Re-review appears once summary["rereview"] exists, respecting order: draft, review, qc, autofix, rereview
    job2 = Job(
        stage="draft",
        status="running",
        options={"review": True},
        summary={
            "draft": {"selected": 10},
            "review": {"selected": 10},
            "autofix": {"selected": 3},
            "rereview": {"selected": 2},
        },
    )
    db.add(job2)
    db.flush()
    assert [s["key"] for s in strip_stages(db, job2)] == ["draft", "review", "qc", "autofix", "rereview"]


def test_current_stage_per_summary_stage_earlier_done_later_waiting(db):
    job = Job(
        stage="draft",
        status="running",
        options={"review": True},
        summary={
            "stage": "autofix",
            "draft": {"selected": 10},
            "review": {"selected": 10},
            "autofix": {"selected": 5},
            "rereview": {"selected": 2},
        },
    )
    db.add(job)
    db.flush()

    stages = strip_stages(db, job)
    states = {s["key"]: s["state"] for s in stages}
    assert states == {
        "draft": "done",
        "review": "done",
        "qc": "waiting",
        "autofix": "current",
        "rereview": "waiting",
    }


def test_paused_job_keeps_current_stage(db):
    job = Job(
        stage="draft",
        status="paused",
        finished_at=None,
        options={"review": True},
        summary={
            "stage": "review",
            "draft": {"selected": 10},
            "review": {"selected": 10},
        },
    )
    db.add(job)
    db.flush()

    stages = strip_stages(db, job)
    states = {s["key"]: s["state"] for s in stages}
    assert states == {
        "draft": "done",
        "review": "current",
        "qc": "waiting",
    }


@pytest.mark.parametrize("status", ["done", "done_with_errors"])
def test_finished_job_marks_all_stages_done(db, status):
    job = Job(
        stage="draft",
        status=status,
        finished_at=datetime.now(UTC),
        options={"review": True},
        summary={
            "stage": "rereview",
            "draft": {"selected": 10},
            "review": {"selected": 10},
            "autofix": {"selected": 5},
            "rereview": {"selected": 2},
        },
    )
    db.add(job)
    db.flush()

    stages = strip_stages(db, job)
    assert all(s["state"] == "done" for s in stages)
    assert [s["key"] for s in stages] == ["draft", "review", "qc", "autofix", "rereview"]


_SUMMARY_AT = {
    "draft": {"draft": {"selected": 10}, "stage": "draft"},
    "review": {"draft": {"selected": 10}, "review": {"selected": 10}, "stage": "review"},
    "autofix": {
        "draft": {"selected": 10},
        "review": {"selected": 10},
        "autofix": {"selected": 5},
        "stage": "autofix",
    },
    "fluency": {
        "draft": {"selected": 10},
        "review": {"selected": 10},
        "fluency": {"selected": 10},
        "stage": "fluency",
    },
}
_STATES_AT = {
    "draft": {"draft": "current", "review": "waiting", "qc": "waiting"},
    "review": {"draft": "done", "review": "current", "qc": "waiting"},
    "autofix": {"draft": "done", "review": "done", "qc": "waiting", "autofix": "current"},
    "fluency": {"draft": "done", "review": "done", "fluency": "current", "qc": "waiting"},
}


@pytest.mark.parametrize("status", ["cancelled", "failed"])
@pytest.mark.parametrize("stage", ["draft", "review", "fluency", "autofix"])
def test_stopped_or_failed_job_keeps_its_stage_even_with_finished_at_set(db, status, stage):
    job = Job(
        stage="draft",
        status=status,
        finished_at=datetime.now(UTC),
        options={"review": True},
        summary=_SUMMARY_AT[stage],
    )
    db.add(job)
    db.flush()

    states = {s["key"]: s["state"] for s in strip_stages(db, job)}
    assert states == _STATES_AT[stage]


def test_restart_failed_job_keeps_its_stage(project_ctx, db):
    job = Job(stage="draft", status="running", options={"review": True}, summary=_SUMMARY_AT["review"])
    db.add(job)
    db.commit()

    _fail_interrupted_jobs(project_ctx.Session)  # what a server restart does to a running job

    db.refresh(job)
    assert (job.status, job.finished_at is not None) == ("failed", True)
    states = {s["key"]: s["state"] for s in strip_stages(db, job)}
    assert states == _STATES_AT["review"]


@pytest.mark.parametrize(
    ("files", "total"),
    [({"a.ks": 5, "b.ks": "x", "c.ks": None, "d.ks": 2.5, "e.ks": 3}, 8), ([1, 2], 0), ("12", 0)],
)
def test_draft_total_from_files_sums_only_ints_and_tolerates_a_non_dict(db, files, total):
    job = Job(stage="draft", status="running", summary={"files": files})
    db.add(job)
    db.flush()

    assert strip_stages(db, job)[0]["total"] == total


def _add_lines(db, n):
    sf = ScriptFile(relative_path="scene.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()
    lines = [
        Line(file_id=sf.id, ordinal=i, line_type="dialogue", source_raw=f"Line {i}", source_hash=f"h{i}")
        for i in range(1, n + 1)
    ]
    db.add_all(lines)
    db.flush()
    return lines


_M2F_SUMMARY = {"files": {"a.ks": 89}, "autofix": {"selected": 89, "fixed": 89, "clean": 89, "kept": 0}}


def test_old_autofix_only_job_without_draft_rows_has_no_draft_item(db):
    job = Job(stage="draft", status="done", finished_at=datetime.now(UTC), summary=_M2F_SUMMARY)
    db.add(job)
    db.flush()

    assert [s["key"] for s in strip_stages(db, job)] == ["qc", "autofix"]


def test_old_job_with_draft_rows_keeps_its_draft_item_beside_autofix(db):
    job = Job(stage="draft", status="done", finished_at=datetime.now(UTC), summary=_M2F_SUMMARY)
    db.add(job)
    db.flush()
    line = _add_lines(db, 1)[0]
    db.add(AiResponse(job_id=job.id, line_id=line.id, stage="draft", author="test", action="drafted"))
    db.flush()

    stages = strip_stages(db, job)
    assert [s["key"] for s in stages] == ["draft", "qc", "autofix"]
    assert (stages[0]["done"], stages[0]["total"]) == (1, 89)


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("review", ["review", "qc"]),
        ("fluency", ["fluency", "qc"]),
        ("autofix", ["qc", "autofix"]),
        ("route_review", ["qc", "route_review"]),
        ("rereview", ["qc", "rereview"]),
        ("escalate", ["qc", "escalate"]),
    ],
)
def test_no_draft_key_and_no_draft_rows_but_a_later_stage_key_omits_draft(db, key, expected):
    job = Job(stage="draft", status="done", finished_at=datetime.now(UTC), summary={"files": {"a.ks": 3}, key: {}})
    db.add(job)
    db.flush()

    assert [s["key"] for s in strip_stages(db, job)] == expected


def test_counts_per_rules_including_review_on_untouched_line(db):
    job = Job(
        stage="draft",
        status="running",
        options={"review": True},
        summary={
            "draft": {"selected": 10},
            "review": {"selected": 5},
            "autofix": {"selected": 2},
            "rereview": {"selected": 1},
        },
    )
    db.add(job)
    db.flush()

    lines = _add_lines(db, 5)

    def respond(line, stage, action):
        db.add(AiResponse(job_id=job.id, line_id=line.id, stage=stage, author="test", action=action))

    # Line 1: touched by draft, and by review twice (a rewrite, then a second pass): one line, two rows
    respond(lines[0], "draft", "drafted")
    respond(lines[0], "review", "kept")
    respond(lines[0], "review", "rewrote")
    # Line 2: touched by draft twice (a retry): one line, two rows
    respond(lines[1], "draft", "drafted")
    respond(lines[1], "draft", "drafted")
    # Line 3: touched by review only (draft did not touch it!)
    respond(lines[2], "review", "rewrote")
    # Line 4: touched by autofix twice: one line, two rows
    respond(lines[3], "autofix", "fixed")
    respond(lines[3], "autofix", "fixed")
    # Line 5: touched by draft only, so the draft and review counts differ
    respond(lines[4], "draft", "drafted")
    db.flush()

    stages = strip_stages(db, job)
    by_key = {s["key"]: s for s in stages}

    # Draft: 3 lines (1, 2, 5) from 4 rows, total 10
    assert by_key["draft"]["done"] == 3
    assert by_key["draft"]["total"] == 10

    # Review: 2 lines (1, 3) from 3 rows, total 5
    assert by_key["review"]["done"] == 2
    assert by_key["review"]["total"] == 5

    # QC: 5 distinct lines across the job (1 to 5) from 9 rows, total None
    assert by_key["qc"]["done"] == 5
    assert by_key["qc"]["total"] is None

    # Auto-fix: 1 line (line 4) from 2 rows, total 2
    assert by_key["autofix"]["done"] == 1
    assert by_key["autofix"]["total"] == 2

    # Re-review: done None, total 1
    assert by_key["rereview"]["done"] is None
    assert by_key["rereview"]["total"] == 1


@pytest.mark.parametrize(
    ("summary", "expected"),
    [
        ({"draft": {"selected": 10}, "review": {"selected": 0}}, ["draft", "qc"]),
        ({"draft": {"selected": 10}, "autofix": {"selected": 0}}, ["draft", "review", "qc"]),
        (
            {"draft": {"selected": 10}, "review": {"selected": 4}, "rereview": {"selected": 0}},
            ["draft", "review", "qc"],
        ),
        (
            {"draft": {"selected": 10}, "review": {"selected": 0}, "autofix": {"selected": 3}},
            ["draft", "qc", "autofix"],
        ),
    ],
)
def test_a_stage_that_selected_zero_lines_has_no_item(db, summary, expected):
    job = Job(stage="draft", status="done", options={"review": True}, summary=summary)
    db.add(job)
    db.flush()

    assert [s["key"] for s in strip_stages(db, job)] == expected


def test_review_in_options_with_no_summary_key_yet_stays_waiting_with_no_total(db):
    job = Job(stage="draft", status="running", options={"review": True}, summary={"draft": {"selected": 5}})
    db.add(job)
    db.flush()

    review = next(s for s in strip_stages(db, job) if s["key"] == "review")
    assert review == {"key": "review", "label": "Review", "state": "waiting", "done": 0, "total": None}


def test_omitted_draft_with_the_stage_still_draft_makes_review_current(db):
    job = Job(
        stage="draft",
        status="running",
        options={"review": True},
        summary={"draft": {"selected": 0}, "stage": "draft"},
    )
    db.add(job)
    db.flush()

    stages = strip_stages(db, job)
    assert [(s["key"], s["state"]) for s in stages] == [("review", "current"), ("qc", "waiting")]


def test_omitted_draft_with_the_stage_still_draft_makes_the_next_included_stage_current(db):
    job = Job(
        stage="draft",
        status="running",
        summary={"draft": {"selected": 0}, "stage": "draft", "autofix": {"selected": 2}},
    )
    db.add(job)
    db.flush()

    assert [(s["key"], s["state"]) for s in strip_stages(db, job)] == [("qc", "waiting"), ("autofix", "current")]


def test_the_first_included_stage_after_an_omitted_draft_is_the_current_one(db):
    job = Job(
        stage="draft",
        status="running",
        options={"review": True},
        summary={"draft": {"selected": 0}, "stage": "draft", "autofix": {"selected": 2}, "rereview": {"selected": 1}},
    )
    db.add(job)
    db.flush()

    states = {s["key"]: s["state"] for s in strip_stages(db, job)}
    assert states == {"review": "current", "qc": "waiting", "autofix": "waiting", "rereview": "waiting"}


def test_omitted_draft_and_no_other_stage_leaves_nothing_current(db):
    job = Job(stage="draft", status="running", summary={"draft": {"selected": 0}, "stage": "draft"})
    db.add(job)
    db.flush()

    assert [(s["key"], s["state"]) for s in strip_stages(db, job)] == [("qc", "waiting")]


def test_omitted_draft_leaves_a_later_current_stage_alone(db):
    job = Job(
        stage="draft",
        status="running",
        options={"review": True},
        summary={
            "draft": {"selected": 0},
            "stage": "autofix",
            "review": {"selected": 5},
            "autofix": {"selected": 2},
        },
    )
    db.add(job)
    db.flush()

    states = {s["key"]: s["state"] for s in strip_stages(db, job)}
    assert states == {"review": "done", "qc": "waiting", "autofix": "current"}


def test_unknown_summary_stage_reads_as_the_draft_position(db):
    job = Job(
        stage="draft",
        status="running",
        options={"review": True},
        summary={"stage": "bogus", "draft": {"selected": 10}, "review": {"selected": 10}},
    )
    db.add(job)
    db.flush()

    states = {s["key"]: s["state"] for s in strip_stages(db, job)}
    assert states == {"draft": "current", "review": "waiting", "qc": "waiting"}


_FLUENCY_OPTIONS = {"review": True, "fluency": True}


def test_fluency_run_lists_draft_review_fluency_qc_autofix_in_order(db):
    job = Job(
        stage="draft",
        status="running",
        options=_FLUENCY_OPTIONS,
        summary={
            "draft": {"selected": 10},
            "review": {"selected": 10},
            "fluency": {"selected": 8},
            "autofix": {"selected": 2},
        },
    )
    db.add(job)
    db.flush()

    stages = strip_stages(db, job)
    assert [s["key"] for s in stages] == ["draft", "review", "fluency", "qc", "autofix"]
    assert next(s for s in stages if s["key"] == "fluency") == {
        "key": "fluency", "label": "Fluency", "state": "waiting", "done": 0, "total": 8,
    }


def test_fluency_in_options_with_no_summary_key_yet_stays_waiting_with_no_total(db):
    job = Job(stage="draft", status="running", options=_FLUENCY_OPTIONS, summary={"draft": {"selected": 5}})
    db.add(job)
    db.flush()

    fluency = next(s for s in strip_stages(db, job) if s["key"] == "fluency")
    assert fluency == {"key": "fluency", "label": "Fluency", "state": "waiting", "done": 0, "total": None}


def test_a_project_with_no_fluency_runner_has_no_fluency_item(db):
    job = Job(
        stage="draft",
        status="running",
        options={"review": True},
        summary={"draft": {"selected": 10}, "review": {"selected": 10}, "stage": "review"},
    )
    db.add(job)
    db.flush()

    assert [s["key"] for s in strip_stages(db, job)] == ["draft", "review", "qc"]


def test_fluency_that_selected_zero_lines_has_no_item(db):
    job = Job(
        stage="draft",
        status="done",
        options=_FLUENCY_OPTIONS,
        summary={"draft": {"selected": 10}, "review": {"selected": 10}, "fluency": {"selected": 0}},
    )
    db.add(job)
    db.flush()

    assert [s["key"] for s in strip_stages(db, job)] == ["draft", "review", "qc"]


def test_fluency_stage_is_current_with_draft_and_review_done_and_draft_not_highlighted(db):
    job = Job(
        stage="draft",
        status="running",
        options=_FLUENCY_OPTIONS,
        summary={
            "stage": "fluency",
            "draft": {"selected": 10},
            "review": {"selected": 10},
            "fluency": {"selected": 8},
            "autofix": {"selected": 2},
        },
    )
    db.add(job)
    db.flush()

    states = {s["key"]: s["state"] for s in strip_stages(db, job)}
    assert states == {"draft": "done", "review": "done", "fluency": "current", "qc": "waiting", "autofix": "waiting"}


def test_omitted_draft_with_fluency_current_highlights_fluency(db):
    job = Job(
        stage="draft",
        status="running",
        options=_FLUENCY_OPTIONS,
        summary={"draft": {"selected": 0}, "stage": "fluency", "review": {"selected": 5}, "fluency": {"selected": 4}},
    )
    db.add(job)
    db.flush()

    states = {s["key"]: s["state"] for s in strip_stages(db, job)}
    assert states == {"review": "done", "fluency": "current", "qc": "waiting"}


def test_omitted_draft_with_the_stage_still_draft_makes_a_lone_fluency_current(db):
    job = Job(
        stage="draft",
        status="running",
        options={"fluency": True},
        summary={"draft": {"selected": 0}, "stage": "draft", "fluency": {"selected": 4}},
    )
    db.add(job)
    db.flush()

    assert [(s["key"], s["state"]) for s in strip_stages(db, job)] == [("fluency", "current"), ("qc", "waiting")]


@pytest.mark.parametrize("status", ["done", "done_with_errors"])
def test_finished_job_marks_fluency_done(db, status):
    job = Job(
        stage="draft",
        status=status,
        finished_at=datetime.now(UTC),
        options=_FLUENCY_OPTIONS,
        summary=_SUMMARY_AT["fluency"],
    )
    db.add(job)
    db.flush()

    stages = strip_stages(db, job)
    assert [s["key"] for s in stages] == ["draft", "review", "fluency", "qc"]
    assert all(s["state"] == "done" for s in stages)


@pytest.mark.parametrize("status", ["cancelled", "failed"])
def test_stopped_or_failed_job_does_not_tick_fluency(db, status):
    job = Job(
        stage="draft",
        status=status,
        finished_at=datetime.now(UTC),
        options=_FLUENCY_OPTIONS,
        summary=_SUMMARY_AT["fluency"],
    )
    db.add(job)
    db.flush()

    states = {s["key"]: s["state"] for s in strip_stages(db, job)}
    assert states["fluency"] != "done"
    assert states["qc"] == "waiting"


def test_fluency_done_counts_distinct_lines_and_total_comes_from_the_summary(db):
    job = Job(
        stage="draft",
        status="running",
        options=_FLUENCY_OPTIONS,
        summary={"draft": {"selected": 10}, "fluency": {"selected": 4}},
    )
    db.add(job)
    db.flush()

    lines = _add_lines(db, 3)

    def respond(line, stage, action):
        db.add(AiResponse(job_id=job.id, line_id=line.id, stage=stage, author="test", action=action))

    # Line 1: fluency twice (a retry): one line, two rows
    respond(lines[0], "fluency", "kept")
    respond(lines[0], "fluency", "rewrote")
    # Line 2: fluency once
    respond(lines[1], "fluency", "kept")
    # Line 3: draft only
    respond(lines[2], "draft", "drafted")
    db.flush()

    by_key = {s["key"]: s for s in strip_stages(db, job)}
    assert (by_key["fluency"]["done"], by_key["fluency"]["total"]) == (2, 4)
    assert by_key["qc"]["done"] == 3
    assert by_key["draft"]["done"] == 1


_ESCALATE_SUMMARY = {
    "draft": {"selected": 10},
    "review": {"selected": 10},
    "fluency": {"selected": 8},
    "autofix": {"selected": 2},
    "rereview": {"selected": 2},
    "escalate": {"selected": 5},
}


def test_escalate_run_lists_every_stage_in_order_with_escalate_last(db):
    job = Job(stage="draft", status="running", options=_FLUENCY_OPTIONS, summary=dict(_ESCALATE_SUMMARY))
    db.add(job)
    db.flush()

    stages = strip_stages(db, job)
    assert [s["key"] for s in stages] == ["draft", "review", "fluency", "qc", "autofix", "rereview", "escalate"]
    assert stages[-1] == {"key": "escalate", "label": "Escalate", "state": "waiting", "done": 0, "total": 5}


def test_escalate_in_options_without_a_summary_key_has_no_item(db):
    job = Job(
        stage="draft",
        status="running",
        options={"review": True, "escalate": True},
        summary={"draft": {"selected": 5}},
    )
    db.add(job)
    db.flush()

    assert "escalate" not in [s["key"] for s in strip_stages(db, job)]


def test_escalate_that_selected_zero_lines_has_no_item(db):
    job = Job(
        stage="draft",
        status="done",
        options={"review": True, "escalate": True},
        summary={"draft": {"selected": 10}, "review": {"selected": 10}, "escalate": {"selected": 0}},
    )
    db.add(job)
    db.flush()

    assert [s["key"] for s in strip_stages(db, job)] == ["draft", "review", "qc"]


def test_escalate_stage_is_current_with_the_stages_before_it_done_and_draft_not_highlighted(db):
    job = Job(
        stage="draft",
        status="running",
        options=_FLUENCY_OPTIONS,
        summary={**_ESCALATE_SUMMARY, "stage": "escalate"},
    )
    db.add(job)
    db.flush()

    states = {s["key"]: s["state"] for s in strip_stages(db, job)}
    assert states == {
        "draft": "done",
        "review": "done",
        "fluency": "done",
        "qc": "waiting",
        "autofix": "done",
        "rereview": "done",
        "escalate": "current",
    }


def test_an_earlier_stage_current_leaves_escalate_waiting(db):
    job = Job(
        stage="draft",
        status="running",
        options=_FLUENCY_OPTIONS,
        summary={**_ESCALATE_SUMMARY, "stage": "rereview"},
    )
    db.add(job)
    db.flush()

    states = {s["key"]: s["state"] for s in strip_stages(db, job)}
    assert (states["rereview"], states["escalate"]) == ("current", "waiting")


def test_omitted_draft_with_escalate_current_highlights_escalate(db):
    job = Job(
        stage="draft",
        status="running",
        summary={"draft": {"selected": 0}, "stage": "escalate", "escalate": {"selected": 3}},
    )
    db.add(job)
    db.flush()

    assert [(s["key"], s["state"]) for s in strip_stages(db, job)] == [("qc", "waiting"), ("escalate", "current")]


def test_omitted_draft_with_the_stage_still_draft_makes_a_lone_escalate_current(db):
    job = Job(
        stage="draft",
        status="running",
        summary={"draft": {"selected": 0}, "stage": "draft", "escalate": {"selected": 3}},
    )
    db.add(job)
    db.flush()

    assert [(s["key"], s["state"]) for s in strip_stages(db, job)] == [("qc", "waiting"), ("escalate", "current")]


@pytest.mark.parametrize("status", ["done", "done_with_errors"])
def test_finished_job_marks_escalate_done(db, status):
    job = Job(
        stage="draft",
        status=status,
        finished_at=datetime.now(UTC),
        options=_FLUENCY_OPTIONS,
        summary={**_ESCALATE_SUMMARY, "stage": "escalate"},
    )
    db.add(job)
    db.flush()

    stages = strip_stages(db, job)
    assert stages[-1]["key"] == "escalate"
    assert all(s["state"] == "done" for s in stages)


@pytest.mark.parametrize("status", ["cancelled", "failed"])
def test_stopped_or_failed_job_does_not_tick_or_highlight_escalate(db, status):
    job = Job(
        stage="draft",
        status=status,
        finished_at=datetime.now(UTC),
        options=_FLUENCY_OPTIONS,
        summary={**_ESCALATE_SUMMARY, "stage": "escalate"},
    )
    db.add(job)
    db.flush()

    states = {s["key"]: s["state"] for s in strip_stages(db, job)}
    assert states["escalate"] == "current"  # a stopped run keeps its stopped stage; the strip only lights `current` for a live run
    assert states["qc"] == "waiting"


def test_a_halted_escalate_stage_with_only_a_selected_count_still_gets_its_total(db):
    # A halted run leaves summary["escalate"] as {"selected": N}, with no kept / rewrote / flagged
    job = Job(
        stage="draft",
        status="cancelled",
        finished_at=datetime.now(UTC),
        summary={"draft": {"selected": 10}, "stage": "escalate", "escalate": {"selected": 4}},
    )
    db.add(job)
    db.flush()

    escalate = next(s for s in strip_stages(db, job) if s["key"] == "escalate")
    assert (escalate["total"], escalate["done"]) == (4, 0)


def test_an_old_job_with_no_escalate_key_is_unchanged(db):
    job = Job(
        stage="draft",
        status="done",
        finished_at=datetime.now(UTC),
        options={"review": True},
        summary={"draft": {"selected": 10}, "review": {"selected": 10}, "autofix": {"selected": 2}},
    )
    db.add(job)
    db.flush()

    assert [s["key"] for s in strip_stages(db, job)] == ["draft", "review", "qc", "autofix"]


def test_escalate_done_counts_distinct_lines_and_total_comes_from_the_summary(db):
    job = Job(stage="draft", status="running", summary={"draft": {"selected": 10}, "escalate": {"selected": 4}})
    db.add(job)
    db.flush()

    lines = _add_lines(db, 3)

    def respond(line, stage, action):
        db.add(AiResponse(job_id=job.id, line_id=line.id, stage=stage, author="test", action=action))

    # Line 1: escalate twice (a retry): one line, two rows
    respond(lines[0], "escalate", "kept")
    respond(lines[0], "escalate", "rewrote")
    # Line 2: escalate once
    respond(lines[1], "escalate", "kept")
    # Line 3: fluency only, which must not count for escalate
    respond(lines[2], "fluency", "kept")
    db.flush()

    by_key = {s["key"]: s for s in strip_stages(db, job)}
    assert (by_key["escalate"]["done"], by_key["escalate"]["total"]) == (2, 4)
    assert by_key["qc"]["done"] == 3


def test_rereview_counts_the_review_answers_after_it_started_and_review_keeps_the_ones_before(db):
    job = Job(
        stage="draft",
        status="running",
        options={"review": True},
        summary={"draft": {"selected": 3}, "review": {"selected": 3}, "autofix": {"selected": 2},
                 "rereview": {"selected": 2}, "stage": "rereview"},
    )
    db.add(job)
    db.flush()
    lines = _add_lines(db, 3)

    def respond(line, stage):
        db.add(AiResponse(job_id=job.id, line_id=line.id, stage=stage, author="test", action="kept"))
        db.flush()

    for line in lines:
        respond(line, "draft")
    respond(lines[0], "review")
    respond(lines[1], "review")
    respond(lines[0], "autofix")
    start = db.query(AiResponse.id).order_by(AiResponse.id.desc()).first()[0]
    job.summary = {**job.summary, "stage_starts": {"rereview": start}}
    respond(lines[0], "review")  # re-reviews a line first Review saw
    respond(lines[2], "judge")  # the judge's answer is not the stage's
    db.flush()

    by_key = {s["key"]: s for s in strip_stages(db, job)}

    assert (by_key["review"]["done"], by_key["review"]["total"]) == (2, 3)
    assert (by_key["rereview"]["done"], by_key["rereview"]["total"]) == (1, 2)
    assert by_key["rereview"]["state"] == "current"


@pytest.mark.parametrize("reaches_rereview", [True, False])
def test_each_stage_that_saves_reviews_counts_only_its_own(db, reaches_rereview):
    """Review, Route review and Re-review all save `review`, and a closing message saves `escalate`."""
    selected = {"review": 1, "route_review": 3, **({"rereview": 2} if reaches_rereview else {}), "escalate": 2}
    job = Job(stage="draft", status="running", options={"review": True, "escalate": True}, summary={
        "draft": {"selected": 4}, "stage": "escalate", **{key: {"selected": n} for key, n in selected.items()}})
    db.add(job)
    db.flush()
    lines, starts = _add_lines(db, 4), {}

    def begin(key):
        starts[key] = db.query(func.max(AiResponse.id)).scalar() or 0

    def respond(stage, *answered):
        for line in answered:
            db.add(AiResponse(job_id=job.id, line_id=line.id, stage=stage, author="test", action="kept"))
            db.flush()

    begin("review")
    respond("review", lines[0])
    begin("route_review")
    respond("review", lines[1], lines[2])
    respond("escalate", lines[1])  # the closing message
    if reaches_rereview:
        begin("rereview")
        respond("review", lines[0], lines[3])
    begin("escalate")
    respond("escalate", lines[0])
    job.summary = {**job.summary, "stage_starts": starts}
    db.flush()

    stages = [(s["key"], s["label"], s["done"], s["total"]) for s in strip_stages(db, job)][1:]
    assert stages == [
        ("review", "Review", 1, 1), ("qc", "QC", 4 if reaches_rereview else 3, None),
        ("route_review", "Read-through", 2, 3),
        *([("rereview", "Re-review", 2, 2)] if reaches_rereview else []),
        ("escalate", "Escalate", 1, 2),
    ]


def test_route_review_is_current_before_the_later_stages_and_hidden_without_lines(db):
    job = Job(stage="draft", status="running", options={"review": True}, summary={
        "draft": {"selected": 0}, "review": {"selected": 0}, "route_review": {"selected": 5}, "stage": "draft"})
    db.add(job)
    db.flush()
    assert [(s["key"], s["state"]) for s in strip_stages(db, job)] == [("qc", "waiting"), ("route_review", "current")]
    job.summary = {**job.summary, "route_review": {"selected": 0}}
    assert [s["key"] for s in strip_stages(db, job)] == ["qc"]


_ROUTE_OPTIONS = {"review": True, "route_review": True, "routes": [{"name": "Common", "scripts": [1]}]}


def test_route_review_waits_in_the_list_from_the_start_of_the_run(db):
    job = Job(stage="draft", status="running", options=_ROUTE_OPTIONS, summary={"draft": {"selected": 5}})
    db.add(job)
    db.flush()

    stages = strip_stages(db, job)
    assert [s["key"] for s in stages] == ["draft", "review", "qc", "route_review"]
    assert stages[-1] == {"key": "route_review", "label": "Read-through", "state": "waiting", "done": 0, "total": None}


@pytest.mark.parametrize(
    "changed",
    [
        {"route_review": False},  # switched off before the run was continued
        {"routes": []},
        {"review": False},  # it runs on the Review runner, so without one the stage never starts
    ],
)
def test_route_review_that_will_not_run_has_no_item(db, changed):
    job = Job(
        stage="draft", status="running", options={**_ROUTE_OPTIONS, **changed}, summary={"draft": {"selected": 5}}
    )
    db.add(job)
    db.flush()

    assert "route_review" not in [s["key"] for s in strip_stages(db, job)]


def test_route_review_in_options_that_selected_zero_lines_has_no_item(db):
    summary = {"draft": {"selected": 5}, "route_review": {"selected": 0}}
    job = Job(stage="draft", status="running", options=_ROUTE_OPTIONS, summary=summary)
    db.add(job)
    db.flush()

    assert "route_review" not in [s["key"] for s in strip_stages(db, job)]


@pytest.mark.parametrize("status, stage, answers, state", [
    ("running", "route_review", 0, "current"),  # its turn is not over
    ("cancelled", "route_review", 0, "current"),
    ("running", "rereview", 0, "skipped"),
    ("done", "rereview", 0, "skipped"),
    ("done", "rereview", 1, "done"),
])
def test_read_through_is_skipped_when_its_turn_is_over_and_it_read_no_line(db, status, stage, answers, state):
    summary = {"draft": {"selected": 5}, "route_review": {"selected": 5}, "stage": stage,
               "stage_starts": {"route_review": 0}}
    job = Job(stage="draft", status=status, options=_ROUTE_OPTIONS, summary=summary)
    db.add(job)
    db.flush()
    for line in _add_lines(db, answers):
        db.add(AiResponse(job_id=job.id, line_id=line.id, stage="review", author="test", action="kept"))
    db.flush()

    assert [s["state"] for s in strip_stages(db, job) if s["key"] == "route_review"] == [state]


@pytest.mark.parametrize("lines_for, waiting", [
    (["route_review"], ["fluency", "route_review"]),  # every line is on a route: Read-through reads it, not Review
    (["review"], ["review", "fluency"]),
    (["review", "route_review"], ["review", "fluency", "route_review"]),
    ([], ["fluency"]),
])
def test_review_and_read_through_wait_in_the_list_only_when_the_run_has_lines_for_them(db, lines_for, waiting):
    options = {**_ROUTE_OPTIONS, "fluency": True, "lines_for": lines_for}
    job = Job(stage="draft", status="running", options=options, summary={"draft": {"selected": 5}, "stage": "draft"})
    db.add(job)
    db.flush()

    assert [s["key"] for s in strip_stages(db, job) if s["key"] not in ("draft", "qc")] == waiting
    # Fluency's turn: Review has looked and found none, and the list stays as it was
    job.summary = {**job.summary, "review": {"selected": 3 if "review" in lines_for else 0},
                   "fluency": {"selected": 5}, "stage": "fluency"}
    assert [s["key"] for s in strip_stages(db, job) if s["key"] not in ("draft", "qc")] == waiting


def test_a_stage_that_found_lines_after_all_is_listed(db):
    options = {**_ROUTE_OPTIONS, "lines_for": ["route_review"]}
    job = Job(stage="draft", status="running", options=options,
              summary={"draft": {"selected": 5}, "review": {"selected": 2}, "stage": "review"})
    db.add(job)
    db.flush()

    assert [s["key"] for s in strip_stages(db, job)] == ["draft", "review", "qc", "route_review"]


def test_the_strip_and_the_run_have_the_stages_in_the_same_order():
    assert tuple(run_strip._PIPELINE_ORDER) == PIPELINE_ORDER
