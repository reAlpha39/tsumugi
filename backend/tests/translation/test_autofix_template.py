import json
import re
from pathlib import Path

import pytest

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


@pytest.mark.parametrize("variant", ["default", "edited_system", "edited_user", "inactive"])
def test_reopen_upgrades_only_the_exact_active_pre_honorific_autofix_pair(tmp_path, variant):
    # Literal snapshot of the active pair before this fix, independent of migration constants.
    old_system, old_user = json.loads(Path(__file__).with_name("historical_honorific_autofix.json").read_text(encoding="utf-8"))
    system = old_system + (" Owner system edit." if variant == "edited_system" else "")
    user = old_user + (" Owner user edit." if variant == "edited_user" else "")
    active = variant != "inactive"
    path = tmp_path / "honorific.sqlite"
    with open_db(path)() as db:
        row = db.query(PromptTemplate).filter_by(stage="autofix", is_active=True).one()
        row.system_prompt, row.user_prompt_template, row.is_active = system, user, active
        row_id = row.id
        db.commit()

    for _ in range(2):  # A second actual reopen must leave the row and template count unchanged.
        open_db.cache_clear()
        with open_db(path)() as db:
            row = db.get(PromptTemplate, row_id)
            assert row.is_active == active
            if variant == "default":
                assert "Follow the style guide for honorifics" in row.system_prompt
                assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES["autofix"][1:]
            else:
                assert (row.system_prompt, row.user_prompt_template) == (system, user)
            assert db.query(PromptTemplate).filter_by(stage="autofix").count() == (2 if not active else 1)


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


def test_threads_seeding_at_once_leave_one_active_autofix_template(tmp_path: Path, monkeypatch):
    """FastAPI opens the database from its threadpool, so two opens can both see no row."""
    import threading
    import time

    from app.db import session as session_module

    class SlowTemplates(dict):  # widens the window between "no row" and the insert
        def __getitem__(self, key):
            time.sleep(0.005)
            return super().__getitem__(key)

    open_db.cache_clear()
    maker = open_db(tmp_path / "race.db")
    monkeypatch.setattr(session_module, "DEFAULT_TEMPLATES", SlowTemplates(DEFAULT_TEMPLATES))
    threads_per_trial = 8

    for _ in range(30):
        with maker() as db:
            db.query(PromptTemplate).filter_by(stage="autofix").delete()
            db.commit()
        barrier = threading.Barrier(threads_per_trial)
        errors: list[BaseException] = []

        def seed():
            barrier.wait()
            try:
                session_module._seed_autofix_template(maker)
            except BaseException as e:  # noqa: BLE001 - reported below
                errors.append(e)

        threads = [threading.Thread(target=seed) for _ in range(threads_per_trial)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert errors == []
        with maker() as db:
            rows = db.query(PromptTemplate).filter_by(stage="autofix").all()
            assert len(rows) == 1
            assert rows[0].is_active is True


def test_the_prompt_defines_every_field_of_a_line():
    _, system, user = DEFAULT_TEMPLATES["autofix"]
    block = (system + user).split("Lines:\n")[0]
    for field in ("id", "speaker", "text", "draft", "issues", "before"):
        assert f'"{field}"' in block, field
    assert "Japanese" in block.split('"text"')[1].split('"draft"')[0]
    assert "context only" in block.split('"before"')[1]


def test_the_seed_adds_an_active_template_when_only_an_inactive_one_exists(tmp_path: Path):
    from app.db import session as session_module

    open_db.cache_clear()
    maker = open_db(tmp_path / "inactive.db")
    with maker() as db:
        db.query(PromptTemplate).filter_by(stage="autofix").update({"is_active": False})
        db.commit()

    session_module._seed_autofix_template(maker)

    with maker() as db:
        rows = db.query(PromptTemplate).filter_by(stage="autofix").order_by(PromptTemplate.id).all()
        assert [row.is_active for row in rows] == [False, True]


def test_the_seed_adds_nothing_when_an_active_template_exists(tmp_path: Path):
    from app.db import session as session_module

    open_db.cache_clear()
    maker = open_db(tmp_path / "active.db")
    session_module._seed_autofix_template(maker)
    session_module._seed_autofix_template(maker)

    with maker() as db:
        assert db.query(PromptTemplate).filter_by(stage="autofix").count() == 1


def test_the_seed_takes_no_write_lock_when_the_template_is_there(tmp_path: Path):
    """Every open_db runs the seed, so a database that has the row must be read, not locked."""
    import sqlite3
    import time

    from app.db import session as session_module

    open_db.cache_clear()
    db_path = tmp_path / "locked.db"
    maker = open_db(db_path)
    other = sqlite3.connect(db_path, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")  # another writer holds SQLite's write lock
    try:
        started = time.monotonic()
        session_module._seed_autofix_template(maker)  # would wait out the 5 s busy timeout, then raise
        assert time.monotonic() - started < 1
    finally:
        other.execute("ROLLBACK")
        other.close()
