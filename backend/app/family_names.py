"""Accepting a `family_name` proposal: the given-name-only character takes the family name the text gave it."""

from collections.abc import Mapping
from typing import Any

from sqlalchemy.orm import Session

from app.characters import KeyConflict, apply_english_name, check_keys, resolve_speakers
from app.db.models import Character, GlossaryEntry, Proposal
from app.person_names import owners_of, strip_honorifics

_OWNER_EDITS = ("name_jp", "family_en")


def _character(db: Session, payload: Mapping[str, Any]) -> Character:
    """The character the proposal was made for, or a ProposalConflict: nothing is written before this passes."""
    from app.proposals import ProposalConflict

    old = payload["name_jp"]
    c = db.get(Character, payload["character_id"])
    if c is None:
        raise ProposalConflict(f'"{old}" is no longer a character')
    if c.name_jp != old or set(c.user_edited_fields or []) & set(_OWNER_EDITS):
        raise ProposalConflict(f'"{old}" changed since the proposal')
    if (c.family_en or "").strip():
        raise ProposalConflict(f'"{old}" already has a family name')
    return c


def _family_en(payload: Mapping[str, Any], edits: Mapping[str, Any] | None) -> str:
    from app.proposals import ProposalInvalid

    raw = (edits or {}).get("family_en")
    family_en = (payload["family_en"] if raw is None else raw or "").strip()
    if not family_en:
        raise ProposalInvalid("family name must not be empty")
    return family_en


def _rekey_style_proposals(db: Session, old: str, new: str) -> None:
    from app.proposals import OPEN_STATUSES

    taken = db.query(Proposal.id).filter_by(kind="character", key=new).first() is not None
    if taken:  # the unique (kind, key) would refuse it; the old one stays as it is
        return
    for p in db.query(Proposal).filter(Proposal.kind == "character", Proposal.key == old, Proposal.status.in_(OPEN_STATUSES)):
        p.key = new


def _move_rows(db: Session, c: Character, full: str) -> list[int]:
    """The full-name rows (alone or with an honorific) that now resolve to `c` alone become its `person` rows."""
    characters = db.query(Character).all()
    moved = []
    for entry in db.query(GlossaryEntry).order_by(GlossaryEntry.id):
        if strip_honorifics(entry.source_term)[0] != full:
            continue
        if [o.id for o in owners_of(entry, characters)] == [c.id]:
            entry.category, entry.character_id = "person", c.id
            moved.append(entry.id)
    return moved


def accept_family_name(db: Session, proposal: Proposal, edits: Mapping[str, Any] | None) -> dict[str, Any]:
    from app.proposals import ProposalConflict

    payload = dict(proposal.payload or {})
    c = _character(db, payload)
    family_en = _family_en(payload, edits)
    old = c.name_jp
    new = f"{payload['family_jp']} {old}"
    try:
        check_keys(db, [new], exclude_id=c.id)
    except KeyConflict as exc:
        raise ProposalConflict(f'"{exc.key}" is already held by {exc.owner}') from exc

    c.name_jp = new
    if old not in (c.aliases or []):
        c.aliases = [*(c.aliases or []), old]
    apply_english_name(c, family_en=family_en)  # no mark_edited: a later VNDB import still matches
    _rekey_style_proposals(db, old, new)
    db.flush()
    entry_ids = _move_rows(db, c, payload["family_jp"] + old)
    resolve_speakers(db)
    return {"family_en": family_en, "name_jp": new, "entry_ids": entry_ids}
