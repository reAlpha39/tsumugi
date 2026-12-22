"""JobEvent writing and pruning: the activity log behind the Run screen (spec 3)."""

from collections.abc import Sequence
from typing import TYPE_CHECKING

from sqlalchemy import case, delete, func, select
from sqlalchemy.orm import Session

from app.characters import attach_name_parts
from app.db.models import Job, JobEvent
from app.queries import PIPELINE_RUN
from app.translation.runners import Runner
from app.translation.speaker_merge import merge_held_speakers, merge_message

if TYPE_CHECKING:
    from app.translation.speakers import Naming

# The kinds the Decisions view shows.
DECISION_KINDS = {
    "approval", "assistant", "rewrote", "restored", "flagged", "settled", "guard", "fixed", "failed", "extracted", "tool", "batch_sent", "batch_done", "fallback", "warning", "judged",
}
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
    decision: bool | None = None,
) -> JobEvent:
    """Adds the event without committing: the caller commits it alone or with the work it describes."""
    payload = dict(data) if data is not None else {}
    if chunk_index is not None:
        payload["chunk_index"] = chunk_index
    event = JobEvent(
        job_id=job_id,
        stage=stage,
        kind=kind,
        decision=kind in DECISION_KINDS if decision is None else decision,
        message=message,
        line_ids=list(line_ids),
        data=payload,
    )
    db.add(event)
    return event


def record_naming_reply(db: Session, job_id: int, stage: str, naming: "Naming") -> None:
    """The naming call's usage, as a reply event marked `naming` so the job's figures can tell it from a draft's.
    Nothing when the glossary named every tag and no call was made."""
    if naming.tokens_in is None and naming.latency_ms == 0:
        return
    data = {"tokens_in": naming.tokens_in, "tokens_out": naming.tokens_out, "latency_ms": naming.latency_ms, "naming": True}
    if naming.cost is not None:
        data["cost"] = naming.cost
    record(db, job_id, stage, "reply", f"Reply in {naming.latency_ms / 1000:.1f} s: speaker names", data=data)


def record_naming_conflicts(db: Session, job_id: int, stage: str, naming: "Naming") -> None:
    """One info event per tag left unnamed because the name check refused the model's guess, and one per open
    new-speaker proposal a new character settled."""
    for tag, reason in naming.conflicts.items():
        record(db, job_id, stage, "info", f'Left "{tag}" unnamed: {reason}')
    for old_key, action, holder in naming.merged:
        record(db, job_id, stage, "info", merge_message(old_key, action, holder))


def attach_and_record_name_parts(db: Session, job_id: int, stage: str) -> None:
    """Attaches each unheld speaker tag that is a part of one character's name to that character (an alias), settles
    any open new-speaker proposal for it, logs each attach, skip and settle, and counts the attaches in the job's
    summary as `name_part_aliases` (left out when none). The caller commits."""
    attached, skipped = attach_name_parts(db)
    for tag, holder in attached:
        record(db, job_id, stage, "info", f'Attached "{tag}" to {holder.name_jp} (part of the name)')
    for tag, holder in skipped:
        message = f'Did not attach "{tag}" to {holder.name_jp} (part of the name): you edited its aliases'
        record(db, job_id, stage, "info", message)
    if attached:
        for _, action, holder_name, old_key in merge_held_speakers(db):
            record(db, job_id, stage, "info", merge_message(old_key, action, holder_name))
        job = db.get(Job, job_id)
        job.summary = {**job.summary, "name_part_aliases": len(attached)}


def _cached(tokens: int | None) -> dict[str, int]:
    """The cached part of the input tokens, left out when no reply reported one: unknown is not zero."""
    return {} if tokens is None else {"tokens_cached": tokens}


def event_figures(db: Session, job_id: int) -> dict[str, int | float | bool | None]:
    reply, batch_done = JobEvent.kind == "reply", JobEvent.kind == "batch_done"
    cost = JobEvent.data["cost"].as_float()
    is_batch = JobEvent.data["batch"].as_boolean().is_(True)
    counted_done = batch_done & JobEvent.data["counted"].as_boolean().is_(True)  # a batch cost no reply carries
    query = (
        select(
            func.count().filter(JobEvent.kind == "retry"),
            func.sum(JobEvent.data["tokens_in"].as_integer()).filter(reply),
            func.sum(JobEvent.data["tokens_out"].as_integer()).filter(reply),
            func.sum(JobEvent.data["tokens_cached"].as_integer()).filter(reply),
            func.avg(JobEvent.data["latency_ms"].as_integer()).filter(reply),
            func.sum(cost).filter(reply),
            func.sum(cost).filter(counted_done),
            func.sum(cost).filter(reply & is_batch),
            func.count().filter(batch_done | (reply & is_batch)),
            func.count().filter(reply & ~is_batch & JobEvent.data["tokens_in"].as_integer().is_not(None) & cost.is_(None)),
        )
        .where(JobEvent.job_id == job_id)
    )
    retries, tokens_in, tokens_out, tokens_cached, latency, reply_cost, done_cost, batch_reply_cost, batch_events, unpriced = (
        db.execute(query).one()
    )
    costs = [c for c in (reply_cost, done_cost) if c is not None]
    batch_costs = [c for c in (batch_reply_cost, done_cost) if c is not None]
    return {
        "retries": retries,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        **_cached(tokens_cached),
        "avg_latency_ms": None if latency is None else round(latency),
        "cost": sum(costs) if costs else None,
        "batch_cost": (sum(batch_costs) if batch_costs else 0.0) if batch_events else None,
        "cost_partial": unpriced > 0,
    }


def stage_figures(db: Session, job_id: int) -> dict[str, dict]:
    """Calls, tokens and cost per stage. A fallback runner's replies count under `fallback`, speaker naming under
    `names`. A stage with neither a reply nor a counted batch cost is absent."""
    stage = case(
        (JobEvent.data["fallback"].as_boolean().is_(True), "fallback"),
        (JobEvent.data["naming"].as_boolean().is_(True), "names"),
        else_=JobEvent.stage,
    )
    reply = JobEvent.kind == "reply"
    cost = JobEvent.data["cost"].as_float()
    counted_done = (JobEvent.kind == "batch_done") & JobEvent.data["counted"].as_boolean().is_(True)
    query = (
        select(
            stage,
            func.count().filter(reply),
            func.sum(JobEvent.data["tokens_in"].as_integer()).filter(reply),
            func.sum(JobEvent.data["tokens_out"].as_integer()).filter(reply),
            func.sum(JobEvent.data["tokens_cached"].as_integer()).filter(reply),
            func.sum(cost).filter(reply | counted_done),
        )
        .where(JobEvent.job_id == job_id, reply | counted_done)
        .group_by(stage)
    )
    return {
        key: {"calls": calls, "tokens_in": tokens_in, "tokens_out": tokens_out, "cost": total, **_cached(tokens_cached)}
        for key, calls, tokens_in, tokens_out, tokens_cached, total in db.execute(query)
    }


def figures_with_stages(db: Session, job_id: int) -> dict:
    return {**event_figures(db, job_id), "by_stage": stage_figures(db, job_id)}


def runner_record(runner: Runner) -> dict[str, str]:
    """What a job keeps of a runner: its name and its kind (`api` or `agy`)."""
    return {"name": runner.name, "kind": runner.author.split(":", 1)[0]}


def prune_old_runs(db: Session, keep: int = 5) -> None:
    """Deletes the bulky events of older pipeline runs, saving their figures first."""
    recent = select(Job.id).where(PIPELINE_RUN).order_by(Job.id.desc()).limit(keep)
    old = select(Job.id).where(PIPELINE_RUN, Job.id.not_in(recent))
    bulky_job_ids = select(JobEvent.job_id).where(JobEvent.job_id.in_(old), JobEvent.kind.in_(BULKY_KINDS)).distinct()
    jobs_to_trim = db.scalars(select(Job).where(Job.id.in_(bulky_job_ids))).all()
    for job in jobs_to_trim:
        figures = job.summary.get("figures")
        if figures is None:
            figures = figures_with_stages(db, job.id)
        job.summary = {**job.summary, "figures": figures, "trimmed": True}
    db.execute(delete(JobEvent).where(JobEvent.job_id.in_(old), JobEvent.kind.in_(BULKY_KINDS)))
