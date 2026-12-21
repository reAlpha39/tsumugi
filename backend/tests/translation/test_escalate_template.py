import re
from pathlib import Path

import pytest

from app.db import session as session_module
from app.db.models import PromptTemplate
from app.db.session import open_db
from app.translation.prompt import DEFAULT_TEMPLATES, validate


def test_default_templates_have_an_escalate_entry_that_validates():
    assert "escalate" in DEFAULT_TEMPLATES
    name, system, user = DEFAULT_TEMPLATES["escalate"]
    assert name == "Default escalate"
    validate(system)
    validate(user)
    used = set(re.findall(r"\{\{(\w+)\}\}", user))
    assert {"style_guide", "characters", "glossary", "box", "history", "lines", "preview"} <= used


def test_the_user_prompt_names_the_three_actions_and_requires_a_note_on_all_three():
    _, _, user = DEFAULT_TEMPLATES["escalate"]
    for action in ('"keep"', '"rewrite"', '"flag"'):
        assert action in user
    assert "required on all three" in user


def test_the_system_prompt_states_the_escalate_rules():
    _, system, _ = DEFAULT_TEMPLATES["escalate"]
    assert "narrower look" in system  # a flag or a QC issue is a doubt raised from a narrower look
    assert "QC issue" in system and "flag" in system
    assert "Default to keep" in system
    assert "only to repair a real error" in system
    assert "[[T0]]" in system
    assert "box size" in system
    assert "still cannot settle" in system  # flag only what the scene cannot settle


def test_open_db_seeds_one_active_escalate_template(tmp_path: Path):
    open_db.cache_clear()
    maker = open_db(tmp_path / "fresh.db")
    with maker() as db:
        rows = db.query(PromptTemplate).filter_by(stage="escalate").all()
        assert len(rows) == 1
        assert rows[0].is_active is True
        assert rows[0].name == "Default escalate"


def test_a_second_open_adds_none(tmp_path: Path):
    open_db.cache_clear()
    path = tmp_path / "second.db"
    open_db(path)
    open_db.cache_clear()
    with open_db(path)() as db:
        assert db.query(PromptTemplate).filter_by(stage="escalate").count() == 1


def test_a_database_without_one_gains_one(tmp_path: Path):
    open_db.cache_clear()
    path = tmp_path / "older.db"
    with open_db(path)() as db:
        db.query(PromptTemplate).filter_by(stage="escalate").delete()
        db.commit()

    open_db.cache_clear()
    with open_db(path)() as db:
        rows = db.query(PromptTemplate).filter_by(stage="escalate").all()
        assert len(rows) == 1 and rows[0].is_active is True


def test_an_existing_active_row_is_kept(tmp_path: Path):
    open_db.cache_clear()
    path = tmp_path / "custom.db"
    with open_db(path)() as db:
        db.query(PromptTemplate).filter_by(stage="escalate").update({"name": "Mine", "system_prompt": "custom"})
        db.commit()

    open_db.cache_clear()
    with open_db(path)() as db:
        rows = db.query(PromptTemplate).filter_by(stage="escalate").all()
        assert [(row.name, row.system_prompt) for row in rows] == [("Mine", "custom")]


def test_the_seed_adds_an_active_template_when_only_an_inactive_one_exists(tmp_path: Path):
    open_db.cache_clear()
    maker = open_db(tmp_path / "inactive.db")
    with maker() as db:
        db.query(PromptTemplate).filter_by(stage="escalate").update({"is_active": False})
        db.commit()

    session_module._seed_template(maker, "escalate")

    with maker() as db:
        rows = db.query(PromptTemplate).filter_by(stage="escalate").order_by(PromptTemplate.id).all()
        assert [row.is_active for row in rows] == [False, True]


FIXTURES = Path(__file__).parent / "fixtures"


def test_grouped_default_equals_the_measured_template():
    from app.translation.prompt import ESCALATE_GROUP_SYSTEM, ESCALATE_GROUP_USER

    assert ESCALATE_GROUP_SYSTEM == (FIXTURES / "esc5-system.txt").read_text(encoding="utf-8")
    assert ESCALATE_GROUP_USER == (FIXTURES / "esc5-user.txt").read_text(encoding="utf-8")


def test_grouped_edits_fail_on_a_missing_anchor():
    from app.translation.prompt import ESCALATE_USER, grouped_escalate_templates

    with pytest.raises(ValueError, match="anchor"):
        grouped_escalate_templates("no anchors", ESCALATE_USER)


def test_span_is_a_grouped_variable_only():
    from app.translation.prompt import STAGE_VARIABLES, TemplateError, check_template

    assert "span" in STAGE_VARIABLES["escalate_group"]
    assert "span" not in STAGE_VARIABLES["escalate"]
    with pytest.raises(TemplateError, match="unknown variable for escalate: span"):
        check_template("escalate", "s", "{{span}} {{lines}}")
    check_template("escalate_group", "s", "{{span}} {{lines}}")


def test_open_db_seeds_the_grouped_template(tmp_path: Path):
    open_db.cache_clear()
    path = tmp_path / "grouped.db"
    open_db(path)
    open_db.cache_clear()
    with open_db(path)() as db:
        rows = db.query(PromptTemplate).filter_by(stage="escalate_group").all()
        assert len(rows) == 1 and rows[0].is_active is True
        assert (rows[0].name, rows[0].system_prompt, rows[0].user_prompt_template) == DEFAULT_TEMPLATES["escalate_group"]
