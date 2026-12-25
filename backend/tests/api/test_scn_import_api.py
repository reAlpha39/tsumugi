"""An import with an unreadable `.scn` must not orphan the lines the project already has from it."""

from pathlib import Path

import pytest

from app.db.models import Line, ScriptFile
from tests.fakes import fake_scn
from tests.helpers.xp3 import write_xp3

A, B = "a.ks.scn", "scenario/b.ks.scn"
REFUSED = "The project has lines from this script, so nothing was imported."


def scn(message: str) -> bytes:
    return fake_scn([{"message": message}])


CUT = scn("壊れた")[:40]


@pytest.fixture
def project(client, db_for, tmp_path):
    """data.xp3 holds a.ks.scn and scenario/b.ks.scn, imported, with one translated line in each."""
    game = tmp_path / "scn"
    game.mkdir()
    (game / "game.exe").write_bytes(b"MZ")
    write_xp3(game / "data.xp3", {A: scn("あ"), B: scn("い")})
    slug = client.post("/api/projects", json={"title": "Scn", "game_path": str(game)}).json()["id"]
    assert client.post(f"/api/projects/{slug}/import", json={}).status_code == 200
    with db_for(slug) as db:
        for line in db.query(Line):
            line.translation, line.status = "English", "accepted"
        db.commit()
    return slug, game


def lines(db_for, slug) -> list[tuple]:
    with db_for(slug) as db:
        return [(x.id, x.status, x.ordinal, x.translation) for x in db.query(Line).order_by(Line.id)]


def tree(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def assert_refused(client, db_for, ctx_for, slug, rel):
    """The import answers 422 naming `rel`, and the database and source/ stay exactly as they were."""
    folder = ctx_for(slug).dir
    before, source = lines(db_for, slug), tree(folder / "source")
    assert len(before) == 2 and source

    r = client.post(f"/api/projects/{slug}/import", json={})

    assert r.status_code == 422, r.json()
    assert r.json()["file"] == rel and r.json()["line"] is None
    assert REFUSED in r.json()["reason"]
    assert lines(db_for, slug) == before
    assert tree(folder / "source") == source
    assert not (folder / "source.new").exists()


def test_a_broken_script_with_lines_stops_the_import_and_changes_nothing(project, client, db_for, ctx_for):
    slug, game = project
    write_xp3(game / "data.xp3", {A: scn("別の文"), B: CUT})
    assert_refused(client, db_for, ctx_for, slug, B)


def test_it_is_found_again_when_the_script_moved_to_another_folder(project, client, db_for, ctx_for):
    slug, game = project
    write_xp3(game / "data.xp3", {A: scn("あ"), "other/B.ks.scn": CUT})
    assert_refused(client, db_for, ctx_for, slug, "other/B.ks.scn")


def test_a_broken_script_that_is_new_is_only_listed(project, client, db_for):
    slug, game = project
    before = lines(db_for, slug)
    write_xp3(game / "data.xp3", {A: scn("あ"), B: scn("い"), "c.ks.scn": CUT})

    r = client.post(f"/api/projects/{slug}/import", json={})

    assert r.status_code == 200, r.json()
    assert r.json()["unreadable"] == ["c.ks.scn"] and r.json()["orphaned"] == 0
    assert lines(db_for, slug) == before


def test_a_broken_script_with_only_orphaned_lines_is_only_listed(project, client, db_for):
    slug, game = project
    with db_for(slug) as db:
        script = db.query(ScriptFile).filter_by(relative_path=B).one()
        db.query(Line).filter_by(file_id=script.id).one().status = "orphaned"
        db.commit()
    before = lines(db_for, slug)
    write_xp3(game / "data.xp3", {A: scn("あ"), B: CUT})

    r = client.post(f"/api/projects/{slug}/import", json={})

    assert r.status_code == 200, r.json()
    assert r.json()["unreadable"] == [B] and r.json()["orphaned"] == 0
    assert lines(db_for, slug) == before
