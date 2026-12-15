"""The style guide's version history: one row per real change, with a label, who made it and the lines changed."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Project, Proposal, StyleGuideVersion
from app.style_guide_text import PROJECT_RULES, change_label, line_changes, normalized

_WHO = {"owner": "you", "reference": "Reference", "assistant": "Assistant"}
_FIXED_LABELS = {"seed": "Saved before History", "base": "Written from the base guide", "restore": "", "context": "Replaced the Context"}


def _versions(db: Session) -> list[StyleGuideVersion]:
    return list(db.scalars(select(StyleGuideVersion).order_by(StyleGuideVersion.id)))


def record_version(
    db: Session, text: str, *, event: str, source: str | None, restored_from: int | None = None
) -> StyleGuideVersion | None:
    """Add a version unless the text matches the newest one apart from trailing spaces."""
    newest = db.scalars(select(StyleGuideVersion).order_by(StyleGuideVersion.id.desc())).first()
    if newest is not None and normalized(newest.text) == normalized(text):
        return None
    version = StyleGuideVersion(text=text, event=event, source=source, restored_from=restored_from)
    db.add(version)
    db.flush()
    return version


def seed_versions(db: Session) -> None:
    """A guide saved before History existed becomes its first version."""
    project = db.scalars(select(Project)).first()
    if project is None or not (project.style_guide or "").strip():
        return
    if db.scalars(select(StyleGuideVersion.id).limit(1)).first() is not None:
        return
    record_version(db, project.style_guide, event="seed", source=None)


def restore_version(db: Session, version_id: int) -> StyleGuideVersion | None:
    """Write an earlier version's text back as the guide and record that as a new version."""
    old = db.get(StyleGuideVersion, version_id)
    if old is None:
        raise LookupError(f"No style guide version {version_id}")
    project = db.scalars(select(Project)).one()
    project.style_guide = old.text
    return record_version(db, old.text, event="restore", source="owner", restored_from=old.id)


def _label(event: str, before: str, after: str, added: list[str]) -> str:
    if event in _FIXED_LABELS:
        return _FIXED_LABELS[event]
    if event == "addition":
        rules = [line for line in added if line.startswith("- ")] or added
        if len(rules) == 1 and rules[0].startswith("- "):
            return f'Added "{rules[0]}"'
        return f"Added {len(rules)} rules to {PROJECT_RULES}"
    return change_label(before, after)


def history_items(db: Session) -> list[dict]:
    """Every version, newest first."""
    versions = _versions(db)
    by_id = {version.id: version for version in versions}
    items = []
    for index, version in enumerate(versions):
        previous = versions[index - 1].text if index else None
        removed, added = line_changes(previous, version.text) if previous is not None else ([], [])
        source = by_id.get(version.restored_from) if version.event == "restore" else None
        items.append({
            "type": "version",
            "id": version.id,
            "event": version.event,
            "label": _label(version.event, previous or "", version.text, added),
            "who": _WHO.get(version.source or ""),
            "at": version.created_at.isoformat(),
            "added": added,
            "removed": removed,
            "current": index == len(versions) - 1,
            "restored_from_at": source.created_at.isoformat() if source else None,
        })
    items.reverse()
    rejected = db.scalars(select(Proposal).where(Proposal.kind == "style_guide", Proposal.status == "rejected"))
    for proposal in rejected:
        rules = (proposal.payload or {}).get("rules")
        if not rules:
            continue
        at = proposal.decided_at or proposal.created_at
        label = f'Rejected "{rules[0]}"' if len(rules) == 1 else f"Rejected {len(rules)} rules"
        items.insert(0, {"type": "rejected", "proposal_id": proposal.id, "label": label, "who": "you",
                         "at": at.isoformat(), "rules": list(rules)})
    # Stable sort: on an equal time the rejected items (inserted first) lead and versions keep their order.
    return sorted(items, key=lambda item: datetime.fromisoformat(item["at"]), reverse=True)


def migrate_style_proposals(db: Session) -> None:
    """A waiting whole-text addition (the old guide plus "- " lines) becomes its lines, so Accept places them
    under Project rules whatever the guide is by then. Any other row is left as it is."""
    for proposal in db.scalars(select(Proposal).where(Proposal.kind == "style_guide",
                                                      Proposal.status.in_(("pending", "flagged", "rejected")))):
        payload = proposal.payload or {}
        based_on, text = payload.get("based_on"), payload.get("text")
        if "rules" in payload or not based_on or not isinstance(text, str) or not text.startswith(based_on):
            continue
        rest = [line.strip() for line in text[len(based_on):].splitlines() if line.strip()]
        if rest and all(line.startswith("- ") for line in rest):
            kept = {k: v for k, v in payload.items() if k not in ("text", "based_on")}
            proposal.payload = {**kept, "rules": rest}
