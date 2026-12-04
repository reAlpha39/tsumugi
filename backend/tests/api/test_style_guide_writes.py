from app.assistant.tools import setup_names
from app.db.models import Proposal
from app.proposals import rollback
from app.style_guide_history import history_items, record_version


def _history(db_for, slug):
    with db_for(slug) as db:
        return history_items(db)


def test_a_guide_patch_records_a_version_by_you(client, project_slug, db_for):
    client.patch(f"/api/projects/{project_slug}", json={"style_guide": "Narration\n- A."})
    assert [(i["event"], i["who"]) for i in _history(db_for, project_slug)] == [("edit", "you")]


def test_a_patch_that_only_adds_trailing_spaces_records_nothing_more(client, project_slug, db_for):
    url = f"/api/projects/{project_slug}"
    client.patch(url, json={"style_guide": "Narration\n- A."})
    client.patch(url, json={"style_guide": "Narration  \n- A.\n"})
    assert len(_history(db_for, project_slug)) == 1


def test_a_patch_without_the_guide_records_nothing(client, project_slug, db_for):
    client.patch(f"/api/projects/{project_slug}", json={"chars_per_line": 50})
    assert _history(db_for, project_slug) == []


def test_the_source_reference_is_refused(client, project_slug):
    res = client.patch(f"/api/projects/{project_slug}", json={"style_guide": "x", "style_guide_source": "reference"})
    assert res.status_code == 422


def test_the_assistant_source_is_signed_by_the_assistant(client, project_slug, db_for):
    res = client.patch(
        f"/api/projects/{project_slug}", json={"style_guide": "Narration\n- A.", "style_guide_source": "assistant"}
    )
    assert res.status_code == 200
    assert [i["who"] for i in _history(db_for, project_slug)] == ["Assistant"]


def test_the_assistant_edit_is_signed_by_the_assistant(monkeypatch):
    seen = {}
    monkeypatch.setattr(setup_names, "call_route", lambda route, body, ctx: seen.setdefault("body", body))
    setup_names._edit_style_guide(type("Env", (), {"ctx": None})(), {"text": "Narration\n- A."})
    assert seen["body"].style_guide_source == "assistant"


def test_rolling_back_an_accepted_guide_records_a_version_by_you(db, project):
    project.style_guide = "Narration\n- New."
    record_version(db, project.style_guide, event="edit", source="owner")
    prop = Proposal(kind="style_guide", key="style_guide", status="accepted",
                    payload={"text": "Narration\n- New.", "based_on": "Narration\n- Old."})
    db.add(prop)
    db.flush()
    rollback(db, prop)
    top = history_items(db)[0]
    assert (project.style_guide, top["who"], top["removed"], top["added"]) == (
        "Narration\n- Old.", "you", ["- New."], ["- Old."])
