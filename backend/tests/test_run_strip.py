from datetime import UTC, datetime

import pytest

from app.db.models import AiResponse, Job, Line, ScriptFile
from app.run_strip import strip_stages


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


def test_finished_job_marks_all_stages_done(db):
    job = Job(
        stage="draft",
        status="done",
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

    # Create file and 4 lines
    sf = ScriptFile(relative_path="scene.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()

    lines = [
        Line(file_id=sf.id, ordinal=i, line_type="dialogue", source_raw=f"Line {i}", source_hash=f"h{i}")
        for i in range(1, 5)
    ]
    for line in lines:
        db.add(line)
    db.flush()

    # Line 1: touched by draft, review
    db.add(AiResponse(job_id=job.id, line_id=lines[0].id, stage="draft", author="test", action="drafted"))
    db.add(AiResponse(job_id=job.id, line_id=lines[0].id, stage="review", author="test", action="kept"))
    # Line 2: touched by draft only
    db.add(AiResponse(job_id=job.id, line_id=lines[1].id, stage="draft", author="test", action="drafted"))
    # Line 3: touched by review only (draft did not touch it!)
    db.add(AiResponse(job_id=job.id, line_id=lines[2].id, stage="review", author="test", action="rewrote"))
    # Line 4: touched by autofix
    db.add(AiResponse(job_id=job.id, line_id=lines[3].id, stage="autofix", author="test", action="fixed"))
    db.flush()

    stages = strip_stages(db, job)
    by_key = {s["key"]: s for s in stages}

    # Draft: 2 lines (line 1, line 2), total 10
    assert by_key["draft"]["done"] == 2
    assert by_key["draft"]["total"] == 10

    # Review: 2 lines (line 1, line 3), total 5
    assert by_key["review"]["done"] == 2
    assert by_key["review"]["total"] == 5

    # QC: 4 distinct lines across the job (1, 2, 3, 4), total None
    assert by_key["qc"]["done"] == 4
    assert by_key["qc"]["total"] is None

    # Auto-fix: 1 line (line 4), total 2
    assert by_key["autofix"]["done"] == 1
    assert by_key["autofix"]["total"] == 2

    # Re-review: done None, total 1
    assert by_key["rereview"]["done"] is None
    assert by_key["rereview"]["total"] == 1
