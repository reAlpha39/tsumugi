import re
import sqlite3
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects import sqlite
from sqlalchemy.schema import CreateTable

from app.db.models import Character, GlossaryEntry
from app.db.session import close_db, open_db


def _old_database(path: Path) -> None:
    """What an older build left: glossary_entry as the current model declares it, minus character_id."""
    with open_db(path)() as db:
        db.add(Character(name_jp="白河 灯莉", family_en="Shirakawa", given_en="Akari", name_en="Shirakawa Akari"))
        db.commit()
    close_db(path)
    ddl = str(CreateTable(GlossaryEntry.__table__).compile(dialect=sqlite.dialect()))
    old_ddl = "\n".join(
        line for line in ddl.splitlines() if "character_id" not in line
    )
    old_ddl = re.sub(r",\s*\)\s*$", "\n)", old_ddl)
    con = sqlite3.connect(path)
    con.execute("DROP TABLE glossary_entry")
    con.execute(old_ddl)
    con.commit()
    con.close()


def _columns(path: Path) -> set[str]:
    con = sqlite3.connect(path)
    try:
        return {row[1] for row in con.execute("PRAGMA table_info(glossary_entry)")}
    finally:
        con.close()


def test_open_db_tags_once_on_upgrade(tmp_path):
    path = tmp_path / "project.db"
    _old_database(path)
    assert "character_id" not in _columns(path)
    con = sqlite3.connect(path)
    con.execute("INSERT INTO glossary_entry (source_term, target_term, category, notes) VALUES ('灯莉', 'Akari', 'other', '')")
    con.commit()
    con.close()

    maker = open_db(path)
    assert "character_id" in _columns(path)
    with maker() as db:
        entry = db.scalars(select(GlossaryEntry)).one()
        assert entry.category == "person" and entry.target_term == "Akari"
        assert db.scalars(select(Character)).one().name_jp == "白河 灯莉"
        entry.category = "other"
        db.commit()

    close_db(path)
    with open_db(path)() as db:
        assert db.scalars(select(GlossaryEntry)).one().category == "other"


def test_a_fresh_database_is_not_tagged(tmp_path, monkeypatch):
    import app.person_names as person_names

    calls = []
    monkeypatch.setattr(person_names, "tag_person_rows", lambda db: calls.append(1))
    open_db(tmp_path / "fresh.db")
    assert calls == []
