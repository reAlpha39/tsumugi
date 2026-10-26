from app.db.models import Job, Proposal
from tests.fakes import PrepareRunner
from tests.prepare_helpers import add_glossary_entry, seed


def test_prepare_starts_a_job_and_a_second_start_is_refused(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: None)   # the job stays queued
    first = client.post(f"/api/projects/{project_slug}/prepare")
    assert first.status_code == 201
    second = client.post(f"/api/projects/{project_slug}/prepare")
    assert second.status_code == 409 and second.json()["detail"] == "a run is already active"


def start_prepare_options(client, slug, db_for, monkeypatch, **post):
    """Starts a prepare job that stays queued and returns the options it was created with."""
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: None)   # the job stays queued
    res = client.post(f"/api/projects/{slug}/prepare", **post)
    assert res.status_code == 201
    with db_for(slug) as db:
        return db.get(Job, res.json()["id"]).options


def test_prepare_stores_include_declined_in_the_job_options(client, project_slug, db_for, monkeypatch):
    options = start_prepare_options(client, project_slug, db_for, monkeypatch, json={"include_declined": True})
    assert options == {"prepare": True, "include_declined": True}


def test_prepare_without_a_body_stores_include_declined_false(client, project_slug, db_for, monkeypatch):
    assert start_prepare_options(client, project_slug, db_for, monkeypatch) == {"prepare": True, "include_declined": False}


def test_prepare_with_an_empty_object_stores_include_declined_false(client, project_slug, db_for, monkeypatch):
    options = start_prepare_options(client, project_slug, db_for, monkeypatch, json={})
    assert options == {"prepare": True, "include_declined": False}


def test_prepare_refuses_a_non_boolean_include_declined(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: None)
    for bad in ("yes", "true", 1, None):
        res = client.post(f"/api/projects/{project_slug}/prepare", json={"include_declined": bad})
        assert res.status_code == 422, bad
    with db_for(project_slug) as db:
        assert db.query(Job).count() == 0


def test_prepare_without_a_runner_is_409(client, project_slug):
    res = client.post(f"/api/projects/{project_slug}/prepare")
    assert res.status_code == 409 and res.json()["detail"] == "no prepare runner"


def test_a_draft_run_blocks_prepare(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    with db_for(project_slug) as db:
        db.add(Job(stage="draft", status="running", options={"pipeline": True}, runner={}, scope={}, log=[]))
        db.commit()
    res = client.post(f"/api/projects/{project_slug}/prepare")
    assert res.status_code == 409 and res.json()["detail"] == "a run is already active"


def test_a_prepare_run_blocks_a_draft(client, project_slug, db_for):
    with db_for(project_slug) as db:
        db.add(Job(stage="prepare", status="running", options={"prepare": True}, runner={}, scope={}, log=[]))
        db.commit()
    res = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})
    assert res.status_code == 409 and res.json()["detail"] == "a run is already active"


def test_get_proposals_lists_counts_samples_and_hides_declined(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending"), ("乙", "accepted"), ("丙", "declined")])   # helper: rows with a payload and a sample line id
    body = client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()
    assert body["counts"] == {"pending": 1, "accepted": 1, "rejected": 0}
    assert [i["key"] for i in body["items"]] == ["甲", "乙"] and body["job"] is None
    assert body["items"][0]["samples"][0].keys() >= {"line_id", "file_path", "ordinal", "source", "translation"}


def test_proposals_list_the_most_frequent_terms_first_and_the_older_row_among_equals(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending", 5), ("乙", "pending", 50), ("丙", "pending", 5)])
    body = client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()
    assert [i["key"] for i in body["items"]] == ["乙", "甲", "丙"]


def test_a_proposal_with_no_evidence_counts_as_no_lines(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending", 0), ("乙", "pending", 2)])
    with db_for(project_slug) as db:
        db.query(Proposal).filter_by(key="甲").one().payload = {"english": "x"}
        db.commit()
    body = client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()
    assert [i["key"] for i in body["items"]] == ["乙", "甲"]


def test_accept_conflict_is_409_and_an_invalid_edit_is_422(client, project_slug, db_for):
    ids = seed(db_for, project_slug, [("甲", "pending"), ("乙", "pending")])
    add_glossary_entry(db_for, project_slug, "甲")
    taken = client.post(f"/api/projects/{project_slug}/proposals/{ids['甲']}/accept", json={})
    assert taken.status_code == 409 and taken.json()["detail"] == '"甲" is already in the glossary'
    bad = client.post(f"/api/projects/{project_slug}/proposals/{ids['乙']}/accept", json={"english": " "})
    assert bad.status_code == 422


def test_accept_reject_restore_return_the_updated_proposal(client, project_slug, db_for):
    ids = seed(db_for, project_slug, [("甲", "pending")])
    base = f"/api/projects/{project_slug}/proposals/{ids['甲']}"
    assert client.post(f"{base}/reject").json()["status"] == "rejected"
    assert client.post(f"{base}/restore").json()["status"] == "pending"
    assert client.post(f"{base}/accept", json={"english": "Kou"}).json()["payload"]["english"] == "Kou"


def test_accept_all_and_reject_remaining_report_counts(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending"), ("乙", "pending"), ("丙", "pending")])
    add_glossary_entry(db_for, project_slug, "乙")
    assert client.post(f"/api/projects/{project_slug}/proposals/accept-all").json() == {"accepted": 2, "skipped": 1}
    assert client.post(f"/api/projects/{project_slug}/proposals/reject-remaining").json() == {"rejected": 1}


def test_unknown_proposal_is_404(client, project_slug):
    assert client.post(f"/api/projects/{project_slug}/proposals/999/accept", json={}).status_code == 404
