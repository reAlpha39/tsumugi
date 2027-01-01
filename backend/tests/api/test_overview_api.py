import pytest
from fastapi.testclient import TestClient

from app.db.models import Project
from app.engines import BY_ENGINE
from app.engines.kirikiri.adapter import KirikiriAdapter
from tests.fakes import FakeRunner


def _url(slug):
    return f"/api/projects/{slug}/overview"


def _run_pipeline(client, slug, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    jid = client.post(f"/api/projects/{slug}/pipeline", json={"scope": {}, "options": {}}).json()["id"]
    list(client.get(f"/api/projects/{slug}/jobs/{jid}/stream").iter_lines())
    return jid


def test_overview_has_the_documented_shape(client, project_slug, monkeypatch):
    jid = _run_pipeline(client, project_slug, monkeypatch)
    body = client.get(_url(project_slug)).json()
    assert set(body) == {"progress", "usage", "waiting", "last_run", "files", "routes"}
    p = body["progress"]
    assert set(p) == {"total", "done", "accepted", "approved", "edited", "triage", "drafted", "untranslated"}
    assert p["total"] == 7 and p["accepted"] == 6 and p["triage"] == 1
    assert p["done"] == p["accepted"] + p["approved"] + p["edited"]
    assert set(body["usage"]) == {"totals", "rows"}
    assert set(body["usage"]["totals"]) == {"runs", "run_seconds", "tokens_in", "tokens_out", "cost", "cost_complete"}
    [row] = body["usage"]["rows"][:1]
    assert set(row) == {"id", "label", "detail", "kind", "stages", "calls", "tokens_in", "tokens_out", "cost", "cost_label"}
    assert row["id"] == "runner:fake:api" and row["stages"][0] == "draft" and row["cost_label"] == "not_reported"
    assert body["usage"]["totals"]["runs"] == 1
    assert [w["kind"] for w in body["waiting"]][:1] == ["triage"]
    last = body["last_run"]
    assert last["id"] == jid and last["status"] == "done" and last["lines"] == 7
    assert isinstance(last["created_at"], str) and isinstance(last["finished_at"], str)
    [file] = body["files"]
    assert set(file) == {"id", "path", "lines", "done", "drafted", "triage"} and file["lines"] == 7


def test_overview_of_a_project_with_no_jobs(client, project_slug):
    body = client.get(_url(project_slug)).json()
    assert body["usage"]["rows"] == []
    t = body["usage"]["totals"]
    assert (t["runs"], t["run_seconds"], t["tokens_in"], t["tokens_out"], t["cost"]) == (0, 0, 0, 0, None)
    assert body["last_run"] is None and body["progress"]["untranslated"] == 7


def test_overview_has_the_projects_routes_as_saved(client, project_slug, db_for):
    assert client.get(_url(project_slug)).json()["routes"] == []
    routes = [{"name": "Common", "before": [], "scripts": [1]}, {"name": "Aoi", "before": ["Common"], "scripts": []}]
    with db_for(project_slug) as db:
        db.get(Project, project_slug).routes = routes
        db.commit()
    assert client.get(_url(project_slug)).json()["routes"] == routes


def test_overview_is_readable_from_the_lan_and_needs_a_session(app, lan_client, project_slug):
    assert lan_client.get(_url(project_slug)).status_code == 200
    anonymous = TestClient(app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})
    assert anonymous.get(_url(project_slug)).status_code == 401


def test_overview_of_an_unknown_project_is_404(client):
    assert client.get(_url("nope")).status_code == 404


def test_overview_usage_is_unchanged_by_clearing_the_assistant(client, project_slug, db_for):
    from app.db.models import AssistantMessage

    with db_for(project_slug) as db:
        db.add(AssistantMessage(role="assistant", text="x", tokens_in=20, tokens_out=2, cost=0.25, model="m"))
        db.commit()
    before = client.get(_url(project_slug)).json()["usage"]
    assert [r["id"] for r in before["rows"]] == ["assistant"]
    assert client.delete(f"/api/projects/{project_slug}/assistant").status_code in (200, 204)
    after = client.get(_url(project_slug)).json()["usage"]
    assert after == before
    assert after["totals"]["cost"] == pytest.approx(0.25)


def _patch_reason(client, slug, db_for):
    with db_for(slug) as db:
        db.get(Project, slug).patch_built_at = None
        db.commit()
    return [w for w in client.get(_url(slug)).json()["waiting"] if w["kind"] == "patch"]


def test_a_kirikiri_project_still_reads_build_patch_xp3(client, project_slug, db_for, ctx_for, monkeypatch):
    _run_pipeline(client, project_slug, monkeypatch)
    build = ctx_for(project_slug).dir / "build"
    build.mkdir()
    (build / "patch.xp3").write_bytes(b"x")
    assert _patch_reason(client, project_slug, db_for) == []  # built, and no revision is newer


def test_the_patch_item_reads_the_engines_own_artefact_name(client, project_slug, db_for, ctx_for, monkeypatch):
    """A built patch.ypf counts as built; the Kirikiri name it never wrote does not."""
    class StubAdapter(KirikiriAdapter):  # stands in for the Yu-ris adapter until Task 5 lands
        @classmethod
        def engine_name(cls) -> str:
            return "yuris"

        def patch_filename(self) -> str:
            return "patch.ypf"

    monkeypatch.setitem(BY_ENGINE, "yuris", StubAdapter)
    _run_pipeline(client, project_slug, monkeypatch)  # a translated line is what makes a patch wait at all
    with db_for(project_slug) as db:
        db.get(Project, project_slug).engine = "yuris"
        db.commit()
    build = ctx_for(project_slug).dir / "build"
    assert _patch_reason(client, project_slug, db_for)[0]["reason"] == "not_built"  # nothing written yet
    build.mkdir()
    (build / "patch.xp3").write_bytes(b"x")
    assert _patch_reason(client, project_slug, db_for)[0]["reason"] == "not_built"  # not this engine's artefact
    (build / "patch.ypf").write_bytes(b"x")
    assert _patch_reason(client, project_slug, db_for) == []  # built, and no revision is newer
