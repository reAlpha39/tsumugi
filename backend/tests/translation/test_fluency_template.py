import re
from pathlib import Path

from app.db.models import PromptTemplate
from app.db.session import open_db
from app.translation.prompt import DEFAULT_TEMPLATES, FLUENCY_USER, RUBY_RULE, validate


def test_default_templates_have_a_fluency_entry_that_validates():
    assert "fluency" in DEFAULT_TEMPLATES
    name, system, user = DEFAULT_TEMPLATES["fluency"]
    assert name == "Default fluency"
    validate(system)
    validate(user)
    assert "{{box}}" not in system
    assert "{{box}}" not in user
    allowed = {"style_guide", "characters", "glossary", "history", "preview", "lines", "source_lang", "target_lang", "term_rule"}
    used = set(re.findall(r"\{\{(\w+)\}\}", user))
    assert used <= allowed
    expected_vars = {"style_guide", "characters", "glossary", "history", "lines", "preview"}
    assert expected_vars <= used


def test_fluency_prompts_content():
    _, system, user = DEFAULT_TEMPLATES["fluency"]
    assert "Each line comes with its Japanese source and its current English." in system
    assert "Use the Japanese to establish meaning, not as an English sentence pattern" in system
    assert 'Return "keep" only when you would independently write the existing line exactly as it stands.' in system
    assert "Use flexible glossary forms when their notes fit." in system
    assert system.endswith(RUBY_RULE)
    assert "You see only the English." not in system
    assert "without the original" not in system
    assert user == FLUENCY_USER
    for action in ('"action": "keep"', '"action": "rewrite"', '"action": "flag"'):
        assert action in user
    assert "[[T0]]" in system or "[[T0]]" in user


def test_open_db_seeds_one_active_fluency_template(tmp_path: Path):
    open_db.cache_clear()
    db_path = tmp_path / "fresh.db"
    maker = open_db(db_path)
    with maker() as db:
        fluency = db.query(PromptTemplate).filter_by(stage="fluency").all()
        assert len(fluency) == 1
        assert fluency[0].is_active is True
        assert fluency[0].name == "Default fluency"


def test_open_db_second_open_does_not_add_another(tmp_path: Path):
    open_db.cache_clear()
    db_path = tmp_path / "second_open.db"
    maker1 = open_db(db_path)
    with maker1() as db:
        assert db.query(PromptTemplate).filter_by(stage="fluency").count() == 1

    open_db.cache_clear()
    maker2 = open_db(db_path)
    with maker2() as db:
        assert db.query(PromptTemplate).filter_by(stage="fluency").count() == 1


def test_open_db_seeds_a_database_that_lacks_it(tmp_path: Path):
    open_db.cache_clear()
    db_path = tmp_path / "existing.db"
    maker = open_db(db_path)
    with maker() as db:
        assert db.query(PromptTemplate).filter_by(stage="fluency").count() == 1
        db.query(PromptTemplate).filter_by(stage="fluency").delete()
        db.commit()
        assert db.query(PromptTemplate).filter_by(stage="fluency").count() == 0

    open_db.cache_clear()
    maker2 = open_db(db_path)
    with maker2() as db:
        fluency = db.query(PromptTemplate).filter_by(stage="fluency").all()
        assert len(fluency) == 1
        assert fluency[0].is_active is True

    open_db.cache_clear()
    maker3 = open_db(db_path)
    with maker3() as db:
        assert db.query(PromptTemplate).filter_by(stage="fluency").count() == 1


def test_the_seed_adds_an_active_template_when_only_an_inactive_one_exists(tmp_path: Path):
    from app.db import session as session_module

    open_db.cache_clear()
    maker = open_db(tmp_path / "inactive.db")
    with maker() as db:
        db.query(PromptTemplate).filter_by(stage="fluency").update({"is_active": False})
        db.commit()

    session_module._seed_template(maker, "fluency")

    with maker() as db:
        rows = db.query(PromptTemplate).filter_by(stage="fluency").order_by(PromptTemplate.id).all()
        assert [row.is_active for row in rows] == [False, True]


def test_the_seed_adds_nothing_when_an_active_template_exists(tmp_path: Path):
    from app.db import session as session_module

    open_db.cache_clear()
    maker = open_db(tmp_path / "active.db")
    session_module._seed_template(maker, "fluency")
    session_module._seed_template(maker, "fluency")

    with maker() as db:
        assert db.query(PromptTemplate).filter_by(stage="fluency").count() == 1


def test_the_seed_takes_no_write_lock_when_the_template_is_there(tmp_path: Path):
    import sqlite3
    import time

    from app.db import session as session_module

    open_db.cache_clear()
    db_path = tmp_path / "locked.db"
    maker = open_db(db_path)
    other = sqlite3.connect(db_path, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    try:
        started = time.monotonic()
        session_module._seed_template(maker, "fluency")
        assert time.monotonic() - started < 1
    finally:
        other.execute("ROLLBACK")
        other.close()
