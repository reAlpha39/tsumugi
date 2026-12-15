import pytest

from app.db.models import Project, Proposal, StyleGuideVersion
from app.proposals import CONTEXT_KIND, ProposalConflict, ProposalInvalid, accept, reject, rollback
from app.style_guide_history import history_items
from app.style_guide_text import CONTEXT_OPENING

OPENING = f"Context: {CONTEXT_OPENING}"


def context_proposal(db, text="New.", key="context"):  # (kind, key) is unique: a second proposal needs its own key
    p = Proposal(kind=CONTEXT_KIND, key=key, status="pending", payload={"text": text, "replaces": "Old.", "sample_line_ids": []})
    db.add(p)
    db.flush()
    return p


def set_guide(db, text):
    project = db.query(Project).one()
    project.style_guide = text
    db.flush()
    return project


def test_accept_replaces_span_and_records_history(db):
    project = set_guide(db, "Context: Old. Translate every line X\n\nRules")
    p = context_proposal(db)
    accept(db, p)
    assert project.style_guide.startswith(f"{OPENING} New. Translate every line X")
    assert project.style_guide.endswith("\n\nRules")
    last = db.query(StyleGuideVersion).order_by(StyleGuideVersion.id.desc()).first()
    assert (last.event, last.source) == ("context", "reference")
    assert history_items(db)[0]["label"] == "Replaced the Context"
    assert p.status == "accepted" and p.payload["text"] == "New."


def test_accept_refinds_span_in_current_guide(db):
    project = set_guide(db, "Context: Old.\n\nRules")
    p = context_proposal(db)
    project.style_guide = "Context: Edited by owner.\n\nRules\n- r"
    accept(db, p)
    assert project.style_guide == f"{OPENING} New.\n\nRules\n- r"


def test_edit_then_accept_saves_edited_text_as_owner(db):
    project = set_guide(db, "Context: Old.\n\nRules")
    p = context_proposal(db)
    accept(db, p, {"text": "Mine."})
    assert f"{OPENING} Mine." in project.style_guide
    assert p.payload["text"] == "Mine."
    assert db.query(StyleGuideVersion).order_by(StyleGuideVersion.id.desc()).first().source == "owner"


def test_accept_refused_past_limit(db):
    guide = "Context: Old.\n\n" + "x" * (10_490 - len("Context: Old.\n\n"))
    project = set_guide(db, guide)
    p = context_proposal(db)
    with pytest.raises(ProposalConflict, match="would pass 10,500 characters"):
        accept(db, p)
    assert project.style_guide == guide and p.status == "pending"


def test_accept_rejects_empty_text(db):
    set_guide(db, "Context: Old.")
    with pytest.raises(ProposalInvalid, match="Context must not be empty"):
        accept(db, context_proposal(db), {"text": "  "})


def test_reject_and_rollback_refused(db):
    set_guide(db, "Context: Old.")
    first = context_proposal(db)
    reject(db, first)
    assert first.status == "rejected"
    second = context_proposal(db, key="context-2")
    accept(db, second)
    with pytest.raises(ProposalConflict, match="undone from the guide's History"):
        rollback(db, second)


@pytest.mark.parametrize("guide", ["", "  \n"])
def test_accept_refused_while_the_guide_is_empty(db, guide):
    project = set_guide(db, guide)
    p = context_proposal(db)
    with pytest.raises(ProposalConflict, match="the Reference run writes the guide"):
        accept(db, p)
    assert project.style_guide == guide and p.status == "pending"


def test_edit_starting_with_the_opening_is_not_written_twice(db):
    project = set_guide(db, "Context: Old.\n\nRules")
    p = context_proposal(db)
    accept(db, p, {"text": f"{CONTEXT_OPENING}  Mine."})
    assert project.style_guide == f"{OPENING} Mine.\n\nRules"
    assert p.payload["text"] == "Mine."


def test_edit_holding_only_the_opening_is_refused_as_empty(db):
    set_guide(db, "Context: Old.")
    with pytest.raises(ProposalInvalid, match="Context must not be empty"):
        accept(db, context_proposal(db), {"text": f" {CONTEXT_OPENING} "})
