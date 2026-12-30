"""Declines the machine-made speaking styles of walk-on, group and mask tags, with no model call."""

from collections.abc import Mapping, Sequence

from sqlalchemy.orm import Session

from app.db.models import Character, GlossaryEntry, Line, Proposal
from app.proposals import _ACCEPT_REASON, ProposalConflict, ProposalInvalid, accept, flag, rollback
from app.translation.prepare_judge import Settled
from app.translation.speaker_merge import _FLAG_REASON
from app.translation.style_judge import gate_name, is_known, judged_record, known_names_only, quoted_names
from app.translation.style_scope import WALK_ON_NOTE, speaker_line_counts, wants_style

DECLINED = "declined"
ROLLED_BACK = "rolled back and declined"
FAILED_PREFIX = "failed: "
_STATUSES = ("pending", "flagged", "accepted")


def decline_walk_on_styles(db: Session) -> list[tuple[Proposal, str]]:
    """Each changed or refused style proposal with its outcome: `declined`, `rolled back and declined` or
    `refused: <message>`. New-speaker proposals are `merge_held_speakers`'; an accepted style the owner wrote or edited
    is theirs and is left alone without a mention."""
    characters = db.query(Character).all()
    by_name = {c.name_jp: c for c in characters}
    counts = speaker_line_counts(db)
    props = (
        db.query(Proposal)
        .filter(Proposal.kind == "character", Proposal.status.in_(_STATUSES))
        .order_by(Proposal.id)
        .all()
    )
    results: list[tuple[Proposal, str]] = []
    for prop in props:
        char = by_name.get(prop.key)
        if (prop.payload or {}).get("is_new") or char is None or wants_style(char.name_jp, counts.get(char.id, 0), characters):
            continue
        outcome = DECLINED
        if prop.status == "accepted":
            if "personality_prompt" in (char.user_edited_fields or []):
                continue
            try:
                rollback(db, prop)
            except ProposalConflict as err:
                results.append((prop, f"refused: {err}"))
                continue
            outcome = ROLLED_BACK
        prop.status = "declined"
        prop.note = f"{_FLAG_REASON.sub('', prop.note or '')} ({WALK_ON_NOTE})".strip()
        results.append((prop, outcome))
    return results


def waited_names(judged: Mapping) -> list[str]:
    """The names a judge flag waits for: the one the gate refused (the reason then speaks for the style, and what it
    quotes holds nothing up), else the recorded `waiting`, or the names the reason quotes in a flag older than that."""
    if name := gate_name(judged.get("gate", "")):
        return [name]
    return list(judged["waiting"]) if "waiting" in judged else quoted_names(judged.get("reason", ""))


def _mixed_samples(prop: Proposal, holder: Character, sample_lines: Mapping[int, Line]) -> bool:
    ids = (prop.payload or {}).get("sample_line_ids") or []
    return any(lid in sample_lines and sample_lines[lid].character_id != holder.id for lid in ids)


def heal_reason(
    prop: Proposal,
    holder: Character | None,
    characters: Sequence[Character],
    glossary: Sequence[GlossaryEntry],
    counts: Mapping[int, int],
    sample_lines: Mapping[int, Line],
) -> str | None:
    """Why the judge should look at this style proposal again: `names` (a flag whose waited-for names are now all
    known), `known_names` (a flag whose only objection named people the project knows, written before the judge saw
    their given and family English) or `samples` (a decision made once on samples that held another speaker's
    lines); None when it should not be asked: an owner's decision or cleared style, a proposal the judge never
    judged, or one that needs nothing."""
    payload = prop.payload or {}
    judged = payload.get("judged") or {}
    if (
        prop.kind != "character" or payload.get("is_new") or holder is None
        or not wants_style(holder.name_jp, counts.get(holder.id, 0), characters)
        or judged.get("runner") in (None, "", "name check")
    ):
        return None
    if (
        prop.status == "flagged" and not (holder.personality_prompt or "").strip()
        and "personality_prompt" not in (holder.user_edited_fields or [])
    ):
        waiting = waited_names(judged)
        if waiting and all(is_known(n, characters, glossary) for n in waiting):
            return "names"
        if not judged.get("gate") and known_names_only(judged.get("reason") or "", characters, glossary):
            return "known_names"
        return "samples" if not judged.get("labeled") and _mixed_samples(prop, holder, sample_lines) else None
    if (
        prop.status == "accepted" and judged.get("verdict") in ("accept", "edit") and not judged.get("labeled")
        and holder.personality_prompt == payload.get("style")
        and "personality_prompt" not in (holder.user_edited_fields or [])
    ):
        return "samples" if _mixed_samples(prop, holder, sample_lines) else None
    return None


def heal_inputs(
    db: Session, props: Sequence[Proposal]
) -> tuple[list[Character], list[GlossaryEntry], dict[int, int], dict[int, Line]]:
    """What `heal_reason` reads, once: the characters, the accepted glossary, the line counts and the proposals' sample lines."""
    ids = {lid for p in props for lid in (p.payload or {}).get("sample_line_ids") or []}
    lines = {ln.id: ln for ln in db.query(Line).filter(Line.id.in_(ids))} if ids else {}
    return db.query(Character).all(), db.query(GlossaryEntry).all(), speaker_line_counts(db), lines


def heal_candidates(db: Session) -> list[int]:
    props = (
        db.query(Proposal)
        .filter(Proposal.kind == "character", Proposal.status.in_(("flagged", "accepted")))
        .order_by(Proposal.id)
        .all()
    )
    characters, glossary, counts, lines = heal_inputs(db, props)
    by_name = {c.name_jp: c for c in characters}
    return [p.id for p in props if heal_reason(p, by_name.get(p.key), characters, glossary, counts, lines)]


def apply_heal(
    db: Session,
    prop: Proposal,
    holder: Character,
    settled: Settled,
    runner: str,
    characters: Sequence[Character],
    glossary: Sequence[GlossaryEntry],
) -> str:
    """Writes the judge's second answer: `accepted`, `edited`, `flagged` or `failed: <message>` (nothing written)."""
    flag_reason = settled.gate or settled.reason
    was_accepted = prop.status == "accepted"
    try:
        with db.begin_nested():
            if settled.verdict == "flag" and was_accepted:
                rollback(db, prop)
                flag(db, prop, flag_reason)
            elif settled.verdict == "flag":
                prop.note = f"{_FLAG_REASON.sub('', prop.note or '')} (Flagged by the judge: {flag_reason})".strip()
            elif prop.status == "flagged":
                prop.note = _FLAG_REASON.sub("", prop.note or "")
                accept(db, prop, settled.edits, mark_owner=False)
                prop.note = f"{prop.note} (Accepted by the judge: {settled.reason})".strip()
            judged = {"judged": judged_record(settled, runner, characters, glossary)}
            if was_accepted and settled.verdict == "edit":
                holder.personality_prompt = settled.edits["style"]
                judged["style"] = settled.edits["style"]  # a later rollback still matches
                prop.note = f"{_ACCEPT_REASON.sub('', prop.note or '')} (Accepted by the judge: {settled.reason})".strip()
            prop.payload = {**prop.payload, **judged}
            db.flush()
    except (ProposalConflict, ProposalInvalid) as exc:
        return f"{FAILED_PREFIX}{exc}"
    return {"flag": "flagged", "edit": "edited"}.get(settled.verdict, "accepted")
