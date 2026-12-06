from app.db.models import Character, Proposal
from app.translation.name_conflicts import Reading, conflict_reason, find_conflicts, first_conflict, project_readings


def R(key, english, pid=None, name=True):
    return Reading(key, english, pid, is_name=name)


def test_a_short_name_missing_from_the_longer_english_conflicts():
    short, long = R("一登", "Kazuto", 1), R("常坂一登", "Ichito Tokisaka", 2)
    assert find_conflicts([short, long]) == [(short, long)]


def test_a_name_inside_a_word_is_not_a_word_start():
    assert len(find_conflicts([R("愛乃亜", "Anoa", 1), R("愛乃亜さん", "Menoa-san", 2)])) == 1


def test_a_kana_name_inside_a_longer_kana_word_does_not_conflict():
    assert find_conflicts([R("トラ", "Tiger"), R("レストラン店員", "Restaurant Staff", 2)]) == []
    assert find_conflicts([R("ナナ", "Nana"), R("バナナ売り", "Banana Seller", 2)]) == []
    assert find_conflicts([R("みく", "Miku"), R("おみくじ係", "Fortune Clerk", 2)]) == []


def test_a_kana_name_at_a_word_edge_still_conflicts():
    assert len(find_conflicts([R("ナナ", "Nana", 1), R("深山ナナ", "Miyama Nono", 2)])) == 1
    assert len(find_conflicts([R("ニコラ", "Nicolas", 1), R("ニコラ・ケフェウス", "Nicola Cepheus", 2)])) == 1
    assert len(find_conflicts([R("トラ", "Tiger", 1), R("トラさん", "Tora-san", 2)])) == 1


def test_a_name_with_an_honorific_does_not_conflict():
    assert find_conflicts([R("二乃", "Nino"), R("二乃ちゃん", "Nino-chan", 2)]) == []


def test_a_lowercase_english_is_not_compared():
    assert find_conflicts([R("魔法使", "mage", 1), R("大魔法使", "archmage", 2)]) == []


def test_a_one_character_key_is_not_compared():
    assert find_conflicts([R("元", "Gen"), R("地元", "hometown", 2)]) == []


def test_equal_keys_are_not_compared():
    assert find_conflicts([R("一登", "Kazuto", 1), R("一登", "Ichito")]) == []


def test_the_reason_names_the_other_reading():
    assert conflict_reason(R("常坂一登", "Ichito Tokisaka")) == "name reading conflicts with 常坂一登 = Ichito Tokisaka"


def test_first_conflict_looks_both_ways():
    short, long = R("一登", "Kazuto", 1), R("常坂一登", "Ichito Tokisaka", 2)
    assert first_conflict(short, [short, long]) == long
    assert first_conflict(long, [short, long]) == short
    assert first_conflict(R("別人", "Betsu"), [short, long]) is None


def test_a_non_name_reading_is_never_the_shorter_side():
    assert find_conflicts([R("学園", "Academy", name=False), R("学園長", "Principal", 2, name=False)]) == []


def test_a_pending_new_speaker_proposal_for_a_held_key_is_not_a_reading(db):
    db.add(Character(name_jp="一登", name_en="Ichito", given_en="Ichito"))
    db.add(Proposal(kind="character", key="一登", status="pending", payload={"is_new": True, "name": "Kazuto"}))
    db.add(Proposal(kind="character", key="創眞", status="pending", payload={"is_new": True, "name": "Souma"}))
    db.flush()

    readings = project_readings(db)

    assert [r.english for r in readings if r.key == "一登"] == ["Ichito"]  # the character speaks for the key
    assert [r.english for r in readings if r.key == "創眞"] == ["Souma"]  # a key nobody holds still counts
