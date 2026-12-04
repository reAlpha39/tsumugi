import pytest

from app.db.models import Proposal
from app.proposals import ProposalConflict, reject, restore
from app.style_guide_history import history_items, record_version


def _addition(db, key="style_guide", status="pending", rules=("- Ria says nya.",)):
    prop = Proposal(kind="style_guide", key=key, status=status, payload={"rules": list(rules)})
    db.add(prop)
    db.flush()
    return prop


def test_a_rejected_addition_shows_in_history_after_the_version_before_it(db):
    record_version(db, "Narration\n- A.", event="base", source="reference")
    prop = _addition(db)
    reject(db, prop)
    items = history_items(db)
    assert [(i["type"], i["label"]) for i in items] == [
        ("rejected", 'Rejected "- Ria says nya."'), ("version", "Written from the base guide")]
    assert items[0]["proposal_id"] == prop.id and items[1]["current"] is True


def test_two_rejected_rules_are_counted(db):
    reject(db, _addition(db, rules=("- One.", "- Two.")))
    assert history_items(db)[0]["label"] == "Rejected 2 rules"


def test_a_restored_addition_leaves_history(db):
    prop = _addition(db)
    reject(db, prop)
    restore(db, prop)
    assert history_items(db) == []


def test_restoring_while_another_addition_waits_is_refused(db):
    old = _addition(db, key="style_guide:1")
    reject(db, old)
    _addition(db, key="style_guide:2")
    with pytest.raises(ProposalConflict, match="another style guide addition is waiting"):
        restore(db, old)
