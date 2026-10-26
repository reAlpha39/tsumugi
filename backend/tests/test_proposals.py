import pytest
from sqlalchemy.orm import Session

from app.db.models import GlossaryEntry, Proposal
from app.proposals import (
    ProposalConflict,
    ProposalInvalid,
    accept,
    accept_all,
    reject,
    reject_remaining,
    restore,
)


def glossary_proposal(db: Session, key: str, **payload) -> Proposal:
    full_payload = {
        "english": "Hyouji",
        "category": "concept",
        "entry_note": "",
        "marker": "",
        "evidence": {"term_lines": 1, "form_lines": 1},
        "sample_line_ids": [],
    }
    full_payload.update(payload)
    p = Proposal(
        kind="glossary",
        key=key,
        payload=full_payload,
        status="pending",
        note="Agent note",
    )
    db.add(p)
    db.flush()
    return p


def test_accept_writes_the_entry_with_the_owners_edits(db):
    p = glossary_proposal(db, "秤事", english="Hyouji", category="concept", entry_note="Keep.")
    accept(db, p, {"english": " Hakarigoto ", "category": "location"})
    entry = db.query(GlossaryEntry).one()
    assert (entry.source_term, entry.target_term, entry.category, entry.notes) == ("秤事", "Hakarigoto", "location", "Keep.")
    assert p.status == "accepted" and p.payload["english"] == "Hakarigoto"


def test_accept_refuses_an_empty_english_and_an_unknown_category(db):
    p = glossary_proposal(db, "秤事")
    for bad in ({"english": "  "}, {"category": "weapon"}):
        with pytest.raises(ProposalInvalid):
            accept(db, p, bad)
    assert p.status == "pending" and db.query(GlossaryEntry).count() == 0


def test_accept_refuses_a_term_added_meanwhile(db):
    p = glossary_proposal(db, "秤事")
    db.add(GlossaryEntry(source_term="秤事", target_term="x"))
    db.flush()
    with pytest.raises(ProposalConflict, match="already in the glossary"):
        accept(db, p)
    assert p.status == "pending"


def test_reject_restore_and_wrong_status(db):
    p = glossary_proposal(db, "秤事")
    reject(db, p)
    assert p.status == "rejected"
    restore(db, p)
    assert p.status == "pending"
    with pytest.raises(ProposalConflict):
        restore(db, p)
    accept(db, p)
    with pytest.raises(ProposalConflict):
        reject(db, p)


def test_accept_all_skips_a_conflicting_row_and_reports_it(db):
    for t in ("甲", "乙", "丙"):
        glossary_proposal(db, t)
    db.add(GlossaryEntry(source_term="乙", target_term="x"))
    db.flush()
    assert accept_all(db) == (2, 1)
    assert {p.key: p.status for p in db.query(Proposal)} == {"甲": "accepted", "乙": "pending", "丙": "accepted"}


def test_reject_remaining_rejects_every_pending_row_and_leaves_decided_ones(db):
    a, b = glossary_proposal(db, "甲"), glossary_proposal(db, "乙")
    accept(db, glossary_proposal(db, "丙"))
    assert reject_remaining(db) == 2 and (a.status, b.status) == ("rejected", "rejected")
    assert db.query(Proposal).filter_by(key="丙").one().status == "accepted"
