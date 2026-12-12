from app.core.secrets import set_key

OR = "https://openrouter.ai/api/v1"
KEYED = {"name": "keyed", "type": "api", "base_url": OR, "model": "m"}
KEYLESS = {"name": "keyless", "type": "api", "base_url": OR, "model": "m"}
LOCAL = {"name": "local", "type": "api", "base_url": "http://127.0.0.1:1234/v1", "model": "m"}


def _setup(client, slug, runners, stage_runners):
    assert client.put("/api/settings/runners", json=runners).status_code == 200
    set_key("keyed", OR, "sk-test")
    assert client.patch(f"/api/projects/{slug}", json={"stage_runners": stage_runners}).status_code == 200


def test_an_openrouter_runner_with_no_key_refuses_the_run(client, project_slug):
    _setup(client, project_slug, [KEYED, KEYLESS], {"draft": "keyed", "escalate": "keyless"})

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert (r.status_code, r.json()["detail"]) == (409, 'Escalate runner "keyless" has no API key.')
    assert client.get(f"/api/projects/{project_slug}/jobs/latest").status_code == 404  # before any job


def test_autofix_inheriting_a_keyless_draft_runner_names_draft(client, project_slug):
    _setup(client, project_slug, [KEYLESS], {"draft": "keyless"})

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert (r.status_code, r.json()["detail"]) == (409, 'Draft runner "keyless" has no API key.')


def test_a_keyless_local_endpoint_still_runs(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.jobs.run_pipeline", lambda *a, **k: None)
    _setup(client, project_slug, [LOCAL], {"draft": "local"})

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert r.status_code == 201
