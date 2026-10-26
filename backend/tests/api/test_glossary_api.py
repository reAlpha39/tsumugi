import pytest

from app.db.models import Line


def _url(slug, tail=""):
    return f"/api/projects/{slug}/glossary{tail}"


def test_glossary_crud(client, project_slug):
    created = client.post(_url(project_slug), json={"source_term": " 聖杯 ", "target_term": " Holy Grail "})
    assert created.status_code == 201
    entry = created.json()
    assert entry == {"id": entry["id"], "source_term": "聖杯", "target_term": "Holy Grail", "category": "other", "notes": ""}

    patched = client.patch(_url(project_slug, f"/{entry['id']}"), json={"category": "item", "notes": " the cup "})
    assert patched.status_code == 200
    assert patched.json() == {**entry, "category": "item", "notes": "the cup"}

    client.post(_url(project_slug), json={"source_term": "冬木", "target_term": "Fuyuki", "category": "location"})
    listed = client.get(_url(project_slug)).json()
    assert [e["source_term"] for e in listed] == ["聖杯", "冬木"]

    assert client.delete(_url(project_slug, f"/{entry['id']}")).status_code == 204
    assert [e["source_term"] for e in client.get(_url(project_slug)).json()] == ["冬木"]


def test_duplicate_source_term_is_409(client, project_slug):
    client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Grail"})
    other = client.post(_url(project_slug), json={"source_term": "令呪", "target_term": "Command Spell"}).json()

    dup = client.post(_url(project_slug), json={"source_term": " 聖杯 ", "target_term": "Cup"})
    assert dup.status_code == 409 and "聖杯" in dup.json()["detail"]

    clash = client.patch(_url(project_slug, f"/{other['id']}"), json={"source_term": "聖杯", "target_term": "changed"})
    assert clash.status_code == 409
    assert client.get(_url(project_slug)).json()[1] == other  # nothing changed, not even the target


def test_an_entry_may_be_saved_with_its_own_source_term(client, project_slug):
    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Grail"}).json()

    r = client.patch(_url(project_slug, f"/{entry['id']}"), json={"source_term": "聖杯", "target_term": "Cup"})

    assert r.status_code == 200 and r.json()["target_term"] == "Cup"


@pytest.mark.parametrize("category", ["place", "", "Location", None])
def test_bad_category_is_422(client, project_slug, category):
    body = {"source_term": "聖杯", "target_term": "Grail", "category": category}
    assert client.post(_url(project_slug), json=body).status_code == 422
    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Grail"}).json()
    assert client.patch(_url(project_slug, f"/{entry['id']}"), json={"category": category}).status_code == 422
    assert client.get(_url(project_slug)).json() == [entry]


@pytest.mark.parametrize(
    "body",
    [
        {"source_term": "", "target_term": "Grail"},
        {"source_term": "  ", "target_term": "Grail"},
        {"source_term": "聖杯", "target_term": ""},
        {"source_term": "聖杯", "target_term": " 　"},
        {"source_term": "聖杯"},
        {"target_term": "Grail"},
    ],
)
def test_an_empty_or_missing_term_is_422(client, project_slug, body):
    assert client.post(_url(project_slug), json=body).status_code == 422


def test_patch_refuses_an_empty_or_null_term(client, project_slug):
    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Grail"}).json()
    for field in ("source_term", "target_term"):
        for bad in ("", " ", None):
            assert client.patch(_url(project_slug, f"/{entry['id']}"), json={field: bad}).status_code == 422
    assert client.get(_url(project_slug)).json() == [entry]


def test_unknown_id_is_404(client, project_slug):
    assert client.patch(_url(project_slug, "/999"), json={"notes": "x"}).status_code == 404
    assert client.delete(_url(project_slug, "/999")).status_code == 404
    assert client.get("/api/projects/nope/glossary").status_code == 404


def test_create_sends_back_accepted_lines_lacking_the_term(client, project_slug, db_for):
    with db_for(project_slug) as db:
        grail_line = db.query(Line).filter(Line.source_raw.contains("聖杯")).first()
        other_line = db.query(Line).filter(Line.source_raw.contains("シロウ")).first()
        grail_line.translation = "The war begins tonight."
        grail_line.status = "accepted"
        grail_line.qc_status = "clean"
        other_line.translation = "Wait."
        other_line.status = "accepted"
        other_line.qc_status = "clean"
        db.commit()
        grail_id, other_id = grail_line.id, other_line.id

    res = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Holy Grail"})
    assert res.status_code == 201

    with db_for(project_slug) as db:
        g = db.get(Line, grail_id)
        o = db.get(Line, other_id)
        assert g.status == "drafted"
        assert g.qc_status == "warning"
        assert any(i["rule"] == "GLOSSARY_CONSISTENCY" for i in g.qc_issues)
        assert o.status == "accepted"
        assert o.qc_status == "clean"

    proj = client.get(f"/api/projects/{project_slug}").json()
    rec = proj["last_qc_recheck"]
    assert rec is not None
    assert rec["cause"] == "glossary entry"
    assert rec["sent_back"] == 1
    assert rec["by_reason"] == {"Glossary": 1}


def test_edit_rechecks_the_old_and_the_new_term(client, project_slug, db_for):
    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Holy Grail"}).json()
    with db_for(project_slug) as db:
        line1 = db.query(Line).filter(Line.source_raw.contains("聖杯")).first()
        line2 = db.query(Line).filter(Line.source_raw.contains("シロウ")).first()
        line1.translation = "The war begins."
        line1.status = "drafted"
        line1.qc_status = "warning"
        line2.translation = '[voice storage="s01"]Wait Shirou.'
        line2.status = "accepted"
        line2.qc_status = "clean"
        db.commit()
        id1, id2 = line1.id, line2.id

    # Target change that makes line1 clean: it stays drafted with qc_status == "clean"
    res = client.patch(_url(project_slug, f"/{entry['id']}"), json={"target_term": "war"})
    assert res.status_code == 200
    with db_for(project_slug) as db:
        l1 = db.get(Line, id1)
        assert l1.status == "drafted"
        assert l1.qc_status == "clean"

    # Rename source_term from 聖杯 to シロウ with target Shirou:
    # line1 (聖杯) is rechecked and stays clean; line2 (シロウ) lacks Shirou-sama and is sent back
    res2 = client.patch(_url(project_slug, f"/{entry['id']}"), json={"source_term": "シロウ", "target_term": "Shirou-sama"})
    assert res2.status_code == 200
    with db_for(project_slug) as db:
        l1 = db.get(Line, id1)
        l2 = db.get(Line, id2)
        assert l1.status == "drafted" and l1.qc_status == "clean"
        assert l2.status == "drafted" and l2.qc_status == "warning"
        assert any(i["rule"] == "GLOSSARY_CONSISTENCY" for i in l2.qc_issues)


def test_delete_clears_the_issue(client, project_slug, db_for):
    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Holy Grail"}).json()
    with db_for(project_slug) as db:
        line = db.query(Line).filter(Line.source_raw.contains("聖杯")).first()
        line.translation = "The war begins."
        line.status = "drafted"
        line.qc_status = "warning"
        db.commit()
        lid = line.id

    assert client.delete(_url(project_slug, f"/{entry['id']}")).status_code == 204
    with db_for(project_slug) as db:
        l = db.get(Line, lid)
        assert l.qc_status == "clean"
        assert l.qc_issues == []


def test_duplicate_409_writes_no_record(client, project_slug):
    client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Holy Grail"})
    dup = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Cup"})
    assert dup.status_code == 409
    proj = client.get(f"/api/projects/{project_slug}").json()
    # If a record was written from the first valid creation, its cause is "glossary entry".
    # But trying to post a duplicate does not update/create a record for the duplicate.
    # To be even stricter, let's test that duplicate on a fresh project or with known record writes nothing:
    # Here, the first creation did not demote any line (no accepted lines had 聖杯 without Holy Grail).
    # So last_qc_recheck is None!
    assert proj.get("last_qc_recheck") is None

