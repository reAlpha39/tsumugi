import re
from pathlib import Path

from app.db.models import PromptTemplate
from app.db.session import open_db
from app.translation.prompt import DEFAULT_TEMPLATES, validate


def test_default_templates_have_an_autofix_entry_that_validates():
    assert "autofix" in DEFAULT_TEMPLATES
    name, system, user = DEFAULT_TEMPLATES["autofix"]
    assert name == "Default auto-fix"
    validate(system)
    validate(user)
    allowed = {"style_guide", "characters", "glossary", "box", "lines", "source_lang", "target_lang"}
    used = set(re.findall(r"\{\{(\w+)\}\}", user))
    assert used <= allowed
    assert "box" in used
    assert "lines" in used


def test_open_db_seeds_one_active_autofix_template(tmp_path: Path):
    open_db.cache_clear()
    db_path = tmp_path / "fresh.db"
    maker = open_db(db_path)
    with maker() as db:
        autofix = db.query(PromptTemplate).filter_by(stage="autofix").all()
        assert len(autofix) == 1
        assert autofix[0].is_active is True
        assert autofix[0].name == "Default auto-fix"
        assert db.query(PromptTemplate).filter_by(stage="draft").count() == 0


def test_open_db_seeds_a_database_that_lacks_it(tmp_path: Path):
    open_db.cache_clear()
    db_path = tmp_path / "existing.db"
    maker = open_db(db_path)
    with maker() as db:
        assert db.query(PromptTemplate).filter_by(stage="autofix").count() == 1
        db.query(PromptTemplate).filter_by(stage="autofix").delete()
        db.commit()
        assert db.query(PromptTemplate).filter_by(stage="autofix").count() == 0

    open_db.cache_clear()
    maker2 = open_db(db_path)
    with maker2() as db:
        autofix = db.query(PromptTemplate).filter_by(stage="autofix").all()
        assert len(autofix) == 1
        assert autofix[0].is_active is True

    open_db.cache_clear()
    maker3 = open_db(db_path)
    with maker3() as db:
        assert db.query(PromptTemplate).filter_by(stage="autofix").count() == 1
