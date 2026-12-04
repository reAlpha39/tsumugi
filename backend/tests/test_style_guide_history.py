import pytest

from app.db.models import Project, StyleGuideVersion
from app.db.session import close_db, open_db
from app.style_guide_history import history_items, record_version, restore_version, seed_versions


def test_a_version_is_recorded_once_per_real_change(db):
    assert record_version(db, "Narration\n- A.", event="edit", source="owner") is not None
    assert record_version(db, "Narration\n- A.  \n", event="edit", source="owner") is None
    assert db.query(StyleGuideVersion).count() == 1


def test_history_is_newest_first_with_label_who_and_changes(db):
    record_version(db, "Narration\n- A.", event="base", source="reference")
    record_version(db, "Narration\n- B.", event="edit", source="owner")
    items = history_items(db)
    assert [(i["label"], i["who"], i["current"]) for i in items] == [
        ("Edited Narration", "you", True), ("Written from the base guide", "Reference", False)]
    assert (items[0]["removed"], items[0]["added"]) == (["- A."], ["- B."])
    assert (items[1]["removed"], items[1]["added"]) == ([], [])


def test_an_addition_is_labelled_by_its_rule(db):
    record_version(db, "Narration\n- A.", event="base", source="reference")
    record_version(db, "Narration\n- A.\n\nProject rules\n- Ria says nya.", event="addition", source="reference")
    assert history_items(db)[0]["label"] == 'Added "- Ria says nya."'


def test_two_rules_in_one_addition_are_counted(db):
    record_version(db, "Narration\n- A.", event="base", source="reference")
    record_version(db, "Narration\n- A.\n\nProject rules\n- One.\n- Two.", event="addition", source="reference")
    assert history_items(db)[0]["label"] == "Added 2 rules to Project rules"


def test_the_assistant_is_named(db):
    record_version(db, "Narration\n- A.", event="edit", source="assistant")
    assert history_items(db)[0]["who"] == "Assistant"


def test_seed_records_a_guide_saved_before_history_once(db, project):
    project.style_guide = "Narration\n- A."
    seed_versions(db)
    seed_versions(db)
    assert [(i["label"], i["who"], i["event"]) for i in history_items(db)] == [("Saved before History", None, "seed")]


def test_seed_records_nothing_for_an_empty_guide(db):
    seed_versions(db)
    assert history_items(db) == []


def test_restore_writes_the_old_text_as_a_new_current_version(db, project):
    first = record_version(db, "Narration\n- A.", event="base", source="reference")
    project.style_guide = "Narration\n- B."
    record_version(db, project.style_guide, event="edit", source="owner")
    restore_version(db, first.id)
    assert project.style_guide == "Narration\n- A."
    top = history_items(db)[0]
    assert (top["event"], top["who"], top["current"], top["label"]) == ("restore", "you", True, "")
    assert top["restored_from_at"] == first.created_at.isoformat()
    assert db.query(StyleGuideVersion).count() == 3


def test_restore_of_an_unknown_version_raises_lookup_error(db):
    with pytest.raises(LookupError):
        restore_version(db, 999)


def test_open_db_seeds_a_guide_an_older_build_saved(project_ctx):
    with project_ctx.Session() as db:
        db.query(Project).one().style_guide = "Narration\n- A."
        db.commit()
    path = project_ctx.dir / "project.db"
    close_db(path)
    open_db(path)
    close_db(path)
    with open_db(path)() as db:
        assert [i["event"] for i in history_items(db)] == ["seed"]
