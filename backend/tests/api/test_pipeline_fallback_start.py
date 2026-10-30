import threading

from app.db.models import Job
from tests.fakes import FakeRunner

API = {"name": "fake", "type": "api", "base_url": "http://x/v1", "model": "m"}


def _project_with_missing_fallback(client, slug):
    assert client.put("/api/settings/runners", json=[API]).status_code == 200
    assert client.patch(
        f"/api/projects/{slug}", json={"stage_runners": {"draft": "fake", "fallback": "gone"}}
    ).status_code == 200


def test_a_missing_fallback_runner_refuses_the_run(client, project_slug):
    _project_with_missing_fallback(client, project_slug)

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert (r.status_code, r.json()["detail"]) == (409, "no fallback runner")
    assert client.get(f"/api/projects/{project_slug}/jobs/latest").status_code == 404  # before any job


def test_jobs_route_ignores_the_fallback(client, project_slug, monkeypatch):
    _project_with_missing_fallback(client, project_slug)
    monkeypatch.setattr("app.api.jobs.run_job", lambda *a, **k: None)

    r = client.post(f"/api/projects/{project_slug}/jobs", json={"stage": "draft", "scope": {}, "options": {}})

    assert r.status_code == 201


def test_the_fallback_runner_reaches_the_pipeline_thread(client, project_slug, db_for, monkeypatch):
    draft, autofix, fallback = FakeRunner(), FakeRunner(), FakeRunner()
    runners = {"draft": draft, "autofix": autofix, "fallback": fallback}
    monkeypatch.setattr("app.api.jobs.runner_for", lambda settings, project, stage: runners[stage])
    started, calls = threading.Event(), []

    def fake_run_pipeline(*args, **kwargs):
        calls.append(kwargs)
        started.set()

    monkeypatch.setattr("app.api.jobs.run_pipeline", fake_run_pipeline)
    assert client.patch(
        f"/api/projects/{project_slug}", json={"stage_runners": {"draft": "fake", "fallback": "fb"}}
    ).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert r.status_code == 201 and started.wait(5)
    assert calls[0]["fallback_runner"] is fallback
    with db_for(project_slug) as db:
        assert db.get(Job, r.json()["id"]).options["fallback"] is True
