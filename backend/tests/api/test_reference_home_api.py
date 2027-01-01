from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.db.models import GlossaryEntry, Job, Proposal
from tests.conftest import BASE


def _url(slug):
    return f"/api/projects/{slug}/reference/home"


def test_an_empty_project_gives_two_empty_lists(client, project_slug):
    assert client.get(_url(project_slug)).json() == {"added": [], "missing": []}


def test_the_start_of_a_run_ends_in_a_time_zone(client, project_slug, ctx_for):
    with ctx_for(project_slug).Session() as db:
        job = Job(stage="prepare", options={"prepare": True}, started_at=datetime.now(UTC))
        db.add(job)
        db.flush()
        db.add_all([GlossaryEntry(source_term="星見台", target_term="Hoshimidai", category="place"),
                    Proposal(kind="glossary", key="星見台", status="accepted", payload={}, job_id=job.id)])
        db.commit()
    [group] = client.get(_url(project_slug)).json()["added"]
    assert datetime.fromisoformat(group["started_at"]).tzinfo


def test_it_is_readable_from_the_lan(lan_client, project_slug):
    assert lan_client.get(_url(project_slug)).status_code == 200


def test_it_needs_a_session(app, project_slug):
    assert TestClient(app, base_url=BASE).get(_url(project_slug)).status_code == 401


def test_an_unknown_project_is_not_found(client):
    response = client.get(_url("nope"))
    assert response.status_code == 404
    assert response.json()["detail"] == "project not found"
