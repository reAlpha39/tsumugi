"""What waits on the Reference page: one count per tab, plus the header's bulk-action counts."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.characters import unassigned_speakers
from app.db.models import GlossaryForm, Proposal
from app.proposals import OPEN_STATUSES

_PROPOSAL_KINDS = ("glossary", "character", "style_guide", "audit", "family_name", "identity", "context")
_TABS = ("glossary", "characters", "style_guide", "audit")


def reference_counts(db: Session) -> dict:
    rows = db.execute(
        select(Proposal.kind, Proposal.status, func.count()).where(Proposal.kind.in_(_PROPOSAL_KINDS)).group_by(Proposal.kind, Proposal.status)
    ).all()
    by = {(kind, status): n for kind, status, n in rows}

    def total(kind: str, statuses: tuple[str, ...]) -> int:
        return sum(by.get((kind, status), 0) for status in statuses)

    # a person-name proposal waits on Characters, not on Glossary
    def person_in(statuses: tuple[str, ...]) -> int:
        return db.scalar(select(func.count()).select_from(Proposal).where(
            Proposal.kind == "glossary", Proposal.status.in_(statuses), func.json_extract(Proposal.payload, "$.category") == "person")) or 0

    person = person_in(OPEN_STATUSES)
    open_forms = db.scalar(select(func.count()).select_from(GlossaryForm).where(GlossaryForm.status.in_(("pending", "flagged")))) or 0
    keyed = set(db.scalars(select(Proposal.key).where(Proposal.kind == "character", Proposal.status.in_(OPEN_STATUSES))))
    unnamed = sum(1 for tag, _ in unassigned_speakers(db, skip_orphans=True) if tag not in keyed)
    return {
        "glossary": total("glossary", OPEN_STATUSES) - person + open_forms,
        "characters": sum(total(kind, OPEN_STATUSES) for kind in ("character", "family_name", "identity")) + person + unnamed,
        "style_guide": total("style_guide", OPEN_STATUSES) + total("context", OPEN_STATUSES),
        "audit": total("audit", OPEN_STATUSES),
        "accept_all": total("glossary", ("pending",)) - person_in(("pending",)) + total("character", ("pending",)),
        "reject_all": sum(total(kind, OPEN_STATUSES) for kind in ("glossary", "character", "style_guide", "family_name", "identity", "context")) - person,
        "declined": total("glossary", ("declined",)) + total("character", ("declined",)),
    }


def reference_waiting(db: Session) -> int:
    counts = reference_counts(db)
    return sum(counts[tab] for tab in _TABS)
