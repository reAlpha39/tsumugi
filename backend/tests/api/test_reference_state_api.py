from datetime import UTC, datetime

from app import reference_counts
from app.db.models import Proposal


def test_state_route_returns_jobs_tabs_and_counts(client, project_slug):
    body = client.get(f"/api/projects/{project_slug}/reference/state").json()
    assert set(body) == {"job", "audit_job", "tabs", "in_use", "accept_all", "reject_all", "declined"}
    assert set(body["tabs"]) == {"glossary", "characters", "style_guide", "audit"}
    assert set(body["in_use"]) == {"glossary", "characters", "auto_named", "style_guide_chars", "style_guide_max", "routes", "route_scripts"}


def test_state_counts_once(client, project_slug, monkeypatch):
    # polled every 2 s during a run
    counted = []
    monkeypatch.setattr(reference_counts, "unassigned_speakers", lambda *_args, **_kwargs: counted.append(1) or [])
    assert client.get(f"/api/projects/{project_slug}/reference/state").status_code == 200
    assert len(counted) == 1


def test_project_out_carries_reference_waiting(client, project_slug):
    # the sample game has two speaker tags no character holds, so two characters wait
    state = client.get(f"/api/projects/{project_slug}/reference/state").json()
    waiting = client.get(f"/api/projects/{project_slug}").json()["reference_waiting"]
    assert waiting == state["tabs"]
    assert sum(waiting.values()) == 2


def test_the_project_list_leaves_reference_waiting_out(client, project_slug):
    assert all("reference_waiting" not in p for p in client.get("/api/projects").json())


def test_proposals_carry_their_dates(client, project_slug, ctx_for):
    with ctx_for(project_slug).Session() as db:
        db.add(Proposal(kind="glossary", key="常連", status="rejected", payload={}, decided_at=datetime.now(UTC)))
        db.commit()
    item = client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()["items"][0]
    assert item["created_at"] and item["decided_at"]


def test_an_undecided_proposal_has_a_null_decided_at(client, project_slug, ctx_for):
    with ctx_for(project_slug).Session() as db:
        db.add(Proposal(kind="glossary", key="常連", status="pending", payload={}))
        db.commit()
    item = client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()["items"][0]
    assert item["created_at"] and item["decided_at"] is None


def test_glossary_forms_carry_created_at(client, project_slug):
    entry = client.post(f"/api/projects/{project_slug}/glossary", json={"source_term": "叔母さん", "target_term": "Auntie", "category": "other", "kind": "flexible"})
    assert entry.status_code in (200, 201), entry.text
    r = client.post(f"/api/projects/{project_slug}/glossary/{entry.json()['id']}/forms", json={"text": "Aunt", "when_note": "formal"})
    assert r.status_code in (200, 201), r.text
    forms = client.get(f"/api/projects/{project_slug}/glossary").json()[0]["forms"]
    assert forms[0]["created_at"]


def test_person_proposals_wait_on_characters(client, project_slug, ctx_for):
    with ctx_for(project_slug).Session() as db:
        db.add_all([Proposal(kind="glossary", key="灯莉", status="pending", payload={"category": "person"}),
                    Proposal(kind="glossary", key="師匠", status="flagged", payload={"category": "other"}),
                    Proposal(kind="glossary", key="由岐子", status="rejected", payload={"category": "person"})])
        db.commit()
    tabs = client.get(f"/api/projects/{project_slug}/reference/state").json()["tabs"]
    assert tabs["glossary"] == 1
    assert tabs["characters"] == 1 + 2  # the person proposal, plus the sample game's two unnamed speaker tags
