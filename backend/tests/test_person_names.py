from types import SimpleNamespace

from app.db.models import Character
from app.person_names import expected_english, is_group, name_kind, name_part, owners, owners_of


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
