"""Jobs routes: start a run, pause, resume and stop it, its stats, its activity log and the live stream.
The session requirement is added where main_app includes the router."""

import json
import threading
import time
from collections.abc import Callable, Iterator
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.api.lines import MAX_LIMIT
from app.api.projects import BUSY, _import_lock, _project, project_ctx
from app.core import proc as procs
from app.core.agy import AgyPathError
from app.core.config import Settings
from app.core.secrets import get_key
from app.core.security import SESSION_COOKIE
from app.db.models import AiResponse, Job, JobEvent, Line, Project, ScriptFile
from app.db.session import INTERRUPTED_STATUSES  # the statuses of a job that is still live
from app.explicit_scripts import scripts_left_out
from app.projects import ProjectContext
from app.queries import LISTED_RUN, PIPELINE_RUN, latest_pipeline_job
from app.routes import reading_order, scope_names
from app.run_strip import COMPLETED, strip_stages
from app.translation.events import event_figures, runner_record
from app.translation.runners import Runner, is_openrouter
from app.translation.pipeline import is_guarded, run_job, run_pipeline, runner_for
from app.translation.route_select import stages_with_lines
from app.translation.run_counts import script_counts

router = APIRouter(prefix="/api/projects/{slug}")

POLL_S = 0.5
# action -> (the statuses it applies to, the new status)
_TRANSITIONS = {
    "pause": (("running",), "paused"),
    "resume": (("paused",), "running"),
    "stop": (INTERRUPTED_STATUSES, "cancelled"),
}


class Scope(BaseModel):
    file_ids: list[int] | None = None


class Options(BaseModel):
    include_drafted: bool = False
    overwrite_reviewed: bool = False
    review_accepted: bool = False
    review_again: bool = False
    fluency_accepted: bool = False
    fluency_again: bool = False
    escalate_again: bool = False


class RunIn(BaseModel):
    scope: Scope = Scope()
    options: Options = Options()


class JobIn(RunIn):
    stage: Literal["draft"]  # the only stage in M1


def _job(db: Session, job_id: int) -> Job:
    if (job := db.get(Job, job_id)) is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job


def _stats(db: Session, job_id: int) -> dict:
    job = db.get(Job, job_id)
    figures = job.summary.get("figures") if job and job.summary else None
    if figures is None:
        figures = event_figures(db, job_id)
    processed = db.query(func.count(func.distinct(AiResponse.line_id))).filter(AiResponse.job_id == job_id).scalar()
    # A finished run says what it accepted; its lines may have been approved or sent back since.
    accepted = job.summary.get("accepted") if job and job.summary and job.status in COMPLETED else None
    if accepted is None:
        responded = select(AiResponse.line_id).where(AiResponse.job_id == job_id)
        accepted = db.query(func.count(Line.id)).filter(Line.status == "accepted", Line.id.in_(responded)).scalar()
    return {
        "lines_processed": processed,
        "accepted": accepted,
        **{k: v for k, v in figures.items() if k != "by_stage"},
    }


def _files(db: Session, job: Job) -> list[dict]:
    """Each file of the run with its progress through the stage running now, or the stage a stopped or failed run
    ended in, in the order that stage hands them out. A finished run, and a job from before `stage_files`, counts the
    lines with any answer in the job, in the order of the run's routes, then by file id."""
    summary = job.summary or {}
    totals = summary.get("files", {})
    stage_files = summary.get("stage_files")
    answered = (
        db.query(ScriptFile.relative_path, func.count(func.distinct(AiResponse.line_id)))
        .join(Line, Line.file_id == ScriptFile.id)
        .join(AiResponse, AiResponse.line_id == Line.id)
        .filter(AiResponse.job_id == job.id)
    )
    if job.status in COMPLETED or not isinstance(stage_files, dict):
        processed = dict(answered.group_by(ScriptFile.relative_path))
        routes = (job.options or {}).get("routes") or []
        paths = _paths(db) if routes else {}
        story = [path for path in reading_order(routes, paths) if path in totals]
        return [{"path": path, "total": totals[path], "processed": processed.get(path, 0)}
                for path in dict.fromkeys([*story, *totals])]
    processed = dict(
        answered.filter(
            AiResponse.id > summary.get("stage_after", 0), AiResponse.stage.notin_(("judge", "rereview_check"))
        )
        .group_by(ScriptFile.relative_path)
    )
    out = []
    for path in totals:
        total = stage_files.get(path, 0)
        out.append({"path": path, "total": total, "processed": min(processed.get(path, 0), total)})
    if place := {path: n for n, path in enumerate(summary.get("stage_order") or [])}:
        # first a file the saved order lacks (a run from before 2026-12-31), last those with nothing to do in it
        out.sort(key=lambda file: place.get(file["path"], -1 if file["total"] else len(place)))
    return out


def is_pausing(slug: str, job_id: int, status: str) -> bool:
    """Paused, with calls sent before the Pause still running."""
    return status == "paused" and procs.in_flight((slug, job_id))


def job_out(db: Session, job: Job, slug: str) -> dict:
    return {
        "id": job.id,
        "kind": run_kind(job.options or {}),
        "stage": job.stage,
        "status": job.status,
        "pausing": is_pausing(slug, job.id, job.status),
        "chunks_done": job.chunks_done,
        "chunks_total": job.chunks_total,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "log": job.log,
        "summary": job.summary,
        "runner": job.runner or {},
        "stats": _stats(db, job.id),
        "files": _files(db, job),
        "stages": strip_stages(db, job),
        "quota": {**job.quota, "decided": job.quota_choice} if job.quota else None,
    }


RUN_KINDS = (("pipeline", "pipeline"), ("prepare", "prepare"), ("audit", "audit"), ("name_speakers", "names"),
             ("extract", "extract"))


def run_kind(options: dict) -> str | None:
    """The Logs page's kind of a run, from the flag its route set in `options`; None for a run Logs does not list."""
    return next((kind for flag, kind in RUN_KINDS if options.get(flag) is True), None)


def run_item(row) -> dict:
    get = (lambda k, d=None: row.get(k, d)) if isinstance(row, dict) else (lambda k, d=None: getattr(row, k, d))
    runner_val = get("runner")
    runner = runner_val if isinstance(runner_val, dict) else {}
    summary_val = get("summary")
    summary = summary_val if isinstance(summary_val, dict) else {}
    files_val = summary.get("files")
    files_map = files_val if isinstance(files_val, dict) else {}
    failed_chunks = get("failed_chunks")
    if failed_chunks is None:
        log = get("log") or []
        failed_chunks = len(log)
    options_val = get("options")
    return {
        "id": get("id"),
        "kind": run_kind(options_val if isinstance(options_val, dict) else {}),
        "stage": get("stage"),
        "status": get("status"),
        "created_at": get("created_at"),
        "started_at": get("started_at"),
        "finished_at": get("finished_at"),
        "runner": runner.get("name"),
        "files": len(files_map),
        "lines": sum(files_map.values()),
        "failed_chunks": int(failed_chunks),
        "accepted": summary.get("accepted"),
    }


def event_out(event: JobEvent) -> dict:
    return {
        "id": event.id,
        "created_at": event.created_at,
        "stage": event.stage,
        "kind": event.kind,
        "decision": event.decision,
        "message": event.message,
        "line_ids": event.line_ids,
        "data": event.data,
    }


PIPELINE_SLOTS = ("draft", "autofix", "review", "fluency", "escalate", "fallback", "judge")


def _refuse_keyless(settings, project, *, pipeline: bool) -> None:
    """Refuses a run whose OpenRouter runner has no stored key, before any call: OpenRouter answers every keyless call
    with 401. Other endpoints may need no key (a local server), so only OpenRouter is checked."""
    slots = project.stage_runners or {}
    for stage in PIPELINE_SLOTS if pipeline else ("draft",):
        name = slots.get(stage) or (slots.get("draft") if stage == "autofix" else None)
        config = next((r for r in settings.runners if r.name == name), None)
        if config is None or config.type != "api" or not is_openrouter(config.base_url):
            continue
        if get_key(config.name, config.base_url) is None:
            label = "Auto-fix" if stage == "autofix" else stage.capitalize()
            raise HTTPException(status_code=409, detail=f'{label} runner "{name}" has no API key.')


def _runners(settings, project, *, pipeline: bool) -> dict[str, Runner | None]:
    """The project's runner per stage slot (None when the slot is off), or a 409 naming the one that cannot be used."""
    slots = project.stage_runners or {}
    runners: dict[str, Runner | None] = {}
    for stage in PIPELINE_SLOTS if pipeline else ("draft",):
        if stage not in ("draft", "autofix") and not slots.get(stage):  # Auto-fix falls back to the draft runner
            runners[stage] = None
            continue
        try:
            runners[stage] = runner_for(settings, project, stage)
        except AgyPathError as e:
            raise HTTPException(status_code=409, detail=str(e)) from None
        except LookupError:
            raise HTTPException(status_code=409, detail=f"no {stage} runner") from None
    _refuse_keyless(settings, project, pipeline=pipeline)
    return runners


def _pipeline_options(project: Project, runners: dict[str, Runner | None]) -> dict[str, bool]:
    """What a run takes from the project now, also when it is continued."""
    optional = ("review", "fluency", "escalate", "fallback", "judge")
    return {"pipeline": True, **{stage: runners[stage] is not None for stage in optional},
            "route_review": project.route_review}


def _route_options(settings: Settings, ctx: ProjectContext, db: Session, project: Project, review: Runner | None) -> dict:
    """What decides which lines are the routes' own. Set when a run starts and never again, so no line changes sides in
    the middle of it. Not in `summary`, which goes to the browser twice a second."""
    if not project.route_review or not project.routes:
        return {}
    guard = is_guarded(settings, review)
    scripts = {script for route in project.routes for script in route["scripts"]}
    skip = scripts_left_out(ctx.dir / "source", project, _paths(db), guard=guard) & scripts
    return {"routes": project.routes, "route_guard": guard, "route_skip": sorted(skip)}


def _paths(db: Session) -> dict[int, str]:
    return dict(db.query(ScriptFile.id, ScriptFile.relative_path).all())


def _refuse_routes_without_review(options: dict, scope: dict, review: Runner | None) -> None:
    """Refuses a run that would read a route with Review off: the session runs on that runner."""
    if not options["route_review"] or review is not None:
        return
    scripts = {script for route in options.get("routes") or [] for script in route["scripts"]}
    file_ids = scope.get("file_ids")
    in_scope = scripts if file_ids is None else scripts.intersection(file_ids)  # no scope takes every script
    if in_scope:
        raise HTTPException(status_code=409, detail="Read-through needs a Review runner.")


def _runner_records(runners: dict[str, Runner | None], *, pipeline: bool) -> dict[str, dict[str, str]]:
    named = {**runners, "names": runners["draft"]} if pipeline else runners
    return {stage: runner_record(r) for stage, r in named.items() if r is not None}


def _scope_record(db: Session, project: Project, scope: dict) -> dict[str, list[str]]:
    """Worked out once, at Start, so a later rename of a route leaves the run as it was."""
    names = scope_names(project.routes or [], scope.get("file_ids"), set(db.scalars(select(ScriptFile.id))))
    return {} if names is None else {"scope_names": names}


def _launch(ctx: ProjectContext, job_id: int, runners: dict[str, Runner | None]) -> None:
    others = {f"{stage}_runner": runners[stage] for stage in PIPELINE_SLOTS if stage != "draft"}
    threading.Thread(target=run_pipeline, args=(ctx, job_id, runners["draft"]), kwargs=others, daemon=True).start()


def _refuse_if_live(db: Session) -> None:
    live = or_(Job.status.in_(INTERRUPTED_STATUSES), and_(Job.status == "cancelled", Job.finished_at.is_(None)))
    if db.query(Job.id).filter(live).first():
        raise HTTPException(status_code=409, detail="a run is already active")


def _start(request: Request, ctx: ProjectContext, body: RunIn, *, pipeline: bool) -> dict:
    # Held while checking and inserting, so neither an import nor a second start lands in between.
    lock = _import_lock(ctx.dir)
    if not lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail=BUSY)
    try:
        with ctx.Session() as db:
            project = _project(db, ctx)
            _refuse_if_live(db)
            settings = request.app.state.settings  # once, so the guard of the runners is the one written down
            runners = _runners(settings, project, pipeline=pipeline)
            runner = runners["draft"]
            options, scope = body.options.model_dump(), body.scope.model_dump(exclude_none=True)
            if pipeline:
                options |= _pipeline_options(project, runners) | _route_options(settings, ctx, db, project, runners["review"])
                _refuse_routes_without_review(options, scope, runners["review"])
                if options.get("routes"):
                    options["lines_for"] = stages_with_lines(db, Job(scope=scope, options=options))
            job = Job(
                stage="draft",
                runner={"name": runner.name, "model": runner.model},
                summary={"runners": _runner_records(runners, pipeline=pipeline),
                         **(_scope_record(db, project, scope) if pipeline else {})},
                scope=scope,
                options=options,
                log=[],
            )
            db.add(job)
            db.commit()
    finally:
        lock.release()
    if pipeline:
        _launch(ctx, job.id, runners)
    else:
        threading.Thread(target=run_job, args=(ctx, job.id, runner), daemon=True).start()
    return {"id": job.id}


@router.post("/pipeline", status_code=201)
def start_pipeline(body: RunIn, request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    return _start(request, ctx, body, pipeline=True)


@router.get("/pipeline/routes")
def pipeline_routes(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    """What the Run pipeline popup lists. Routes and numbers in one answer, so it never mixes them with older ones."""
    with ctx.Session() as db:
        project = _project(db, ctx)
        skip = scripts_left_out(ctx.dir / "source", project, _paths(db), guard=False) if project.route_review else ()
        return {
            "routes": project.routes or [],
            "route_review": project.route_review,
            "scripts": script_counts(db, project, skip),
        }


@router.post("/jobs", status_code=201)
def start_job(body: JobIn, request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    return _start(request, ctx, body, pipeline=False)


@router.get("/jobs")
def list_jobs(
    limit: int = Query(50, ge=1),
    offset: int = Query(0, ge=0),
    ctx: ProjectContext = Depends(project_ctx),
) -> dict:
    limit = min(limit, MAX_LIMIT)
    with ctx.Session() as db:
        total = db.scalar(select(func.count(Job.id)).where(LISTED_RUN)) or 0
        stmt = (
            select(
                Job.id,
                Job.stage,
                Job.status,
                Job.created_at,
                Job.started_at,
                Job.finished_at,
                Job.runner,
                Job.summary,
                Job.options,
                func.coalesce(func.json_array_length(Job.log), 0).label("failed_chunks"),
            )
            .where(LISTED_RUN)
            .order_by(Job.id.desc())
            .offset(offset)
            .limit(limit)
        )
        rows = db.execute(stmt).all()
        items = [{**run_item(row), "pausing": is_pausing(ctx.slug, row.id, row.status)} for row in rows]
        return {"items": items, "total": total}


@router.get("/jobs/latest")  # before /jobs/{job_id}, which would reject "latest" as an id
def latest(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        if (job := latest_pipeline_job(db)) is None:
            raise HTTPException(status_code=404, detail="no run yet")
        return job_out(db, job, ctx.slug)


@router.get("/jobs/{job_id}")
def get_job(job_id: int, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        return job_out(db, _job(db, job_id), ctx.slug)


def _transition(ctx: ProjectContext, job_id: int, action: str) -> dict:
    from contextlib import nullcontext
    from app.extract_agent.launch_lock import launch_lock

    with launch_lock if action == "stop" else nullcontext():
        return _transition_locked(ctx, job_id, action)


def _transition_locked(ctx: ProjectContext, job_id: int, action: str) -> dict:
    """Writes only the status, and only from a status the action applies to. A read-check-write would wait
    on the worker's final transaction, then overwrite the finished job."""
    sources, target = _TRANSITIONS[action]
    with ctx.Session() as db:
        changed = db.execute(update(Job).where(Job.id == job_id, Job.status.in_(sources)).values(status=target))
        db.commit()
        job = _job(db, job_id)
        if not changed.rowcount:
            raise HTTPException(status_code=409, detail=f"cannot {action} a job that is {job.status}")
        if action == "stop":
            procs.kill_owned((ctx.slug, job_id))
        return job_out(db, job, ctx.slug)


@router.post("/jobs/{job_id}/pause")
def pause(job_id: int, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    return _transition(ctx, job_id, "pause")


@router.post("/jobs/{job_id}/resume")
def resume(job_id: int, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    return _transition(ctx, job_id, "resume")


@router.post("/jobs/{job_id}/continue")
def continue_run(job_id: int, request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    """Reopens the latest pipeline run after a Stop, a failure or a server restart, at the stage it had reached. The
    run keeps its id, scope and options; the runners are the project's current ones, so a failed one can be replaced."""
    lock = _import_lock(ctx.dir)  # as in _start: neither an import nor a second start lands in between
    if not lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail=BUSY)
    try:
        with ctx.Session() as db:
            project = _project(db, ctx)
            job = _job(db, job_id)
            _refuse_if_live(db)
            if job.status not in ("cancelled", "failed"):
                raise HTTPException(status_code=409, detail=f"cannot continue a job that is {job.status}")
            latest_job = latest_pipeline_job(db)
            if latest_job is None or latest_job.id != job_id:
                raise HTTPException(status_code=409, detail="only the latest pipeline run can continue")
            runners = _runners(request.app.state.settings, project, pipeline=True)
            options = {**job.options, **_pipeline_options(project, runners)}
            _refuse_routes_without_review(options, job.scope or {}, runners["review"])
            # figures and the leftover counts are taken again at the end; a batch the run was waiting for is gone
            ended = ("figures", "unreviewed", "unpolished", "batch", "continue_from")
            summary = {k: v for k, v in job.summary.items() if k not in ended}
            if (reached := summary.get("stage")) is not None:  # None: it ended before Draft started
                summary["continue_from"] = reached
            job.summary = {**summary, "runners": _runner_records(runners, pipeline=True)}
            job.options = options
            job.runner = {"name": runners["draft"].name, "model": runners["draft"].model}
            job.log = [entry for entry in job.log if entry["line_ids"]]  # why the run ended no longer holds
            job.chunks_total = job.chunks_done
            job.quota, job.quota_choice = None, None
            job.status, job.finished_at = "queued", None
            procs.drop_owner((ctx.slug, job_id))  # a Stop's cancel mark must not reach the new calls
            db.commit()
            out = job_out(db, job, ctx.slug)
    finally:
        lock.release()
    _launch(ctx, job_id, runners)
    return out


@router.post("/jobs/{job_id}/stop")
def stop(job_id: int, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    return _transition(ctx, job_id, "stop")


class QuotaAnswer(BaseModel):
    choice: Literal["wait", "fallback"]


@router.post("/jobs/{job_id}/quota")
def answer_quota(job_id: int, body: QuotaAnswer, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    """Records the owner's answer to a run's open quota question, once. Like a status change it is one UPDATE
    guarded by the state it needs, so two answers cannot both land."""
    with ctx.Session() as db:
        job = _job(db, job_id)
        if body.choice == "fallback" and job.quota and not job.quota.get("fallback"):
            raise HTTPException(status_code=422, detail="this run has no fallback runner")
        changed = db.execute(
            update(Job)
            # json_type, not IS NOT NULL: a cleared question may be stored as JSON null
            .where(Job.id == job_id, Job.status.in_(("running", "paused")), func.json_type(Job.quota) == "object",
                   Job.quota_choice.is_(None))
            .values(quota_choice=body.choice)
        )
        db.commit()
        if not changed.rowcount:
            raise HTTPException(status_code=409, detail="no open quota question")
        db.refresh(job)
        return job_out(db, job, ctx.slug)


@router.get("/jobs/{job_id}/log")
def log(
    job_id: int,
    after: int = Query(0, ge=0),
    limit: int = Query(200, ge=1),
    decisions: bool = False,
    ctx: ProjectContext = Depends(project_ctx),
) -> list[dict]:
    with ctx.Session() as db:
        _job(db, job_id)
        query = db.query(JobEvent).filter(JobEvent.job_id == job_id, JobEvent.id > after)
        if decisions:
            query = query.filter(JobEvent.decision)
        return [event_out(event) for event in query.order_by(JobEvent.id).limit(min(limit, MAX_LIMIT))]


def _json(value: dict) -> str:
    return json.dumps(jsonable_encoder(value))


def _events(ctx: ProjectContext, job_id: int, after: int, signed_in: Callable[[], bool]) -> Iterator[str]:
    sent = None
    while True:
        if not signed_in():  # the session ended (a regenerated token) after the stream opened
            return
        with ctx.Session() as db:  # a fresh session per poll sees other sessions' commits
            # The job is read before the events: finished_at is the worker's last write, so once it is set
            # every event of the run is already committed and this poll flushes them all.
            job = db.get(Job, job_id)
            events = db.query(JobEvent).filter(JobEvent.job_id == job_id, JobEvent.id > after).order_by(JobEvent.id)
            events = events.all()
            state = _json(job_out(db, job, ctx.slug))
        idle = not events and state == sent
        for event in events:
            yield f"id: {event.id}\nevent: log\ndata: {_json(event_out(event))}\n\n"
            after = event.id
        if state != sent:  # no id: a job update must not move the client's Last-Event-ID
            yield f"event: job\ndata: {state}\n\n"
            sent = state
        if job.finished_at is not None:  # not on status alone: a Stop lands while the worker finishes a chunk
            return
        if idle:  # a client that left is noticed only at a yield, so a quiet (e.g. paused) job still yields
            yield ": ping\n\n"
        time.sleep(POLL_S)


@router.get("/jobs/{job_id}/stream")
def stream(
    job_id: int,
    request: Request,
    after: int = Query(0, ge=0),
    last_event_id: int | None = Header(None),  # a reconnecting EventSource sends it
    ctx: ProjectContext = Depends(project_ctx),
) -> StreamingResponse:
    with ctx.Session() as db:
        _job(db, job_id)  # a 404 before the stream starts
    start = after if last_event_id is None else last_event_id
    sid = request.cookies.get(SESSION_COOKIE)
    events = _events(ctx, job_id, start, lambda: sid in request.app.state.sessions)
    return StreamingResponse(events, media_type="text/event-stream")
