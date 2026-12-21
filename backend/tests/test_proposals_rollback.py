import pytest

from app.db.models import Character, GlossaryEntry, GlossaryForm, Line, Project, TermNote
from app.proposals import ProposalConflict, accept, reject, rollback
from tests.prepare_helpers import add_character, add_speaker_lines, glossary_proposal
from tests.test_proposals_setup import character_proposal, style_proposal


def test_rollback_deletes_the_glossary_entry_and_puts_the_proposal_back_to_pending(db):
    p = glossary_proposal(db, "秤事")
    accept(db, p, {"english": "Hakarigoto"})
    rollback(db, p)
    assert db.query(GlossaryEntry).count() == 0
    assert (p.status, p.payload["english"]) == ("pending", "Hakarigoto")


def test_rolling_back_a_glossary_proposal_removes_its_pending_forms_and_notes(db):
    p = glossary_proposal(db, "秤事", kind="flexible")
    accept(db, p)
    entry = db.query(GlossaryEntry).one()
    line = add_speaker_lines(db, "愛乃亜", 1)[0]
    db.add(GlossaryForm(entry_id=entry.id, text="Hakarigoto", when_note="boasting", status="pending", origin="fluency"))
    db.add(TermNote(entry_id=entry.id, line_id=line.id, note="boast"))
    db.flush()
    rollback(db, p)
    assert db.query(GlossaryForm).count() == db.query(TermNote).count() == db.query(GlossaryEntry).count() == 0


def test_rollback_keeps_an_entry_the_glossary_held_before_the_accept(db):
    db.add(GlossaryEntry(source_term="秤事", target_term="Hyouji"))
    p = glossary_proposal(db, "秤事", english="Hyouji")
    db.flush()
    accept(db, p)
    rollback(db, p)
    assert [e.target_term for e in db.query(GlossaryEntry)] == ["Hyouji"]
    assert p.status == "pending" and "settled" not in p.payload


def test_rollback_refuses_a_glossary_entry_edited_since_the_accept(db):
    p = glossary_proposal(db, "秤事")
    accept(db, p)
    db.query(GlossaryEntry).one().target_term = "Hakarigoto"
    with pytest.raises(ProposalConflict, match="changed since it was accepted"):
        rollback(db, p)
    assert p.status == "accepted" and db.query(GlossaryEntry).count() == 1


def test_rollback_refuses_a_glossary_entry_whose_note_was_edited(db):
    p = glossary_proposal(db, "叔母さん", english="Aunt", kind="flexible", entry_note="Descriptive noun.")
    accept(db, p)
    db.query(GlossaryEntry).one().notes = "Always Aunt."
    with pytest.raises(ProposalConflict, match="changed since it was accepted"):
        rollback(db, p)
    assert p.status == "accepted" and db.query(GlossaryEntry).count() == 1


def test_rollback_refuses_a_glossary_entry_whose_category_was_edited(db):
    p = glossary_proposal(db, "秤事", category="concept")
    accept(db, p)
    db.query(GlossaryEntry).one().category = "other"
    with pytest.raises(ProposalConflict, match="changed since it was accepted"):
        rollback(db, p)
    assert p.status == "accepted"


def test_rollback_refuses_a_glossary_entry_given_a_listed_form(db):
    p = glossary_proposal(db, "叔母さん", english="Aunt", kind="flexible")
    accept(db, p)
    entry = db.query(GlossaryEntry).one()
    db.add(GlossaryForm(entry_id=entry.id, text="Auntie", when_note="direct address", status="listed", origin="owner"))
    db.flush()
    with pytest.raises(ProposalConflict, match="changed since it was accepted"):
        rollback(db, p)
    assert p.status == "accepted"
    assert [f.text for f in db.query(GlossaryForm)] == ["Auntie"]


def test_rollback_refuses_when_the_entry_was_renamed_to_an_overlapping_term(db):
    p = glossary_proposal(db, "主くん", english="Owner-kun")
    accept(db, p)
    db.query(GlossaryEntry).one().source_term = "飼い主くん"
    db.flush()
    with pytest.raises(ProposalConflict, match="飼い主くん"):
        rollback(db, p)
    assert p.status == "accepted" and db.query(GlossaryEntry).count() == 1


def test_rollback_of_a_glossary_entry_deleted_meanwhile_only_resets_the_status(db):
    p = glossary_proposal(db, "秤事")
    accept(db, p)
    db.delete(db.query(GlossaryEntry).one())
    db.flush()
    rollback(db, p)
    assert p.status == "pending"


def test_rollback_clears_the_style_it_wrote_to_an_existing_character(db):
    c = add_character(db, "愛乃亜", name_en="Menoa")
    p = character_proposal(db, "愛乃亜")
    accept(db, p)
    rollback(db, p)
    assert (c.personality_prompt, c.name_en, p.status) == ("", "Menoa", "pending")


def test_rollback_refuses_a_style_edited_since_the_accept(db):
    c = add_character(db, "愛乃亜", name_en="Menoa")
    p = character_proposal(db, "愛乃亜")
    accept(db, p)
    c.personality_prompt = "Quiet."
    with pytest.raises(ProposalConflict, match="changed since it was accepted"):
        rollback(db, p)
    assert c.personality_prompt == "Quiet." and p.status == "accepted"


def test_rollback_deletes_the_character_it_created_and_frees_its_lines(db):
    add_speaker_lines(db, "少女", 3)
    p = character_proposal(db, "少女", is_new=True, name="Girl")
    accept(db, p)
    held = {cid for (cid,) in db.query(Line.character_id)}
    assert held == {db.query(Character).one().id}
    rollback(db, p)
    assert db.query(Character).count() == 0 and p.status == "pending"
    assert {cid for (cid,) in db.query(Line.character_id)} == {None}


def test_rollback_of_a_created_character_keeps_a_person_row_linked_to_it_unlinked(db):
    p = character_proposal(db, "少女", is_new=True, name="Girl")
    accept(db, p)
    character = db.query(Character).one()
    row = GlossaryEntry(source_term="少ちゃん", target_term="Shou-chan", category="person", character_id=character.id)
    db.add(row)
    db.flush()
    rollback(db, p)
    assert db.query(Character).count() == 0 and p.status == "pending"
    assert db.get(GlossaryEntry, row.id).character_id is None


def test_rollback_refuses_a_created_character_renamed_since_the_accept(db):
    p = character_proposal(db, "少女", is_new=True, name="Girl")
    accept(db, p)
    db.query(Character).one().name_en = "Maiden"
    with pytest.raises(ProposalConflict, match="changed since it was accepted"):
        rollback(db, p)
    assert db.query(Character).count() == 1


def test_rollback_puts_the_old_style_guide_back(db):
    project = db.query(Project).one()
    project.style_guide = "Guide A"
    p = style_proposal(db, text="Guide B", based_on="Guide A")
    accept(db, p)
    rollback(db, p)
    assert (project.style_guide, p.status) == ("Guide A", "pending")
    accept(db, p)  # the guide equals based_on again, so a second Accept works
    assert project.style_guide == "Guide B"


def test_rollback_refuses_a_style_guide_edited_since_the_accept(db):
    project = db.query(Project).one()
    project.style_guide = "Guide A"
    p = style_proposal(db, text="Guide B", based_on="Guide A")
    accept(db, p)
    project.style_guide = "Guide C"
    with pytest.raises(ProposalConflict, match="changed since it was accepted"):
        rollback(db, p)
    assert project.style_guide == "Guide C"


def test_rollback_refuses_a_proposal_that_is_not_accepted(db):
    p = glossary_proposal(db, "秤事")
    with pytest.raises(ProposalConflict, match="not accepted"):
        rollback(db, p)
    reject(db, p)
    with pytest.raises(ProposalConflict, match="not accepted"):
        rollback(db, p)



def test_rollback_refuses_changed_kind_and_keeps_children(db):
    p = glossary_proposal(db, "秤事", kind="flexible")
    accept(db, p)
    entry = db.query(GlossaryEntry).one()
    line = add_speaker_lines(db, "愛乃亜", 1)[0]
    db.add(GlossaryForm(entry_id=entry.id, text="Hakarigoto", when_note="boasting", status="listed", origin="owner"))
    db.add(TermNote(entry_id=entry.id, line_id=line.id, note="boast"))
    entry.kind = "fixed"
    db.flush()
    with pytest.raises(ProposalConflict, match="changed since it was accepted"):
        rollback(db, p)
    assert p.status == "accepted"
    assert db.query(GlossaryEntry).count() == db.query(GlossaryForm).count() == db.query(TermNote).count() == 1


def test_rollback_legacy_accepted_proposal_without_kind(db):
    p = glossary_proposal(db, "秤事")
    accept(db, p)
    p.payload = {key: value for key, value in p.payload.items() if key != "kind"}
    rollback(db, p)
    assert p.status == "pending" and db.query(GlossaryEntry).count() == 0


def test_rollback_of_a_created_character_sends_back_the_you_line_of_its_term(db):
    from app.qc.rules import apply_qc
    from tests.fixtures import SAMPLE_CONFIG

    (hero_line,) = add_speaker_lines(db, "主人公（名）", 1)
    (you_line,) = add_speaker_lines(db, "ナナ", 1)
    db.add(Character(name_jp="深山 ナナ", name_en="", aliases=["ナナ"]))
    p = character_proposal(db, "主人公（名）", is_new=True, name="Hero")
    accept(db, p)
    hero = db.query(Character).filter_by(name_jp="主人公（名）").one()
    db.add(GlossaryEntry(source_term="おにいさん", target_term="Onii-san", category="person", character_id=hero.id))
    you_line.source_raw, you_line.line_type = "「おにいさんの部屋で」", "dialogue"
    you_line.translation, you_line.status = '"In your room."', "accepted"
    db.flush()
    apply_qc(you_line, SAMPLE_CONFIG)
    assert you_line.status == "accepted" and you_line.qc_status == "clean"

    rollback(db, p)

    assert you_line.status == "drafted"
    assert [i["rule"] for i in you_line.qc_issues] == ["GLOSSARY_CONSISTENCY"]
