import sqlite3

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.characters import (
    KeyConflict,
    attach_name_parts,
    character_keys,
    check_keys,
    clear_stale_speaker_names,
    derive_parts,
    export_speaker,
    fill_name_parts,
    join_name,
    name_part_holder,
    resolve_speakers,
    unassigned_speakers,
)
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


def _holders(db, lines) -> list[int | None]:
    db.expire_all()  # rows the fixture inserted in this session were never loaded, so read them back from the DB
    return [line.character_id for line in lines]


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


def test_an_older_character_table_gains_speaker_en_and_keeps_its_rows(tmp_path):
    path = tmp_path / "old.db"
    other_tables = [t for t in Base.metadata.sorted_tables if t.name != "character"]
    raw = sqlite3.connect(path)
    raw.execute(  # the table as M2a made it, before speaker_en
        "CREATE TABLE character (id INTEGER NOT NULL PRIMARY KEY, name_jp VARCHAR NOT NULL UNIQUE, "
        "name_en VARCHAR NOT NULL, aliases TEXT NOT NULL, gender VARCHAR NOT NULL, notes TEXT NOT NULL, "
        "personality_prompt TEXT NOT NULL, vndb_char_id VARCHAR UNIQUE, user_edited_fields TEXT NOT NULL)"
    )
    raw.execute(
        "INSERT INTO character VALUES (1, '玖星 創眞', 'Kujou Souma', '[\"創眞\"]', 'male', 'A boy.', 'Shy.', 'c9', "
        "'[\"name_en\"]')"
    )
    raw.commit()
    raw.close()
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine, tables=other_tables)
    engine.dispose()

    maker = open_db(path)

    columns = {row[1] for row in sqlite3.connect(path).execute("PRAGMA table_info(character)")}
    assert "speaker_en" in columns
    with maker() as db:
        souma = db.query(Character).one()
        assert souma.speaker_en == ""
        assert (souma.name_jp, souma.name_en, souma.aliases, souma.gender, souma.notes) == (
            "玖星 創眞", "Kujou Souma", ["創眞"], "male", "A boy."
        )
        assert (souma.personality_prompt, souma.vndb_char_id, souma.user_edited_fields) == ("Shy.", "c9", ["name_en"])


def _open_with_old_characters(tmp_path, rows):
    """open_db on a database whose `character` table is the one the speaker name build made: speaker_en, no parts.
    A row is (id, name_jp, name_en, speaker_en, aliases, gender, notes, personality_prompt, vndb_char_id, edited)."""
    path = tmp_path / "old.db"
    other_tables = [t for t in Base.metadata.sorted_tables if t.name != "character"]
    raw = sqlite3.connect(path)
    raw.execute(
        "CREATE TABLE character (id INTEGER NOT NULL PRIMARY KEY, name_jp VARCHAR NOT NULL UNIQUE, "
        "name_en VARCHAR NOT NULL, speaker_en VARCHAR NOT NULL DEFAULT '', aliases TEXT NOT NULL, "
        "gender VARCHAR NOT NULL, notes TEXT NOT NULL, personality_prompt TEXT NOT NULL, "
        "vndb_char_id VARCHAR UNIQUE, user_edited_fields TEXT NOT NULL)"
    )
    raw.executemany("INSERT INTO character VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    raw.commit()
    raw.close()
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine, tables=other_tables)
    engine.dispose()
    return path, open_db(path)


def test_an_older_character_table_gains_the_name_parts_and_they_are_filled_once(tmp_path):
    path, maker = _open_with_old_characters(
        tmp_path,
        [
            (1, "玖星 創眞", "Kujou Souma", "Sou", '["創眞"]', "male", "A boy.", "Shy.", "c9", '["name_en"]'),
            (2, "凛", "Rin Tohsaka", "", "[]", "", "", "", None, "[]"),
            (3, "名無し", "", "", "[]", "", "", "", None, "[]"),
        ],
    )

    columns = {row[1] for row in sqlite3.connect(path).execute("PRAGMA table_info(character)")}
    assert {"family_en", "given_en"} <= columns
    with maker() as db:
        souma, rin, nameless = db.query(Character).order_by(Character.id).all()
        assert [(c.family_en, c.given_en) for c in (souma, rin, nameless)] == [
            ("Kujou", "Souma"), ("", "Rin Tohsaka"), ("", ""),
        ]
        assert (souma.name_jp, souma.name_en, souma.speaker_en, souma.aliases, souma.gender, souma.notes) == (
            "玖星 創眞", "Kujou Souma", "Sou", ["創眞"], "male", "A boy."
        )
        assert (souma.personality_prompt, souma.vndb_char_id, souma.user_edited_fields) == ("Shy.", "c9", ["name_en"])
        assert (rin.name_en, nameless.name_en) == ("Rin Tohsaka", "")
        assert fill_name_parts(db) == 0  # filled once at open, so a second pass finds nothing to do


def test_an_older_character_table_gains_auto_named_false(tmp_path):
    path, maker = _open_with_old_characters(  # the helper's table has no auto_named column
        tmp_path,
        [
            (1, "玖星 創眞", "Kujou Souma", "Sou", '["創眞"]', "male", "A boy.", "Shy.", "c9", '["name_en"]'),
            (2, "凛", "", "", "[]", "", "", "", None, "[]"),
        ],
    )

    columns = {row[1]: row for row in sqlite3.connect(path).execute("PRAGMA table_info(character)")}
    assert "auto_named" in columns
    stored = [row[0] for row in sqlite3.connect(path).execute("SELECT auto_named FROM character ORDER BY id")]
    assert stored == [0, 0]  # false in the file, not NULL
    with maker() as db:
        assert [c.auto_named for c in db.query(Character).order_by(Character.id)] == [False, False]


def test_opening_clears_the_speaker_names_the_old_import_filled_and_only_those(tmp_path):
    _, maker = _open_with_old_characters(
        tmp_path,
        [
            (1, "玖星 創眞", "Kujou Souma", "Souma", "[]", "", "", "", "c1", '["gender"]'),  # old import: equals given
            (2, "白河 灯莉", "Shirakawa Akari", "Akari-chan", "[]", "", "", "", "c2", "[]"),  # differs from given
            (3, "凛", "Rin", "Rin", "[]", "", "", "", None, '["speaker_en"]'),  # the owner typed it
            (4, "名無し", "", "", "[]", "", "", "", None, "[]"),
        ],
    )

    with maker() as db:
        souma, akari, rin, nameless = db.query(Character).order_by(Character.id).all()
        assert [c.speaker_en for c in (souma, akari, rin, nameless)] == ["", "Akari-chan", "Rin", ""]
        assert (souma.given_en, akari.given_en, rin.given_en) == ("Souma", "Akari", "Rin")  # the parts came first
        assert clear_stale_speaker_names(db) == 0  # cleared at open, so a second pass finds nothing to do


def test_clear_stale_speaker_names_returns_how_many_it_cleared(db):
    db.add_all(
        [
            Character(name_jp="創眞", given_en="Souma", speaker_en="Souma"),
            Character(name_jp="灯莉", given_en="Akari", speaker_en="Akari-chan"),
            Character(name_jp="凛", given_en="Rin", speaker_en="Rin", user_edited_fields=["speaker_en"]),
            Character(name_jp="名無し"),
        ]
    )

    assert clear_stale_speaker_names(db) == 1

    assert [c.speaker_en for c in db.query(Character).order_by(Character.id)] == ["", "Akari-chan", "Rin", ""]
    assert clear_stale_speaker_names(db) == 0


def test_join_and_derive_name_parts():
    assert join_name("Kujou", "Souma") == "Kujou Souma"
    assert join_name("", "Souma") == "Souma"
    assert join_name("Kujou", "") == "Kujou"
    assert derive_parts("Kujou Souma", "玖星 創眞") == ("Kujou", "Souma")
    assert derive_parts("Kujou Souma", "玖星　創眞") == ("Kujou", "Souma")  # the ideographic space counts
    assert derive_parts("Charles Maroth", "シャルル・マロース") == ("", "Charles Maroth")
    assert derive_parts("Rin Tohsaka", "凛") == ("", "Rin Tohsaka")
    assert derive_parts("Rin Tohsaka Emiya", "凛 衛宮") == ("", "Rin Tohsaka Emiya")
    assert derive_parts("Rin", "凛 衛宮") == ("", "Rin")
    assert derive_parts("", "凛 衛宮") == ("", "")


def test_export_speaker_picks_the_first_non_blank():
    assert export_speaker("Sou", "Souma", "Kujou Souma") == "Sou"
    assert export_speaker("", "Souma", "Kujou Souma") == "Souma"
    assert export_speaker("", " ", "Rin") == "Rin"
    assert export_speaker(" Sou ", "Souma", "Kujou Souma") == "Sou"
    assert export_speaker("", " ", "  ") is None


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


def test_resolve_compares_tags_after_trimming_surrounding_whitespace(db, many_lines):
    tags = ["リン　", " リン", "リン", "\tリン 　"]  # U+3000, a leading space, none, a tab and mixed
    _speak(db, many_lines, tags)
    rin = _rin(db, name_jp="リン", aliases=[])

    assert resolve_speakers(db) == 4

    assert _holders(db, many_lines[:4]) == [rin.id] * 4
    assert [line.speaker_raw for line in many_lines[:4]] == tags  # the stored tag is left as extracted
    assert resolve_speakers(db) == 0


def test_resolve_does_not_match_a_key_with_an_inner_space_by_a_tag_without_it(db, many_lines):
    _speak(db, many_lines, ["リン", "リ ン　", None])
    spaced = _rin(db, name_jp="リ ン", aliases=[])

    assert resolve_speakers(db) == 1

    assert _holders(db, many_lines[:3]) == [None, spaced.id, None]  # NULL stays unmatched


def test_resolve_clears_a_line_whose_trimmed_tag_is_no_longer_held(db, many_lines):
    _speak(db, many_lines, ["リン　"])
    rin = _rin(db, name_jp="リン", aliases=[])
    resolve_speakers(db)
    assert _holders(db, many_lines[:1]) == [rin.id]

    rin.name_jp = "鈴"

    assert resolve_speakers(db) == 1
    assert _holders(db, many_lines[:1]) == [None]


def test_unassigned_speakers_lists_the_trimmed_tag_with_the_combined_count(db, many_lines):
    _speak(db, many_lines, ["リン　", " リン", "リン", "B"])

    assert unassigned_speakers(db) == [("リン", 3), ("B", 1)]

    _rin(db, name_jp="リン", aliases=[])
    assert unassigned_speakers(db) == [("B", 1)]


def test_unassigned_speakers_is_empty_without_speakers(db, many_lines):
    assert unassigned_speakers(db) == []
    assert db.query(Line).count() == 75


def _cast(*names: str, **fields) -> list[Character]:
    return [Character(name_jp=name, aliases=[], **fields) for name in names]


@pytest.mark.parametrize(
    ("full", "tag"),
    [
        ("ニコラ・ケフェウス", "ニコラ"),
        ("ニコラ・ケフェウス", "ケフェウス"),
        ("ニコラ･ケフェウス", "ニコラ"),  # the half-width middle dot
        ("常坂 一登", "一登"),
        ("常坂\u3000一登", "一登"),
        ("エリナ・オレゴヴナ・アヴェーン", "オレゴヴナ"),
    ],
)
def test_a_tag_that_is_one_part_of_one_name_has_a_holder(full, tag):
    cast = _cast("凛", full)
    assert name_part_holder(cast, tag) is cast[1]


@pytest.mark.parametrize(
    ("names", "tag"),
    [
        (("常坂 一登", "常坂 二乃"), "常坂"),  # siblings share the family name: it names no one
        (("ニコラ・ケフェウス",), "ニ"),  # one character is too short
        (("ニコラ・ケフェウス",), "ニコ"),  # a prefix is not a part
        (("ニコラ・ケフェウス",), "ニコラ・ケフェウス"),  # the whole name is already a key
        (("ニコラ・ケフェウス", "ニコラ"), "ニコラ"),  # a character already holds the tag
        (("ニコラ",), "ニコラ"),
        (("凛",), "リン"),
    ],
)
def test_a_tag_with_no_single_name_part_holder_has_none(names, tag):
    assert name_part_holder(_cast(*names), tag) is None


def test_a_tag_held_as_an_alias_has_no_holder():
    cast = _cast("ニコラ・ケフェウス", "凛")
    cast[1].aliases = ["ニコラ"]
    assert name_part_holder(cast, "ニコラ") is None


def test_attach_adds_a_name_part_tag_as_an_alias_and_resolves_its_lines(db, many_lines):
    _speak(db, many_lines, ["ニコラ", "ニコラ", "一登", "常坂", "セイバー"])
    nicola, ichito, nino = (
        Character(name_jp=name, aliases=["ニコ"] if name.startswith("ニコラ") else [], user_edited_fields=[])
        for name in ("ニコラ・ケフェウス", "常坂 一登", "常坂 二乃")
    )
    db.add_all([nicola, ichito, nino])
    db.flush()

    attached, skipped = attach_name_parts(db)

    assert attached == [("ニコラ", nicola), ("一登", ichito)] and skipped == []  # most lines first
    assert nicola.aliases == ["ニコ", "ニコラ"] and ichito.aliases == ["一登"] and nino.aliases == []
    assert nicola.user_edited_fields == [] and ichito.user_edited_fields == []  # not the owner's edit
    assert _holders(db, many_lines[:5]) == [nicola.id, nicola.id, ichito.id, None, None]
    assert unassigned_speakers(db) == [("セイバー", 1), ("常坂", 1)]
    assert attach_name_parts(db) == ([], [])  # a second run attaches nothing new


def test_attach_name_parts_still_sees_a_tag_with_only_orphaned_lines(db, many_lines):
    _speak(db, many_lines, ["ニコラ"])
    many_lines[0].status = "orphaned"
    nicola = Character(name_jp="ニコラ・ケフェウス", aliases=[], user_edited_fields=[])
    db.add(nicola)
    db.flush()

    assert unassigned_speakers(db) == [("ニコラ", 1)] and unassigned_speakers(db, skip_orphans=True) == []

    attached, _ = attach_name_parts(db)

    assert attached == [("ニコラ", nicola)]


def test_attach_leaves_an_owner_owned_alias_list_alone(db, many_lines):
    _speak(db, many_lines, ["ニコラ"])
    nicola = Character(name_jp="ニコラ・ケフェウス", aliases=["ニコ"], user_edited_fields=["aliases"])
    db.add(nicola)
    db.flush()

    assert attach_name_parts(db) == ([], [("ニコラ", nicola)])
    assert nicola.aliases == ["ニコ"] and _holders(db, many_lines[:1]) == [None]
