from app.db.models import GlossaryEntry, Proposal
from app.translation.family_detect import FAMILY_KIND, propose_family_names
from tests.fixtures import SAMPLE_CONFIG
from tests.prepare_helpers import add_character, add_lines


def _lines(db, *sources):
    return add_lines(db, [("f.ks", source, None) for source in sources])


def _propose(db, lines):
    return propose_family_names(db, lines, SAMPLE_CONFIG, 1)


def _tokisaka(db):
    add_character(db, "常坂 二乃", family_en="Tokisaka", given_en="Nino", name_en="Tokisaka Nino")
    return add_character(db, "一登")


def test_full_name_in_five_lines_proposes_the_family(db):
    ichito = _tokisaka(db)
    lines = _lines(db, *["常坂一登が来た"] * 5)
    (prop,) = _propose(db, lines)
    assert prop.kind == FAMILY_KIND and prop.key == "常坂一登" and prop.status == "pending"
    assert prop.payload == {
        "character_id": ichito.id,
        "name_jp": "一登",
        "family_jp": "常坂",
        "family_en": "Tokisaka",
        "line_count": 5,
        "sample_line_ids": [line.id for line in lines],
    }
    assert prop.note == '"常坂一登" appears in 5 lines.' and prop.job_id == 1
    assert prop in db.new


def test_four_lines_propose_nothing(db):
    _tokisaka(db)
    assert _propose(db, _lines(db, *["常坂一登が来た"] * 4)) == []


def test_honorific_after_the_full_name_counts_the_line_once(db):
    _tokisaka(db)
    lines = _lines(db, *["「常坂一登君」"] * 3, *["「常坂一登」"] * 2)
    (prop,) = _propose(db, lines)
    assert prop.key == "常坂一登" and prop.payload["line_count"] == 5


def test_samples_are_the_first_five_lines_in_order(db):
    _tokisaka(db)
    lines = _lines(db, *["常坂一登と常坂一登"] * 7)
    (prop,) = _propose(db, lines)
    assert prop.payload["line_count"] == 7 and prop.payload["sample_line_ids"] == [l.id for l in lines[:5]]


def test_group_speaker_and_one_character_key_are_skipped(db):
    add_character(db, "常坂 二乃", family_en="Tokisaka")
    add_character(db, "二乃")
    add_character(db, "愛乃亜")
    add_character(db, "一登・二乃・愛乃亜")
    add_character(db, "登")
    lines = _lines(db, *["常坂一登・二乃・愛乃亜"] * 5, *["常坂登"] * 5)
    assert _propose(db, lines) == []


def test_two_families_keep_the_one_with_most_lines(db):
    add_character(db, "常坂 二乃", family_en="Tokisaka")
    add_character(db, "八坂 一花", family_en="Yasaka")
    ichito = add_character(db, "一登")
    lines = _lines(db, *["常坂一登"] * 5, *["八坂一登"] * 6)
    (prop,) = _propose(db, lines)
    assert prop.key == "八坂一登" and prop.payload["family_en"] == "Yasaka" and prop.payload["character_id"] == ichito.id


def test_unowned_person_row_is_a_family(db):
    db.add(GlossaryEntry(source_term="鷺澤", target_term="Sagisawa", category="person"))
    add_character(db, "有里咲")
    (prop,) = _propose(db, _lines(db, *["鷺澤有里咲が笑う"] * 5))
    assert prop.key == "鷺澤有里咲" and prop.payload["family_en"] == "Sagisawa"


def test_the_character_family_english_wins_over_a_person_row(db):
    add_character(db, "常坂 二乃", family_en="Tokisaka")
    db.add(GlossaryEntry(source_term="常坂", target_term="Tokizaka", category="person"))
    add_character(db, "一登")
    (prop,) = _propose(db, _lines(db, *["常坂一登"] * 5))
    assert prop.payload["family_en"] == "Tokisaka"


def test_a_person_row_without_english_is_no_family(db):
    db.add(GlossaryEntry(source_term="鷺澤", target_term="", category="person"))
    add_character(db, "有里咲")
    assert _propose(db, _lines(db, *["鷺澤有里咲"] * 5)) == []


def test_rejected_key_is_not_proposed_again(db):
    _tokisaka(db)
    db.add(Proposal(kind=FAMILY_KIND, key="常坂一登", status="rejected", payload={}))
    assert _propose(db, _lines(db, *["常坂一登"] * 5)) == []


def test_a_character_with_an_open_proposal_gets_no_second_one(db):
    ichito = _tokisaka(db)
    db.add(Proposal(kind=FAMILY_KIND, key="八坂一登", status="pending", payload={"character_id": ichito.id}))
    assert _propose(db, _lines(db, *["常坂一登"] * 5)) == []


def test_owner_edited_family_is_skipped(db):
    ichito = _tokisaka(db)
    ichito.user_edited_fields = ["family_en"]
    assert _propose(db, _lines(db, *["常坂一登"] * 5)) == []


def test_a_character_with_a_family_is_not_given_name_only(db):
    add_character(db, "常坂 二乃", family_en="Tokisaka")
    add_character(db, "一登", family_en="Kamiya")
    assert _propose(db, _lines(db, *["常坂一登"] * 5)) == []


def test_choice_lines_and_orphans_are_not_read(db):
    _tokisaka(db)
    lines = _lines(db, *["常坂一登"] * 5)
    lines[0].line_type = "choice"
    lines[1].status = "orphaned"
    assert _propose(db, lines) == []
