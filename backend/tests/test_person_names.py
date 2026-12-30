from types import SimpleNamespace

import pytest

from app.db.models import Character
from app.person_names import (
    all_owners,
    expected_english,
    is_group,
    name_kind,
    name_part,
    name_term_filter,
    nickname_owners,
    owners,
    owners_of,
    rename_updates,
    strip_honorifics,
)


def _char(
    id: int, name_jp: str, family: str = "", given: str = "", aliases: list[str] | None = None, name_en: str | None = None
) -> Character:
    full = f"{family} {given}".strip() if name_en is None else name_en
    return Character(id=id, name_jp=name_jp, family_en=family, given_en=given, name_en=full, aliases=aliases or [])


def _entry(term: str, character_id: int | None = None) -> SimpleNamespace:
    # GlossaryEntry gains character_id in Task 2; these functions read only source_term and character_id.
    return SimpleNamespace(source_term=term, character_id=character_id)


AKARI = _char(1, "白河 灯莉", "Shirakawa", "Akari")
NINO = _char(2, "常坂 二乃", "Tokisaka", "Nino")
GEN = _char(3, "常坂 元", "Tokisaka", "Gen")
YUKINA = _char(4, "常坂 雪那", "Tokisaka", "Yukina", ["雪"])
ICHITO = _char(5, "一登", "", "Ichito")
ANOA = _char(6, "八坂 愛乃亜", "Yasaka", "Anoa")
GROUP = _char(7, "一登・二乃・愛乃亜")
NICOLA = _char(8, "ニコラ・ケフェウス", "", "Nicola Cepheus", name_en="Nicola Cepheus")  # as VNDB stores it
ALL = [AKARI, NINO, GEN, YUKINA, ICHITO, ANOA, GROUP, NICOLA]


def test_name_parts_and_full_name_belong_to_their_character():
    assert owners("灯莉", ALL) == [AKARI]
    assert owners("白河灯莉", ALL) == [AKARI]
    assert name_part(AKARI, "灯莉") == "given"
    assert name_part(AKARI, "白河") == "family"
    assert expected_english(AKARI, "白河灯莉") == "Shirakawa Akari"
    assert name_kind(_entry("灯莉"), ALL) == "name"


def test_shared_surname_has_every_holder_as_owner():
    assert owners("常坂", ALL) == [NINO, GEN, YUKINA]


def test_honorific_form_is_address_and_one_char_stem_needs_a_suffix():
    assert owners("元さん", ALL) == [GEN]
    assert name_kind(_entry("元さん"), ALL) == "address"
    assert owners("元", ALL) == []


def test_new_matching_suffixes_count():
    assert owners("雪姉", ALL) == [YUKINA]
    assert owners("雪ちゃんさん", ALL) == [YUKINA]  # repeated suffixes come off, longest first


def test_a_bare_honorific_is_not_a_name():
    assert owners("さん", ALL) == []


def test_group_speaker_never_owns():
    assert is_group(GROUP, ALL) is True
    assert is_group(ICHITO, ALL) is False
    assert owners("一登", ALL) == [ICHITO]
    assert owners("一登・二乃・愛乃亜", ALL) == []


def test_middle_dot_single_person_is_not_a_group():
    assert is_group(NICOLA, ALL) is False
    assert owners("ニコラ", ALL) == [NICOLA]
    assert name_part(NICOLA, "ニコラ") is None
    assert expected_english(NICOLA, "ニコラ") == "Nicola"
    assert expected_english(NICOLA, "ケフェウス") == "Cepheus"
    assert name_part(NICOLA, "ニコラ・ケフェウス") == "full"
    assert expected_english(NICOLA, "ニコラ・ケフェウス") == "Nicola Cepheus"


def test_link_overrides_matching_and_unmatched_term_is_nickname():
    linked = _entry("いっくん", ICHITO.id)
    assert owners_of(linked, ALL) == [ICHITO]
    assert name_kind(linked, ALL) == "nickname"
    assert owners_of(_entry("いっくん"), ALL) == []
    assert owners_of(_entry("一登", 999), ALL) == [ICHITO]  # a link to a character not in the list is ignored


def test_one_part_name_maps_to_given():
    assert name_part(ICHITO, "一登") == "given"
    assert expected_english(ICHITO, "一登") == "Ichito"


def test_alias_and_missing_english_have_no_expected_english():
    assert name_part(YUKINA, "雪") is None
    assert expected_english(YUKINA, "雪") is None
    assert expected_english(GROUP, "一登・二乃・愛乃亜") is None  # no English set


def test_middle_dot_part_has_no_english_when_the_word_count_differs():
    nicola = _char(9, "ニコラ・ケフェウス", name_en="Nicola")
    assert expected_english(nicola, "ニコラ") is None
    assert expected_english(nicola, "ニコラ・ケフェウス") == "Nicola"


def test_a_term_that_is_an_alias_ending_in_a_suffix_character_matches_itself():
    sensei = _char(9, "保健室の先生", aliases=["保健の先生"])
    assert owners("保健の先生", [sensei]) == [sensei]
    assert owners("保健の先生", [sensei, AKARI]) == [sensei]


def test_owners_of_reads_a_real_glossary_entry():
    from app.db.models import GlossaryEntry
    linked = GlossaryEntry(source_term="いっくん", target_term="Ikkun", category="person", character_id=ICHITO.id)
    assert owners_of(linked, ALL) == [ICHITO]
    assert owners_of(GlossaryEntry(source_term="灯莉", target_term="Akari", category="person"), ALL) == [AKARI]


# --- rename updates (need a database) ---

from app.characters import apply_english_name  # noqa: E402
from app.db.models import GlossaryEntry  # noqa: E402
from app.person_names import RowUpdate, apply_rename_updates, rename_updates  # noqa: E402


def _seed(db, characters, rows):
    for c in characters:
        db.add(Character(name_jp=c.name_jp, family_en=c.family_en, given_en=c.given_en, name_en=c.name_en, aliases=c.aliases))
    db.flush()
    for term, english in rows:
        db.add(GlossaryEntry(source_term=term, target_term=english, category="person"))
    db.commit()


def _by_term(db, term):
    return db.query(GlossaryEntry).filter_by(source_term=term).one()


def test_rename_offers_parts_full_name_and_address_but_not_nicknames(db):
    _seed(db, [_char(1, "常坂 一登", "Tokisaka", "Ichito", ["いっくん"])],
          [("一登", "Ichito"), ("常坂一登", "Tokisaka Ichito"), ("一登くん", "Ichito-kun"), ("いっくん", "Ikkun")])
    character = db.query(Character).one()
    updates = rename_updates(db, character, "Tokisaka", "Kazuto")
    assert [(u.source_term, u.old, u.new, u.owners, u.ticked) for u in updates] == [
        ("一登", "Ichito", "Kazuto", 1, True),
        ("常坂一登", "Tokisaka Ichito", "Tokisaka Kazuto", 1, True),
        ("一登くん", "Ichito-kun", "Kazuto-kun", 1, True),
    ]
    assert all(isinstance(u, RowUpdate) for u in updates)
    assert db.query(Character).count() == 1  # the detached copy never reaches the session


def test_shared_surname_is_offered_unticked(db):
    _seed(db, [_char(1, "常坂 一登", "Tokisaka", "Ichito"), _char(2, "常坂 二乃", "Tokisaka", "Nino")], [("常坂", "Tokisaka")])
    character = db.query(Character).filter_by(name_jp="常坂 一登").one()
    [update] = rename_updates(db, character, "Tokisaki", "Ichito")
    assert (update.new, update.owners, update.ticked) == ("Tokisaki", 2, False)


def test_customised_address_row_is_not_offered(db):
    _seed(db, [_char(1, "一登", "", "Ichito")], [("一登くん", "Kazu-kun")])
    assert rename_updates(db, db.query(Character).one(), "", "Kazuto") == []


def test_unchanged_rows_are_not_offered(db):
    _seed(db, [_char(1, "常坂 一登", "Tokisaka", "Ichito")], [("一登", "Ichito"), ("一登くん", "Ichito-kun")])
    assert rename_updates(db, db.query(Character).one(), "Tokisaki", "Ichito") == []


def test_middle_dot_name_parts_are_not_offered(db):
    _seed(db, [_char(1, "ニコラ・ケフェウス", "", "Nicola Cepheus", name_en="Nicola Cepheus")], [("ニコラ", "Nicola")])
    assert rename_updates(db, db.query(Character).one(), "", "Nikola Cepheus") == []


def test_apply_writes_only_the_ticked_rows(db):
    _seed(db, [_char(1, "常坂 一登", "Tokisaka", "Ichito")], [("一登", "Ichito"), ("一登くん", "Ichito-kun")])
    character = db.query(Character).one()
    terms = apply_rename_updates(db, character, "Tokisaka", "Kazuto", [_by_term(db, "一登くん").id, 9999])
    db.commit()
    assert terms == ["一登くん"]
    assert (_by_term(db, "一登").target_term, _by_term(db, "一登くん").target_term) == ("Ichito", "Kazuto-kun")
    assert character.given_en == "Ichito"  # the character itself is the caller's to write


def test_apply_english_name_helper_is_what_the_copy_uses():
    probe = SimpleNamespace(name_jp="常坂 一登", family_en="Tokisaka", given_en="Ichito", name_en="Tokisaka Ichito")
    apply_english_name(probe, family_en="Tokisaka", given_en="Kazuto")
    assert probe.name_en == "Tokisaka Kazuto"


# --- tagging existing rows ---

from app.db.models import Proposal  # noqa: E402
from app.person_names import tag_person_rows  # noqa: E402


def test_tag_person_rows_only_touches_matching_other_rows(db):
    db.add_all([Character(name_jp="白河 灯莉", family_en="Shirakawa", given_en="Akari", name_en="Shirakawa Akari"),
                Character(name_jp="常坂 元", family_en="Tokisaka", given_en="Gen", name_en="Tokisaka Gen")])
    db.add_all([GlossaryEntry(source_term=t, target_term=e, category=c, notes="n")
                for t, e, c in [("灯莉", "Akari", "other"), ("元さん", "Gen-san", "other"), ("由岐子", "Yukiko", "other"),
                                ("師匠", "Master", "other"), ("香々見島", "Kagami Island", "location")]])
    db.commit()
    assert tag_person_rows(db) == (2, 0)
    db.commit()
    rows = {e.source_term: (e.category, e.target_term, e.notes) for e in db.query(GlossaryEntry)}
    assert rows == {"灯莉": ("person", "Akari", "n"), "元さん": ("person", "Gen-san", "n"), "由岐子": ("other", "Yukiko", "n"),
                    "師匠": ("other", "Master", "n"), "香々見島": ("location", "Kagami Island", "n")}


def test_tag_person_rows_tags_open_proposals(db):
    db.add(Character(name_jp="白河 灯莉", family_en="Shirakawa", given_en="Akari", name_en="Shirakawa Akari"))
    db.add_all([Proposal(kind="glossary", key="灯莉", status="pending", payload={"english": "Akari", "category": "other"}),
                Proposal(kind="glossary", key="白河", status="flagged", payload={"english": "Shirakawa", "category": "other"}),
                Proposal(kind="glossary", key="灯莉さん", status="accepted", payload={"english": "Akari-san", "category": "other"}),
                Proposal(kind="glossary", key="師匠", status="pending", payload={"english": "Master", "category": "other"})])
    db.commit()
    assert tag_person_rows(db) == (0, 2)
    db.commit()
    got = {p.key: p.payload["category"] for p in db.query(Proposal)}
    assert got == {"灯莉": "person", "白河": "person", "灯莉さん": "other", "師匠": "other"}


TERM_CAST = [
    _char(1, "常坂 二乃", "Tokisaka", "Nino"),
    _char(2, "常坂 一登", "Tokisaka", "Ichito"),
    _char(3, "八坂 愛乃亜", "Yasaka", "Anoa"),
    _char(4, "一登・二乃・愛乃亜"),
    _char(5, "由岐子", "", "Yukiko"),
]


def test_name_term_filter_keeps_shared_surnames_and_family_compounds():
    drop = name_term_filter(TERM_CAST)
    assert not drop("常坂")  # two Tokisakas: shared
    assert not drop("常坂家")  # starts with a family part
    assert not drop("八坂家")  # one Yasaka, still a family compound
    assert drop("八坂")  # one owner: covered
    assert drop("常坂さん")  # address form of a shared surname
    assert drop("一登くん")  # address form
    assert drop("常坂一登")  # full name, one owner
    assert drop("一登達")  # contains a given name, not a family start
    assert drop("由岐子")  # one owner
    assert not drop("学園")  # no name


def test_name_term_filter_drops_family_plus_given_name_of_a_given_name_only_character():
    drop = name_term_filter([_char(1, "常坂 二乃", "Tokisaka", "Nino"), _char(2, "一登", "", "Ichito")])
    assert drop("常坂一登")  # not an owner (一登 has no family part), but 一登 follows the family part
    assert not drop("常坂家")


def test_name_term_filter_ignores_group_speakers():
    drop = name_term_filter(TERM_CAST)
    assert drop("一登")  # one owner: 常坂 一登; the group speaker is not a second owner


TSUKIKO = _char(11, "久保寺 月子", "Kubodera", "Tsukiko", ["久保寺", "月子", "久保寺月子"])
NANA = _char(12, "深山 ナナ", "Miyama", "Nana")
NANA_TSUKIKO = _char(13, "ナナ・月子")
TSUKIKO_MOTHER = Character(id=14, name_jp="月子の母", given_en="Tsukiko's Mother", name_en="Tsukiko's Mother",
                           aliases=[], auto_named=True, user_edited_fields=[], family_en="")
KIN_CAST = [TSUKIKO, NANA, NANA_TSUKIKO, TSUKIKO_MOTHER]


def _described(id: int, name_jp: str) -> Character:
    return Character(id=id, name_jp=name_jp, given_en=name_jp, name_en=name_jp, aliases=[], auto_named=True,
                     user_edited_fields=[], family_en="")


def test_a_role_tag_covers_its_own_word_and_no_longer_one():
    drop = name_term_filter([AKARI, _described(20, "子鹿"), _described(21, "イブ")])
    assert not drop("子鹿商店")  # a shop, not the fawn that speaks
    assert not drop("ダイブ")
    assert drop("子鹿") and drop("子鹿さん") and drop("イブさん")
    assert drop("灯莉達")  # a person's name still covers the words that hold it


def test_a_tag_the_owner_edited_is_a_name_again():
    fawn = _described(20, "子鹿")
    fawn.user_edited_fields = ["name_en"]
    assert name_term_filter([fawn])("子鹿商店")


def test_a_family_part_before_a_role_tag_is_still_a_name():
    drop = name_term_filter([NINO, _described(20, "一登")])  # 一登 was named from a one-word tag
    assert drop("常坂一登") and not drop("常坂家")


def test_kinship_suffixes_strip():
    assert strip_honorifics("月ねえ") == ("月", "ねえ")
    assert strip_honorifics("月ねえちゃん") == ("月", "ねえちゃん")
    assert strip_honorifics("雪姉ちゃん") == ("雪", "姉ちゃん")
    assert strip_honorifics("麦にーちゃん") == ("麦", "にーちゃん")


def test_a_shortened_given_name_has_its_one_owner():
    assert nickname_owners("月ねえ", KIN_CAST) == [TSUKIKO]
    assert owners("月ねえ", KIN_CAST) == []
    assert all_owners("月ねえ", KIN_CAST) == [TSUKIKO]


def test_a_one_part_name_owns_its_nickname():
    solo = _char(16, "月子", "", "Tsukiko")
    assert nickname_owners("月ねえ", [solo]) == [solo]


def test_a_stem_two_given_names_share_has_no_owner():
    assert nickname_owners("月ねえ", [*KIN_CAST, _char(15, "久保寺 月美", "Kubodera", "Tsukimi")]) == []


@pytest.mark.parametrize("term", ["月", "つきねえ", "月子ねえ", "久ねえ"])
def test_no_nickname_owner_without_suffix_kanji_stem_shorter_given_name(term):
    assert nickname_owners(term, KIN_CAST) == []


def test_everyday_words_with_an_honorific_own_nothing():
    cast = [_char(21, "神崎 真", "Kanzaki", "Makoto"), _described(22, "主人公"), _described(23, "母親")]
    assert [nickname_owners(t, cast) for t in ("神様", "主君", "母さん")] == [[], [], []]


def test_owners_of_links_an_unlinked_nickname_row():
    assert owners_of(_entry("月ねえ"), KIN_CAST) == [TSUKIKO]


def test_a_shortened_name_row_is_a_nickname_and_stays_a_scan_candidate():
    assert name_kind(_entry("月ねえ"), KIN_CAST) == "nickname"
    drop = name_term_filter(KIN_CAST)
    assert not drop("月ねえ") and drop("月子ねえ")
    assert name_kind(_entry("月子ねえ"), KIN_CAST) == "address"


def test_a_renamed_character_leaves_its_nickname_row_alone(db):
    from app.db.models import GlossaryEntry
    tsukiko = Character(name_jp="久保寺 月子", family_en="Kubodera", given_en="Tsukiko", name_en="Kubodera Tsukiko")
    db.add_all([tsukiko, GlossaryEntry(source_term="月ねえ", target_term="Tsuki-nee", category="person")])
    db.flush()
    assert rename_updates(db, tsukiko, "Kubodera", "Tsukino") == []


def test_owners_of_with_precomputed_keys_agrees_without_them():
    from app.person_names import name_key_map

    keys = name_key_map(ALL)
    for entry in (_entry("一登"), _entry("元さん"), _entry("ニコラ"), _entry("一登・二乃", 3), _entry("誰か")):
        assert owners_of(entry, ALL, keys) == owners_of(entry, ALL)
