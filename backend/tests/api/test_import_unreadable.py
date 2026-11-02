"""The import route's answer names the scripts the adapter could not read, for every engine."""

from pathlib import Path

import app.api.projects as projects_api
from app.core.config import load_settings
from app.db.models import Project
from app.api.projects import NEEDS_EXTRACTION_MESSAGE
from app.engines.base import ImportResult
from app.engines.bgi.adapter import BGI_MAGIC, BgiAdapter
from app.projects import open_project


def bgi_game(tmp_path: Path) -> Path:
    game = tmp_path / "bgi"
    game.mkdir()
    (game / "game.exe").write_bytes(b"MZ")
    (game / "data01000.arc").write_bytes(BGI_MAGIC + b"\x00" * 8)
    return game


def test_a_kirikiri_import_reports_no_unreadable_scripts(client, project_slug):
    # the key is present for every engine, so the UI never has to guess
    assert client.post(f"/api/projects/{project_slug}/import", json={}).json()["unreadable"] == []


def test_a_bgi_import_names_the_scripts_it_could_not_read(client, tmp_path, monkeypatch):
    game = bgi_game(tmp_path)
    slug = client.post("/api/projects", json={"title": "Bgi", "game_path": str(game)}).json()["id"]

    def stage(ctx_dir, **kwargs):
        (ctx_dir / "source.new").mkdir(parents=True, exist_ok=True)
        return ImportResult([], False, unreadable=["broken", "data02000.arc"])

    monkeypatch.setattr(BgiAdapter, "import_scripts", lambda self, *a: stage(a[2]))
    body = client.post(f"/api/projects/{slug}/import", json={}).json()
    assert body["unreadable"] == ["broken", "data02000.arc"]
    assert body["new"] == 0 and body["needs_unencrypted_dll"] is False


def test_an_import_records_the_engine_it_detected(client, tmp_path, monkeypatch):
    # a project row that says kirikiri but whose folder is BGI imports through the detected adapter; the row must
    # follow, or the build picks the Kirikiri adapter and fails on a script it cannot read.
    game = bgi_game(tmp_path)
    slug = client.post("/api/projects", json={"title": "Bgi", "game_path": str(game)}).json()["id"]

    def stage(ctx_dir, **kwargs):
        (ctx_dir / "source.new").mkdir(parents=True, exist_ok=True)
        return ImportResult([], False)

    monkeypatch.setattr(BgiAdapter, "import_scripts", lambda self, *a: stage(a[2]))
    with open_project(load_settings(), slug).Session() as db:
        db.get(Project, slug).engine = "kirikiri"
        db.commit()
    assert client.post(f"/api/projects/{slug}/import", json={}).status_code == 200
    with open_project(load_settings(), slug).Session() as db:
        assert db.get(Project, slug).engine == "bgi"


def test_a_bgi_import_with_nothing_extracted_answers_needs_extraction(client, tmp_path):
    game = bgi_game(tmp_path)
    slug = client.post("/api/projects", json={"title": "Bgi", "game_path": str(game)}).json()["id"]
    r = client.post(f"/api/projects/{slug}/import", json={})
    assert r.status_code == 409
    assert r.json() == {"detail": "needs_extraction", "message": NEEDS_EXTRACTION_MESSAGE}
