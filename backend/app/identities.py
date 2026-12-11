"""Accepting an `identity` proposal: each of the two characters gets a note saying the other is the same person.

The notes are appended, never replacing what the character's notes held, so Roll back can take exactly them away."""

from collections.abc import Mapping
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import Character, Proposal
from app.translation.names import NOTES_CUT


def _characters(db: Session, payload: Mapping[str, Any]) -> tuple[Character, Character]:
    from app.proposals import ProposalConflict

    found = []
    for character_id, name in zip(payload["character_ids"], payload["names"], strict=True):
        c = db.get(Character, character_id)
        if c is None or name not in (c.name_jp, *(c.aliases or [])):  # an id SQLite reused after a delete
            raise ProposalConflict(f'"{name}" is no longer a character')
        found.append(c)
    return found[0], found[1]


def _notes(payload: Mapping[str, Any], edits: Mapping[str, Any] | None) -> tuple[str, str]:
    from app.proposals import ProposalInvalid

    picked = []
    for field in ("note_a", "note_b"):
        raw = (edits or {}).get(field)
        note = " ".join((payload[field] if raw is None else raw).split())
        if not note:
            raise ProposalInvalid(f"{field} must not be empty")
        picked.append(note)
    return picked[0], picked[1]


def _appended(c: Character, note: str) -> str:
    from app.proposals import ProposalConflict

    joined = f"{(c.notes or '').strip()} {note}".strip()
    if len(joined) > NOTES_CUT:
        raise ProposalConflict(f'the notes of "{c.name_jp}" would pass {NOTES_CUT} characters')
    return joined


def accept_identity(db: Session, proposal: Proposal, edits: Mapping[str, Any] | None) -> dict[str, Any]:
    payload = dict(proposal.payload or {})
    a, b = _characters(db, payload)
    note_a, note_b = _notes(payload, edits)
    new_a, new_b = _appended(a, note_a), _appended(b, note_b)  # both checked before either is written
    a.notes, b.notes = new_a, new_b
    return {"note_a": note_a, "note_b": note_b}


def _without(c: Character, note: str) -> str:
    from app.proposals import ProposalConflict

    notes = c.notes or ""
    if note not in notes:
        raise ProposalConflict(f'the notes of "{c.name_jp}" changed since it was accepted')
    joined = f" {note}"  # as Accept appended it, after the notes it found
    return (notes.replace(joined, "", 1) if joined in notes else notes.replace(note, "", 1)).strip()


def rollback_identity(db: Session, proposal: Proposal) -> None:
    payload = proposal.payload or {}
    a, b = _characters(db, payload)
    new_a, new_b = _without(a, payload["note_a"]), _without(b, payload["note_b"])
    a.notes, b.notes = new_a, new_b
