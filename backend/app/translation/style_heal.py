"""Declines the machine-made speaking styles of walk-on, group and mask tags, with no model call."""

from sqlalchemy.orm import Session

from app.db.models import Character, Proposal
from app.proposals import ProposalConflict, rollback
from app.translation.speaker_merge import _FLAG_REASON
from app.translation.style_scope import WALK_ON_NOTE, speaker_line_counts, wants_style

DECLINED = "declined"
ROLLED_BACK = "rolled back and declined"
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
