import pytest

import app.proposals as proposals_module
from app.db.models import GlossaryEntry, Proposal
from app.proposals import (
    ProposalConflict,
    ProposalInvalid,
    accept,
    accept_all,
    flag,
    reject,
    reject_remaining,
    restore,
)
from app.queries import pending_proposal_count
from app.proposals import rollback
from tests.prepare_helpers import glossary_proposal


def test_accept_writes_the_entry_with_the_owners_edits(db):
    p = glossary_proposal(db, "秤事", english="Hyouji", category="concept", entry_note="Keep.")
    accept(db, p, {"english": " Hakarigoto ", "category": "location", "entry_note": " Use it. "})
    entry = db.query(GlossaryEntry).one()
    assert (entry.source_term, entry.target_term, entry.category, entry.notes) == ("秤事", "Hakarigoto", "location", "Use it.")
    assert p.status == "accepted" and p.payload["english"] == "Hakarigoto"


def test_accepting_writes_the_kind(db):
    p = glossary_proposal(db, "秤事", kind="flexible")
    accept(db, p)
    assert db.query(GlossaryEntry).one().kind == "flexible"


def test_an_edit_can_change_the_kind(db):
    p = glossary_proposal(db, "秤事", kind="fixed")
    accept(db, p, {"kind": "flexible"})
    assert db.query(GlossaryEntry).one().kind == "flexible"


def test_an_edit_refuses_an_invalid_kind(db):
    p = glossary_proposal(db, "秤事", kind="fixed")
    with pytest.raises(ProposalInvalid, match="unknown kind: other"):
        accept(db, p, {"kind": "other"})
    assert p.status == "pending" and db.query(GlossaryEntry).count() == 0


def _accepted_note(db, edits):
    """Accepts a proposal of "Hyouji" with the note "Keep Hyouji." and returns (entry notes, payload note)."""
    p = glossary_proposal(db, "秤事", english="Hyouji", entry_note="Keep Hyouji.")
    accept(db, p, edits)
    return db.query(GlossaryEntry).one().notes, p.payload["entry_note"]


def test_a_changed_english_drops_the_agents_note_when_the_owner_left_the_note_alone(db):
    assert _accepted_note(db, {"english": "Hakarigoto", "entry_note": "Keep Hyouji."}) == ("", "")


def test_a_changed_english_with_no_note_in_the_edit_drops_the_agents_note_too(db):
    assert _accepted_note(db, {"english": "Hakarigoto"}) == ("", "")


def test_a_changed_english_keeps_a_note_the_owner_edited(db):
    edits = {"english": "Hakarigoto", "entry_note": "Use Hakarigoto."}
    assert _accepted_note(db, edits) == ("Use Hakarigoto.", "Use Hakarigoto.")


def test_an_unchanged_english_keeps_the_agents_note(db):
    assert _accepted_note(db, {"english": "Hyouji", "entry_note": "Keep Hyouji."}) == ("Keep Hyouji.", "Keep Hyouji.")


def test_an_accept_with_no_edits_keeps_the_agents_note(db):
    assert _accepted_note(db, None) == ("Keep Hyouji.", "Keep Hyouji.")


def test_english_that_differs_only_by_surrounding_whitespace_is_unchanged(db):
    assert _accepted_note(db, {"english": "  Hyouji "}) == ("Keep Hyouji.", "Keep Hyouji.")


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
    with pytest.raises(ProposalConflict, match='^"秤事" is already in the glossary as "x"$'):
        accept(db, p)
    assert p.status == "pending"


def test_accept_of_a_term_the_glossary_already_holds_the_same_way_settles_it(db):
    # The entry came in another way (Settings, the assistant) while the proposal sat pending.
    db.add(GlossaryEntry(source_term="香々見学園", target_term="Kagami Academy", category="location", notes="The school."))
    p = glossary_proposal(db, "香々見学園", english="Kagami Academy", category="other")
    db.flush()
    accept(db, p, {"english": " kagami academy "})
    assert p.status == "accepted"
    assert [(e.target_term, e.category, e.notes) for e in db.query(GlossaryEntry)] == [
        ("Kagami Academy", "location", "The school.")
    ]
    assert (p.payload["english"], p.payload["category"], p.payload["entry_note"]) == (
        "Kagami Academy", "location", "The school."
    )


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


def test_reject_remaining_rejects_pending_rows_of_every_kind(db):
    glossary_proposal(db, "甲")
    db.add_all(
        [
            Proposal(kind="character", key="あゆ", payload={}, status="pending", note=""),
            Proposal(kind="style_guide", key="style_guide", payload={}, status="pending", note=""),
        ]
    )
    db.flush()
    assert reject_remaining(db) == 3
    assert {p.status for p in db.query(Proposal)} == {"rejected"}


def test_accept_turns_a_term_added_by_another_session_into_a_conflict(db, project_ctx, monkeypatch):
    p = glossary_proposal(db, "秤事")
    db.commit()
    real_flush = db.flush

    def flush_after_a_rival(*args, **kwargs):  # the Settings POST lands after the check, before the entry is written
        if any(isinstance(obj, GlossaryEntry) for obj in db.new):
            monkeypatch.setattr(db, "flush", real_flush)
            with project_ctx.Session() as other:
                other.add(GlossaryEntry(source_term="秤事", target_term="rival"))
                other.commit()
        return real_flush(*args, **kwargs)

    monkeypatch.setattr(db, "flush", flush_after_a_rival)
    with pytest.raises(ProposalConflict, match='^"秤事" is already in the glossary$'):
        accept(db, p)
    assert p.status == "pending" and [e.target_term for e in db.query(GlossaryEntry)] == ["rival"]


def test_the_category_names_are_defined_once():
    from app.translation import prepare

    assert prepare.CATEGORIES is proposals_module.CATEGORIES


def test_flagging_waits_for_the_owner_with_the_reason_on_the_note(db):
    p = glossary_proposal(db, "秤事")
    flag(db, p, "two renderings fit")
    assert p.status == "flagged" and p.note == "Agent note (Flagged by the judge: two renderings fit)"
    with pytest.raises(ProposalConflict, match="already flagged"):
        flag(db, p, "again")


def test_only_a_pending_proposal_can_be_flagged(db):
    p = glossary_proposal(db, "秤事")
    accept(db, p)
    with pytest.raises(ProposalConflict, match="already accepted"):
        flag(db, p, "late")
    assert p.status == "accepted"


def test_a_flagged_proposal_can_be_accepted_with_edits(db):
    p = glossary_proposal(db, "秤事", english="Hyouji")
    flag(db, p, "unsure")
    accept(db, p, {"english": "Hakarigoto", "kind": "flexible"})
    entry = db.query(GlossaryEntry).one()
    assert (entry.target_term, entry.kind, p.status) == ("Hakarigoto", "flexible", "accepted")


def test_a_flagged_proposal_can_be_rejected_and_restored_to_pending(db):
    p = glossary_proposal(db, "秤事")
    flag(db, p, "unsure")
    reject(db, p)
    assert p.status == "rejected"
    restore(db, p)
    assert p.status == "pending"


def test_a_flagged_proposal_cannot_be_restored(db):
    p = glossary_proposal(db, "秤事")
    flag(db, p, "unsure")
    with pytest.raises(ProposalConflict, match="not rejected"):
        restore(db, p)


def test_accept_all_leaves_a_flagged_proposal_to_the_owner(db):
    flagged, pending = glossary_proposal(db, "秤事"), glossary_proposal(db, "別事", english="Other")
    flag(db, flagged, "unsure")
    assert accept_all(db) == (1, 0)
    assert (flagged.status, pending.status) == ("flagged", "accepted")


def test_reject_remaining_rejects_a_flagged_proposal_too(db):
    p = glossary_proposal(db, "秤事")
    flag(db, p, "unsure")
    assert reject_remaining(db) == 1 and p.status == "rejected"


def test_a_flagged_proposal_counts_as_pending_for_the_project(db):
    flag(db, glossary_proposal(db, "秤事"), "unsure")
    glossary_proposal(db, "別事")
    assert pending_proposal_count(db) == 2


def test_rollback_after_a_judges_accept_works_as_for_an_owners_edit(db):
    p = glossary_proposal(db, "秤事", english="Hyouji", judged={"verdict": "edit", "reason": "r", "runner": "judge"})
    accept(db, p, {"english": "Hakarigoto"})
    assert p.payload["english"] == "Hakarigoto" and p.payload["judged"]["verdict"] == "edit"
    rollback(db, p)
    assert p.status == "pending" and db.query(GlossaryEntry).count() == 0
    assert p.payload["english"] == "Hakarigoto"  # the edit is kept


def _person_mix(db):
    glossary_proposal(db, "学園", category="other")
    person = glossary_proposal(db, "常坂", category="person")
    db.add_all(
        [
            Proposal(kind="character", key="あゆ", payload={"name": "Ayu", "is_new": True, "style": "Cheerful."}, status="pending", note=""),
            Proposal(kind="style_guide", key="style_guide", payload={}, status="pending", note=""),
            Proposal(kind="family_name", key="常坂一登", payload={}, status="pending", note=""),
        ]
    )
    db.flush()
    return person


def test_accept_all_leaves_person_proposals_pending(db):
    person = _person_mix(db)
    assert accept_all(db) == (2, 0)
    assert person.status == "pending"
    assert {p.key: p.status for p in db.query(Proposal)}["学園"] == "accepted"


def test_reject_remaining_leaves_person_proposals_open(db):
    person = _person_mix(db)
    person.status = "flagged"
    db.flush()
    assert reject_remaining(db) == 4
    assert person.status == "flagged"
    assert {p.status for p in db.query(Proposal) if p is not person} == {"rejected"}
