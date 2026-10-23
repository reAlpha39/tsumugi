import sqlite3

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.characters import KeyConflict, character_keys, check_keys, resolve_speakers, unassigned_speakers
from app.db.models import Base, Character, Line, Project
from app.db.session import open_db


def _rin(db, **fields) -> Character:
    character = Character(**{"name_jp": "凛", "aliases": ["リン"], **fields})
    db.add(character)
    db.flush()
    return character


def _speak(db, lines, speakers):
    for line, speaker in zip(lines, speakers):
        line.speaker_raw = speaker
    db.flush()


def test_an_older_database_gains_the_tables_and_keeps_its_data(tmp_path):
    path = tmp_path / "old.db"
    old_tables = [t for t in Base.metadata.sorted_tables if t.name not in ("character", "glossary_entry")]
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine, tables=old_tables)
    with Session(engine) as db:
        db.add(Project(id="old", title="Old", game_path="/g"))
        db.commit()
    engine.dispose()

    maker = open_db(path)

    names = {row[0] for row in sqlite3.connect(path).execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"character", "glossary_entry"} <= names
    with maker() as db:
        assert db.get(Project, "old").title == "Old"


def test_resolve_matches_name_and_alias_exactly(db, imported_lines):
    by_speaker = {line.speaker_raw: line for line in imported_lines}  # リン, セイバー and None (one of several)
    no_speaker = next(line for line in imported_lines if line.speaker_raw is None)
    near_miss = next(line for line in imported_lines if line.speaker_raw is None and line is not no_speaker)
    near_miss.speaker_raw = "リンさん"  # contains a key but is not one
    rin = _rin(db)

    assert resolve_speakers(db) == 1

    assert by_speaker["リン"].character_id == rin.id
    assert by_speaker["セイバー"].character_id is None  # a speaker no character holds
    assert no_speaker.character_id is None
    assert near_miss.character_id is None
    assert resolve_speakers(db) == 0


def test_resolve_matches_the_name_as_well_as_an_alias(db, imported_lines):
    rin_line = next(line for line in imported_lines if line.speaker_raw == "リン")
    rin = _rin(db, name_jp="リン", aliases=[])

    resolve_speakers(db)

    assert rin_line.character_id == rin.id


def test_resolve_follows_an_alias_change_and_a_delete(db, imported_lines):
    rin_line = next(line for line in imported_lines if line.speaker_raw == "リン")
    rin = _rin(db)
    resolve_speakers(db)
    assert rin_line.character_id == rin.id

    rin.aliases = []
    assert resolve_speakers(db) == 1
    assert rin_line.character_id is None

    rin.aliases = ["リン"]
    assert resolve_speakers(db) == 1
    assert rin_line.character_id == rin.id

    db.delete(rin)
    assert resolve_speakers(db) == 1
    assert rin_line.character_id is None


def test_resolve_moves_a_key_from_one_character_to_another(db, imported_lines):
    rin_line = next(line for line in imported_lines if line.speaker_raw == "リン")
    first = _rin(db)
    second = _rin(db, name_jp="鈴", aliases=[])
    resolve_speakers(db)
    assert rin_line.character_id == first.id

    first.aliases = []
    second.aliases = ["リン"]

    assert resolve_speakers(db) == 1
    assert rin_line.character_id == second.id


def test_check_keys_names_the_holder(db):
    rin = _rin(db)

    with pytest.raises(KeyConflict) as alias_clash:
        check_keys(db, ["リン"])
    assert alias_clash.value.key == "リン"
    assert alias_clash.value.owner == "凛"

    with pytest.raises(KeyConflict) as name_clash:
        check_keys(db, ["誰か", "凛"])
    assert name_clash.value.key == "凛"
    assert name_clash.value.owner == "凛"

    check_keys(db, ["リン", "凛"], exclude_id=rin.id)
    check_keys(db, ["誰か"])


def test_character_keys_are_the_name_then_the_aliases(db):
    assert character_keys(_rin(db, aliases=["リン", "凛ちゃん"])) == ["凛", "リン", "凛ちゃん"]


def test_character_keys_of_an_unsaved_character(db):
    assert character_keys(Character(name_jp="凛")) == ["凛"]  # aliases is still None before the INSERT


def test_unassigned_speakers_counts_and_orders(db, many_lines):
    _speak(db, many_lines, ["B"] * 3 + ["A"] * 3 + ["C"] + ["D"] * 5)
    _rin(db, name_jp="D", aliases=[])

    assert unassigned_speakers(db) == [("A", 3), ("B", 3), ("C", 1)]


def test_unassigned_speakers_is_empty_without_speakers(db, many_lines):
    assert unassigned_speakers(db) == []
    assert db.query(Line).count() == 75
