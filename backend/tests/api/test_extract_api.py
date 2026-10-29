import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import update

from app.db.models import Job
from app.extracting import run_extract
from tests.fixtures import SAMPLE_KS, ks_bytes


@pytest.fixture(autouse=True)
def threads(monkeypatch):
    """The run is never started on its own and never starts a real agy; tests run run_extract by hand."""

    def refuse(*args, **kwargs):
        raise AssertionError("a real program was started")

    started = []
    monkeypatch.setattr("app.extracting.threading.Thread", lambda **kw: SimpleNamespace(start=lambda: started.append(kw)))
    monkeypatch.setattr("app.extracting.subprocess.Popen", refuse)
    return started


def _fake_agy(tmp_path) -> Path:
    """An agy that resolve_agy finds: on POSIX, which() needs the exec bit."""
    path = tmp_path / "agy.exe"
    path.write_bytes(b"MZ")
    path.chmod(0o755)
    return path


def _set_agy(app, path) -> None:
    app.state.settings = app.state.settings.model_copy(update={"agy_path": str(path)})


def test_extract_route(app, client, lan_client, project_slug, tmp_path, threads):
    url = f"/api/projects/{project_slug}/extract"
    r = client.post(url)
    assert (r.status_code, r.json()) == (422, {"detail": "set the agy path in Settings"})
    _set_agy(app, tmp_path / "missing.exe")
    assert client.post(url).status_code == 422
    _set_agy(app, _fake_agy(tmp_path))
    assert lan_client.post(url).status_code == 403
    r = client.post(url)
    assert r.status_code == 201 and r.json() == {"job_id": threads[0]["args"][2]}
    assert client.post(url).status_code == 409  # the first one is still queued
    assert len(threads) == 1


def test_active_extract_job_route(app, client, lan_client, project_slug, tmp_path, threads, db_for):
    url = f"/api/projects/{project_slug}/extract"
    assert client.get(url).json() == {"job_id": None, "method": None}
    with db_for(project_slug) as db:  # a pipeline run is not an extract job
        db.add(Job(stage="draft", status="running", runner={}, scope={}, options={"pipeline": True}, log=[]))
        db.commit()
        assert client.get(url).json() == {"job_id": None, "method": None}
        db.query(Job).update({"status": "done"})
        db.commit()
    _set_agy(app, _fake_agy(tmp_path))
    job_id = client.post(url).json()["job_id"]
    assert client.get(url).json() == {"job_id": job_id, "method": "agent"}
    assert lan_client.get(url).json() == {"job_id": job_id, "method": "agent"}  # only the start is host-only
    assert client.post(f"/api/projects/{project_slug}/jobs/{job_id}/stop").status_code == 200
    # Stopped but not yet finished: the panel keeps following it, as the start and dump routes still refuse on it.
    assert client.get(url).json() == {"job_id": job_id, "method": "agent"}
    with db_for(project_slug) as db:  # the worker's last write
        db.execute(update(Job).values(finished_at=datetime.now(UTC)))
        db.commit()
    assert client.get(url).json() == {"job_id": None, "method": None}


def test_dump_and_agent_keep_apart(app, client, project_slug, sample_game, tmp_path, threads, fake_tools, monkeypatch):
    monkeypatch.setattr("app.patching.subprocess.Popen", lambda args, cwd: None)
    base = f"/api/projects/{project_slug}"
    _set_agy(app, _fake_agy(tmp_path))
    assert client.post(f"{base}/dump/start").status_code == 200
    r = client.post(f"{base}/extract")
    assert (r.status_code, r.json()) == (409, {"detail": "finish the dump before letting an agent extract"})
    (sample_game / "unencrypted/scenario").mkdir(parents=True)
    (sample_game / "unencrypted/scenario/first.ks").write_bytes(ks_bytes(SAMPLE_KS, "cp932"))
    assert client.post(f"{base}/dump/finish").status_code == 200
    assert client.post(f"{base}/extract").status_code == 201
    r = client.post(f"{base}/dump/start")
    assert (r.status_code, r.json()) == (409, {"detail": "an extract is running; stop it or let it finish first"})


def test_stopped_extract_job_ends_without_starting_agy(app, client, project_slug, tmp_path, threads):
    _set_agy(app, _fake_agy(tmp_path))
    url = f"/api/projects/{project_slug}"
    job_id = client.post(f"{url}/extract").json()["job_id"]
    assert client.post(f"{url}/jobs/{job_id}/stop").json()["status"] == "cancelled"
    run_extract(*threads[0]["args"])  # Popen refuses: a Stop before the run starts means agy never starts
    data = [line for line in client.get(f"{url}/jobs/{job_id}/stream").iter_lines() if line.startswith("data:")]
    job = json.loads(data[-1].removeprefix("data: "))
    assert (job["stage"], job["status"]) == ("extract", "cancelled") and job["finished_at"] is not None
    assert client.get(f"{url}/jobs/latest").status_code == 404  # not a pipeline run
