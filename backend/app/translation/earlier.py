from collections.abc import Sequence
from dataclasses import dataclass
import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AiResponse, Line, Revision
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask_for_line, mask_translation

RESTORE_BLOCK_INTRO = (
    "\n\nEarlier shortenings of these lines were rejected by review because they lost meaning. "
    "Do not repeat them: keep what each review note says was lost, and fit the box another way.\n"
)


@dataclass(frozen=True)
class Earlier:
    text: str
    changed_by: str


def earlier_text(db: Session, line: Line, *, ignore_reviews: bool = False) -> Earlier | None:
    revisions = db.scalars(
        select(Revision).where(Revision.line_id == line.id)
        .order_by(Revision.created_at.desc(), Revision.id.desc())
    ).all()
    latest_answer = None if ignore_reviews else db.scalar(
        select(func.max(AiResponse.created_at)).where(
            AiResponse.line_id == line.id,
            (AiResponse.stage == "review") | (
                (AiResponse.stage == "escalate") & AiResponse.action.in_(("kept", "rewrote"))
            ),
        )
    )
    stages = []
    for revision in revisions:
        if revision.stage not in ("fluency", "autofix") or (
            latest_answer is not None and revision.created_at <= latest_answer
        ):
            if not stages or revision.text == line.translation:
                return None
            names = {"fluency": "Fluency", "autofix": "Auto-fix"}
            ordered = list(dict.fromkeys(reversed(stages)))
            return Earlier(revision.text, ", then ".join(
                names[stage] if i == 0 else names[stage].lower()
                for i, stage in enumerate(ordered)
            ))
        stages.append(revision.stage)
    return None


@dataclass(frozen=True)
class Restore:
    candidate: str
    note: str


def restores(db: Session, line: Line) -> list[Restore]:
    """Re-review restores whose text is the line's current text, newest first."""
    found = []
    revisions = db.query(Revision).filter_by(line_id=line.id).order_by(Revision.id.desc())
    for revision in revisions:
        if revision.stage not in ("review", "fluency", "autofix"):
            break  # a human edit, fresh draft, TM or Escalate decision permits reconsideration
        rejected = revision.rejected_autofix
        if revision.text != line.translation or not rejected or rejected.get("source") != line.source_raw:
            continue
        note = db.scalar(
            select(AiResponse.note).where(
                AiResponse.revision_id == revision.id, AiResponse.stage == "review"
            ).order_by(AiResponse.id.desc())
        )
        found.append(Restore(rejected["candidate"], note or ""))
    return found


def restore_block(db: Session, lines: Sequence[Line], config: ParserConfig, *, engine: str = 'kirikiri') -> str:
    entries = []
    for line in lines:
        found = restores(db, line)
        masked = mask_for_line(line, config, engine=engine) if found else None
        entries += [
            {"id": str(line.id), "rejected_candidate": mask_translation(r.candidate, masked),
             "review_note": r.note}
            for r in found
        ]
    return RESTORE_BLOCK_INTRO + json.dumps(entries, ensure_ascii=False) if entries else ""
