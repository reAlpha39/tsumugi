"""A short term that nearly always stands inside one longer phrase (大塔 in 星の大塔) is asked as the phrase."""

import pytest

from app.db.models import GlossaryEntry, Proposal
from app.proposals import accept, rollback
from app.translation.candidates import find_candidates
from app.translation.long_phrases import lengthen_entries
from tests.fixtures import SAMPLE_CONFIG
from tests.prepare_helpers import add_character, add_lines, glossary_proposal


def rows(phrase: int, bare: int, lead: str = "星の") -> list[tuple[str, str, None]]:
    texts = [f"{lead}大塔へ{i}" for i in range(phrase)] + [f"あの、大塔だ{i}" for i in range(bare)]
    return [("a.ks", text, None) for text in texts]


def found(lines, **kw):
    return {c.term: c.count for c in find_candidates(lines, SAMPLE_CONFIG, kw.pop("is_name", lambda t: False), kw.pop("skip", set()), **kw)[0]}


def test_the_phrase_is_asked_in_place_of_the_term_it_nearly_always_holds(db):
    lines = add_lines(db, rows(24, 8))
    assert found(lines, lengthen=True) == {"星の大塔": 24}
    assert found(lines) == {"大塔": 32}  # the audit and the Context evidence count terms as they are


@pytest.mark.parametrize("phrase, bare", [(23, 8), (19, 0)])
def test_a_term_with_other_uses_or_few_lines_stays_as_it_is(db, phrase, bare):
    assert "大塔" in found(add_lines(db, rows(phrase, bare)), lengthen=True)


def test_a_term_led_by_a_person_s_name_stays_as_it_is(db):
    lines = add_lines(db, rows(24, 0, "桜井の"))
    assert found(lines, lengthen=True, is_name=lambda t: t == "桜井") == {"大塔": 24}


def test_a_phrase_the_project_already_holds_is_not_asked_again(db):
    assert found(add_lines(db, rows(24, 0)), lengthen=True, skip={"星の大塔"}) == {}


def judged(db, term="大塔", verdict="accept", **payload) -> Proposal:
    fields = {"english": "Star Tower", "kind": "fixed", "category": "location", "entry_note": "", **payload}
    prop = glossary_proposal(db, term, judged={"verdict": verdict}, **fields)
    accept(db, prop)
    return prop


def entry_terms(db):
    return sorted(e.source_term for e in db.query(GlossaryEntry))


def test_an_entry_the_judge_accepted_takes_the_phrase_and_can_still_be_rolled_back(db):
    add_lines(db, rows(24, 0))
    prop = judged(db)
    assert lengthen_entries(db, SAMPLE_CONFIG) == [("大塔", "星の大塔")]
    assert entry_terms(db) == ["星の大塔"] and prop.key == "星の大塔"
    assert lengthen_entries(db, SAMPLE_CONFIG) == []
    rollback(db, prop)
    assert entry_terms(db) == []


def test_an_entry_the_owner_decided_stays(db):
    add_lines(db, rows(24, 0))
    judged(db, verdict="flag")  # flagged, so the owner pressed Accept
    assert lengthen_entries(db, SAMPLE_CONFIG) == []
    assert entry_terms(db) == ["大塔"]


def test_an_entry_the_owner_edited_stays(db):
    add_lines(db, rows(24, 0))
    judged(db)
    db.query(GlossaryEntry).one().target_term = "Great Tower"
    assert lengthen_entries(db, SAMPLE_CONFIG) == []


@pytest.mark.parametrize("held", ["entry", "proposal"])
def test_a_phrase_that_is_already_there_stops_the_change(db, held):
    add_lines(db, rows(24, 0))
    judged(db)
    if held == "entry":
        db.add(GlossaryEntry(source_term="星の大塔", target_term="Tower of Stars"))
    else:
        db.add(Proposal(kind="glossary", key="星の大塔", status="rejected", payload={}, note=""))
    db.flush()
    assert lengthen_entries(db, SAMPLE_CONFIG) == []


def test_a_person_s_name_before_the_term_leaves_the_entry(db):
    add_character(db, "桜井 遥", name_en="Sakurai Haruka")
    add_lines(db, rows(24, 0, "桜井の"))
    judged(db)
    assert lengthen_entries(db, SAMPLE_CONFIG) == []
