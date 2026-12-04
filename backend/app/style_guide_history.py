"""The style guide's version history: one row per real change, with a label, who made it and the lines changed."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Project, StyleGuideVersion
from app.style_guide_text import PROJECT_RULES, change_label, line_changes, normalized

_WHO = {"owner": "you", "reference": "Reference", "assistant": "Assistant"}
_FIXED_LABELS = {"seed": "Saved before History", "base": "Written from the base guide", "restore": ""}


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
    return items[::-1]
