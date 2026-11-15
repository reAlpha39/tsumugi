import pytest

from app.db.models import GlossaryEntry, GlossaryForm, Proposal
from app.proposals import AUDIT_KIND, ProposalConflict, ProposalInvalid, accept, accept_all, reject, reject_remaining, restore, rollback
from tests.prepare_helpers import glossary_proposal

SPELLINGS = ("Haneyasumi", "Hayasume", "Hayasumi", "Hanesumi", "Hanayasumi")


def audit_row(db, key="羽休山", spellings=SPELLINGS[:3], status="pending"):
    """An audit proposal as the term audit stores it: one group per spelling, the first the most common."""
    groups = [
        {"spelling": s, "spellings": [s], "count": 3 - i if i < 2 else 1, "line_ids": [i * 10 + 1]}
        for i, s in enumerate(spellings)
    ]
    p = Proposal(
        kind=AUDIT_KIND,
        key=key,
        status=status,
        note="",
        payload={
            "english": spellings[0], "category": "location", "entry_note": "", "kind": "fixed", "suggested": spellings[0],
            "decision": "majority", "groups": groups, "not_found": [], "term_lines": 5, "sample_line_ids": [],
        },
    )
    db.add(p)
    db.flush()
    return p


def entry_and_forms(db):
    entry = db.query(GlossaryEntry).one()
    forms = [(f.text, f.status, f.origin) for f in db.query(GlossaryForm).filter_by(entry_id=entry.id).order_by(GlossaryForm.id)]
    return entry, forms


def test_accepting_an_audit_proposal_writes_a_fixed_entry(db):
    p = audit_row(db)
    accept(db, p)
    entry, forms = entry_and_forms(db)
    assert (entry.source_term, entry.target_term, entry.category, entry.kind) == ("羽休山", "Haneyasumi", "location", "fixed")
    assert forms == [] and p.status == "accepted"


def test_picking_another_rendering_writes_that_one(db):
    p = audit_row(db)
    accept(db, p, {"english": "Hayasume", "kind": "fixed"})
    assert db.query(GlossaryEntry).one().target_term == "Hayasume"


def test_keep_several_writes_a_flexible_entry_with_listed_forms(db):
    p = audit_row(db)
    accept(db, p, {"english": "Haneyasumi", "kind": "flexible", "forms": ["Hayasume"]})
    entry, forms = entry_and_forms(db)
    assert entry.kind == "flexible" and forms == [("Hayasume", "listed", "audit")]
    assert p.payload["forms"] == ["Hayasume"]


def test_flexible_without_forms_lists_every_other_group_up_to_the_cap(db):
    p = audit_row(db, spellings=SPELLINGS)
    accept(db, p, {"kind": "flexible"})
    _, forms = entry_and_forms(db)
    assert [f[0] for f in forms] == ["Hayasume", "Hayasumi", "Hanesumi"]
    assert p.payload["forms"] == ["Hayasume", "Hayasumi", "Hanesumi"]


def test_more_forms_than_the_cap_is_refused(db):
    p = audit_row(db)
    with pytest.raises(ProposalInvalid, match="at most 4 forms"):
        accept(db, p, {"kind": "flexible", "forms": ["A", "B", "C", "D"]})
    assert p.status == "pending"


def test_forms_on_a_fixed_entry_are_refused(db):
    p = audit_row(db)
    with pytest.raises(ProposalInvalid, match="a fixed entry has no other forms"):
        accept(db, p, {"kind": "fixed", "forms": ["Hayasume"]})


def test_an_empty_form_is_refused(db):
    p = audit_row(db)
    with pytest.raises(ProposalInvalid, match="forms must not be empty"):
        accept(db, p, {"kind": "flexible", "forms": ["Hayasume", "  "]})


def test_a_form_equal_to_the_main_english_is_dropped(db):
    p = audit_row(db)
    accept(db, p, {"kind": "flexible", "forms": ["haneyasumi", "Hayasume", "HAYASUME"]})
    assert entry_and_forms(db)[1] == [("Hayasume", "listed", "audit")]


def test_rolling_back_a_fixed_audit_entry_deletes_it(db):
    p = audit_row(db)
    accept(db, p)
    rollback(db, p)
    assert db.query(GlossaryEntry).count() == 0 and p.status == "pending"


def test_a_flexible_audit_entry_cannot_be_rolled_back(db):
    p = audit_row(db)
    accept(db, p, {"kind": "flexible", "forms": ["Hayasume"]})
    with pytest.raises(ProposalConflict, match="changed since it was accepted"):
        rollback(db, p)
    assert p.status == "accepted" and db.query(GlossaryEntry).count() == 1


def test_rollback_drops_accepted_by(db):
    p = audit_row(db)
    accept(db, p)
    p.payload = {**p.payload, "accepted_by": "judge"}
    rollback(db, p)
    assert "accepted_by" not in p.payload and "settled" not in p.payload


@pytest.mark.parametrize(
    "suffix", ['(Accepted automatically: 4 of 4 lines say "Category".)', "(Accepted by the judge: Most lines (3) agree.)"]
)
def test_rollback_drops_the_accept_reason_from_the_note(db, suffix):
    """カテゴリー on dc5fl (field check): accepted again by the owner, its note still said accepted automatically."""
    p = audit_row(db)
    accept(db, p)
    p.note = f"A mage rank. {suffix}"
    rollback(db, p)
    assert p.note == "A mage rank."


def test_rolling_back_an_audit_proposal_marks_it_rolled_back(db):
    p = audit_row(db)
    accept(db, p)
    rollback(db, p)
    assert p.payload["rolled_back"] is True
    accept(db, p)  # the owner may still accept it
    assert p.status == "accepted" and db.query(GlossaryEntry).count() == 1


def test_accept_all_leaves_audit_proposals_alone(db):
    p = audit_row(db)
    g = glossary_proposal(db, "秤事")
    assert accept_all(db) == (1, 0)
    assert (p.status, g.status) == ("pending", "accepted")


def test_reject_remaining_leaves_audit_proposals_alone(db):
    p = audit_row(db)
    g = glossary_proposal(db, "秤事")
    assert reject_remaining(db) == 1
    assert (p.status, g.status) == ("pending", "rejected")


def test_an_audit_proposal_can_be_rejected_and_restored(db):
    p = audit_row(db)
    reject(db, p)
    assert p.status == "rejected"
    restore(db, p)
    assert p.status == "pending"
