import pytest

from app.db.models import Proposal
from app.proposals import ProposalConflict, ProposalInvalid, accept, rollback
from app.translation.identity_detect import IDENTITY_KIND, pair_key
from app.translation.names import NOTES_CUT, _character_line
from tests.prepare_helpers import add_character


def _setup(db, notes_a="", notes_b=""):
    a = add_character(db, "桜来 瑞花", name_en="Sakuragi Mizuha", notes=notes_a)
    b = add_character(db, "由岐子", name_en="Yukiko", notes=notes_b)
    prop = Proposal(
        kind=IDENTITY_KIND,
        key=pair_key(a.id, b.id),
        status="pending",
        payload={"character_ids": [a.id, b.id], "names": [a.name_jp, b.name_jp], "note_a": "Real name is 由岐子.", "note_b": "Same person as 瑞花.", "sample_line_ids": []},
    )
    db.add(prop)
    db.flush()
    return a, b, prop


def test_accept_puts_each_note_first_and_keeps_the_old_text(db):
    a, b, prop = _setup(db, notes_a="Calm.")
    accept(db, prop)
    assert a.notes == "Real name is 由岐子. Calm." and b.notes == "Same person as 瑞花."
    assert prop.status == "accepted"


def test_accept_takes_the_owners_edits(db):
    a, b, prop = _setup(db)
    accept(db, prop, {"note_a": " Edited. ", "note_b": "Also edited."})
    assert a.notes == "Edited." and b.notes == "Also edited."
    assert prop.payload["note_a"] == "Edited."


def test_an_empty_note_is_refused(db):
    _, _, prop = _setup(db)
    with pytest.raises(ProposalInvalid):
        accept(db, prop, {"note_a": "  "})


def test_a_gone_character_is_refused(db):
    a, _, prop = _setup(db)
    db.delete(a)
    db.flush()
    with pytest.raises(ProposalConflict):
        accept(db, prop)
    assert prop.status == "pending"


def test_long_notes_keep_the_new_sentence_in_the_prompt(db):
    _, b, prop = _setup(db, notes_b="x" * 290)  # as long as many VNDB descriptions
    accept(db, prop)
    assert b.notes == "Same person as 瑞花. " + "x" * 290
    assert "Same person as 瑞花." in _character_line(b)  # a prompt takes only the start of the notes
    rollback(db, prop)
    assert b.notes == "x" * 290


def test_a_note_longer_than_a_prompt_takes_is_refused(db):
    a, b, prop = _setup(db, notes_a="Calm.")
    with pytest.raises(ProposalInvalid):
        accept(db, prop, {"note_b": "x" * (NOTES_CUT + 1)})
    assert a.notes == "Calm." and b.notes == ""


def test_rollback_removes_a_note_accepted_when_it_went_last(db):
    a, _, prop = _setup(db, notes_a="Calm.")
    accept(db, prop)
    a.notes = "Calm. Real name is 由岐子."  # as Accept wrote it before 2026-12-30
    rollback(db, prop)
    assert a.notes == "Calm."


def test_rollback_removes_only_the_added_sentences(db):
    a, b, prop = _setup(db, notes_a="Calm.")
    accept(db, prop)
    rollback(db, prop)
    assert a.notes == "Calm." and b.notes == "" and prop.status == "pending"


def test_rollback_is_refused_when_a_note_was_edited(db):
    a, _, prop = _setup(db)
    accept(db, prop)
    a.notes = "Rewritten by the owner."
    with pytest.raises(ProposalConflict):
        rollback(db, prop)


def test_a_reused_id_with_another_character_is_refused(db):
    _, b, prop = _setup(db)
    b.name_jp, b.aliases = "別人", []
    with pytest.raises(ProposalConflict):
        accept(db, prop)


def test_rollback_keeps_the_owners_line_breaks(db):
    a, _, prop = _setup(db, notes_a="Line one.\nLine two.")
    accept(db, prop)
    rollback(db, prop)
    assert a.notes == "Line one.\nLine two."
