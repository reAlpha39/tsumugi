import pytest

from app.db.models import Character, GlossaryEntry, Line, Project


def _url(slug, tail=""):
    return f"/api/projects/{slug}/glossary{tail}"


def test_source_exclusions_roundtrip_and_clear(client, project_slug):
    body = {"source_term": "プリン", "target_term": "Purin", "source_exclusions": [" プリント ", "プリンセス", "プリント"]}
    response = client.post(_url(project_slug), json=body)
    assert response.status_code == 201
    entry = response.json()
    assert entry["source_exclusions"] == ["プリント", "プリンセス"]
    assert client.get(_url(project_slug)).json()[0]["source_exclusions"] == entry["source_exclusions"]
    url = _url(project_slug, f"/{entry['id']}")
    assert client.patch(url, json={"notes": "cat"}).json()["source_exclusions"] == entry["source_exclusions"]
    assert client.patch(url, json={"source_term": "猫"}).status_code == 422
    assert client.patch(url, json={"source_term": "猫", "source_exclusions": []}).status_code == 200


@pytest.mark.parametrize("excluded", [None, "プリント", [""], ["プリン"], ["猫"], [3]])
def test_invalid_source_exclusions_do_not_write(client, project_slug, excluded):
    response = client.post(_url(project_slug), json={"source_term": "プリン", "target_term": "Purin", "source_exclusions": excluded})
    assert response.status_code == 422
    assert client.get(_url(project_slug)).json() == []


def test_exclusion_edits_recheck_affected_lines(client, project_slug, db_for):
    entry = client.post(_url(project_slug), json={"source_term": "プリン", "target_term": "Purin"}).json()
    with db_for(project_slug) as db:
        line = db.query(Line).first()
        line.source_raw, line.translation, line.status = "プリント", "A printout.", "drafted"
        db.commit()
        lid = line.id
    url = _url(project_slug, f"/{entry['id']}")
    assert client.patch(url, json={"source_exclusions": ["プリント"]}).status_code == 200
    with db_for(project_slug) as db:
        line = db.get(Line, lid)
        assert line.qc_status == "clean"
        line.status = "accepted"
        db.commit()
    assert client.patch(url, json={"source_exclusions": []}).status_code == 200
    with db_for(project_slug) as db:
        line = db.get(Line, lid)
        assert line.status == "drafted" and line.qc_status == "warning"


def test_glossary_crud(client, project_slug):
    created = client.post(_url(project_slug), json={"source_term": " 聖杯 ", "target_term": " Holy Grail "})
    assert created.status_code == 201
    entry = created.json()
    assert entry == {"id": entry["id"], "source_term": "聖杯", "target_term": "Holy Grail", "category": "other", "notes": "", "kind": "fixed", "forms": [], "note_count": 0, "source_exclusions": [],
                     "character_id": None, "owner_ids": [], "name_kind": None, "name_part": None, "mismatch": False}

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
    with db_for(project_slug) as db:
        grail_line = db.query(Line).filter(Line.source_raw.contains("聖杯")).first()
        shirou_line = db.query(Line).filter(Line.source_raw.contains("シロウ")).first()
        grail_line.translation = "The war begins."
        grail_line.status = "accepted"
        grail_line.qc_status = "clean"
        shirou_line.translation = '[voice storage="s01"]Wait Shirou.'
        shirou_line.status = "accepted"
        shirou_line.qc_status = "clean"
        db.commit()
        grail_id, shirou_id = grail_line.id, shirou_line.id

    # the old term flags the grail line (and sends it back) when the entry is created
    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "the great me"}).json()
    with db_for(project_slug) as db:
        g, s = db.get(Line, grail_id), db.get(Line, shirou_id)
        assert [i["key"] for i in g.qc_issues] == ["聖杯"]
        assert (g.status, s.status, s.qc_status) == ("drafted", "accepted", "clean")

    # the rename drops the old term: its line is checked again and cleared (the old-term half);
    # the new term's line lacks "Shirou-sama" and is sent back (the new-term half)
    res = client.patch(_url(project_slug, f"/{entry['id']}"), json={"source_term": "シロウ", "target_term": "Shirou-sama"})
    assert res.status_code == 200
    with db_for(project_slug) as db:
        g, s = db.get(Line, grail_id), db.get(Line, shirou_id)
        assert (g.status, g.qc_status, g.qc_issues) == ("drafted", "clean", [])
        assert s.status == "drafted"
        assert [i["key"] for i in s.qc_issues] == ["シロウ"]

    # a target change that makes the line clean: it stays drafted with qc_status == "clean"
    res = client.patch(_url(project_slug, f"/{entry['id']}"), json={"target_term": "Shirou"})
    assert res.status_code == 200
    with db_for(project_slug) as db:
        s = db.get(Line, shirou_id)
        assert (s.status, s.qc_status, s.qc_issues) == ("drafted", "clean", [])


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


def test_duplicate_409_writes_no_record(client, project_slug, db_for):
    assert client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Holy Grail"}).status_code == 201
    known_record = {"at": "2026-10-26T00:00:00+00:00", "cause": "Re-check QC", "checked": 3, "sent_back": 1, "by_reason": {}}
    with db_for(project_slug) as db:
        line = db.query(Line).filter(Line.source_raw.contains("聖杯")).first()
        line.translation = "The war begins."  # lacks both targets: a re-check would send it back
        line.status = "accepted"
        line.qc_status = "clean"
        db.query(Project).one().last_qc_recheck = known_record
        db.commit()
        line_id = line.id

    dup = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Cup"})

    assert dup.status_code == 409
    with db_for(project_slug) as db:
        assert db.get(Line, line_id).status == "accepted"
        assert db.query(Project).one().last_qc_recheck == known_record
    assert client.get(f"/api/projects/{project_slug}").json()["last_qc_recheck"] == known_record


def test_deleting_an_entry_with_forms_and_notes_removes_them(client, project_slug, db_for):
    from app.db.models import GlossaryForm, TermNote

    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Holy Grail"}).json()
    with db_for(project_slug) as db:
        line = db.query(Line).first()
        db.add(GlossaryForm(entry_id=entry["id"], text="the Grail", status="listed", origin="owner"))
        db.add(TermNote(entry_id=entry["id"], line_id=line.id, note="reads stiff here"))
        db.commit()

    assert client.delete(_url(project_slug, f"/{entry['id']}")).status_code == 204
    with db_for(project_slug) as db:
        assert db.query(GlossaryForm).filter_by(entry_id=entry["id"]).count() == 0
        assert db.query(TermNote).filter_by(entry_id=entry["id"]).count() == 0


def test_glossary_items_include_kind_forms_and_note_count(client, project_slug, db_for):
    from app.db.models import GlossaryForm, TermNote

    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Holy Grail"}).json()
    with db_for(project_slug) as db:
        line = db.query(Line).first()
        db.add(GlossaryForm(entry_id=entry["id"], text="the Grail", status="listed", origin="owner"))
        db.add(TermNote(entry_id=entry["id"], line_id=line.id, note="boast"))
        db.commit()
    item = client.get(_url(project_slug)).json()[0]
    assert item["kind"] == "fixed" and item["note_count"] == 1
    assert item["forms"][0]["text"] == "the Grail"
    assert set(item["forms"][0]) == {"id", "text", "when_note", "status", "origin", "line_id", "reason", "draft_note", "created_at"}


def test_kind_is_validated_and_rechecking_sends_line_back(client, project_slug, db_for):
    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "the great me"}).json()
    with db_for(project_slug) as db:
        line = db.query(Line).filter(Line.source_raw.contains("聖杯")).first()
        line.translation, line.status, line.qc_status = "the great me", "accepted", "clean"
        db.commit()
        line_id = line.id
    bad = client.patch(_url(project_slug, f"/{entry['id']}"), json={"kind": "maybe"})
    assert bad.status_code == 422
    changed = client.patch(_url(project_slug, f"/{entry['id']}"), json={"kind": "flexible"})
    assert changed.status_code == 200 and changed.json()["kind"] == "flexible"
    with db_for(project_slug) as db:
        assert db.get(Line, line_id).status == "accepted"


def test_switching_to_fixed_sends_lines_using_a_form_back(client, project_slug, db_for):
    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Atashi-chan-sama", "kind": "flexible"}).json()
    added = client.post(_url(project_slug, f"/{entry['id']}/forms"), json={"text": "the great me", "when_note": "boasting"})
    assert added.status_code == 201
    with db_for(project_slug) as db:
        line = db.query(Line).filter(Line.source_raw.contains("聖杯")).first()
        line.translation, line.status, line.qc_status = "the great me", "accepted", "clean"
        db.commit()
        line_id = line.id
    fixed = client.patch(_url(project_slug, f"/{entry['id']}"), json={"kind": "fixed"})
    assert fixed.status_code == 200
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        assert line.status == "drafted" and any(i["rule"] == "GLOSSARY_CONSISTENCY" for i in line.qc_issues)
    flexible = client.patch(_url(project_slug, f"/{entry['id']}"), json={"kind": "flexible"})
    assert flexible.status_code == 200 and flexible.json()["forms"][0]["status"] == "listed"


def test_owner_forms_have_conflicts_keep_patch_delete_and_pending_list(client, project_slug):
    from app.db.models import GlossaryForm

    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Grail", "kind": "flexible"}).json()
    form = client.post(_url(project_slug, f"/{entry['id']}/forms"), json={"text": "the Grail", "when_note": "formal"})
    assert form.status_code == 201
    assert form.json() == {"id": form.json()["id"], "text": "the Grail", "when_note": "formal", "status": "listed", "origin": "owner", "line_id": None, "reason": "", "draft_note": "", "created_at": form.json()["created_at"]}
    duplicate = client.post(_url(project_slug, f"/{entry['id']}/forms"), json={"text": "THE GRAIL"})
    assert duplicate.status_code == 409 and duplicate.json() == {"detail": "form already exists"}
    pending_id = None
    from app.projects import open_project
    from app.core.config import load_settings
    with open_project(load_settings(), project_slug).Session() as db:
        db.add(GlossaryForm(entry_id=entry["id"], text="grand Grail", status="pending", origin="fluency", reason="context", line_id=1, draft_note="a note"))
        db.commit()
        pending_id = db.query(GlossaryForm).filter_by(entry_id=entry["id"], status="pending").one().id
    pending = client.get(_url(project_slug, "/pending-forms"))
    assert pending.status_code == 200 and pending.json()[0]["entry_id"] == entry["id"]
    kept = client.post(_url(project_slug, f"/forms/{pending_id}/keep"), json={"when_note": "grand context"})
    assert kept.status_code == 200 and kept.json()["status"] == "listed"
    conflict = client.post(_url(project_slug, f"/forms/{pending_id}/keep"), json={"when_note": ""})
    assert conflict.status_code == 409 and conflict.json() == {"detail": "form is not pending"}
    edited = client.patch(_url(project_slug, f"/forms/{pending_id}"), json={"when_note": "updated"})
    assert edited.status_code == 200 and edited.json()["when_note"] == "updated"
    assert client.delete(_url(project_slug, f"/forms/{pending_id}")).status_code == 204
    assert client.get(_url(project_slug, "/pending-forms")).json() == []


def test_entry_flags_lists_only_flagged_rows(client, project_slug):
    from datetime import datetime

    from app.core.config import load_settings
    from app.db.models import GlossaryForm
    from app.projects import open_project

    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Grail", "kind": "flexible"}).json()
    assert client.get(_url(project_slug, "/flags")).json() == []
    with open_project(load_settings(), project_slug).Session() as db:
        db.add(GlossaryForm(entry_id=entry["id"], text="the Cup", status="flagged", origin="judge", reason="entry already has 4 forms", line_id=7))
        db.add(GlossaryForm(entry_id=entry["id"], text="the Chalice", status="flagged", origin="judge", reason="earlier", line_id=3, created_at=datetime(2020, 1, 1)))
        db.add(GlossaryForm(entry_id=entry["id"], text="grand Grail", status="pending", origin="fluency", reason="context", line_id=1))
        db.add(GlossaryForm(entry_id=entry["id"], text="hint", status="suggested", origin="judge", reason="", line_id=2))
        db.commit()
    flags = client.get(_url(project_slug, "/flags"))
    assert flags.status_code == 200
    assert [f["text"] for f in flags.json()] == ["the Chalice", "the Cup"]  # oldest first
    flag = flags.json()[1]
    assert flag["entry_id"] == entry["id"] and flag["source_term"] == "聖杯" and flag["main_form"] == "Grail"
    assert flag["text"] == "the Cup" and flag["reason"] == "entry already has 4 forms" and flag["line_id"] == 7
    assert flag["created_at"] and set(flag) == {"id", "entry_id", "source_term", "main_form", "text", "reason", "line_id", "created_at"}
    assert client.delete(_url(project_slug, f"/forms/{flag['id']}")).status_code == 204
    assert client.delete(_url(project_slug, f"/forms/{flag['id']}")).status_code == 404
    assert [f["text"] for f in client.get(_url(project_slug, "/flags")).json()] == ["the Chalice"]


def test_owner_form_rejections_missing_entry_and_cap(client, project_slug):
    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Grail"}).json()
    fixed = client.post(_url(project_slug, f"/{entry['id']}/forms"), json={"text": "Grail-ish"})
    assert fixed.status_code == 409 and fixed.json() == {"detail": "entry is fixed"}
    assert client.post(_url(project_slug, "/999/forms"), json={"text": "x"}).status_code == 404
    assert client.get(_url(project_slug, "/999/notes")).status_code == 404
    client.patch(_url(project_slug, f"/{entry['id']}"), json={"kind": "flexible"})
    for text in ("one", "two", "three"):
        assert client.post(_url(project_slug, f"/{entry['id']}/forms"), json={"text": text}).status_code == 201
    fifth = client.post(_url(project_slug, f"/{entry['id']}/forms"), json={"text": "four"})
    assert fifth.status_code == 409 and fifth.json() == {"detail": "entry already has 4 forms"}


def test_term_notes_and_pending_form_rollback_recheck(client, project_slug, db_for):
    from app.db.models import GlossaryForm, TermNote

    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Grail", "kind": "flexible"}).json()
    with db_for(project_slug) as db:
        matching = db.query(Line).filter(Line.source_raw.contains("聖杯")).order_by(Line.id).first()
        other = db.query(Line).filter(~Line.source_raw.contains("聖杯")).order_by(Line.id).first()
        other.source_raw = "聖杯"
        lines = [matching, other]
        lines[0].translation, lines[0].status, lines[0].qc_status = "alt form", "accepted", "clean"
        lines[1].translation, lines[1].status, lines[1].qc_status = "Grail", "accepted", "clean"
        for line in lines:
            db.add(TermNote(entry_id=entry["id"], line_id=line.id, note="support"))
        db.add(GlossaryForm(entry_id=entry["id"], text="alt form", status="pending", origin="fluency", line_id=lines[0].id, reason="because", draft_note="support"))
        db.commit()
        line_ids = [line.id for line in lines]
        form_id = db.query(GlossaryForm).filter_by(status="pending").one().id
    notes = client.get(_url(project_slug, f"/{entry['id']}/notes"))
    assert notes.status_code == 200 and [row["line_id"] for row in notes.json()] == list(reversed(line_ids))
    assert client.delete(_url(project_slug, f"/forms/{form_id}")).status_code == 204
    assert client.post(_url(project_slug, f"/forms/{form_id}/keep"), json={}).status_code == 404
    with db_for(project_slug) as db:
        assert db.get(Line, line_ids[0]).status == "drafted"
        assert db.get(Line, line_ids[1]).status == "accepted"


def test_deleted_form_id_is_not_reused(client, project_slug):
    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Grail", "kind": "flexible"}).json()
    url = _url(project_slug, f"/{entry['id']}/forms")
    old = client.post(url, json={"text": "old"}).json()["id"]
    assert client.delete(_url(project_slug, f"/forms/{old}")).status_code == 204
    new = client.post(url, json={"text": "new"}).json()["id"]
    assert new != old
    assert client.post(_url(project_slug, f"/forms/{old}/keep"), json={}).status_code == 404
    assert client.patch(_url(project_slug, f"/forms/{old}"), json={}).status_code == 404
    assert client.delete(_url(project_slug, f"/forms/{old}")).status_code == 404


@pytest.mark.parametrize("texts", [("same", "SAME"), ("one", "two")])
def test_concurrent_owner_forms_are_serialized(client, project_slug, texts):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Grail", "kind": "flexible"}).json()
    url = _url(project_slug, f"/{entry['id']}/forms")
    if texts[0] != texts[1].lower():
        for text in ("existing1", "existing2"):
            assert client.post(url, json={"text": text}).status_code == 201
    barrier = Barrier(2)
    def submit(text):
        barrier.wait(timeout=5)
        return client.post(url, json={"text": text})
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(submit, texts))
    assert sorted(response.status_code for response in responses) == [201, 409]


def test_an_entry_lists_listed_pending_and_suggested_forms_but_not_flagged_ones(client, project_slug):
    from app.core.config import load_settings
    from app.db.models import GlossaryForm
    from app.projects import open_project

    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Grail", "kind": "flexible"}).json()
    with open_project(load_settings(), project_slug).Session() as db:
        for text, status, origin in (("the Cup", "listed", "judge"), ("grand Grail", "pending", "fluency"),
                                     ("a hint", "suggested", "judge"), ("the Chalice", "flagged", "judge")):
            db.add(GlossaryForm(entry_id=entry["id"], text=text, status=status, origin=origin, reason="why", line_id=4))
        db.commit()
    (listed,) = client.get(_url(project_slug)).json()
    assert [(f["text"], f["status"]) for f in listed["forms"]] == [("the Cup", "listed"), ("grand Grail", "pending"), ("a hint", "suggested")]
    assert listed["forms"][0]["origin"] == "judge" and listed["forms"][0]["reason"] == "why" and listed["forms"][0]["line_id"] == 4


def test_a_hint_does_not_count_toward_the_form_cap(client, project_slug):
    from app.core.config import load_settings
    from app.db.models import GlossaryForm
    from app.projects import open_project

    entry = client.post(_url(project_slug), json={"source_term": "聖杯", "target_term": "Grail", "kind": "flexible"}).json()
    with open_project(load_settings(), project_slug).Session() as db:
        db.add(GlossaryForm(entry_id=entry["id"], text="a hint", status="suggested", origin="judge", line_id=2))
        db.commit()
    for text in ("one", "two", "three"):
        assert client.post(_url(project_slug, f"/{entry['id']}/forms"), json={"text": text}).status_code == 201
    assert client.post(_url(project_slug, f"/{entry['id']}/forms"), json={"text": "four"}).status_code == 409


def _character(client, slug, **fields):
    response = client.post(f"/api/projects/{slug}/characters", json=fields)
    assert response.status_code == 201
    return response.json()


def _ichito(client, slug):
    return _character(client, slug, name_jp="常坂 一登", family_en="Tokisaka", given_en="Ichito")


def test_person_category_and_owner_roundtrip(client, project_slug):
    ichito = _ichito(client, project_slug)
    response = client.post(_url(project_slug), json={"source_term": "いっくん", "target_term": "Ikkun", "category": "person", "character_id": ichito["id"]})
    assert response.status_code == 201
    entry = response.json()
    assert entry["category"] == "person" and entry["character_id"] == ichito["id"]
    assert entry["owner_ids"] == [ichito["id"]]
    assert entry["name_kind"] == "nickname" and entry["name_part"] is None and entry["mismatch"] is False
    assert client.get(_url(project_slug)).json()[0]["character_id"] == ichito["id"]


def test_matched_row_reports_owner_kind_part_and_mismatch(client, project_slug):
    ichito = _character(client, project_slug, name_jp="一登", given_en="Ichito")
    entry = client.post(_url(project_slug), json={"source_term": "一登", "target_term": "Kazuto", "category": "person"}).json()
    assert entry["character_id"] is None and entry["owner_ids"] == [ichito["id"]]
    assert entry["name_kind"] == "name" and entry["name_part"] == "given" and entry["mismatch"] is True
    agreeing = client.post(_url(project_slug), json={"source_term": "一登さん", "target_term": " Ichito-san ", "category": "person"}).json()
    assert agreeing["name_kind"] == "address" and agreeing["mismatch"] is False  # an address form has no part


def test_non_person_row_has_no_person_fields(client, project_slug):
    _character(client, project_slug, name_jp="一登", given_en="Ichito")
    entry = client.post(_url(project_slug), json={"source_term": "一登", "target_term": "Kazuto"}).json()
    assert (entry["character_id"], entry["owner_ids"], entry["name_kind"], entry["name_part"], entry["mismatch"]) == (None, [], None, None, False)


def test_owner_only_on_person_rows(client, project_slug):
    ichito = _ichito(client, project_slug)
    body = {"source_term": "いっくん", "target_term": "Ikkun", "character_id": ichito["id"]}
    assert client.post(_url(project_slug), json={**body, "category": "other"}).status_code == 422
    assert client.post(_url(project_slug), json=body).status_code == 422  # the default category is other
    entry = client.post(_url(project_slug), json={**body, "category": "person"}).json()
    moved = client.patch(_url(project_slug, f"/{entry['id']}"), json={"category": "location"})
    assert moved.status_code == 200 and moved.json()["character_id"] is None
    again = client.patch(_url(project_slug, f"/{entry['id']}"), json={"character_id": ichito["id"]})
    assert again.status_code == 422


def test_patch_sets_and_clears_the_owner_without_touching_other_fields(client, project_slug):
    ichito = _ichito(client, project_slug)
    entry = client.post(_url(project_slug), json={"source_term": "いっくん", "target_term": "Ikkun", "category": "person"}).json()
    url = _url(project_slug, f"/{entry['id']}")
    linked = client.patch(url, json={"character_id": ichito["id"]}).json()
    assert linked["character_id"] == ichito["id"] and linked["target_term"] == "Ikkun"
    assert client.patch(url, json={"character_id": None}).json()["character_id"] is None
    assert client.patch(url, json={"notes": None}).status_code == 422  # other fields still refuse null


def test_owner_must_exist_and_not_be_a_group(client, project_slug):
    _character(client, project_slug, name_jp="一登", given_en="Ichito")
    _character(client, project_slug, name_jp="二乃", given_en="Nino")
    group = _character(client, project_slug, name_jp="一登・二乃")
    body = {"source_term": "いっくん", "target_term": "Ikkun", "category": "person"}
    assert client.post(_url(project_slug), json={**body, "character_id": 9999}).status_code == 404
    assert client.post(_url(project_slug), json={**body, "character_id": group["id"]}).status_code == 422
    assert client.get(_url(project_slug)).json() == []


def test_new_character_from_entry_links_in_one_write(client, project_slug):
    entry = client.post(_url(project_slug), json={"source_term": "由岐子", "target_term": "Yukiko"}).json()
    response = client.post(_url(project_slug, f"/{entry['id']}/character"), json={"name_jp": "由岐子", "given_en": "Yukiko"})
    assert response.status_code == 201
    created = response.json()
    assert created["character"]["name_jp"] == "由岐子"
    assert created["entry"]["category"] == "person" and created["entry"]["character_id"] == created["character"]["id"]
    assert [c["name_jp"] for c in client.get(f"/api/projects/{project_slug}/characters").json()] == ["由岐子"]
    assert client.get(_url(project_slug)).json()[0]["character_id"] == created["character"]["id"]


def test_new_character_key_conflict_writes_nothing(client, project_slug):
    _character(client, project_slug, name_jp="由岐子", given_en="Yukiko")
    entry = client.post(_url(project_slug), json={"source_term": "ゆっこ", "target_term": "Yukko"}).json()
    response = client.post(_url(project_slug, f"/{entry['id']}/character"), json={"name_jp": "由岐子"})
    assert response.status_code == 409
    assert client.get(_url(project_slug)).json()[0]["category"] == "other"
    assert len(client.get(f"/api/projects/{project_slug}/characters").json()) == 1
    assert client.post(_url(project_slug, "/9999/character"), json={"name_jp": "誰か"}).status_code == 404


def test_new_character_that_would_be_a_group_writes_nothing(client, project_slug):
    _character(client, project_slug, name_jp="一登", given_en="Ichito")
    _character(client, project_slug, name_jp="二乃", given_en="Nino")
    entry = client.post(_url(project_slug), json={"source_term": "一登と二乃", "target_term": "Ichito and Nino"}).json()
    response = client.post(_url(project_slug, f"/{entry['id']}/character"), json={"name_jp": "一登・二乃"})
    assert response.status_code == 422 and "group" in response.json()["detail"]
    assert client.get(_url(project_slug)).json()[0]["category"] == "other"
    assert len(client.get(f"/api/projects/{project_slug}/characters").json()) == 2


def _stale_clean_line(db_for, slug):
    with db_for(slug) as db:
        line = db.query(Line).first()
        line.source_raw, line.translation, line.status, line.qc_status = "一登", "Someone.", "drafted", "clean"  # a recheck would warn
        db.commit()
        return line.id


def test_linking_a_person_row_rechecks_its_lines(client, project_slug, db_for):
    ichito = _character(client, project_slug, name_jp="一登", given_en="Ichito")
    entry = client.post(_url(project_slug), json={"source_term": "一登", "target_term": "Ichito", "category": "person"}).json()
    lid = _stale_clean_line(db_for, project_slug)
    assert client.patch(_url(project_slug, f"/{entry['id']}"), json={"character_id": ichito["id"]}).status_code == 200
    with db_for(project_slug) as db:
        assert db.get(Line, lid).qc_status == "warning"  # the holder decides whether "you" is accepted


def test_a_link_change_on_a_row_that_is_not_a_person_does_not_recheck_lines(client, project_slug, db_for):
    entry = client.post(_url(project_slug), json={"source_term": "一登", "target_term": "Ichito", "category": "other"}).json()
    lid = _stale_clean_line(db_for, project_slug)
    assert client.patch(_url(project_slug, f"/{entry['id']}"), json={"character_id": None}).status_code == 200
    with db_for(project_slug) as db:
        assert db.get(Line, lid).qc_status == "clean"


def _held_you(db_for, slug, **kwargs):
    from tests.fixtures import held_you_project

    with db_for(slug) as db:
        entry, you_line, hero_line = held_you_project(db, **kwargs)
        db.commit()
        return entry.id, you_line.id, hero_line.id


def test_unlinking_the_holder_sends_a_cleared_line_back(client, project_slug, db_for):
    entry_id, line_id, _ = _held_you(db_for, project_slug)

    assert client.patch(_url(project_slug, f"/{entry_id}"), json={"character_id": None}).status_code == 200

    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        assert line.status == "drafted"
        assert [i["rule"] for i in line.qc_issues] == ["GLOSSARY_CONSISTENCY"]


def test_linking_a_person_row_clears_its_you_lines(client, project_slug, db_for):
    entry_id, line_id, _ = _held_you(db_for, project_slug, linked=False, status="drafted")
    with db_for(project_slug) as db:
        assert db.get(Line, line_id).qc_status == "warning"
        hero_id = db.query(Character).filter(Character.name_jp == "主人公（名）").one().id

    assert client.patch(_url(project_slug, f"/{entry_id}"), json={"character_id": hero_id}).status_code == 200

    with db_for(project_slug) as db:
        assert db.get(Line, line_id).qc_status == "clean"


def test_new_character_from_a_row_clears_its_you_lines(client, project_slug, db_for):
    entry_id, line_id, _ = _held_you(db_for, project_slug, linked=False, hero_exists=False, status="drafted")
    with db_for(project_slug) as db:
        assert db.get(Line, line_id).qc_status == "warning"

    response = client.post(_url(project_slug, f"/{entry_id}/character"), json={"name_jp": "主人公（名）"})

    assert response.status_code == 201
    with db_for(project_slug) as db:
        assert db.get(Line, line_id).qc_status == "clean"


def _settled(db_for, slug, entry_id):
    with db_for(slug) as db:
        return db.get(GlossaryEntry, entry_id).link_settled


def test_only_a_changed_link_settles_whose_name_it_is(client, project_slug, db_for):
    ichito = client.post(f"/api/projects/{project_slug}/characters", json={"name_jp": "一登", "name_en": "Ichito"}).json()
    entry = client.post(_url(project_slug), json={"source_term": "いっくん", "target_term": "Ikkun"}).json()
    url = _url(project_slug, f"/{entry['id']}")
    assert client.patch(url, json={"target_term": "Ikkun!", "category": "other", "character_id": None}).status_code == 200
    assert _settled(db_for, project_slug, entry["id"]) is False
    assert client.patch(url, json={"category": "person", "character_id": ichito["id"]}).status_code == 200
    assert client.patch(url, json={"character_id": None}).json()["character_id"] is None
    assert _settled(db_for, project_slug, entry["id"]) is True


def test_deleting_the_character_opens_its_entries_again(client, project_slug, db_for):
    ichito = client.post(f"/api/projects/{project_slug}/characters", json={"name_jp": "一登", "name_en": "Ichito"}).json()
    entry = client.post(_url(project_slug), json={"source_term": "いっくん", "target_term": "Ikkun", "category": "person"}).json()
    assert client.patch(_url(project_slug, f"/{entry['id']}"), json={"character_id": ichito["id"]}).status_code == 200
    assert client.delete(f"/api/projects/{project_slug}/characters/{ichito['id']}").status_code == 204
    assert _settled(db_for, project_slug, entry["id"]) is False


@pytest.mark.parametrize("before, after, settled", [("concept", "person", False), ("other", "person", False), ("person", "other", True)])
def test_filing_a_term_as_a_person_leaves_its_owner_open(client, project_slug, db_for, before, after, settled):
    entry = client.post(_url(project_slug), json={"source_term": "いっくん", "target_term": "Ikkun", "category": before}).json()
    assert client.patch(_url(project_slug, f"/{entry['id']}"), json={"category": after}).status_code == 200
    assert _settled(db_for, project_slug, entry["id"]) is settled


@pytest.mark.parametrize("notes, left", [(" ", ["lessons"]), ("Use 'evening classes'.", ["evening classes", "lessons"])])
def test_emptying_a_note_takes_its_wordings_away(client, project_slug, db_for, notes, left):
    from app.db.models import GlossaryForm

    entry = client.post(f"/api/projects/{project_slug}/glossary", json={
        "source_term": "夜学", "target_term": "night school", "kind": "flexible", "notes": "Use 'evening classes' for the lessons."}).json()
    with db_for(project_slug) as db:
        db.add(GlossaryForm(entry_id=entry["id"], text="evening classes", status="listed", origin="note"))
        db.add(GlossaryForm(entry_id=entry["id"], text="lessons", status="listed", origin="owner"))
        db.get(GlossaryEntry, entry["id"]).notes_read = entry["notes"]
        db.commit()
    assert client.patch(f"/api/projects/{project_slug}/glossary/{entry['id']}", json={"notes": notes}).status_code == 200
    with db_for(project_slug) as db:
        assert sorted(f.text for f in db.query(GlossaryForm)) == left
        assert (db.get(GlossaryEntry, entry["id"]).notes_read == "") is (left == ["lessons"])
