"""Proposal rules: accept, reject, restore, rollback, accept-all and reject-remaining."""

import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.characters import (
    FORBIDDEN_IN_NAME,
    KeyConflict,
    apply_english_name,
    check_keys,
    mark_edited,
    resolve_speakers,
)
from app.db.models import Character, GlossaryEntry, GlossaryForm, Project, Proposal
from app.family_names import accept_family_name
from app.identities import accept_identity, rollback_identity
from app.glossary_forms import FORM_CAP, KINDS as GLOSSARY_KINDS, KIND_FIXED, KIND_FLEXIBLE, NOTE_ORIGIN, delete_entry_children
from app.style_guide_history import record_version, seed_versions
from app.style_guide_text import CONTEXT_OPENING, with_context, with_project_rules

CATEGORIES = ("location", "item", "concept", "other", "person")
KINDS = ("glossary", "character", "style_guide")
STYLE_GUIDE_KEY = "style_guide"
CONTEXT_KIND = "context"  # replaces the guide's Context line; settled on the Style guide tab
AUDIT_KIND = "audit"  # the term audit's proposals: not in KINDS, so the Scan, Accept all and Reject remaining leave them alone
OPEN_STATUSES = ("pending", "flagged")  # waiting for the owner; a flagged one is a pending one the judge doubted
# The reason the audit or the judge appends to the note when it accepts for the owner (always last); a rollback drops it.
_ACCEPT_REASON = re.compile(r"\s*\(Accepted (?:automatically|by the judge): .*\Z", re.S)


class ProposalConflict(Exception):
    """The data changed or status conflicts; message is the 409 text."""


class ProposalInvalid(ValueError):
    """The owner's edit is unusable; message is the 422 text."""


def frequency_order(prop: Proposal) -> tuple[int, int]:
    """Most frequent term first, then the older row: batches finish in any order, so ids do not say which is common."""
    payload = prop.payload or {}
    evidence = payload.get("evidence")
    # an audit keeps its count at the top of the payload
    term_lines = evidence.get("term_lines") if isinstance(evidence, dict) else payload.get("term_lines")
    count = term_lines if term_lines is not None else payload.get("line_count")
    return -(count or 0), prop.id


def _already_in_glossary(term: str, english: str | None = None) -> ProposalConflict:
    held = f' as "{english}"' if english else ""
    return ProposalConflict(f'"{term}" is already in the glossary{held}')


def _merged_fields(payload: Mapping[str, object], edits: Mapping[str, str | None]) -> tuple[str, str, str, str]:
    """The glossary fields to write: the owner's edit over the proposal's payload."""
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

    raw_kind = edits.get("kind", payload.get("kind", KIND_FIXED))
    kind = (raw_kind or "").strip()
    if kind not in GLOSSARY_KINDS:
        raise ProposalInvalid(f"unknown kind: {kind}")

    raw_note = edits["entry_note"] if "entry_note" in edits else payload.get("entry_note")
    return english, category, _note_to_write(payload, english, (raw_note or "").strip()), kind


def _note_to_write(payload: Mapping[str, object], english: str, note: str) -> str:
    """The agent's note was written for its own English: when the owner changed the English and left the note
    alone, it would contradict the entry in every draft prompt, so it is dropped."""
    english_changed = english != (payload.get("english") or "").strip()
    note_untouched = note == (payload.get("entry_note") or "").strip()
    return "" if english_changed and note_untouched else note


def _accept_glossary(db: Session, proposal: Proposal, edits: Mapping[str, str] | None) -> dict[str, Any]:
    payload = dict(proposal.payload or {})
    english, category, entry_note, kind = _merged_fields(payload, dict(edits or {}))

    if held := db.query(GlossaryEntry).filter_by(source_term=proposal.key).first():
        # The entry came in another way (Settings, the assistant) while the proposal sat pending. When it says the same,
        # Accept only settles the proposal, so a re-run's leftover is cleared with one click instead of a refusal.
        if held.target_term.strip().casefold() != english.casefold():
            raise _already_in_glossary(proposal.key, held.target_term)
        # settled: Accept wrote nothing, so a rollback must leave the entry alone.
        return {"english": held.target_term, "category": held.category, "entry_note": held.notes or "", "kind": held.kind, "settled": True}

    linked = payload.get("character_id")  # app.translation.call_owner found whose name it is
    owner = db.get(Character, linked) if linked and category == "person" else None
    entry = GlossaryEntry(source_term=proposal.key, target_term=english, category=category, notes=entry_note, kind=kind,
                          character_id=owner.id if owner else None,
                          link_settled=bool(linked) and (owner is not None or category != "person"))
    try:
        with db.begin_nested():  # a Settings POST of the same term can land after the check above
            db.add(entry)
            db.flush()
    except IntegrityError as exc:
        raise _already_in_glossary(proposal.key) from exc

    return {"english": english, "category": category, "entry_note": entry_note, "kind": kind}


def _distinct_forms(texts: Sequence[str], english: str) -> list[str]:
    """The forms without the main English and without repeats, compared case-insensitively, in order."""
    seen = {english.casefold()}
    return [t for t in texts if not (t.casefold() in seen or seen.add(t.casefold()))]


def _audit_forms(payload: Mapping[str, Any], edits: Mapping[str, Any], english: str, kind: str) -> list[str]:
    """The listed forms a flexible audit entry gets: the owner's, else the other renderings the audit found, up to the cap."""
    if (owner := edits.get("forms")) is None:
        if kind != KIND_FLEXIBLE:
            return []
        others = [g["spelling"] for g in payload.get("groups") or []]
        return _distinct_forms(others, english)[: FORM_CAP - 1]
    forms = [str(f).strip() for f in owner]
    if not all(forms):
        raise ProposalInvalid("forms must not be empty")
    if forms and kind == KIND_FIXED:
        raise ProposalInvalid("a fixed entry has no other forms")
    forms = _distinct_forms(forms, english)
    if len(forms) + 1 > FORM_CAP:
        raise ProposalInvalid(f"at most {FORM_CAP} forms")
    return forms


def _accept_audit(db: Session, proposal: Proposal, edits: Mapping[str, Any] | None) -> dict[str, Any]:
    """Accept writes the glossary entry like a glossary proposal; a flexible entry also gets its forms as listed forms."""
    payload = dict(proposal.payload or {})
    entry_edits = {k: v for k, v in (edits or {}).items() if k != "forms"}
    english, _, _, kind = _merged_fields(payload, entry_edits)
    forms = _audit_forms(payload, edits or {}, english, kind)  # refused before anything is written

    merged = _accept_glossary(db, proposal, entry_edits)
    if merged.get("settled"):
        return merged
    entry = db.query(GlossaryEntry).filter_by(source_term=proposal.key).one()
    db.add_all(GlossaryForm(entry_id=entry.id, text=text, status="listed", origin=AUDIT_KIND) for text in forms)
    return {**merged, "forms": forms}


def _accept_character(
    db: Session, proposal: Proposal, edits: Mapping[str, str] | None, mark_owner: bool = True, recheck: bool = True
) -> dict[str, Any]:
    payload = dict(proposal.payload or {})
    edits_map = dict(edits or {})

    raw_style = edits_map["style"] if "style" in edits_map else payload.get("style")
    style = (raw_style or "").strip()
    if not style:
        raise ProposalInvalid("speaking style must not be empty")

    is_new = bool(payload.get("is_new"))
    if not is_new:
        c = db.query(Character).filter_by(name_jp=proposal.key).first()
        if c is None:
            raise ProposalConflict(f'"{proposal.key}" is no longer a character')
        if (c.personality_prompt or "").strip():
            raise ProposalConflict(f'"{proposal.key}" already has a speaking style')
        c.personality_prompt = style
        if mark_owner:  # the judge's style is not the owner's edit: a later Scan may refresh it
            mark_edited(c, ["personality_prompt"])
        return {"style": style}

    raw_name = edits_map["name"] if "name" in edits_map else payload.get("name")
    name = (raw_name or "").strip()
    if not name:
        raise ProposalInvalid("name must not be empty")
    if any(ch in FORBIDDEN_IN_NAME for ch in name):
        raise ProposalInvalid("name may not contain [, ], 【, 】 or a line break")

    try:
        check_keys(db, [proposal.key])
    except KeyConflict as exc:
        raise ProposalConflict(f'"{exc.key}" is already held by {exc.owner}') from exc

    c = Character(
        name_jp=proposal.key,
        aliases=[],
        auto_named=False,
        personality_prompt=style,
        user_edited_fields=[],
    )
    apply_english_name(c, name_en=name)
    mark_edited(c, ["name_en", "family_en", "given_en", "personality_prompt"])
    try:
        with db.begin_nested():
            db.add(c)
            db.flush()
    except IntegrityError as exc:
        raise ProposalConflict(f'"{proposal.key}" is already held by another character') from exc

    resolve_speakers(db, recheck=recheck)
    return {"name": name, "style": style}


def _edited_rules(raw: Any) -> list[str]:
    """The owner's rule lines: stripped, empty ones dropped, each one a "- " line."""
    lines = (line.strip() for line in raw or ())
    bodies = (line[2:].strip() if line.startswith("- ") else line.lstrip("-").strip() for line in lines)
    rules = [f"- {body}" for body in bodies if body]
    if not rules:
        raise ProposalInvalid("the rule must not be empty")
    return rules


def _accept_style_guide(db: Session, proposal: Proposal, edits: Mapping[str, Any] | None) -> dict[str, Any]:
    payload = dict(proposal.payload or {})
    edits_map = dict(edits or {})
    from app.translation.prepare_style import STYLE_GUIDE_CUT  # prepare_style reaches this module through speakers

    project = db.query(Project).one()
    before = project.style_guide or ""

    if "rules" in payload:  # an addition: its lines go under Project rules of the guide as it is now
        rules = _edited_rules(edits_map["rules"] if "rules" in edits_map else payload["rules"])
        text = with_project_rules(before, rules)
        if len(text) > STYLE_GUIDE_CUT:
            raise ProposalConflict(f"the style guide would pass {STYLE_GUIDE_CUT:,} characters")
        event, owner_edited = "addition", "rules" in edits_map
        merged: dict[str, Any] = {"rules": rules, "text": text, "based_on": before}
    else:
        based_on = payload.get("based_on", "")
        if before != (based_on or ""):
            raise ProposalConflict("the style guide changed since this was proposed")
        raw_text = edits_map["text"] if "text" in edits_map else payload.get("text")
        text = (raw_text or "").strip()
        if not text:
            raise ProposalInvalid("style guide text must not be empty")
        event, owner_edited = ("base" if not before else "edit"), "text" in edits_map
        merged = {"text": text}

    seed_versions(db)  # a guide saved before History is its first version, so the change below has something to diff
    project.style_guide = text
    record_version(db, text, event=event, source="owner" if owner_edited else "reference")
    return merged


def _accept_context(db: Session, proposal: Proposal, edits: Mapping[str, Any] | None) -> dict[str, Any]:
    payload = dict(proposal.payload or {})
    edits_map = dict(edits or {})
    from app.translation.prepare_style import STYLE_GUIDE_CUT  # prepare_style reaches this module through speakers

    text = ((edits_map["text"] if "text" in edits_map else payload.get("text")) or "").strip()
    text = text.removeprefix(CONTEXT_OPENING).lstrip()  # with_context writes the opening; an edit may repeat it
    if not text:
        raise ProposalInvalid("the Context must not be empty")
    project = db.query(Project).one()
    if not (project.style_guide or "").strip():  # the run settles its own row once it has written the guide
        raise ProposalConflict("the Reference run writes the guide")
    guide = with_context(project.style_guide or "", text)  # the Context line as it is now, not as it was proposed
    if len(guide) > STYLE_GUIDE_CUT:
        raise ProposalConflict(f"the style guide would pass {STYLE_GUIDE_CUT:,} characters")
    seed_versions(db)
    project.style_guide = guide
    record_version(db, guide, event="context", source="owner" if "text" in edits_map else "reference")
    return {"text": text}


def accept(
    db: Session, proposal: Proposal, edits: Mapping[str, Any] | None = None, mark_owner: bool = True, *, recheck: bool = True
) -> None:
    """`recheck` False leaves the address terms' lines to the caller (accept_all re-checks once at its end)."""
    if proposal.status not in OPEN_STATUSES:
        raise ProposalConflict(f"proposal is already {proposal.status}")

    payload = dict(proposal.payload or {})
    if proposal.kind == "glossary":
        merged = _accept_glossary(db, proposal, edits)
    elif proposal.kind == AUDIT_KIND:
        merged = _accept_audit(db, proposal, edits)
    elif proposal.kind == "character":
        merged = _accept_character(db, proposal, edits, mark_owner, recheck)
    elif proposal.kind == "style_guide":
        merged = _accept_style_guide(db, proposal, edits)
    elif proposal.kind == CONTEXT_KIND:
        merged = _accept_context(db, proposal, edits)
    elif proposal.kind == "family_name":
        merged = accept_family_name(db, proposal, edits)
    elif proposal.kind == "identity":
        merged = accept_identity(db, proposal, edits)
    else:
        raise ProposalConflict(f"unknown proposal kind: {proposal.kind}")

    proposal.status = "accepted"
    proposal.payload = {**payload, **merged}
    db.flush()


def reject(db: Session, proposal: Proposal) -> None:
    if proposal.status not in OPEN_STATUSES:
        raise ProposalConflict(f"proposal is already {proposal.status}")
    proposal.status = "rejected"
    proposal.decided_at = datetime.now(UTC)
    db.flush()


def flag(db: Session, proposal: Proposal, reason: str, *, by: str = "the judge") -> None:
    """The judge (or a code check, named in `by`) doubts a pending proposal: it waits for the owner, with the reason
    on its note."""
    if proposal.status != "pending":
        raise ProposalConflict(f"proposal is already {proposal.status}")
    proposal.status = "flagged"
    proposal.note = f"{proposal.note or ''} (Flagged by {by}: {reason})".strip()
    db.flush()


def restore(db: Session, proposal: Proposal) -> None:
    if proposal.status != "rejected":
        raise ProposalConflict(f"proposal is not rejected (status is {proposal.status})")
    if proposal.kind == STYLE_GUIDE_KEY and db.query(Proposal.id).filter(
        Proposal.kind == STYLE_GUIDE_KEY, Proposal.status.in_(OPEN_STATUSES)
    ).first():
        raise ProposalConflict("another style guide addition is waiting")
    proposal.status = "pending"
    db.flush()


def _changed_since_accepted(what: str) -> ProposalConflict:
    return ProposalConflict(f"{what} changed since it was accepted")


def glossary_fields_edited(entry: GlossaryEntry, payload: Mapping[str, Any]) -> bool:
    """Accept wrote English, category, note and kind, with no source exclusions."""
    if entry.source_exclusions:
        return True
    if (entry.target_term, entry.kind) != (payload.get("english"), payload.get("kind", KIND_FIXED)):
        return True
    return (entry.category, entry.notes or "") != (payload.get("category", entry.category), payload.get("entry_note") or "")


def glossary_edited_since_accept(db: Session, entry: GlossaryEntry, payload: Mapping[str, Any]) -> bool:
    """Accept wrote those fields and no form, so a changed field or a listed form (the owner added or kept it) is the
    owner's edit. Pending forms, forms read out of the note and term notes are the app's and go with the entry."""
    if glossary_fields_edited(entry, payload):
        return True
    listed = db.query(GlossaryForm).filter_by(entry_id=entry.id, status="listed")
    return listed.filter(GlossaryForm.origin != NOTE_ORIGIN).first() is not None


def overlapping_glossary_entry(db: Session, key: str) -> GlossaryEntry | None:
    return next((e for e in db.query(GlossaryEntry).order_by(GlossaryEntry.id)
                 if key in e.source_term or e.source_term in key), None)


def _rollback_glossary(db: Session, proposal: Proposal) -> None:
    payload = proposal.payload or {}
    if payload.get("settled"):
        return
    held = db.query(GlossaryEntry).filter_by(source_term=proposal.key).first()
    if held is None:
        # A renamed entry is still the owner's edit: refuse when one now covers or sits inside the term.
        # ponytail: an unrelated longer or shorter term also refuses; the proposal then just stays accepted.
        if other := overlapping_glossary_entry(db, proposal.key):
            raise _changed_since_accepted(f'the glossary entry for "{proposal.key}" (now "{other.source_term}")')
        return
    if glossary_edited_since_accept(db, held, payload):
        raise _changed_since_accepted(f'the glossary entry for "{proposal.key}"')
    delete_entry_children(db, held.id)
    db.delete(held)


def _rollback_character(db: Session, proposal: Proposal) -> None:
    payload = proposal.payload or {}
    c = db.query(Character).filter_by(name_jp=proposal.key).first()
    if c is None:
        return
    if (c.personality_prompt or "") != payload.get("style"):
        raise _changed_since_accepted(f'the speaking style of "{proposal.key}"')
    if not payload.get("is_new"):
        c.personality_prompt = ""
        return
    if c.name_en != payload.get("name"):
        raise _changed_since_accepted(f'the name of "{proposal.key}"')
    db.execute(update(GlossaryEntry).where(GlossaryEntry.character_id == c.id).values(character_id=None, link_settled=False))
    db.delete(c)
    db.flush()
    resolve_speakers(db, recheck=False)  # its lines go back to null
    from app.qc.address import recheck_address_terms  # qc imports this module's neighbours

    recheck_address_terms(db, "Character deleted")  # and the terms it held are no longer held


def _rollback_style_guide(db: Session, proposal: Proposal) -> None:
    payload = proposal.payload or {}
    project = db.query(Project).one()
    if (project.style_guide or "") != payload.get("text"):
        raise _changed_since_accepted("the style guide")
    project.style_guide = payload.get("based_on", "")
    record_version(db, project.style_guide, event="edit", source="owner")


def rollback(db: Session, proposal: Proposal) -> None:
    """Undoes what Accept wrote, when it is still as Accept left it, and puts the proposal back to pending with the
    owner's edits kept. What was edited since is refused: the owner's later edit wins over the rollback."""
    if proposal.status != "accepted":
        raise ProposalConflict(f"proposal is not accepted (status is {proposal.status})")
    if proposal.kind in ("glossary", AUDIT_KIND):
        _rollback_glossary(db, proposal)
    elif proposal.kind == "character":
        _rollback_character(db, proposal)
    elif proposal.kind == "style_guide":
        _rollback_style_guide(db, proposal)
    elif proposal.kind == CONTEXT_KIND:
        raise ProposalConflict("the Context is undone from the guide's History")
    elif proposal.kind == "family_name":
        raise ProposalConflict("a family name is undone on the character")
    elif proposal.kind == "identity":
        rollback_identity(db, proposal)
    else:
        raise ProposalConflict(f"unknown proposal kind: {proposal.kind}")
    proposal.status = "pending"
    proposal.note = _ACCEPT_REASON.sub("", proposal.note or "")
    kept = {k: v for k, v in (proposal.payload or {}).items() if k not in ("settled", "accepted_by")}
    # A rolled-back audit term is the owner's to decide: the audit never asks about it again or replaces it.
    proposal.payload = {**kept, "rolled_back": True} if proposal.kind == AUDIT_KIND else kept
    db.flush()


def is_person_proposal(p: Proposal) -> bool:
    """A person-name proposal waits on Characters for the owner or the judge; bulk actions leave it alone."""
    return p.kind == "glossary" and (p.payload or {}).get("category") == "person"


def accept_all(db: Session, kinds: Sequence[str] = ("glossary", "character")) -> tuple[int, int]:
    props = (
        db.query(Proposal)
        .filter(Proposal.kind.in_(kinds), Proposal.status == "pending")
        .order_by(Proposal.id.asc())
        .all()
    )
    props = [p for p in props if not is_person_proposal(p)]
    accepted = 0
    skipped = 0
    for p in props:
        try:
            with db.begin_nested():
                accept(db, p, recheck=False)  # each new character would re-check every person term's lines under the write lock
            accepted += 1
        except (ProposalConflict, ProposalInvalid):
            skipped += 1
    if any(p.kind == "character" and p.status == "accepted" for p in props):
        from app.qc.address import recheck_address_terms  # qc imports this module's neighbours

        recheck_address_terms(db, "Speakers")
    return accepted, skipped


def reject_remaining(db: Session) -> int:
    """Rejects every pending or flagged proposal of every kind but the audit's and person-name glossary ones: those are decided one at a time."""
    props = db.query(Proposal).filter(Proposal.status.in_(OPEN_STATUSES), Proposal.kind != AUDIT_KIND).all()
    props = [p for p in props if not is_person_proposal(p)]
    for p in props:
        reject(db, p)
    return len(props)
