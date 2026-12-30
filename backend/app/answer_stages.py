"""The stage of the run that gave an answer. Read-through and Re-review save theirs as `review`, and Read-through's
closing message as `escalate`, so whatever asks "was this line reviewed" holds. A person sees the stage that ran."""

from collections.abc import Collection
from typing import NamedTuple

from sqlalchemy.orm import Session

from app.db.models import AiResponse, Job

SHARED = ("review", "escalate")  # the stages others save under
NAMED = ("route_review", "rereview")  # those others


class Answer(NamedTuple):
    id: int  # the AiResponse's
    line_id: int
    revision_id: int | None
    saved_stage: str
    note: str | None
    stage: str


def _running(starts: dict[str, int], answer_id: int) -> str | None:
    """The stages run one after another, and each start is the last answer's id before it."""
    begun = [(start, order, key) for order, (key, start) in enumerate(starts.items()) if start < answer_id]
    return max(begun)[2] if begun else None  # of two with one start, the first answered nothing


def answer_stages(db: Session, line_ids: Collection[int]) -> list[Answer]:
    """The lines' answers saved as Review's or Escalate's, the oldest first, each with the stage that gave it."""
    rows = (
        db.query(AiResponse.id, AiResponse.line_id, AiResponse.revision_id, AiResponse.stage, AiResponse.note, AiResponse.job_id)
        .filter(AiResponse.line_id.in_(line_ids), AiResponse.stage.in_(SHARED))
        .order_by(AiResponse.id)
        .all()
    )
    jobs = db.query(Job.id, Job.summary).filter(Job.id.in_({row.job_id for row in rows}))
    starts = {job_id: (summary or {}).get("stage_starts") or {} for job_id, summary in jobs}
    out = []
    for row in rows:
        key = _running(starts.get(row.job_id, {}), row.id)
        out.append(Answer(row.id, row.line_id, row.revision_id, row.stage, row.note, key if key in NAMED else row.stage))
    return out
