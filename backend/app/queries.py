"""The one home of the Needs you rule and the line counts (Tasks 13 and 18 import these)."""

from sqlalchemy import ColumnElement, Integer, and_, bindparam, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import Job, Line
from app.db.session import INTERRUPTED_STATUSES  # the statuses of a job that is still live
from app.importer import ORPHANED


def latest_pipeline_job(db: Session) -> Job | None:
    query = select(Job).where(Job.options["pipeline"].as_boolean()).order_by(Job.id.desc()).limit(1)
    return db.scalars(query).first()


def active_extract_job_id(db: Session) -> int | None:
    """The agent's job while it is queued, running or paused. A dump and an agent never run together."""
    live = Job.options["extract"].as_boolean() & Job.status.in_(INTERRUPTED_STATUSES)
    return db.scalars(select(Job.id).where(live).order_by(Job.id.desc()).limit(1)).first()


def failed_line_ids(db: Session) -> set[int]:
    job = latest_pipeline_job(db)
    return {line_id for entry in job.log for line_id in entry["line_ids"]} if job else set()


def needs_you_filter(db: Session) -> ColumnElement[bool]:
    # Rendered as literals: a run that failed every line would pass SQLite's bound-variable limit.
    ids = sorted(failed_line_ids(db))
    failed = bindparam("failed_line_ids", ids, type_=Integer, expanding=True, literal_execute=True)
    # An orphan leaves once its translation is discarded; a failure once the line gets a translation.
    return or_(
        and_(Line.status == "drafted", or_(Line.qc_status != "clean", func.json_array_length(Line.flags) > 0)),
        and_(Line.status == ORPHANED, Line.translation.is_not(None)),
        and_(Line.id.in_(failed), Line.translation.is_(None)),
    )


def progress(db: Session) -> dict[str, int]:
    live = Line.status != ORPHANED
    conditions = {
        "total": live,
        "translated": and_(live, Line.translation.is_not(None)),
        "accepted": Line.status == "accepted",
        "reviewed": Line.status == "reviewed",
        "approved": Line.status == "approved",
        "needs_you": needs_you_filter(db),
        "errors": and_(live, Line.qc_status == "error"),
        "warnings": and_(live, Line.qc_status == "warning"),
    }
    counts = db.execute(select(*(func.count().filter(c) for c in conditions.values())).select_from(Line)).one()
    return dict(zip(conditions, counts))
