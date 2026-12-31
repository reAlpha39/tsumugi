"""What waits on each Reference page, the header's bulk-action counts, and what is in use."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.characters import unassigned_speakers
from app.db.models import Character, GlossaryEntry, GlossaryForm, Project, Proposal, ScriptFile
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


def reference_waiting(db: Session) -> dict[str, int]:
    counts = reference_counts(db)
    return {tab: counts[tab] for tab in _TABS}


def reference_in_use(db: Session) -> dict[str, int]:
    from app.translation.prepare_style import STYLE_GUIDE_CUT  # prepare_style reaches this module through speakers

    def count(model, *where) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    project = db.query(Project).one()
    scripts = set(db.scalars(select(ScriptFile.id)))
    return {
        "glossary": count(GlossaryEntry, GlossaryEntry.category != "person"),
        "characters": count(Character),
        "auto_named": count(Character, Character.auto_named.is_(True)),
        "style_guide_chars": len(project.style_guide or ""),
        "style_guide_max": STYLE_GUIDE_CUT,
        "routes": len(project.routes),
        "route_scripts": sum(script in scripts for route in project.routes for script in route["scripts"]),
    }
