"""Proposal rules: accept, reject, restore, accept-all and reject-remaining."""

from collections.abc import Mapping, Sequence

from sqlalchemy.orm import Session

from app.db.models import GlossaryEntry, Proposal

CATEGORIES = ("location", "item", "concept", "other")


class ProposalConflict(Exception):
    """The data changed or status conflicts; message is the 409 text."""


class ProposalInvalid(ValueError):
    """The owner's edit is unusable; message is the 422 text."""


def accept(db: Session, proposal: Proposal, edits: Mapping[str, str] | None = None) -> None:
    if proposal.status != "pending":
        raise ProposalConflict(f"proposal is already {proposal.status}")

    payload = dict(proposal.payload or {})
    edits_map = dict(edits or {})

    if "english" in edits_map:
        raw_en = edits_map["english"]
        if raw_en is None:
            raise ProposalInvalid("english must not be empty")
        english = raw_en.strip()
        if not english:
            raise ProposalInvalid("english must not be empty")
    else:
        raw_en = payload.get("english")
        english = (raw_en or "").strip()
        if not english:
            raise ProposalInvalid("english must not be empty")

    if "category" in edits_map:
        cat = edits_map["category"]
        if cat is None:
            raise ProposalInvalid("category must not be empty")
        category = cat.strip()
        if category not in CATEGORIES:
            raise ProposalInvalid(f"unknown category: {category}")
    else:
        cat = payload.get("category", "other")
        category = (cat or "").strip() or "other"
        if category not in CATEGORIES:
            raise ProposalInvalid(f"unknown category: {category}")

    if "entry_note" in edits_map:
        raw_note = edits_map["entry_note"]
        entry_note = (raw_note or "").strip()
    else:
        entry_note = (payload.get("entry_note") or "").strip()

    if db.query(GlossaryEntry.id).filter_by(source_term=proposal.key).first():
        raise ProposalConflict(f'"{proposal.key}" is already in the glossary')

    entry = GlossaryEntry(
        source_term=proposal.key,
        target_term=english,
        category=category,
        notes=entry_note,
    )
    db.add(entry)
    proposal.status = "accepted"
    proposal.payload = {
        **payload,
        "english": english,
        "category": category,
        "entry_note": entry_note,
    }
    db.flush()


def reject(db: Session, proposal: Proposal) -> None:
    if proposal.status != "pending":
        raise ProposalConflict(f"proposal is already {proposal.status}")
    proposal.status = "rejected"
    db.flush()


def restore(db: Session, proposal: Proposal) -> None:
    if proposal.status != "rejected":
        raise ProposalConflict(f"proposal is not rejected (status is {proposal.status})")
    proposal.status = "pending"
    db.flush()


def accept_all(db: Session, kinds: Sequence[str] = ("glossary",)) -> tuple[int, int]:
    props = (
        db.query(Proposal)
        .filter(Proposal.kind.in_(kinds), Proposal.status == "pending")
        .order_by(Proposal.id.asc())
        .all()
    )
    accepted = 0
    skipped = 0
    for p in props:
        try:
            with db.begin_nested():
                accept(db, p)
            accepted += 1
        except (ProposalConflict, ProposalInvalid):
            skipped += 1
    return accepted, skipped


def reject_remaining(db: Session, kinds: Sequence[str] = ("glossary",)) -> int:
    props = (
        db.query(Proposal)
        .filter(Proposal.kind.in_(kinds), Proposal.status == "pending")
        .all()
    )
    for p in props:
        reject(db, p)
    return len(props)
