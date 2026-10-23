import pytest

from app import vndb_import
from app.db.models import Character, Project
from app.vndb import VndbCharacter, VndbError, VnHit

BUSY = "VNDB is busy, try again in a minute"


def _url(slug, tail):
    return f"/api/projects/{slug}/vndb{tail}"


def _rin():
    return VndbCharacter(
        id="c1", name="Rin Tohsaka", original="凛", aliases=("リン",), description="A magus.", gender="female"
    )


def _fetching(monkeypatch, result):
    """Replaces the VNDB fetch; returns the list of ids it was asked for. `result` may be an exception."""
    asked: list[str] = []

    def fetch(vndb_id):
        asked.append(vndb_id)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr("app.vndb.fetch_characters", fetch)
    return asked


def _linked_id(db_for, slug):
    with db_for(slug) as db:
        return db.get(Project, slug).vndb_id


def test_search_returns_hits_and_validates_the_query(client, project_slug, monkeypatch):
    asked: list[str] = []

    def search(query):
        asked.append(query)
        return [VnHit("v17", "Fate/stay night", "フェイト", "2004-01-30"), VnHit("v18", "Other", None, None)]

    monkeypatch.setattr("app.vndb.search_vn", search)

    ok = client.get(_url(project_slug, "/search"), params={"q": "  fate "})
    assert ok.status_code == 200
    assert ok.json() == [
        {"id": "v17", "title": "Fate/stay night", "alttitle": "フェイト", "released": "2004-01-30"},
        {"id": "v18", "title": "Other", "alttitle": None, "released": None},
    ]
    assert asked == ["fate"]  # trimmed

    assert client.get(_url(project_slug, "/search"), params={"q": "x" * 100}).status_code == 200
    for bad in ({"q": ""}, {"q": "   "}, {"q": "x" * 101}, {}):
        assert client.get(_url(project_slug, "/search"), params=bad).status_code == 422, bad
    assert len(asked) == 2  # a rejected query never reaches VNDB


def test_search_failure_is_502(client, project_slug, monkeypatch):
    def search(query):
        raise VndbError(BUSY)

    monkeypatch.setattr("app.vndb.search_vn", search)

    r = client.get(_url(project_slug, "/search"), params={"q": "fate"})

    assert r.status_code == 502 and r.json()["detail"] == BUSY


def test_import_stores_the_id_and_returns_the_counts(client, project_slug, db_for, monkeypatch):
    asked = _fetching(monkeypatch, [_rin()])

    r = client.post(_url(project_slug, "/import"), json={"vndb_id": "v17"})

    assert r.status_code == 200, r.text
    assert r.json() == {
        "vndb_id": "v17", "added": 1, "updated": 0, "linked": 0, "skipped": 0, "ambiguous_keys": 0,
        "lines_resolved": 1,  # the fixture has one リン line
    }
    assert asked == ["v17"]
    assert _linked_id(db_for, project_slug) == "v17"
    with db_for(project_slug) as db:
        rin = db.query(Character).one()
        assert (rin.name_jp, rin.name_en, rin.aliases, rin.vndb_char_id) == ("凛", "Rin Tohsaka", ["リン"], "c1")


def test_import_without_a_body_reuses_the_stored_id(client, project_slug, monkeypatch):
    asked = _fetching(monkeypatch, [_rin()])
    assert client.post(_url(project_slug, "/import"), json={"vndb_id": "v17"}).status_code == 200

    no_body = client.post(_url(project_slug, "/import"))
    empty_body = client.post(_url(project_slug, "/import"), json={})

    assert no_body.status_code == empty_body.status_code == 200
    assert no_body.json() == empty_body.json() == {
        "vndb_id": "v17", "added": 0, "updated": 0, "linked": 0, "skipped": 0, "ambiguous_keys": 0,
        "lines_resolved": 0,
    }
    assert asked == ["v17", "v17", "v17"]


def test_import_with_no_novel_linked_is_409(client, project_slug, db_for, monkeypatch):
    asked = _fetching(monkeypatch, [_rin()])

    for kwargs in ({}, {"json": {}}):
        r = client.post(_url(project_slug, "/import"), **kwargs)
        assert r.status_code == 409 and r.json()["detail"] == "no novel is linked"

    assert asked == []  # nothing is asked of VNDB without an id
    with db_for(project_slug) as db:
        assert db.query(Character).count() == 0


@pytest.mark.parametrize("bad", ["123", "V17", "v", "v1x", "v１７", "v17\n", " v17", ""])
def test_a_malformed_id_is_422(client, project_slug, monkeypatch, bad):
    asked = _fetching(monkeypatch, [_rin()])

    r = client.post(_url(project_slug, "/import"), json={"vndb_id": bad})

    assert r.status_code == 422
    assert asked == []


def test_a_vndb_failure_is_502_and_changes_nothing(client, project_slug, db_for, monkeypatch):
    with db_for(project_slug) as db:
        db.get(Project, project_slug).vndb_id = "v1"
        db.commit()
    _fetching(monkeypatch, VndbError(BUSY))

    r = client.post(_url(project_slug, "/import"), json={"vndb_id": "v2"})

    assert r.status_code == 502 and r.json()["detail"] == BUSY
    assert _linked_id(db_for, project_slug) == "v1"
    with db_for(project_slug) as db:
        assert db.query(Character).count() == 0


def test_a_failure_while_importing_rolls_back_the_id_and_the_characters(client, project_slug, db_for, monkeypatch):
    _fetching(monkeypatch, [_rin()])
    real = vndb_import.import_characters

    def import_then_fail(db, characters):
        real(db, characters)  # the characters are flushed into the open transaction
        raise RuntimeError("boom")

    monkeypatch.setattr("app.api.vndb.import_characters", import_then_fail)

    with pytest.raises(RuntimeError):
        client.post(_url(project_slug, "/import"), json={"vndb_id": "v17"})

    assert _linked_id(db_for, project_slug) is None
    with db_for(project_slug) as db:
        assert db.query(Character).count() == 0


def test_any_session_can_import(lan_client, project_slug, monkeypatch):
    _fetching(monkeypatch, [_rin()])

    r = lan_client.post(_url(project_slug, "/import"), json={"vndb_id": "v17"})

    assert r.status_code == 200 and r.json()["added"] == 1
