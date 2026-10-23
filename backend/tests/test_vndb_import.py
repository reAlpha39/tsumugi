from pathlib import Path

import httpx
import pytest

from app.characters import character_keys
from app.db.models import Character
from app.vndb import VndbCharacter, fetch_characters
from app.vndb_import import ImportCounts, _set_fields, import_characters

FIXTURE = Path(__file__).parent / "data" / "vndb_v36687_characters.json"


def _vc(cid, original, name="Name", aliases=(), description="", gender=""):
    return VndbCharacter(
        id=cid, name=name, original=original, aliases=tuple(aliases), description=description, gender=gender
    )


def _owners(db) -> dict[str, str]:
    """Every key mapped to the name_jp of its holder."""
    return {key: c.name_jp for c in db.query(Character) for key in character_keys(c)}


def _by_name(db, name_jp) -> Character:
    return db.query(Character).filter_by(name_jp=name_jp).one()


def _parts(character: Character) -> tuple[str, str]:
    return character.family_en, character.given_en


def _snapshot(db) -> dict[str, tuple]:
    return {
        c.name_jp: (c.name_en, c.family_en, c.given_en, c.aliases, c.gender, c.notes) for c in db.query(Character)
    }


def test_new_characters_are_mapped_and_resolved(db, imported_lines):
    rin_line = next(line for line in imported_lines if line.speaker_raw == "リン")
    vndb = _vc("c1", "遠坂 リン", name="Rin Tohsaka", aliases=["Rin"], description="A mage.", gender="female")

    counts = import_characters(db, [vndb])

    rin = db.query(Character).one()
    assert (rin.name_jp, rin.name_en, rin.gender, rin.notes) == ("遠坂 リン", "Rin Tohsaka", "female", "A mage.")
    assert (rin.vndb_char_id, rin.user_edited_fields, rin.personality_prompt) == ("c1", [], "")
    assert rin.aliases == ["遠坂", "リン", "遠坂リン"]  # the Latin alias is not a key
    assert counts == ImportCounts(added=1, updated=0, linked=0, skipped=0, ambiguous_keys=0, lines_resolved=1)
    assert rin_line.character_id == rin.id


def test_a_shared_family_name_goes_to_no_one(db):
    counts = import_characters(db, [_vc("c1", "八坂 可子"), _vc("c2", "八坂 愛乃亜")])

    assert _owners(db) == {
        "八坂 可子": "八坂 可子",
        "可子": "八坂 可子",
        "八坂可子": "八坂 可子",
        "八坂 愛乃亜": "八坂 愛乃亜",
        "愛乃亜": "八坂 愛乃亜",
        "八坂愛乃亜": "八坂 愛乃亜",
    }
    assert (counts.added, counts.ambiguous_keys) == (2, 1)


def test_a_duplicate_original_is_skipped_before_names_are_compared(db):
    counts = import_characters(db, [_vc("c1", "白河 灯莉"), _vc("c2", "白河 灯莉", aliases=["あかり"])])

    akari = db.query(Character).one()
    assert (counts.added, counts.skipped, counts.ambiguous_keys) == (1, 1, 0)
    assert akari.vndb_char_id == "c1"
    assert akari.aliases == ["白河", "灯莉", "白河灯莉"]  # the skipped twin brings nothing, not even an alias


@pytest.mark.parametrize("reverse", [False, True], ids=["part first", "name first"])
def test_an_original_equal_to_a_generated_key_is_its_own_name(db, reverse):
    vndb = [_vc("c1", "八坂 可子"), _vc("c2", "可子")]

    counts = import_characters(db, vndb[::-1] if reverse else vndb)

    owners = _owners(db)
    assert owners["可子"] == "可子"  # a name_jp is an identity; the part generated from 八坂 可子 is refused
    assert owners["八坂"] == owners["八坂可子"] == "八坂 可子"
    assert (counts.added, counts.skipped, counts.ambiguous_keys) == (2, 0, 1)


@pytest.mark.parametrize("reverse", [False, True], ids=["alias first", "part first"])
def test_an_alias_and_a_name_part_that_collide_go_to_neither_whatever_the_order(db, reverse):
    vndb = [_vc("c1", "西 京子", aliases=["可子"]), _vc("c2", "八坂 可子")]

    counts = import_characters(db, vndb[::-1] if reverse else vndb)

    owners = _owners(db)
    assert "可子" not in owners
    assert owners["京子"] == owners["西"] == "西 京子"
    assert owners["八坂"] == owners["八坂可子"] == "八坂 可子"
    assert (counts.added, counts.ambiguous_keys) == (2, 1)


def test_a_japanese_alias_that_two_characters_share_goes_to_neither(db):
    counts = import_characters(
        db, [_vc("c1", "山田 太郎", aliases=["タロ", "山ちゃん"]), _vc("c2", "鈴木 次郎", aliases=["タロ"])]
    )

    owners = _owners(db)
    assert "タロ" not in owners
    assert owners["山ちゃん"] == owners["太郎"] == "山田 太郎"
    assert owners["次郎"] == "鈴木 次郎"
    assert (counts.added, counts.ambiguous_keys) == (2, 1)


def test_a_missing_or_taken_original_is_skipped(db):
    db.add(Character(name_jp="凛", aliases=["リン"]))
    db.flush()

    counts = import_characters(db, [_vc("c1", None), _vc("c2", " "), _vc("c3", "リン")])

    assert (counts.added, counts.skipped) == (0, 3)
    assert db.query(Character).count() == 1


def test_the_real_d_c_5_response_imports(db):
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, content=FIXTURE.read_bytes(), headers={"content-type": "application/json"})
    )
    characters = fetch_characters("v36687", transport=transport)

    counts = import_characters(db, characters)

    owners = _owners(db)
    assert (counts.added, counts.skipped, counts.linked, counts.updated) == (17, 1, 0, 0)
    assert counts.ambiguous_keys == 2  # 八坂 and 常坂
    assert all(key in owners for key in ("杉並", "創眞", "雪姉"))
    assert "八坂" not in owners and "常坂" not in owners
    ichito = _by_name(db, "常坂 一登")
    assert "Icchan" not in ichito.aliases and "いっちゃん" in ichito.aliases
    assert ichito.name_en == "Tokisaka Ichito" and ichito.gender == "male"
    assert _parts(_by_name(db, "玖星 創眞")) == ("Kujou", "Souma")
    assert _parts(_by_name(db, "白河 灯莉")) == ("Shirakawa", "Akari")
    assert sum(1 for c in db.query(Character) if c.family_en) == 14
    assert [_parts(_by_name(db, jp)) for jp in ("杉並", "アイシア", "シャルル・マロース")] == [
        ("", "Suginami"),
        ("", "Aisia"),
        ("", "Charles Maroth"),
    ]
    assert all(c.speaker_en == "" for c in db.query(Character))  # the import leaves the speaker name to the export


def test_a_hand_made_character_is_linked_and_keeps_its_edits(db):
    db.add(Character(name_jp="玖星 創眞", name_en="Mine", given_en="Mine", user_edited_fields=["name_en"]))
    db.flush()

    counts = import_characters(
        db, [_vc("c9", "玖星 創眞", name="Kujou Souma", description="A boy.", gender="male")]
    )

    souma = db.query(Character).one()
    assert (counts.added, counts.linked, counts.updated) == (0, 1, 0)
    assert (souma.name_en, souma.gender, souma.notes) == ("Mine", "male", "A boy.")
    assert (_parts(souma), souma.speaker_en) == (("", "Mine"), "")  # the whole group stays the owner's
    assert souma.vndb_char_id == "c9" and souma.user_edited_fields == ["name_en"]
    assert souma.aliases == ["玖星", "創眞", "玖星創眞"]


def test_a_vndb_update_clears_the_automatic_mark(db):
    db.add_all(
        [
            Character(  # matched by VNDB id; the names are not the owner's
                name_jp="玖星 創眞", name_en="Old Name", family_en="Old", given_en="Name", vndb_char_id="c1",
                auto_named=True,
            ),
            Character(name_jp="鈴木 太郎", name_en="Hand", given_en="Hand", auto_named=True),  # linked by name_jp
            Character(  # the owner edited the given name: the whole group is protected
                name_jp="佐藤 花子", name_en="Mine Own", family_en="Mine", given_en="Own", vndb_char_id="c3",
                aliases=["佐藤", "花子", "佐藤花子"], user_edited_fields=["given_en"], auto_named=True,
            ),
            Character(  # already holds what VNDB gives: the mark going false is not a change
                name_jp="杉並", name_en="Suginami", given_en="Suginami", vndb_char_id="c4", auto_named=True
            ),
        ]
    )
    db.flush()

    counts = import_characters(
        db,
        [
            _vc("c1", "玖星 創眞", name="Kujou Souma"),
            _vc("c2", "鈴木 太郎", name="Taro Suzuki"),
            _vc("c3", "佐藤 花子", name="Hanako Sato"),
            _vc("c4", "杉並", name="Suginami"),
        ],
    )

    souma, taro, hanako, suginami = (_by_name(db, n) for n in ("玖星 創眞", "鈴木 太郎", "佐藤 花子", "杉並"))
    assert (souma.name_en, _parts(souma), souma.auto_named) == ("Kujou Souma", ("Kujou", "Souma"), False)
    assert (taro.vndb_char_id, taro.name_en, _parts(taro), taro.auto_named) == (
        "c2", "Taro Suzuki", ("Taro", "Suzuki"), False
    )
    assert (hanako.name_en, _parts(hanako), hanako.auto_named) == ("Mine Own", ("Mine", "Own"), True)
    assert (suginami.name_en, suginami.auto_named) == ("Suginami", False)
    # souma's names changed; hanako is protected; suginami's mark going false alone is not a change
    assert (counts.updated, counts.linked) == (1, 1)


def test_an_update_never_removes_aliases_or_characters_or_edits(db):
    import_characters(
        db,
        [
            _vc("c1", "鈴木 太郎", name="Taro", aliases=["タロちゃん"], description="old", gender="male"),
            _vc("c2", "佐藤 花子", name="Hanako"),
        ],
    )
    taro = _by_name(db, "鈴木 太郎")
    taro.notes, taro.user_edited_fields, taro.personality_prompt = "Mine", ["notes"], "Shy."
    db.flush()

    counts = import_characters(db, [_vc("c1", "鈴木 太郎", name="Taro S.", description="new", gender="non-binary")])

    taro = _by_name(db, "鈴木 太郎")
    assert (counts.added, counts.updated, counts.linked, counts.skipped) == (0, 1, 0, 0)
    assert (taro.name_en, taro.gender, taro.notes) == ("Taro S.", "non-binary", "Mine")
    assert "タロちゃん" in taro.aliases  # VNDB dropped it; it stays
    assert taro.user_edited_fields == ["notes"] and taro.personality_prompt == "Shy."
    hanako = _by_name(db, "佐藤 花子")  # absent from the second list; untouched
    assert (hanako.name_en, hanako.vndb_char_id) == ("Hanako", "c2")


def test_a_repeated_import_changes_nothing(db):
    vndb = [_vc("c1", "鈴木 太郎", aliases=["タロちゃん"], gender="male"), _vc("c2", "杉並")]
    import_characters(db, vndb)
    before = _snapshot(db)

    counts = import_characters(db, vndb)

    assert counts == ImportCounts(added=0, updated=0, linked=0, skipped=0, ambiguous_keys=0, lines_resolved=0)
    assert before == _snapshot(db)


def test_an_existing_key_is_not_taken(db):
    db.add(Character(name_jp="凛", aliases=["可子"]))  # a manual alias that the import would also generate
    db.flush()

    counts = import_characters(db, [_vc("c1", "八坂 可子")])

    owners = _owners(db)
    assert owners["可子"] == "凛"
    assert owners["八坂"] == owners["八坂可子"] == "八坂 可子"
    assert (counts.added, counts.ambiguous_keys) == (1, 1)


def test_name_en_loses_brackets_and_line_breaks(db):
    import_characters(db, [_vc("c1", "遠坂 リン", name=" Rin [Tohsaka]\r\n")])

    assert db.query(Character).one().name_en == "Rin Tohsaka"


def test_name_en_loses_the_other_line_separators_too(db):
    import_characters(db, [_vc("c1", "遠坂 リン", name="Ri\u2028n Tohsa\x85ka")])

    rin = db.query(Character).one()
    assert (rin.name_en, _parts(rin)) == ("Rin Tohsaka", ("Rin", "Tohsaka"))


def test_name_en_loses_the_japanese_brackets_too(db):
    import_characters(db, [_vc("c1", "遠坂 リン", name="Rin】Q【")])

    assert db.query(Character).one().name_en == "RinQ"


def test_the_english_name_is_split_into_family_and_given(db):
    import_characters(db, [_vc("c1", "玖星 創眞", name="Kujou Souma"), _vc("c2", "白河　灯莉", name="Shirakawa Akari")])

    souma, akari = _by_name(db, "玖星 創眞"), _by_name(db, "白河　灯莉")
    assert (souma.name_en, _parts(souma), souma.speaker_en) == ("Kujou Souma", ("Kujou", "Souma"), "")
    assert (akari.name_en, _parts(akari), akari.speaker_en) == ("Shirakawa Akari", ("Shirakawa", "Akari"), "")  # U+3000


def test_names_that_do_not_line_up_go_whole_into_the_given_name(db):
    import_characters(
        db,
        [
            _vc("c1", "杉並", name="Suginami"),
            _vc("c2", "シャルル・マロース", name="Charles Maroth"),
            _vc("c3", "三 四 五", name="Three Four Five"),
            _vc("c4", "鈴木 太郎", name="Taro Suzuki Junior"),
        ],
    )

    got = {c.name_jp: (c.name_en, *_parts(c)) for c in db.query(Character)}
    assert got["杉並"] == ("Suginami", "", "Suginami")
    assert got["シャルル・マロース"] == ("Charles Maroth", "", "Charles Maroth")
    assert got["三 四 五"] == ("Three Four Five", "", "Three Four Five")  # three parts in both names
    assert got["鈴木 太郎"] == ("Taro Suzuki Junior", "", "Taro Suzuki Junior")  # three parts on one side only


def test_a_missing_original_gives_the_whole_name_as_given():
    hanako = Character(name_jp="佐藤 花子", user_edited_fields=[])  # import_characters skips such a VNDB entry

    assert _set_fields(hanako, _vc("c1", None, name="Hanako Sato")) is True

    assert (hanako.name_en, _parts(hanako)) == ("Hanako Sato", ("", "Hanako Sato"))


def test_forbidden_characters_are_removed_from_the_parts(db):
    import_characters(
        db,
        [
            _vc("c1", "遠坂 リン", name="Rin [Tohsaka]"),
            _vc("c2", "鈴木 太郎", name="Taro【Suzuki】"),
            _vc("c3", "佐藤 花子", name="[Hanako]\r\n"),
            _vc("c4", "高橋 次郎", name=" Jiro\r\nTakahashi "),
        ],
    )

    got = {c.name_jp: (c.name_en, *_parts(c)) for c in db.query(Character)}
    assert got["遠坂 リン"] == ("Rin Tohsaka", "Rin", "Tohsaka")
    assert got["鈴木 太郎"] == ("TaroSuzuki", "", "TaroSuzuki")  # one word once the brackets are gone
    assert got["佐藤 花子"] == ("Hanako", "", "Hanako")
    assert got["高橋 次郎"] == ("JiroTakahashi", "", "JiroTakahashi")  # the line break goes before the name is split
    assert all(not any(ch in value for ch in "[]【】\r\n") for fields in got.values() for value in fields)


@pytest.mark.parametrize("edited", ["name_en", "family_en", "given_en"])
def test_an_edit_to_any_name_field_protects_all_three(db, edited):
    import_characters(db, [_vc("c1", "玖星 創眞", name="Kujou Souma")])
    souma = _by_name(db, "玖星 創眞")
    souma.name_en, souma.family_en, souma.given_en = "Mine Own", "Mine", "Own"
    souma.user_edited_fields = [edited]
    db.flush()

    counts = import_characters(db, [_vc("c1", "玖星 創眞", name="Other Person")])

    souma = _by_name(db, "玖星 創眞")
    assert (souma.name_en, souma.family_en, souma.given_en) == ("Mine Own", "Mine", "Own")
    assert (counts.added, counts.updated) == (0, 0)


def test_an_unedited_character_gets_its_parts_on_update_and_a_repeat_changes_nothing(db):
    db.add(
        Character(
            name_jp="玖星 創眞",
            name_en="Kujou Souma",  # saved by an older build: a name and no parts
            aliases=["玖星", "創眞", "玖星創眞"],
            user_edited_fields=[],
            vndb_char_id="c1",
        )
    )
    db.flush()
    vndb = [_vc("c1", "玖星 創眞", name="Kujou Souma")]

    first = import_characters(db, vndb)

    souma = db.query(Character).one()
    assert (souma.name_en, _parts(souma), souma.speaker_en) == ("Kujou Souma", ("Kujou", "Souma"), "")
    assert (first.added, first.updated) == (0, 1)  # the parts alone are the change
    assert import_characters(db, vndb).updated == 0
