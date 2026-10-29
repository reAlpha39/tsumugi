"""JobEvent writing and pruning: the activity log behind the Run screen (spec 3)."""

from collections.abc import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db.models import Job, JobEvent
from app.queries import PIPELINE_RUN

# The kinds the Decisions view shows.
DECISION_KINDS = {"rewrote", "restored", "flagged", "settled", "guard", "fixed", "failed", "extracted", "tool"}
BULKY_KINDS: tuple[str, ...] = ("chunk_sent", "context", "reply")


def record(
    db: Session,
    job_id: int,
    stage: str,
    kind: str,
    message: str,
    *,
    line_ids: Sequence[int] = (),
    data: dict | None = None,
    chunk_index: int | None = None,
) -> JobEvent:
    """Adds the event without committing: the caller commits it alone or with the work it describes."""
    payload = dict(data) if data is not None else {}
    if chunk_index is not None:
        payload["chunk_index"] = chunk_index
    event = JobEvent(
        job_id=job_id,
        stage=stage,
        kind=kind,
        decision=kind in DECISION_KINDS,
        message=message,
        line_ids=list(line_ids),
        data=payload,
    )
    db.add(event)
    return event


def event_figures(db: Session, job_id: int) -> dict[str, int | None]:
    reply = JobEvent.kind == "reply"
    query = (
        select(
            func.count().filter(JobEvent.kind == "retry"),
            func.sum(JobEvent.data["tokens_in"].as_integer()).filter(reply),
            func.sum(JobEvent.data["tokens_out"].as_integer()).filter(reply),
            func.avg(JobEvent.data["latency_ms"].as_integer()).filter(reply),
        )
        .where(JobEvent.job_id == job_id)
    )
    retries, tokens_in, tokens_out, latency = db.execute(query).one()
    return {
        "retries": retries,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "avg_latency_ms": None if latency is None else round(latency),
    }


def prune_old_runs(db: Session, keep: int = 5) -> None:
    """Deletes the bulky events of older pipeline runs, saving their figures first."""
    recent = select(Job.id).where(PIPELINE_RUN).order_by(Job.id.desc()).limit(keep)
    old = select(Job.id).where(PIPELINE_RUN, Job.id.not_in(recent))
    bulky_job_ids = select(JobEvent.job_id).where(JobEvent.job_id.in_(old), JobEvent.kind.in_(BULKY_KINDS)).distinct()
    jobs_to_trim = db.scalars(select(Job).where(Job.id.in_(bulky_job_ids))).all()
    for job in jobs_to_trim:
        figures = job.summary.get("figures")
        if figures is None:
            figures = event_figures(db, job.id)
        job.summary = {**job.summary, "figures": figures, "trimmed": True}
    db.execute(delete(JobEvent).where(JobEvent.job_id.in_(old), JobEvent.kind.in_(BULKY_KINDS)))
