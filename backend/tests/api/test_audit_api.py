import pytest

from app.db.models import GlossaryEntry, Job, Project, Proposal
from tests.fakes import PrepareRunner
from tests.prepare_helpers import seed


def stub_runner(monkeypatch, calls=None):
    """A Reference runner and a run_audit that records its arguments and leaves the job queued."""
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_audit", lambda *a, **k: calls.append(a) if calls is not None else None)


def set_stage_runners(db_for, slug, **runners):
    with db_for(slug) as db:
        db.get(Project, slug).stage_runners = runners
        db.commit()


def seed_audit(db_for, slug, rows):
    """Audit proposals from (key, status, term_lines) rows, inserted in the order given."""
    with db_for(slug) as db:
        for key, status, term_lines in rows:
            db.add(Proposal(
                kind="audit", key=key, status=status, note=f"Note for {key}",
                payload={"english": f"English_{key}", "term_lines": term_lines, "groups": [], "sample_line_ids": []},
            ))
        db.commit()


def test_audit_starts_a_job_and_a_second_start_is_refused(client, project_slug, monkeypatch):
    stub_runner(monkeypatch)
    first = client.post(f"/api/projects/{project_slug}/audit")
    assert first.status_code == 201 and isinstance(first.json()["id"], int)
    second = client.post(f"/api/projects/{project_slug}/audit")
    assert second.status_code == 409 and second.json()["detail"] == "a run is already active"


def test_the_audit_job_records_its_options_and_runners(client, project_slug, db_for, monkeypatch):
    stub_runner(monkeypatch)
    res = client.post(f"/api/projects/{project_slug}/audit")
    with db_for(project_slug) as db:
        job = db.get(Job, res.json()["id"])
        assert job.stage == "audit"
        assert job.options == {"audit": True, "fallback": False}
        assert job.summary["runners"]["prepare"]["name"] == "fake"
        assert job.runner == {"name": "fake", "model": "fake-model"}


def test_audit_without_a_runner_is_409(client, project_slug):
    res = client.post(f"/api/projects/{project_slug}/audit")
    assert res.status_code == 409 and res.json()["detail"] == "no prepare runner"


def test_audit_with_a_missing_fallback_or_judge_is_409(client, project_slug, db_for, monkeypatch):
    stub_runner(monkeypatch)
    for stage, detail in (("fallback", "no fallback runner"), ("judge", "no judge runner")):
        set_stage_runners(db_for, project_slug, **{stage: "gone"})
        res = client.post(f"/api/projects/{project_slug}/audit")
        assert res.status_code == 409 and res.json()["detail"] == detail
    with db_for(project_slug) as db:
        assert db.query(Job).count() == 0


def test_audit_passes_the_fallback_judge_and_base_style_to_the_run(client, project_slug, db_for, monkeypatch):
    fb, judge = PrepareRunner(lambda r: {}), PrepareRunner(lambda r: {})
    fb.name, judge.name = "fb", "judge"
    calls = []
    stub_runner(monkeypatch, calls)
    monkeypatch.setattr("app.api.setup.runner_for", lambda settings, project, stage: {"fallback": fb, "judge": judge}[stage])
    set_stage_runners(db_for, project_slug, fallback="fb", judge="judge")
    client.put("/api/settings/base-style-guide", json={"text": "Context: <x>\nOwner base."})
    res = client.post(f"/api/projects/{project_slug}/audit")
    assert res.status_code == 201
    ctx, job_id, runner, fallback, base_style, passed_judge = calls[0]
    assert (job_id, fallback, passed_judge, base_style) == (res.json()["id"], fb, judge, "Context: <x>\nOwner base.")
    with db_for(project_slug) as db:
        job = db.get(Job, job_id)
        assert job.options["fallback"] is True
        assert set(job.summary["runners"]) == {"prepare", "fallback", "judge"}


def test_a_scan_blocks_the_audit_and_the_audit_blocks_a_scan(client, project_slug, db_for, monkeypatch):
    stub_runner(monkeypatch)
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: None)
    with db_for(project_slug) as db:
        db.add(Job(stage="prepare", status="running", options={"prepare": True}, runner={}, scope={}, log=[]))
        db.commit()
    res = client.post(f"/api/projects/{project_slug}/audit")
    assert res.status_code == 409 and res.json()["detail"] == "a run is already active"
    with db_for(project_slug) as db:
        db.query(Job).delete()
        db.commit()
    assert client.post(f"/api/projects/{project_slug}/audit").status_code == 201
    res = client.post(f"/api/projects/{project_slug}/prepare")
    assert res.status_code == 409 and res.json()["detail"] == "a run is already active"


def test_get_audit_with_no_run_has_no_job_and_no_items(client, project_slug):
    body = client.get(f"/api/projects/{project_slug}/audit").json()
    assert body == {"job": None, "counts": {"waiting": 0, "accepted": 0, "declined": 0, "rejected": 0}, "items": []}


def test_get_audit_lists_every_status_waiting_first_then_most_lines(client, project_slug, db_for):
    seed_audit(db_for, project_slug, [
        ("acc", "accepted", 9), ("pen", "pending", 2), ("fla", "flagged", 5), ("dec", "declined", 7), ("rej", "rejected", 3),
    ])
    body = client.get(f"/api/projects/{project_slug}/audit").json()
    assert [i["status"] for i in body["items"]] == ["flagged", "pending", "accepted", "declined", "rejected"]
    assert body["counts"] == {"waiting": 2, "accepted": 1, "declined": 1, "rejected": 1}
    assert body["items"][0].keys() >= {"id", "kind", "key", "status", "note", "payload"}
    assert "samples" not in body["items"][0]  # no screen reads an audit's samples; they were 60% of the reply
    assert {i["kind"] for i in body["items"]} == {"audit"}


def test_get_audit_filters_items_by_status_and_keeps_counts_project_wide(client, project_slug, db_for):
    seed_audit(db_for, project_slug, [("acc", "accepted", 9), ("pen", "pending", 2), ("acc2", "accepted", 1)])
    body = client.get(f"/api/projects/{project_slug}/audit", params={"status": "accepted"}).json()
    assert [i["key"] for i in body["items"]] == ["acc", "acc2"]
    assert body["counts"] == {"waiting": 1, "accepted": 2, "declined": 0, "rejected": 0}


@pytest.mark.parametrize("bad", ["", "done", "ACCEPTED"])
def test_get_audit_refuses_an_unknown_status(client, project_slug, bad):
    assert client.get(f"/api/projects/{project_slug}/audit", params={"status": bad}).status_code == 422


def test_get_audit_orders_equal_line_counts_by_id(client, project_slug, db_for):
    seed_audit(db_for, project_slug, [("b", "pending", 4), ("a", "pending", 4), ("c", "pending", 8)])
    assert [i["key"] for i in client.get(f"/api/projects/{project_slug}/audit").json()["items"]] == ["c", "b", "a"]


def test_get_audit_reports_the_latest_audit_job_not_the_scan(client, project_slug, db_for):
    with db_for(project_slug) as db:
        db.add(Job(stage="prepare", status="completed", options={"prepare": True}, runner={"name": "scan"}, scope={}, log=[]))
        db.add(Job(
            stage="audit", status="completed", options={"audit": True}, runner={"name": "aud", "model": "m"}, scope={},
            summary={"audit": {"checked": 3}}, log=[{"error": "boom"}],
        ))
        db.add(Job(stage="prepare", status="completed", options={"prepare": True}, runner={"name": "scan2"}, scope={}, log=[]))
        db.commit()
    job = client.get(f"/api/projects/{project_slug}/audit").json()["job"]
    assert job["runner"] == {"name": "aud", "model": "m"} and job["summary"] == {"audit": {"checked": 3}}
    assert job.keys() == {
        "id", "status", "chunks_done", "chunks_total", "started_at", "finished_at", "summary", "runner", "errors", "error",
    }
    assert (job["errors"], job["error"]) == (1, "boom")


def test_get_proposals_still_reports_the_scan_job(client, project_slug, db_for):
    with db_for(project_slug) as db:
        db.add(Job(stage="prepare", status="completed", options={"prepare": True}, runner={"name": "scan"}, scope={}, log=[]))
        db.add(Job(stage="audit", status="completed", options={"audit": True}, runner={"name": "aud"}, scope={}, log=[]))
        db.commit()
    assert client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()["job"]["runner"] == {"name": "scan"}


def test_get_proposals_leaves_audit_rows_out_of_its_items_and_total(client, project_slug, db_for):
    seed_audit(db_for, project_slug, [("a", "pending", 4), ("b", "accepted", 2), ("c", "flagged", 3)])
    for kind in ("glossary", "character", "style_guide"):
        body = client.get(f"/api/projects/{project_slug}/proposals?kind={kind}").json()
        assert body["total"] == 0 and body["items"] == []
        assert body["pending_by_kind"] == {"glossary": 0, "character": 0, "style_guide": 0, "family_name": 0, "identity": 0, "context": 0}
    seed(db_for, project_slug, [("甲", "pending")])
    body = client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()
    assert body["total"] == 1 and [i["key"] for i in body["items"]] == ["甲"]


def test_an_accepted_audit_item_carries_its_live_entry(client, project_slug, db_for):
    seed_audit(db_for, project_slug, [("羽休山", "accepted", 5), ("他", "pending", 1)])
    with db_for(project_slug) as db:
        db.add(GlossaryEntry(source_term="羽休山", target_term="Mount Hayasume", category="place", notes=""))
        db.commit()
    items = {i["key"]: i for i in client.get(f"/api/projects/{project_slug}/audit").json()["items"]}
    live = items["羽休山"]["payload"]["live"]
    assert live["state"] in ("same", "edited") and live["entry"]["target_term"] == "Mount Hayasume"
    assert "live" not in items["他"]["payload"]
