import re
from pathlib import Path

from app.db.models import PromptTemplate
from app.db.session import open_db
from app.translation.prompt import DEFAULT_TEMPLATES, validate


def test_default_templates_have_a_review_entry_that_validates():
    assert "review" in DEFAULT_TEMPLATES
    name, system, user = DEFAULT_TEMPLATES["review"]
    assert name == "Default review"
    validate(system)
    validate(user)
    allowed = {"style_guide", "characters", "glossary", "history", "preview", "lines", "source_lang", "target_lang"}
    used = set(re.findall(r"\{\{(\w+)\}\}", user))
    assert used <= allowed
    assert "lines" in used


def test_open_db_seeds_one_active_review_template(tmp_path: Path):
    open_db.cache_clear()
    db_path = tmp_path / "fresh.db"
    maker = open_db(db_path)
    with maker() as db:
        review = db.query(PromptTemplate).filter_by(stage="review").all()
        assert len(review) == 1
        assert review[0].is_active is True
        assert review[0].name == "Default review"
        assert db.query(PromptTemplate).filter_by(stage="draft").count() == 0


def test_open_db_seeds_a_database_that_lacks_it(tmp_path: Path):
    open_db.cache_clear()
    db_path = tmp_path / "existing.db"
    maker = open_db(db_path)
    with maker() as db:
        assert db.query(PromptTemplate).filter_by(stage="review").count() == 1
        db.query(PromptTemplate).filter_by(stage="review").delete()
        db.commit()
        assert db.query(PromptTemplate).filter_by(stage="review").count() == 0

    open_db.cache_clear()
    maker2 = open_db(db_path)
    with maker2() as db:
        review = db.query(PromptTemplate).filter_by(stage="review").all()
        assert len(review) == 1
        assert review[0].is_active is True

    open_db.cache_clear()
    maker3 = open_db(db_path)
    with maker3() as db:
        assert db.query(PromptTemplate).filter_by(stage="review").count() == 1


def test_threads_seeding_at_once_leave_one_active_review_template(tmp_path: Path, monkeypatch):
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
            db.query(PromptTemplate).filter_by(stage="review").delete()
            db.commit()
        barrier = threading.Barrier(threads_per_trial)
        errors: list[BaseException] = []

        def seed():
            barrier.wait()
            try:
                session_module._seed_template(maker, "review")
            except BaseException as e:  # noqa: BLE001 - reported below
                errors.append(e)

        threads = [threading.Thread(target=seed) for _ in range(threads_per_trial)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert errors == []
        with maker() as db:
            rows = db.query(PromptTemplate).filter_by(stage="review").all()
            assert len(rows) == 1
            assert rows[0].is_active is True


def test_the_prompt_defines_every_field_of_a_line():
    _, system, user = DEFAULT_TEMPLATES["review"]
    block = (system + user).split("Lines")[0]
    for field in ("id", "speaker", "text", "draft"):
        assert f'"{field}"' in block, field
    assert "Japanese" in block.split('"text"')[1].split('"draft"')[0]


def test_the_prompt_defines_actions_and_placeholders():
    _, system, user = DEFAULT_TEMPLATES["review"]
    prompt = system + user
    for action in ("keep", "rewrite", "flag"):
        assert action in prompt
    assert "[[T0]]" in prompt or "[[Tn]]" in prompt
    assert "note" in prompt


def test_the_seed_adds_an_active_template_when_only_an_inactive_one_exists(tmp_path: Path):
    from app.db import session as session_module

    open_db.cache_clear()
    maker = open_db(tmp_path / "inactive.db")
    with maker() as db:
        db.query(PromptTemplate).filter_by(stage="review").update({"is_active": False})
        db.commit()

    session_module._seed_template(maker, "review")

    with maker() as db:
        rows = db.query(PromptTemplate).filter_by(stage="review").order_by(PromptTemplate.id).all()
        assert [row.is_active for row in rows] == [False, True]


def test_the_seed_adds_nothing_when_an_active_template_exists(tmp_path: Path):
    from app.db import session as session_module

    open_db.cache_clear()
    maker = open_db(tmp_path / "active.db")
    session_module._seed_template(maker, "review")
    session_module._seed_template(maker, "review")

    with maker() as db:
        assert db.query(PromptTemplate).filter_by(stage="review").count() == 1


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
        session_module._seed_template(maker, "review")  # would wait out the 5 s busy timeout, then raise
        assert time.monotonic() - started < 1
    finally:
        other.execute("ROLLBACK")
        other.close()
