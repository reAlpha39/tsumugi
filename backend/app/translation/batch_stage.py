"""A stage by OpenRouter batch (Draft, first Review, Fluency): every chunk of the stage goes out as one batch (or a
few, when the endpoint answers 413), the stage polls until each batch ends, and the answers are then saved like a
normal call's. Pause holds the polling. Stop ends the stage at once: the batch keeps running at OpenRouter and is
billed."""

import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from itertools import groupby
from typing import NamedTuple

from sqlalchemy.orm import Session

from app.core import proc as procs
from app.db.models import Job, Line, Project
from app.engines.kirikiri.ks_parser import ParseError
from app.projects import ProjectContext, parser_config
from app.qc.rules import reimport_message
from app.translation import pipeline
from app.translation.chunker import ChunkContext, build_context
from app.translation.events import record
from app.translation.openrouter_batch import BatchClient, BatchError, BatchState, Submitted
from app.translation.semantic_policy import PolicyStamp, capture_policy, policy_matches
from app.translation.runners import (
    ApiRunner,
    ChunkRequest,
    Runner,
    RunnerResult,
    is_openrouter,
    redact,
    result_from_completion,
)

BATCH_POLL_S = 30
POLL_ERROR_LIMIT = 10  # failed polls in a row, per batch, that fail the stage
TERMINAL = {"completed", "failed", "expired", "cancelled"}



class BuiltChunk(NamedTuple):
    index: int  # the chunk's 1-based index in the job (= custom_id)
    lines: list[Line]
    request: ChunkRequest  # the stage's real request; answers are parsed against it
    context: ChunkContext | None
    policies: dict[int, PolicyStamp]
    selected: dict[int, str | None]  # each line's translation when the request was built


Built = dict[str, BuiltChunk]  # keyed by custom_id (str(index))


def batch_stage(stage: str, repairs_only: bool) -> bool:
    """Whether the stage may go by batch: Draft, Fluency and first Review. Re-review reads the earlier English and
    its check and judge steps need the answers one chunk at a time, so it makes normal calls."""
    return stage in ("draft", "fluency") or (stage == "review" and not repairs_only)


def is_batch_runner(runner: Runner) -> bool:
    return isinstance(runner, ApiRunner) and runner.config.batch


def _took(seconds: float) -> str:
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes} min {rest} s" if minutes else f"{rest} s"


def _money(cost: float) -> str:
    return f"${cost:.2f}" if cost >= 0.01 or cost == 0 else f"${cost:.3g}"


def _error_text(error: object) -> str:
    if isinstance(error, dict):
        parts = (error.get("code") or error.get("type"), error.get("message"))
        return ": ".join(str(part) for part in parts if part) or str(error)
    return str(error)


def _completion(entry: dict) -> tuple[dict | None, str]:
    """A result entry's chat completion, or (None, why not). `response` is the completion itself or a
    {status_code, body} wrapper (a non-2xx status is an error)."""
    if entry.get("error"):
        return None, _error_text(entry["error"])
    response = entry.get("response")
    if isinstance(response, dict) and ("status_code" in response or "body" in response):
        status, body = response.get("status_code"), response.get("body")
        if isinstance(status, int) and not 200 <= status < 300:
            detail = _error_text(body["error"]) if isinstance(body, dict) and body.get("error") else str(body)
            return None, f"{status}: {detail}"
        response = body
    if isinstance(response, dict) and response:
        return response, ""
    return None, "no response"


def _sort(ids) -> list[str]:
    return sorted(ids, key=int)


def _guard(batch_id: str, state: BatchState, bad: int, total: int) -> str | None:
    """Why the batch's failed chunks are not sent as normal calls (a systematic failure would cost a call each)."""
    if state.status != "completed":
        why = f" ({state.error})" if state.error else ""
        if bad == 0:
            return f"Batch {batch_id} {state.status}{why}; its answers were saved"
        verb = "was" if bad == 1 else "were"
        return f"Batch {batch_id} {state.status}{why}; {_count(bad, 'chunk')} {verb} not sent as normal calls"
    if bad * 2 > total:
        chunks, sent = ("chunk", "it was") if total == 1 else ("chunks", "they were")
        return f"Batch {batch_id}: {bad} of {total} {chunks} failed; {sent} not sent as normal calls"
    return None


def save_batch(
    ctx: ProjectContext,
    run: "pipeline._Run",
    built: Built,
    state: BatchState,
    client: BatchClient,
    *,
    batch_id: str,
    elapsed_s: float,
) -> None:
    """Saves an ended batch's answers like a normal call's, sends the few failed chunks as normal calls after them,
    then deletes a completed batch. A systematic failure, or a run already halted, makes no normal call."""
    entries = {str(e.get("custom_id")): e for e in state.results or [] if isinstance(e, dict)}
    answers: dict[str, RunnerResult] = {}
    unreadable: list[tuple[BuiltChunk, RunnerResult]] = []  # paid for, but no answer: only their usage is kept
    problems: dict[str, str | None] = {}  # chunk -> why its entry is no answer (None: no entry at all)
    responses: dict[str, str | None] = {}  # chunk -> the unreadable answer's text, for the error details
    key = getattr(run.runner, "_api_key", None)
    for cid, b in built.items():
        entry = entries.get(cid)
        completion, why = _completion(entry) if entry is not None else (None, "")
        if completion is None:
            problems[cid] = redact(why, key, 200) if entry is not None else None
            continue
        result = result_from_completion(
            completion, b.request, model=run.runner.model, latency_ms=None,
            openrouter=is_openrouter(run.runner.config.base_url), api_key=key,
        )
        if not result.replies:  # no usable entry (not JSON, `{}`, wrong keys...): the guard counts it as failed
            problems[cid] = (
                f"unreadable answer ({redact(result.diagnostic_reason, key, 200)})" if result.diagnostic_reason
                else "no usable entry"
            )
            unreadable.append((b, replace(result, batch=True)))
            responses[cid] = result.diagnostic_response
            continue
        answers[cid] = replace(result, batch=True)
    guard = _guard(batch_id, state, len(problems), len(built))
    no_calls = guard is not None or run.streaks.halted.is_set()
    own_cost = any(result.cost is not None for result in [*answers.values(), *(r for _, r in unreadable)])
    with ctx.Session() as db:
        message = f"Batch {batch_id} {state.status} in {_took(elapsed_s)}: {len(answers)} answered, {len(problems)} failed"
        if state.cost is not None:
            message += f", cost {_money(state.cost)}"
        data = {"batch_id": batch_id, "cost": state.cost, "counted": not own_cost, "batch": True}
        record(db, run.job_id, run.stage, "batch_done", message, data=data)
        for b, result in unreadable:  # their tokens and cost count once, here: no save path records them
            pipeline._record_reply(db, replace(run, chunk_index=b.index), result)
        db.commit()
    _save_files(ctx, run, [(built[cid], answers[cid]) for cid in _sort(answers)], calls=not no_calls)
    with ctx.Session() as db:
        job = db.get(Job, run.job_id)
        project = db.get(Project, ctx.slug)
        if guard is not None:
            details = _chunk_details(run, built, problems, responses, state)
            if run.streaks.message:  # an earlier batch of a split submit already halted: tell both
                _halt(run, f"{run.streaks.message}; {guard}", _joined(run.streaks.diagnostics, details))
            else:
                _halt(run, guard, details)
        elif not no_calls:
            with procs.owned_by((ctx.slug, run.job_id)):  # so Stop can kill a fallback chunk's calls, as in a worker
                _fall_back(db, run, job, project, built, problems)
        if state.status == "completed":
            _delete(db, run, client, batch_id)
        db.commit()


def _save_chunk(
    db: Session,
    run: "pipeline._Run",
    job: Job,
    project: Project,
    b: BuiltChunk,
    answer: RunnerResult,
    *,
    calls: bool,
) -> None:
    """One answered chunk: the lines the answer left out are retried alone, the judge is asked, then the save.
    `calls` False (a Stop, a halt or a guard) saves the answer as it is; a Pause holds here, before the calls."""
    calls = calls and pipeline._proceed(db, job, run)
    db.expire_all()  # fresh neighbour lines, parser settings and style guide, as in a worker
    config = parser_config(project)
    chunk_run = replace(run, chunk_index=b.index)
    results, failures, judged, checks = [answer], [], None, {}
    calls = calls and all(policy_matches(db, lid, stamp) for lid, stamp in b.policies.items())
    if calls:
        db.commit()  # never hold a write lock over a runner call
        try:
            results, failures = pipeline._finish(db, chunk_run, job, project, config, b.lines, answer)
        except pipeline._Stopped:
            calls = False  # the answer is paid for: keep it
        else:
            db.commit()
    # a line edited during the wait is not saved, so it needs no check
    lines = [line for line in db.query(Line).filter(Line.id.in_([line.id for line in b.lines])).order_by(Line.ordinal)
             if line.translation == b.selected[line.id]]
    results, checks = pipeline._check_restores(db, chunk_run, job, project, lines, results, calls=calls)
    if calls:
        judged = pipeline._ask_judge(db, chunk_run, job, project, b.lines, config,
                                     pipeline._without(results, set(checks)))
    pipeline._save(db, chunk_run, job, b.lines, config, results, failures, judged,
                   policies=b.policies, checks=checks, selected=b.selected)


def _save_file(ctx: ProjectContext, run: "pipeline._Run", answers: list[tuple[BuiltChunk, RunnerResult]], calls: bool) -> None:
    """One file's answers, in chunk order, like `_work_file`."""
    with procs.owned_by((ctx.slug, run.job_id)):
        try:
            with ctx.Session() as db:
                job = db.get(Job, run.job_id)
                project = db.get(Project, ctx.slug)
                for b, answer in answers:
                    _save_chunk(db, run, job, project, b, answer, calls=calls)
        except Exception:
            run.crashed.set()  # the job fails, so the other workers stop making calls
            raise


def _save_files(
    ctx: ProjectContext, run: "pipeline._Run", answers: list[tuple[BuiltChunk, RunnerResult]], *, calls: bool
) -> None:
    """The answers saved file by file, files in parallel up to the runner's limit. Each worker sees a Stop or a halt
    for itself, so every file's remaining answers are saved without further calls."""
    files = [list(group) for _, group in groupby(sorted(answers, key=lambda a: a[0].lines[0].file_id),
                                                   key=lambda a: a[0].lines[0].file_id)]
    if not files:
        return
    with ThreadPoolExecutor(min(run.runner.max_concurrency, len(files))) as pool:
        list(pool.map(lambda file_answers: _save_file(ctx, run, file_answers, calls), files))  # re-raises a worker's error


def _fall_back(
    db: Session,
    run: "pipeline._Run",
    job: Job,
    project: Project,
    built: Built,
    problems: dict[str, str | None],
) -> None:
    """The chunks the batch did not answer, as normal calls with fresh history, in file order."""
    for cid in _sort(problems):
        if not pipeline._proceed(db, job, run):
            return
        index, chunk = built[cid].index, built[cid].lines
        what = "returned no answer for" if problems[cid] is None else "failed"
        why = "" if problems[cid] is None else f" ({problems[cid]})"
        message = f"Batch {what} chunk {index}{why}. Sending it as a normal call"
        record(db, run.job_id, run.stage, "info", message, line_ids=[line.id for line in chunk], chunk_index=index)
        db.commit()
        db.expire_all()
        pipeline._chunk(db, run, job, project, index, chunk)


def _delete(db: Session, run: "pipeline._Run", client: BatchClient, batch_id: str) -> None:
    """So the prompts do not sit at OpenRouter for 30 days; a refusal is only worth a line in the log."""
    try:
        client.delete(batch_id)
    except BatchError as e:
        message = f"Batch {batch_id}: could not delete it at OpenRouter ({e})"
        record(db, run.job_id, run.stage, "info", message)


def _halt(run: "pipeline._Run", message: str, diagnostics: dict | None = None) -> None:
    run.streaks.message = message
    run.streaks.diagnostics = diagnostics  # the "Run stopped" event's error details
    run.streaks.halted.set()  # _run writes the failed event from this


def _details(run: "pipeline._Run", attempts: list[dict]) -> dict | None:
    name = run.runner.name
    return {"runner": name, "attempts": [{**a, "runner": name} for a in attempts]} if attempts else None


def _joined(earlier: dict | None, later: dict | None) -> dict | None:
    if earlier is None or later is None:
        return earlier or later
    return {**later, "attempts": [*earlier["attempts"], *later["attempts"]]}


def _chunk_details(
    run: "pipeline._Run", built: Built, problems: dict[str, str | None], responses: dict[str, str | None],
    state: BatchState,
) -> dict | None:
    """One attempt per chunk the batch did not answer, with why."""
    ended = "" if state.status == "completed" else f" ({state.status}{f': {state.error}' if state.error else ''})"
    return _details(run, [
        {"title": f"Chunk {built[cid].index}", "line_ids": [line.id for line in built[cid].lines],
         "response": responses.get(cid), "reason": problems[cid] or f"No answer in the batch{ended}"}
        for cid in _sort(problems)
    ])


def _row(sub: Submitted, status: str, done: int | None = None, total: int | None = None) -> dict:
    indexes = [int(cid) for cid in sub.custom_ids]
    return {"id": sub.id, "chunks": [min(indexes), max(indexes)], "status": status, "done": done, "total": total}


def _set_rows(job: Job, rows: dict[str, dict]) -> None:
    job.summary = {**job.summary, "batch": list(rows.values())}  # the waiting state the Run screen reads


def _count(n: int, word: str) -> str:
    return f"{n:,} {word}" if n == 1 else f"{n:,} {word}s"


def _build(ctx: ProjectContext, db: Session, run: "pipeline._Run", job: Job, entries: pipeline.FileChunks) -> Built:
    """Every chunk's request, built up front. A chunk whose source no longer parses is failed here, as in a run."""
    project = db.get(Project, ctx.slug)
    config = parser_config(project)
    built: Built = {}
    for index, chunk in entries:
        try:
            context = build_context(db, chunk, config, engine=project.engine)
            if run.stage == "draft":
                request = pipeline._request(db, project, chunk, context, config)
            else:  # first Review and Fluency: the stage's own request, as a normal call builds it
                request = run.build_request(db, project, chunk, config, None, True)
        except ParseError as e:
            failure = pipeline.Failure([line.id for line in chunk], reimport_message(e.reason))
            pipeline._save(db, replace(run, chunk_index=index), job, chunk, config, [], [failure])
            continue
        policies = {line.id: capture_policy(project, line) for line in chunk}
        selected = {line.id: line.translation for line in chunk}
        built[str(index)] = BuiltChunk(index, chunk, request, context, policies, selected)
    return built


def _submit(
    ctx: ProjectContext, db: Session, run: "pipeline._Run", job: Job, client: BatchClient, built: Built
) -> list[Submitted] | None:
    """One POST (or a few); None when it failed, with the stage halted and any batch already created named."""
    runner = run.runner
    try:
        submitted = client.submit([(cid, runner._payload(b.request)) for cid, b in built.items()])
    except BatchError as e:
        created = e.submitted  # a split submit that failed late: these exist at OpenRouter and are billed
        _set_rows(job, {sub.id: _row(sub, "submitted") for sub in created})
        message = f"Batch submit failed: {e}"
        if created:
            message += f". Batches already created at OpenRouter and billed: {', '.join(s.id for s in created)}"
        ids = [line.id for cid in _sort(built) for line in built[cid].lines]
        _halt(run, message, _details(run, [{"title": "Submit", "line_ids": ids, "response": None, "reason": str(e)}]))
        db.commit()
        return None
    _set_rows(job, {sub.id: _row(sub, "submitted") for sub in submitted})
    for sub in submitted:
        lines = sum(len(built[cid].lines) for cid in sub.custom_ids)
        message = (
            f"Batch sent: {_count(len(sub.custom_ids), 'chunk')}, {_count(lines, 'line')}, "
            f"{runner.name} ({runner.model}), batch {sub.id}"
        )
        data = {"batch_id": sub.id, "chunks": len(sub.custom_ids), "lines": lines}
        record(db, run.job_id, run.stage, "batch_sent", message, data=data)
    project = db.get(Project, ctx.slug)
    for b in built.values():
        pipeline._announce(db, replace(run, chunk_index=b.index), project, b.index, b.lines, b.request, b.context)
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
                            _details(run, [{"title": "Status check", "response": None, "reason": str(e)}]),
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


def run_batch_stage(
    ctx: ProjectContext,
    run: "pipeline._Run",
    by_file: list[pipeline.FileChunks],
    client: BatchClient,
    *,
    poll_s: float = BATCH_POLL_S,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """The stage (Draft, first Review or Fluency) for a batch runner, in place of the per-file workers. Returns with the answers saved, or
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
        chunks = {cid: built[cid] for cid in sub.custom_ids}
        save_batch(ctx, run, chunks, finals[sub.id], client, batch_id=sub.id, elapsed_s=elapsed[sub.id])
