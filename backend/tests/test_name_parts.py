from app.characters import name_part_english
from app.db.models import Character


def arisa():
    return Character(name_jp="鷺澤 有里咲", family_en="Sagisawa", given_en="Arisa", name_en="Sagisawa Arisa",
                     aliases=["有里咲", "鷺澤有里咲", "ありさっち"])


def test_the_given_part_expects_the_given_name():
    assert name_part_english(arisa(), "有里咲") == "Arisa"


def test_the_family_part_expects_the_family_name():
    assert name_part_english(arisa(), "鷺澤") == "Sagisawa"


def test_the_whole_name_with_or_without_the_space_expects_the_full_name():
    assert name_part_english(arisa(), "鷺澤有里咲") == "Sagisawa Arisa"
    assert name_part_english(arisa(), "鷺澤 有里咲") == "Sagisawa Arisa"


def test_a_nickname_alias_is_not_name_checked():
    assert name_part_english(arisa(), "ありさっち") is None


def test_a_key_that_is_not_this_character_gives_none():
    assert name_part_english(arisa(), "二乃") is None


def test_a_one_part_name_expects_its_english():
    assert name_part_english(Character(name_jp="一登", name_en="Ichito", aliases=[]), "一登") == "Ichito"


def test_a_full_width_space_splits_the_name():
    c = Character(name_jp="鷺澤　有里咲", family_en="Sagisawa", given_en="Arisa", name_en="Sagisawa Arisa", aliases=[])
    assert name_part_english(c, "有里咲") == "Arisa"


def test_no_english_gives_none():
    assert name_part_english(Character(name_jp="鷺澤 有里咲", name_en="", family_en="", given_en="", aliases=[]), "有里咲") is None
