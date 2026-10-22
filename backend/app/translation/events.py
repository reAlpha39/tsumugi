"""JobEvent writing and pruning: the activity log behind the Run screen (spec 3)."""

from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Job, JobEvent

# The kinds the Decisions view shows.
DECISION_KINDS = {"rewrote", "flagged", "settled", "guard", "fixed", "failed", "extracted"}


def record(
    db: Session,
    job_id: int,
    stage: str,
    kind: str,
    message: str,
    *,
    line_ids: Sequence[int] = (),
    data: dict | None = None,
) -> JobEvent:
    """Adds the event without committing: the caller commits it alone or with the work it describes."""
    event = JobEvent(
        job_id=job_id,
        stage=stage,
        kind=kind,
        decision=kind in DECISION_KINDS,
        message=message,
        line_ids=list(line_ids),
        data=data or {},
    )
    db.add(event)
    return event


def prune_old_runs(db: Session, keep: int = 5) -> None:
    """Deletes the events of every pipeline run but the `keep` newest; AiResponse and Revision keep the history."""
    pipeline = Job.options["pipeline"].as_boolean()
    recent = select(Job.id).where(pipeline).order_by(Job.id.desc()).limit(keep)
    old = select(Job.id).where(pipeline, Job.id.not_in(recent))
    db.execute(delete(JobEvent).where(JobEvent.job_id.in_(old)))
