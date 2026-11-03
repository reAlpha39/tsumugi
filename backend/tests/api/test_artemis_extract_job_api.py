"""POST /extract/cxdec (Extract with bundled tools) starts the Artemis job on an Artemis project, with no host-action
gate: it reads the game's archives in place and writes only the project folder."""

from types import SimpleNamespace

import pytest

from app.artemis_extract import run_artemis_extract
from app.db.models import Job


@pytest.fixture
def artemis_url(app, client, tmp_path, monkeypatch):
    tools = tmp_path / "tools"
    for name in ("GARbro/GARbro.Console.exe", "VNTextPatch/VNTextPatch.exe"):
        (tools / name).parent.mkdir(parents=True, exist_ok=True)
        (tools / name).write_bytes(b"fake")
    app.state.settings = app.state.settings.model_copy(update={"tool_dir": tools})
    game = tmp_path / "artemis-game"
    game.mkdir()
    (game / "game.exe").write_bytes(b"MZ")
    (game / "game.pfs").write_bytes(b"pf8" + b"\x00" * 8)
    r = client.post("/api/projects", json={"title": "Artemis", "game_path": str(game), "game_exe": "game.exe"})
    assert r.status_code == 201
    started = []
    monkeypatch.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: started.append(kw)))
    return f"/api/projects/{r.json()['id']}", game, started, tools


def test_a_lan_device_without_host_actions_starts_artemis_extraction(artemis_url, lan_client, db_for):
    url, _, started, _ = artemis_url
    slug = url.rsplit("/", 1)[1]
    r = lan_client.post(f"{url}/extract/cxdec")
    assert r.status_code == 201
    job_id = r.json()["job_id"]
    with db_for(slug) as db:
        assert db.get_one(Job, job_id).options == {"extract": True, "method": "cxdec"}
    assert started[0]["target"] is run_artemis_extract and started[0]["args"][2] == job_id


def test_get_extract_reports_the_artemis_job_as_cxdec(artemis_url, client):
    url, _, _, _ = artemis_url
    job_id = client.post(f"{url}/extract/cxdec").json()["job_id"]
    assert client.get(f"{url}/extract").json()["job_id"] == job_id
    assert client.get(f"{url}/extract").json()["method"] == "cxdec"
