from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AiResponse, Line, Revision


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
