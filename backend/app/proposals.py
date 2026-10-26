"""Proposal rules: accept, reject, restore, accept-all and reject-remaining."""

from collections.abc import Mapping, Sequence

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import GlossaryEntry, Proposal

CATEGORIES = ("location", "item", "concept", "other")
KINDS = ("glossary", "character", "style_guide")
STYLE_GUIDE_KEY = "style_guide"


class ProposalConflict(Exception):
    """The data changed or status conflicts; message is the 409 text."""


class ProposalInvalid(ValueError):
    """The owner's edit is unusable; message is the 422 text."""


def _already_in_glossary(term: str) -> ProposalConflict:
    return ProposalConflict(f'"{term}" is already in the glossary')


def _merged_fields(payload: Mapping[str, object], edits: Mapping[str, str | None]) -> tuple[str, str, str]:
    """The (english, category, entry_note) to write: the owner's edit over the proposal's payload."""
    raw_english = edits["english"] if "english" in edits else payload.get("english")
    english = (raw_english or "").strip()
    if not english:
        raise ProposalInvalid("english must not be empty")

    if "category" in edits:
        if edits["category"] is None:
            raise ProposalInvalid("category must not be empty")
        category = edits["category"].strip()
    else:
        category = (payload.get("category", "other") or "").strip() or "other"
    if category not in CATEGORIES:
        raise ProposalInvalid(f"unknown category: {category}")

    raw_note = edits["entry_note"] if "entry_note" in edits else payload.get("entry_note")
    return english, category, _note_to_write(payload, english, (raw_note or "").strip())


def _note_to_write(payload: Mapping[str, object], english: str, note: str) -> str:
    """The agent's note was written for its own English: when the owner changed the English and left the note
    alone, it would contradict the entry in every draft prompt, so it is dropped."""
    english_changed = english != (payload.get("english") or "").strip()
    note_untouched = note == (payload.get("entry_note") or "").strip()
    return "" if english_changed and note_untouched else note


def accept(db: Session, proposal: Proposal, edits: Mapping[str, str] | None = None) -> None:
    if proposal.status != "pending":
        raise ProposalConflict(f"proposal is already {proposal.status}")

    payload = dict(proposal.payload or {})
    english, category, entry_note = _merged_fields(payload, dict(edits or {}))

    if db.query(GlossaryEntry.id).filter_by(source_term=proposal.key).first():
        raise _already_in_glossary(proposal.key)

    entry = GlossaryEntry(source_term=proposal.key, target_term=english, category=category, notes=entry_note)
    try:
        with db.begin_nested():  # a Settings POST of the same term can land after the check above
            db.add(entry)
            db.flush()
    except IntegrityError as exc:
        raise _already_in_glossary(proposal.key) from exc

    proposal.status = "accepted"
    proposal.payload = {**payload, "english": english, "category": category, "entry_note": entry_note}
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


def reject_remaining(db: Session) -> int:
    """Rejects every pending proposal of every kind."""
    props = db.query(Proposal).filter(Proposal.status == "pending").all()
    for p in props:
        reject(db, p)
    return len(props)
