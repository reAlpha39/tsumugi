"""POST /extract/cxdec (Extract with bundled tools) starts the Yu-ris job on a Yu-ris project, with no host-action gate."""

from types import SimpleNamespace

import pytest

from app.db.models import Job
from app.yuris_extract import run_yuris_extract
from tests.fakes import fake_ybn
from tests.helpers.ypf import build_ypf


@pytest.fixture
def yuris_url(app, client, tmp_path, monkeypatch):
    tools = tmp_path / "tools"
    (tools / "VNTextPatch").mkdir(parents=True)
    (tools / "VNTextPatch/VNTextPatch.exe").write_bytes(b"fake")
    app.state.settings = app.state.settings.model_copy(update={"tool_dir": tools})
    game = tmp_path / "yuris-game"
    (game / "pac").mkdir(parents=True)
    (game / "game.exe").write_bytes(b"MZ")
    build_ypf(game / "pac" / "data.ypf", {"ysbin/ysc.ybn": b"YSCM" + bytes(8), "ysbin/yst00001.ybn": fake_ybn([])})
    r = client.post("/api/projects", json={"title": "Yuris", "game_path": str(game), "game_exe": "game.exe"})
    assert r.status_code == 201
    started = []
    monkeypatch.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: started.append(kw)))
    return f"/api/projects/{r.json()['id']}", game, started, tools


def test_a_lan_device_without_host_actions_starts_yuris_extraction(yuris_url, lan_client, db_for):
    url, _, started, _ = yuris_url
    slug = url.rsplit("/", 1)[1]
    r = lan_client.post(f"{url}/extract/cxdec")
    assert r.status_code == 201
    job_id = r.json()["job_id"]
    with db_for(slug) as db:
        assert db.get_one(Job, job_id).options == {"extract": True, "method": "cxdec"}
    assert started[0]["target"] is run_yuris_extract and started[0]["args"][2] == job_id


def test_get_extract_reports_the_yuris_job_as_cxdec(yuris_url, client):
    url, _, _, _ = yuris_url
    job_id = client.post(f"{url}/extract/cxdec").json()["job_id"]
    assert client.get(f"{url}/extract").json()["job_id"] == job_id
    assert client.get(f"{url}/extract").json()["method"] == "cxdec"


def test_start_refuses_while_a_run_is_active(yuris_url, client):
    url, _, _, _ = yuris_url
    assert client.post(f"{url}/extract/cxdec").status_code == 201
    r = client.post(f"{url}/extract/cxdec")
    assert (r.status_code, r.json()["detail"]) == (409, "a run is already active")


def test_start_needs_a_ypf_archive(yuris_url, client):
    url, game, _, _ = yuris_url
    (game / "pac" / "data.ypf").unlink()
    r = client.post(f"{url}/extract/cxdec")
    assert (r.status_code, r.json()["detail"]) == (409, "no .ypf archive in the game folder")


def test_start_without_vntextpatch_is_424(yuris_url, client):
    url, _, _, tools = yuris_url
    (tools / "VNTextPatch/VNTextPatch.exe").unlink()
    assert client.post(f"{url}/extract/cxdec").status_code == 424
