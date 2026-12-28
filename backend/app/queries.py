"""The one home of the Triage rule and the line counts (Tasks 13 and 18 import these)."""

from collections.abc import Iterable

from fastapi import HTTPException
from sqlalchemy import ColumnElement, Integer, and_, bindparam, func, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.db.models import AiResponse, Job, Line, Proposal, Revision
from app.db.session import INTERRUPTED_STATUSES  # the statuses of a job that is still live
from app.importer import ORPHANED
from app.proposals import OPEN_STATUSES


PIPELINE_RUN = Job.options["pipeline"].as_boolean()
PREPARE_RUN = Job.options["prepare"].as_boolean()
AUDIT_RUN = Job.options["audit"].as_boolean()
NAMES_RUN = Job.options["name_speakers"].as_boolean()
EXTRACT_RUN = Job.options["extract"].as_boolean()
# The runs the Logs page lists; the assistant job and single-stage runs stay out.
LISTED_RUN = or_(PIPELINE_RUN, PREPARE_RUN, AUDIT_RUN, NAMES_RUN, EXTRACT_RUN)


def refuse_if_pipeline_running(db: Session) -> None:
    if db.scalars(select(Job.id).where(PIPELINE_RUN, Job.status.in_(INTERRUPTED_STATUSES))).first():
        raise HTTPException(status_code=409, detail="a run is in progress; wait for it to finish")


def latest_pipeline_job(db: Session) -> Job | None:
    query = select(Job).where(PIPELINE_RUN).order_by(Job.id.desc()).limit(1)
    return db.scalars(query).first()


def latest_prepare_job(db: Session) -> Job | None:
    query = select(Job).where(PREPARE_RUN).order_by(Job.id.desc()).limit(1)
    return db.scalars(query).first()


def latest_audit_job(db: Session) -> Job | None:
    query = select(Job).where(AUDIT_RUN).order_by(Job.id.desc()).limit(1)
    return db.scalars(query).first()


_EXTRACT_LIVE = or_(Job.status.in_(INTERRUPTED_STATUSES), and_(Job.status == "cancelled", Job.finished_at.is_(None)))


def active_extract(db: Session) -> tuple[int | None, str | None]:
    """The live extraction job and its method, including legacy agent jobs and one stopped but not yet finished."""
    live = Job.options["extract"].as_boolean()
    job = db.scalars(select(Job).where(live, _EXTRACT_LIVE).order_by(Job.id.desc()).limit(1)).first()
    return (job.id, job.options.get("method") or "agent") if job else (None, None)


def active_extract_job_id(db: Session) -> int | None:
    return db.scalars(select(Job.id).where(
        Job.options["extract"].as_boolean(), _EXTRACT_LIVE,
    ).order_by(Job.id.desc()).limit(1)).first()


def failed_line_ids(db: Session) -> set[int]:
    job = latest_pipeline_job(db)
    return {line_id for entry in job.log for line_id in entry["line_ids"]} if job else set()


def _stage_failed_line_ids(db: Session, prefix: str) -> set[int]:
    job = latest_pipeline_job(db)
    return (
        {
            line_id
            for entry in job.log
            if entry.get("error", "").startswith(prefix)
            for line_id in entry.get("line_ids", [])
        }
        if job
        else set()
    )


def review_failed_line_ids(db: Session) -> set[int]:
    return _stage_failed_line_ids(db, "Review failed:")


def fluency_failed_line_ids(db: Session) -> set[int]:
    return _stage_failed_line_ids(db, "Fluency failed:")


def line_id_in(ids: Iterable[int], name: str, column: InstrumentedAttribute[int] = Line.id) -> ColumnElement[bool]:
    """The column IN ids rendered as literals so a long list never exceeds SQLite's bound-variable limit."""
    param = bindparam(name, sorted(ids), type_=Integer, expanding=True, literal_execute=True)
    return column.in_(param)


def needs_you_filter(db: Session) -> ColumnElement[bool]:
    # An orphan leaves once its translation is discarded; a failure once the line gets a translation.
    return or_(
        and_(Line.status == "drafted", or_(Line.qc_status != "clean", func.json_array_length(Line.flags) > 0)),
        and_(
            Line.status == "drafted",
            line_id_in(review_failed_line_ids(db), "review_failed_line_ids"),
            needs_review_filter(),
        ),
        and_(
            Line.status == "drafted",
            line_id_in(fluency_failed_line_ids(db), "fluency_failed_line_ids"),
            needs_polish_filter(),
        ),
        and_(Line.status == ORPHANED, Line.translation.is_not(None)),
        and_(line_id_in(failed_line_ids(db), "failed_line_ids"), Line.translation.is_(None)),
    )


def needs_review_filter() -> ColumnElement[bool]:
    """True when no review answer for the line has created_at later than the line's newest Revision with
    stage in ("draft", "autofix", "fluency", "tm") (a line with no such revision counts any answer as newer). A
    review answer is an AiResponse(stage="review"), or an AiResponse(stage="escalate") whose action is "kept"
    or "rewrote": Escalate reads the current text against the Japanese with the widest context, so its keep or
    rewrite stands in for the review a flagged line never got after auto-fix repaired it (the re-review skips
    flagged lines; a flagged escalate answer does not count). Escalate's own revision (stage "escalate") is
    outside the revision list."""
    latest_rev = (
        select(func.max(Revision.created_at))
        .where(
            Revision.line_id == Line.id,
            Revision.stage.in_(("draft", "autofix", "fluency", "tm")),
        )
        .correlate(Line)
        .scalar_subquery()
    )
    has_newer_review = (
        select(AiResponse.id)
        .where(
            AiResponse.line_id == Line.id,
            or_(
                AiResponse.stage == "review",
                and_(AiResponse.stage == "escalate", AiResponse.action.in_(("kept", "rewrote"))),
            ),
            or_(
                latest_rev.is_(None),
                AiResponse.created_at > latest_rev,
            ),
        )
        .correlate(Line)
        .exists()
    )
    return ~has_newer_review


def needs_polish_filter() -> ColumnElement[bool]:
    """True when no polish answer for the line has created_at later than the line's newest Revision with
    stage in ("draft", "tm") (a line with no such revision counts any answer as newer). A polish answer is an
    AiResponse(stage="fluency"), or an AiResponse(stage="escalate") whose action is "kept" or "rewrote":
    Escalate reads a flagged line against the Japanese with the widest context, so its keep or rewrite
    stands in for the polish Fluency skipped (a flagged escalate answer does not)."""
    latest_rev = (
        select(func.max(Revision.created_at))
        .where(
            Revision.line_id == Line.id,
            Revision.stage.in_(("draft", "tm")),
        )
        .correlate(Line)
        .scalar_subquery()
    )
    has_newer_fluency = (
        select(AiResponse.id)
        .where(
            AiResponse.line_id == Line.id,
            or_(
                AiResponse.stage == "fluency",
                and_(AiResponse.stage == "escalate", AiResponse.action.in_(("kept", "rewrote"))),
            ),
            or_(
                latest_rev.is_(None),
                AiResponse.created_at > latest_rev,
            ),
        )
        .correlate(Line)
        .exists()
    )
    return ~has_newer_fluency


def needs_escalation_filter() -> ColumnElement[bool]:
    """True when the line has no AiResponse(stage="escalate") newer than its newest Revision whose stage is not
    "escalate" (a rewrite writes its own revision and AiResponse in the same clock tick, so counting that
    revision would ask the line again every run; a line with no such revision counts any escalate response as
    newer), or when a Spot-check send-back (AiResponse stage "spot-check", action "sent_back") is newer than
    the line's newest escalate response."""
    latest_rev = (
        select(func.max(Revision.created_at))
        .where(Revision.line_id == Line.id, Revision.stage != "escalate")
        .correlate(Line)
        .scalar_subquery()
    )
    latest_esc = (
        select(func.max(AiResponse.created_at))
        .where(AiResponse.line_id == Line.id, AiResponse.stage == "escalate")
        .correlate(Line)
        .scalar_subquery()
    )
    answered = and_(latest_esc.is_not(None), or_(latest_rev.is_(None), latest_esc > latest_rev))
    sent_back_since = (
        select(AiResponse.id)
        .where(
            AiResponse.line_id == Line.id,
            AiResponse.stage == "spot-check",
            AiResponse.action == "sent_back",
            AiResponse.created_at > latest_esc,
        )
        .correlate(Line)
        .exists()
    )
    return or_(~answered, sent_back_since)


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


def pending_proposal_count(db: Session) -> int:
    query = select(func.count()).select_from(Proposal).where(Proposal.status.in_(OPEN_STATUSES))
    return db.scalar(query) or 0
