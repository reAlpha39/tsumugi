"""The names the app gave speaker tags by itself, put right without the owner."""

import pytest

from app.characters import resolve_speakers
from app.db.models import Character, GlossaryEntry, Line, Proposal
from app.translation.auto_names import keep_honorifics, merge_twins, name_boxes, open_boxes
from tests.prepare_helpers import add_character, add_speaker_lines


def auto(db, name_jp: str, name_en: str, **fields) -> Character:
    family, _, given = name_en.rpartition(" ") if len(name_jp.split()) == 2 else ("", "", name_en)
    return add_character(db, name_jp, **{"name_en": name_en, "family_en": family, "given_en": given, "auto_named": True, **fields})


def person(db, name_jp: str, family: str, given: str, **fields) -> Character:
    return add_character(db, name_jp, name_en=f"{family} {given}", family_en=family, given_en=given, **fields)


def spoken(db, tag: str, count: int = 3) -> None:
    add_speaker_lines(db, tag, count)
    resolve_speakers(db)


# --- one person as two characters


def twins(db, given="Juri", **fields) -> tuple[Character, Character]:
    vndb = person(db, "白瀬 珠莉", "Shirase", given, **{"vndb_char_id": "c1", "gender": "female", "notes": "A baker.", "aliases": ["珠莉"], **fields})
    tag = auto(db, "白瀬 ジュリ", "Shirase Juri", aliases=["ジュリ"], personality_prompt="Brisk.")
    spoken(db, "白瀬 ジュリ")
    return vndb, tag


def test_a_vndb_character_without_lines_joins_the_speaker_of_the_same_name(db):
    vndb, tag = twins(db)
    gone = vndb.id
    db.add(GlossaryEntry(source_term="珠莉さん", target_term="Juri-san", category="person", character_id=gone))
    db.add(Proposal(kind="glossary", key="珠莉様", status="pending", payload={"character_id": gone}, note=""))
    db.flush()
    assert merge_twins(db) == [("白瀬 珠莉", "白瀬 ジュリ")]
    kept = db.query(Character).one()
    assert (kept.id, kept.name_jp, kept.gender, kept.notes, kept.personality_prompt) == (tag.id, "白瀬 ジュリ", "female", "A baker.", "Brisk.")
    assert (kept.vndb_char_id, kept.auto_named, kept.aliases) == ("c1", False, ["ジュリ", "白瀬 珠莉", "珠莉"])
    assert {line.character_id for line in db.query(Line)} == {kept.id}
    assert db.query(GlossaryEntry).one().character_id == kept.id
    assert db.query(Proposal).one().payload["character_id"] == kept.id
    assert merge_twins(db) == []


def test_an_open_same_person_question_about_the_joined_character_is_closed(db):
    vndb, tag = twins(db)
    other = add_character(db, "店長")
    prop = Proposal(kind="identity", key=f"{vndb.id}-{other.id}", status="pending", payload={"character_ids": [vndb.id, other.id], "names": [vndb.name_jp, "店長"]}, note="")
    db.add(prop)
    db.flush()
    merge_twins(db)
    assert prop.status == "declined"


@pytest.mark.parametrize("fields", [{"user_edited_fields": ["notes"]}, {"vndb_char_id": None}, {"given": "Julie"}])
def test_a_character_the_owner_edited_or_another_person_is_not_joined(db, fields):
    twins(db, **fields)
    assert merge_twins(db) == [] and db.query(Character).count() == 2


def test_a_vndb_character_with_lines_is_not_joined(db):
    twins(db)
    spoken(db, "珠莉")
    assert merge_twins(db) == []


def test_two_speakers_of_one_name_are_not_joined(db):
    twins(db)
    auto(db, "白瀬 樹里", "Shirase Juri")
    spoken(db, "白瀬 樹里")
    assert merge_twins(db) == []


# --- a tag that names the person and what the box shows


@pytest.fixture
def cast(db):
    person(db, "白瀬 珠莉", "Shirase", "Juri", aliases=["珠莉", "ジョー"])
    return db


def box(db, tag: str) -> tuple[str, str]:
    c = db.query(Character).filter_by(name_jp=tag).one()
    return c.given_en, c.speaker_en


@pytest.mark.parametrize("shown, english", [("？？？", "???"), ("白瀬", "Shirase"), ("白瀬さん", "Shirase-san")])
def test_the_box_shows_the_second_half_when_the_app_knows_its_english(cast, shown, english):
    auto(cast, f"珠莉／{shown}", f"Juri/{shown}")
    assert name_boxes(cast, "siglus", {}) == [(f"珠莉／{shown}", english)]
    assert box(cast, f"珠莉／{shown}") == ("Juri", english)
    assert open_boxes(cast, "siglus") == {} and name_boxes(cast, "siglus", {}) == []


def test_a_box_word_the_app_does_not_know_waits_for_an_answer(cast):
    auto(cast, "珠莉／少女", "Juri/Girl")
    auto(cast, "珠莉／ジョー", "Juri")  # an alias: its holder's name is not what the box shows
    assert name_boxes(cast, "siglus", {}) == []
    assert list(open_boxes(cast, "siglus")) == ["少女", "ジョー"]
    assert name_boxes(cast, "siglus", {"少女": "Girl", "ジョー": "Joe"}) == [("珠莉／少女", "Girl"), ("珠莉／ジョー", "Joe")]
    assert box(cast, "珠莉／少女") == ("Juri", "Girl")
    assert cast.query(Character).filter_by(name_jp="珠莉／少女").one().auto_named


def test_the_glossary_decides_a_box_word(cast):
    cast.add(GlossaryEntry(source_term="少女", target_term="Young Lady"))
    auto(cast, "珠莉／少女", "Juri/Girl")
    assert name_boxes(cast, "siglus", {}) == [("珠莉／少女", "Young Lady")]


@pytest.mark.parametrize("name", ["Nazoko", "Nazoko/Girl"])
def test_a_person_nobody_knows_keeps_the_name_and_gets_the_box(cast, name):
    auto(cast, "謎子／少女", name)
    name_boxes(cast, "siglus", {"少女": "Girl"})
    assert box(cast, "謎子／少女") == ("Nazoko", "Girl")


@pytest.mark.parametrize("engine, fields", [("kirikiri", {}), ("siglus", {"user_edited_fields": ["given_en"]}), ("siglus", {"auto_named": False})])
def test_another_engine_and_the_owner_s_names_are_left_alone(cast, engine, fields):
    auto(cast, "珠莉／少女", "Juri/Girl", **fields)
    assert open_boxes(cast, engine) == {} and name_boxes(cast, engine, {"少女": "Girl"}) == []


# --- a name with an honorific


def test_a_dropped_honorific_comes_back(cast):
    auto(cast, "珠莉さん", "Juri")
    assert keep_honorifics(cast) == [("珠莉さん", "Juri-san")]
    assert box(cast, "珠莉さん") == ("Juri-san", "")
    assert keep_honorifics(cast) == []


@pytest.mark.parametrize("tag, english", [("珠莉さん", "Ms. Juri"), ("片桐さん", "Katagiri"), ("お客さん", "Customer"), ("珠莉姉", "Juri")])
def test_a_name_that_says_more_or_a_word_that_is_no_known_name_stays(cast, tag, english):
    auto(cast, tag, english)
    assert keep_honorifics(cast) == []


def test_a_role_is_no_name_to_put_an_honorific_on(db):
    auto(db, "店員", "Clerk")
    auto(db, "店員さん", "Clerk")
    assert keep_honorifics(db) == []


def test_the_owner_s_name_keeps_its_form(cast):
    auto(cast, "珠莉さん", "Juri", user_edited_fields=["given_en"])
    assert keep_honorifics(cast) == []
