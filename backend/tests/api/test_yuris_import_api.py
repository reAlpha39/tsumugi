"""An import with an unreadable Yu-ris script must not orphan the lines the project already has from it."""

from pathlib import Path

import pytest

from app.db.models import Line
from tests.helpers.ybn import build_ysc, story
from tests.helpers.ypf import build_ypf, extract_game

A, B, C = "ysbin/yst00001.ybn", "ysbin/yst00002.ybn", "ysbin/yst00003.ybn"
BROKEN = b"not a scenario"


def said(message: str) -> bytes:
    return story([{"message": message}])


@pytest.fixture
def project(client, db_for, tmp_path):
    """Two scripts, extracted and imported, with one translated line in each."""
    game = tmp_path / "game"
    (game / "pac").mkdir(parents=True)
    (game / "game.exe").write_bytes(b"MZ")
    build_ypf(game / "pac" / "data.ypf", {"ysbin/ysc.ybn": build_ysc(), A: said("あ"), B: said("い")})
    folder = extract_game(game, tmp_path / "extracted")
    body = {"title": "Yu", "game_path": str(game), "extracted_dir": str(folder)}
    slug = client.post("/api/projects", json=body).json()["id"]
    assert client.post(f"/api/projects/{slug}/import", json={}).status_code == 200
    with db_for(slug) as db:
        for line in db.query(Line):
            line.translation, line.status = "English", "accepted"
        db.commit()
    return slug, folder


def lines(db_for, slug) -> list[tuple]:
    with db_for(slug) as db:
        return [(x.id, x.status, x.ordinal, x.translation) for x in db.query(Line).order_by(Line.id)]


def tree(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_an_unreadable_script_with_lines_stops_the_import(project, client, db_for, ctx_for):
    slug, folder = project
    (folder / B).write_bytes(BROKEN)
    before, source = lines(db_for, slug), tree(ctx_for(slug).dir / "source")

    r = client.post(f"/api/projects/{slug}/import", json={})

    assert r.status_code == 422, r.json()
    assert r.json()["file"] == B
    assert r.json()["reason"] == (
        "not a YSTB script. The project has lines from this script, so nothing was imported.")
    assert lines(db_for, slug) == before and len(before) == 2
    assert tree(ctx_for(slug).dir / "source") == source


def test_an_unreadable_script_with_no_lines_is_only_listed(project, client, db_for):
    slug, folder = project
    (folder / C).write_bytes(BROKEN)
    before = lines(db_for, slug)

    r = client.post(f"/api/projects/{slug}/import", json={})

    assert r.status_code == 200, r.json()
    assert r.json()["unreadable"] == [C] and r.json()["orphaned"] == 0
    assert lines(db_for, slug) == before
