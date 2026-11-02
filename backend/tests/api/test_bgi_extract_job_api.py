"""POST /extract/cxdec (Extract with bundled tools) starts the BGI job on a BGI project, with no host-action gate."""

from types import SimpleNamespace

import pytest

from app.bgi_extract import run_bgi_extract
from app.db.models import Job
from app.engines.bgi.adapter import BGI_MAGIC


@pytest.fixture
def bgi_url(app, client, tmp_path, monkeypatch):
    tools = tmp_path / "tools"
    for name in ("GARbro/GARbro.Console.exe", "VNTextPatch/VNTextPatch.exe"):
        (tools / name).parent.mkdir(parents=True, exist_ok=True)
        (tools / name).write_bytes(b"fake")
    app.state.settings = app.state.settings.model_copy(update={"tool_dir": tools})
    game = tmp_path / "bgi-game"
    game.mkdir()
    (game / "game.exe").write_bytes(b"MZ")
    (game / "data01000.arc").write_bytes(BGI_MAGIC + b"\x00" * 8)
    r = client.post("/api/projects", json={"title": "Bgi", "game_path": str(game), "game_exe": "game.exe"})
    assert r.status_code == 201
    started = []
    monkeypatch.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: started.append(kw)))
    return f"/api/projects/{r.json()['id']}", game, started, tools


def test_a_lan_device_without_host_actions_starts_bgi_extraction(bgi_url, lan_client, db_for):
    url, _, started, _ = bgi_url
    slug = url.rsplit("/", 1)[1]
    r = lan_client.post(f"{url}/extract/cxdec")
    assert r.status_code == 201
    job_id = r.json()["job_id"]
    with db_for(slug) as db:
        assert db.get_one(Job, job_id).options == {"extract": True, "method": "cxdec"}
    assert started[0]["target"] is run_bgi_extract and started[0]["args"][2] == job_id


def test_get_extract_reports_the_bgi_job_as_cxdec(bgi_url, client):
    url, _, _, _ = bgi_url
    job_id = client.post(f"{url}/extract/cxdec").json()["job_id"]
    assert client.get(f"{url}/extract").json()["job_id"] == job_id
    assert client.get(f"{url}/extract").json()["method"] == "cxdec"


def test_start_refuses_while_a_run_is_active(bgi_url, client):
    url, _, _, _ = bgi_url
    assert client.post(f"{url}/extract/cxdec").status_code == 201
    r = client.post(f"{url}/extract/cxdec")
    assert (r.status_code, r.json()["detail"]) == (409, "a run is already active")


def test_start_needs_a_bgi_archive(bgi_url, client):
    url, game, _, _ = bgi_url
    (game / "data01000.arc").unlink()
    r = client.post(f"{url}/extract/cxdec")
    assert (r.status_code, r.json()["detail"]) == (409, "no BGI archive in the game folder")


def test_start_without_a_bundled_tool_is_424(bgi_url, client):
    url, _, _, tools = bgi_url
    (tools / "GARbro/GARbro.Console.exe").unlink()
    assert client.post(f"{url}/extract/cxdec").status_code == 424


def test_kirikiri_extraction_from_a_lan_device_is_still_403(client, lan_client, project_slug, db_for):
    r = lan_client.post(f"/api/projects/{project_slug}/extract/cxdec")
    assert r.status_code == 403
    with db_for(project_slug) as db:
        assert db.query(Job).count() == 0
