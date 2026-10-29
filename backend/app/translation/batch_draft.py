"""Draft by OpenRouter batch: every chunk of the Draft stage goes out as one batch (or a few, when the endpoint
answers 413), the stage polls until each batch ends, and the answers are then saved like a normal draft.
Pause holds the polling. Stop ends the stage at once: the batch keeps running at OpenRouter and is billed."""

import time
from collections import Counter
from collections.abc import Callable
from dataclasses import replace

from sqlalchemy.orm import Session

from app.db.models import Job, Line, Project
from app.engines.kirikiri.ks_parser import ParseError
from app.projects import ProjectContext, parser_config
from app.qc.rules import reimport_message
from app.translation import pipeline
from app.translation.chunker import build_context
from app.translation.events import record
from app.translation.openrouter_batch import BatchClient, BatchError, BatchState, Submitted
from app.translation.runners import ApiRunner, ChunkRequest, Runner

BATCH_POLL_S = 30
POLL_ERROR_LIMIT = 10  # failed polls in a row, per batch, that fail the stage
TERMINAL = {"completed", "failed", "expired", "cancelled"}

ChunkEntry = tuple[int, list[Line]]  # the chunk's 1-based index in the job and its lines
Built = dict[str, tuple[ChunkEntry, ChunkRequest, object]]  # custom_id -> chunk, request, context


def is_batch_runner(runner: Runner) -> bool:
    return isinstance(runner, ApiRunner) and runner.config.batch


def save_batch(
    ctx: ProjectContext,
    run: "pipeline._Run",
    chunks_by_id: dict[str, ChunkEntry],
    state: BatchState,
    client: BatchClient,
    *,
    batch_id: str,
    elapsed_s: float,
) -> None:
    """Saves an ended batch's answers, falls back for a few failed chunks, deletes the batch (Task 5)."""
    raise NotImplementedError


def _halt(run: "pipeline._Run", message: str) -> None:
    run.streaks.message = message
    run.streaks.halted.set()  # _run writes the failed event from this


def _row(sub: Submitted, status: str, done: int | None = None, total: int | None = None) -> dict:
    indexes = [int(cid) for cid in sub.custom_ids]
    return {"id": sub.id, "chunks": [min(indexes), max(indexes)], "status": status, "done": done, "total": total}


def _set_rows(job: Job, rows: dict[str, dict]) -> None:
    job.summary = {**job.summary, "batch": list(rows.values())}  # the waiting state the Run screen reads


def _count(n: int, word: str) -> str:
    return f"{n:,} {word}" if n == 1 else f"{n:,} {word}s"


def _build(ctx: ProjectContext, db: Session, run: "pipeline._Run", job: Job, entries: list[ChunkEntry]) -> Built:
    """Every chunk's request, built up front. A chunk whose source no longer parses is failed here, as in a run."""
    project = db.get(Project, ctx.slug)
    config = parser_config(project)
    built: Built = {}
    for index, chunk in entries:
        try:
            context = build_context(db, chunk, config)
            request = pipeline._request(db, project, chunk, context)
        except ParseError as e:
            failure = pipeline.Failure([line.id for line in chunk], reimport_message(e.reason))
            pipeline._save(db, replace(run, chunk_index=index), job, chunk, config, [], [failure])
            continue
        built[str(index)] = ((index, chunk), request, context)
    return built


def _submit(
    ctx: ProjectContext, db: Session, run: "pipeline._Run", job: Job, client: BatchClient, built: Built
) -> list[Submitted] | None:
    """One POST (or a few); None when it failed, with the stage halted and any batch already created named."""
    runner = run.runner
    try:
        submitted = client.submit([(cid, runner._payload(request)) for cid, (_, request, _) in built.items()])
    except BatchError as e:
        created = e.submitted  # a split submit that failed late: these exist at OpenRouter and are billed
        _set_rows(job, {sub.id: _row(sub, "submitted") for sub in created})
        message = f"Batch submit failed: {e}"
        if created:
            message += f". Batches already created at OpenRouter and billed: {', '.join(s.id for s in created)}"
        _halt(run, message)
        db.commit()
        return None
    _set_rows(job, {sub.id: _row(sub, "submitted") for sub in submitted})
    for sub in submitted:
        lines = sum(len(built[cid][0][1]) for cid in sub.custom_ids)
        message = (
            f"Batch sent: {_count(len(sub.custom_ids), 'chunk')}, {_count(lines, 'line')}, "
            f"{runner.name} ({runner.model}), batch {sub.id}"
        )
        data = {"batch_id": sub.id, "chunks": len(sub.custom_ids), "lines": lines}
        record(db, run.job_id, run.stage, "batch_sent", message, data=data)
    project = db.get(Project, ctx.slug)
    for (index, chunk), request, context in built.values():
        pipeline._announce(db, replace(run, chunk_index=index), project, index, chunk, request, context)
    db.commit()
    return submitted


def _keep_running(ids: list[str]) -> str:
    if len(ids) == 1:
        return f"batch {ids[0]} keeps running at OpenRouter and is billed"
    return f"batches {', '.join(ids)} keep running at OpenRouter and are billed"


def _wait_a_poll(db: Session, job: Job, run: "pipeline._Run", poll_s: float, sleep: Callable[[float], None]) -> bool:
    """Sleeps one poll interval in one-second steps, so Pause and Stop are seen within a second."""
    left = poll_s
    while left > 0:
        step = min(1.0, left)
        sleep(step)
        left -= step
        if not pipeline._proceed(db, job, run):
            return False
    return True


def _stopped(db: Session, job: Job, run: "pipeline._Run", submitted: list[Submitted], finals: dict) -> None:
    db.refresh(job)
    if job.status != "cancelled":  # a crash or a halt elsewhere: that path writes its own event
        return
    for sub in submitted:
        what = "keeps running at OpenRouter" if sub.id not in finals else "has finished at OpenRouter"
        message = f"Stopped. Batch {sub.id} {what} and is billed; its answers are not saved."
        record(db, run.job_id, run.stage, "batch_stopped", message, data={"batch_id": sub.id})
    db.commit()


def _wait(
    db: Session,
    job: Job,
    run: "pipeline._Run",
    client: BatchClient,
    submitted: list[Submitted],
    finals: dict[str, BatchState],
    elapsed: dict[str, float],
    poll_s: float,
    sleep: Callable[[float], None],
) -> bool:
    """Polls until every batch has ended, filling in each one's final state and wall time. False when the stage
    stopped (Stop, or a halt) first."""
    rows = {sub.id: _row(sub, "submitted") for sub in submitted}
    started = time.monotonic()
    errors: Counter[str] = Counter()
    seen: dict[str, tuple] = {}
    while len(finals) < len(submitted):
        for sub in submitted:
            if sub.id in finals:
                continue
            try:
                state = client.get(sub.id)
            except BatchError as e:
                if e.fatal:  # refused (a 404, say): the wait ends as a failed batch would
                    state = BatchState("failed", None, None, None, None, str(e))
                else:
                    errors[sub.id] += 1
                    if errors[sub.id] >= POLL_ERROR_LIMIT:
                        running = [other.id for other in submitted if other.id not in finals]
                        _halt(
                            run,
                            f"Batch {sub.id}: OpenRouter could not be reached {POLL_ERROR_LIMIT} times in a row; "
                            f"{_keep_running(running)}",
                        )
                        return False
                    record(db, run.job_id, run.stage, "info", f"Batch {sub.id}: status check failed ({e}). Trying again")
                    db.commit()
                    continue
            errors[sub.id] = 0
            rows[sub.id] = _row(sub, state.status, state.done, state.total)
            _set_rows(job, rows)
            key = (state.status, state.done, state.total)
            if state.status in TERMINAL:
                finals[sub.id] = state
                elapsed[sub.id] = time.monotonic() - started
            elif seen.get(sub.id) != key:
                progress = f", {state.done:,} of {state.total:,} done" if state.done is not None and state.total else ""
                message = f"Batch {sub.id}: {state.status.replace('_', ' ')}{progress}"
                data = {"batch_id": sub.id, "status": state.status, "done": state.done, "total": state.total}
                record(db, run.job_id, run.stage, "batch_status", message, data=data)
            seen[sub.id] = key
            db.commit()
        if len(finals) < len(submitted) and not _wait_a_poll(db, job, run, poll_s, sleep):
            return False
    return True


def run_batch_draft(
    ctx: ProjectContext,
    run: "pipeline._Run",
    by_file: list[list[ChunkEntry]],
    client: BatchClient,
    *,
    poll_s: float = BATCH_POLL_S,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """The Draft stage for a batch runner, in place of the per-file workers. Returns with the answers saved, or
    without saving anything when the run was stopped or halted (the caller reads job.status and run.streaks)."""
    entries = [entry for file_chunks in by_file for entry in file_chunks]
    if not entries:
        return
    with ctx.Session() as db:
        job = db.get(Job, run.job_id)
        if not pipeline._proceed(db, job, run):
            return
        built = _build(ctx, db, run, job, entries)
        if not built:
            return
        submitted = _submit(ctx, db, run, job, client, built)
        if submitted is None:
            return
        finals: dict[str, BatchState] = {}
        elapsed: dict[str, float] = {}
        if not _wait(db, job, run, client, submitted, finals, elapsed, poll_s, sleep):
            _stopped(db, job, run, submitted, finals)
            if job.status == "cancelled":
                return
            # a halt, not a Stop: the batches that ended are billed, so their answers are still saved below
    for sub in submitted:
        if sub.id not in finals:
            continue
        chunks = {cid: built[cid][0] for cid in sub.custom_ids}
        save_batch(ctx, run, chunks, finals[sub.id], client, batch_id=sub.id, elapsed_s=elapsed[sub.id])
