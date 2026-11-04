"""POST /extract/cxdec (Extract with bundled tools) starts the Siglus job on a Siglus project, with no host-action gate:
nothing runs the game and the game folder is only read."""

from types import SimpleNamespace

import pytest

from app.db.models import Job
from app.engines import extraction_refusal
from app.siglus_extract import run_siglus_extract
from tests.engines.siglus.helpers import siglus_game


@pytest.fixture
def siglus_url(app, client, tmp_path, monkeypatch):
    game = siglus_game(tmp_path / "siglus-game")
    r = client.post("/api/projects", json={"title": "Siglus", "game_path": str(game), "game_exe": "SiglusEngine.exe"})
    assert r.status_code == 201
    started = []
    monkeypatch.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: started.append(kw)))
    return f"/api/projects/{r.json()['id']}", game, started


def test_a_lan_device_without_host_actions_starts_siglus_extraction(siglus_url, lan_client, db_for):
    url, _, started = siglus_url
    slug = url.rsplit("/", 1)[1]
    r = lan_client.post(f"{url}/extract/cxdec")
    assert r.status_code == 201
    job_id = r.json()["job_id"]
    with db_for(slug) as db:
        assert db.get_one(Job, job_id).options == {"extract": True, "method": "cxdec"}
    assert started[0]["target"] is run_siglus_extract and started[0]["args"][2] == job_id


def test_get_extract_reports_the_siglus_job_as_cxdec(siglus_url, client):
    url, _, _ = siglus_url
    job_id = client.post(f"{url}/extract/cxdec").json()["job_id"]
    assert client.get(f"{url}/extract").json()["job_id"] == job_id
    assert client.get(f"{url}/extract").json()["method"] == "cxdec"


def test_start_refuses_while_a_run_is_active(siglus_url, client):
    url, _, _ = siglus_url
    assert client.post(f"{url}/extract/cxdec").status_code == 201
    r = client.post(f"{url}/extract/cxdec")
    assert (r.status_code, r.json()["detail"]) == (409, "a run is already active")


def test_start_needs_the_exe_and_the_scene_pck(siglus_url, client):
    url, game, _ = siglus_url
    (game / "Scene.pck").unlink()
    r = client.post(f"{url}/extract/cxdec")
    assert (r.status_code, r.json()["detail"]) == (
        409, "no SiglusEngine.exe and Scene.pck in the game folder")


def test_start_without_siglus_ssu_is_424(siglus_url, client, monkeypatch):
    from app.engines.siglus import tool

    url, _, _ = siglus_url
    monkeypatch.setattr(tool, "PREFIX", list(tool.DEFAULT_PREFIX))
    monkeypatch.setattr(tool.importlib.util, "find_spec", lambda name: None)
    assert client.post(f"{url}/extract/cxdec").status_code == 424


@pytest.mark.parametrize("route", ["dump/start", "extract"])
def test_a_siglus_project_refuses_the_dump_and_the_agent(siglus_url, client, route):
    url, game, _ = siglus_url
    before = sorted(p.name for p in game.iterdir())
    r = client.post(f"{url}/{route}")
    assert (r.status_code, r.json()) == (409, {"detail": extraction_refusal("siglus")})
    assert sorted(p.name for p in game.iterdir()) == before  # no DLL, no trigger
