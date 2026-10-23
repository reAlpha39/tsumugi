import pytest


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
