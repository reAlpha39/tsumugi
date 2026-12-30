"""Shared scope for the Scripts lines window and its counts."""

import re

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.characters import TAG_TRIM
from app.db.models import Line, Revision, ScriptFile
from app.importer import ORPHANED

AGENT_STAGES: frozenset[str] = frozenset({"review", "fluency", "escalate", "autofix"})
HASH_ID = re.compile(r"#([0-9]{1,15})")  # 15 digits keep the id inside SQLite's integer range


def latest_stage_subquery(db: Session):
    latest = db.query(Revision.line_id, func.max(Revision.id).label("id")).group_by(Revision.line_id).subquery()
    return db.query(Revision.id, Revision.line_id, Revision.stage).join(latest, Revision.id == latest.c.id).subquery()


def scope_query(db: Session, *, file_id: int | None = None, speaker: str | None = None,
                status: str | None = None, qc: str | None = None, q: str | None = None,
                agent: bool = False, include_orphans: bool = False,
                character_id: int | None = None, source: str | None = None):
    query = db.query(Line).join(ScriptFile, Line.file_id == ScriptFile.id)
    if not include_orphans and status != ORPHANED:
        query = query.filter(Line.status != ORPHANED)
    if file_id is not None:
        query = query.filter(Line.file_id == file_id)
    if speaker:
        query = query.filter(func.trim(Line.speaker_raw, TAG_TRIM) == speaker.strip(TAG_TRIM))
    if character_id is not None:
        query = query.filter(Line.character_id == character_id)
    if source:
        query = query.filter(Line.source_raw.icontains(source, autoescape=True))
    if status:
        query = query.filter(Line.status == status)
    if qc:
        query = query.filter(Line.qc_status == qc)
    if q and (by_id := HASH_ID.fullmatch(q.strip())):  # `#3366` is a line id, never a text search
        query = query.filter(Line.id == int(by_id[1]))
    elif q:
        query = query.filter(
            or_(
                Line.speaker_raw.icontains(q, autoescape=True),
                Line.source_raw.icontains(q, autoescape=True),
                Line.translation.icontains(q, autoescape=True),
            )
        )
    if agent:
        latest = latest_stage_subquery(db)
        query = query.join(latest, latest.c.line_id == Line.id).filter(latest.c.stage.in_(AGENT_STAGES))
    return query
