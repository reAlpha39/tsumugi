"""Setup and proposal routes: prepare job, proposal lists and triage actions."""

import threading
from collections.abc import Sequence
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, StrictBool
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.projects import BUSY, _import_lock, _project, project_ctx
from app.core.agy import AgyPathError
from app.db.models import Character, Job, Line, Project, Proposal, ScriptFile
from app.db.session import INTERRUPTED_STATUSES
from app.projects import ProjectContext, parser_config
from app.proposals import (
    KINDS,
    ProposalConflict,
    ProposalInvalid,
    accept,
    accept_all,
    reject,
    reject_remaining,
    restore,
    rollback,
)
from app.qc.recheck import recheck_terms
from app.queries import latest_prepare_job
from app.translation.candidates import plain_text
from app.translation.events import runner_record
from app.translation.name_job import run_name_speakers, speaker_lines
from app.translation.pipeline import runner_for
from app.translation.prepare import prepare_runner_for, run_prepare
from app.translation.prepare_style import base_style_guide_text
from app.translation.speakers import unnamed_tags

router = APIRouter(prefix="/api/projects/{slug}")

NON_DECLINED_STATUSES = ("pending", "flagged", "accepted", "rejected")
Kind = Literal["glossary", "character", "style_guide"]


class PrepareIn(BaseModel):
    include_declined: StrictBool = False  # strict: pydantic's lax bool would read "yes" as true


class ProposalEditIn(BaseModel):
    kind: str | None = None
    english: str | None = None
    category: str | None = None
    entry_note: str | None = None
    name: str | None = None
    style: str | None = None
    text: str | None = None


def _frequency_order(prop: Proposal) -> tuple[int, int]:
    """Most frequent term first, then the older row: batches finish in any order, so ids do not say which is common."""
    payload = prop.payload or {}
    evidence = payload.get("evidence")
    term_lines = evidence.get("term_lines") if isinstance(evidence, dict) else None
    count = term_lines if term_lines is not None else payload.get("line_count")
    return -(count or 0), prop.id


def _proposals_out(db: Session, project: Project, props: Sequence[Proposal]) -> list[dict]:
    config = parser_config(project)
    all_sample_ids: set[int] = set()
    for prop in props:
        for lid in prop.payload.get("sample_line_ids") or []:
            all_sample_ids.add(lid)

    by_id: dict[int, tuple[Line, str]] = {}
    if all_sample_ids:
        rows = (
            db.query(Line, ScriptFile.relative_path)
            .join(ScriptFile, Line.file_id == ScriptFile.id)
            .filter(Line.id.in_(all_sample_ids))
            .all()
        )
        by_id = {line.id: (line, rel_path) for line, rel_path in rows}

    # A character's held name, gender and notes are read now, not as prepare saw them: the owner may have edited them
    # in Settings since. A label no character holds keeps its snapshot.
    keys = {prop.key for prop in props if prop.kind == "character"}
    holders = {c.name_jp: c for c in db.query(Character).filter(Character.name_jp.in_(keys))} if keys else {}

    outs: list[dict] = []
    for prop in props:
        payload = prop.payload
        if (holder := holders.get(prop.key)) and prop.kind == "character" and not payload.get("is_new"):
            held = {"name_en": holder.name_en or "", "gender": holder.gender or "", "notes": holder.notes or ""}
            payload = {**payload, "held": held}
        sample_ids = prop.payload.get("sample_line_ids") or []
        samples = []
        for lid in sample_ids:
            if lid in by_id:
                line, rel_path = by_id[lid]
                samples.append({
                    "line_id": line.id,
                    "file_path": rel_path,
                    "ordinal": line.ordinal,
                    "source": plain_text(line, config),
                    "translation": line.translation,
                })
        outs.append({
            "id": prop.id,
            "kind": prop.kind,
            "key": prop.key,
            "status": prop.status,
            "note": prop.note,
            "payload": payload,
            "samples": samples,
        })
    return outs


def _proposal_out(db: Session, project: Project, prop: Proposal) -> dict:
    return _proposals_out(db, project, [prop])[0]


@router.post("/prepare", status_code=201)
def start_prepare(
    request: Request,
    body: PrepareIn | None = None,
    ctx: ProjectContext = Depends(project_ctx),
) -> dict:
    lock = _import_lock(ctx.dir)
    if not lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail=BUSY)
    try:
        with ctx.Session() as db:
            project = _project(db, ctx)
            if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES)).first():
                raise HTTPException(status_code=409, detail="a run is already active")
            try:
                runner = prepare_runner_for(request.app.state.settings, project)
            except AgyPathError as e:
                raise HTTPException(status_code=409, detail=str(e)) from None
            except LookupError:
                raise HTTPException(status_code=409, detail="no prepare runner") from None
            fallback = None
            if (project.stage_runners or {}).get("fallback"):
                try:
                    fallback = runner_for(request.app.state.settings, project, "fallback")
                except AgyPathError as e:
                    raise HTTPException(status_code=409, detail=str(e)) from None
                except LookupError:
                    raise HTTPException(status_code=409, detail="no fallback runner") from None
            judge = None
            if (project.stage_runners or {}).get("judge"):
                try:
                    judge = runner_for(request.app.state.settings, project, "judge")
                except AgyPathError as e:
                    raise HTTPException(status_code=409, detail=str(e)) from None
                except LookupError:
                    raise HTTPException(status_code=409, detail="no judge runner") from None
            runners = (
                {"prepare": runner_record(runner)}
                | ({"fallback": runner_record(fallback)} if fallback else {})
                | ({"judge": runner_record(judge)} if judge else {})
            )

            job = Job(
                stage="prepare",
                runner={"name": getattr(runner, "name", "unknown"), "model": getattr(runner, "model", "unknown")},
                scope={},
                summary={"runners": runners},
                options={
                    "prepare": True,
                    "include_declined": body.include_declined if body else False,
                    "fallback": fallback is not None,
                },
                log=[],
            )
            db.add(job)
            db.commit()
            job_id = job.id
    finally:
        lock.release()

    base_style = base_style_guide_text(request.app.state.settings)
    threading.Thread(target=run_prepare, args=(ctx, job_id, runner, fallback, base_style, judge), daemon=True).start()
    return {"id": job_id}


@router.post("/name-speakers", status_code=201)
def start_name_speakers(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    lock = _import_lock(ctx.dir)
    if not lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail=BUSY)
    try:
        with ctx.Session() as db:
            project = _project(db, ctx)
            if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES)).first():
                raise HTTPException(status_code=409, detail="a run is already active")
            try:
                runner = runner_for(request.app.state.settings, project, "draft")
            except AgyPathError as e:
                raise HTTPException(status_code=409, detail=str(e)) from None
            except LookupError:
                raise HTTPException(status_code=409, detail="no draft runner") from None
            if not unnamed_tags(speaker_lines(db, parser_config(project))):
                raise HTTPException(status_code=409, detail="no speakers to name")

            job = Job(
                stage="names",
                runner={"name": getattr(runner, "name", "unknown"), "model": getattr(runner, "model", "unknown")},
                scope={},
                summary={"runners": {"names": runner_record(runner)}},
                options={"name_speakers": True},
                log=[],
            )
            db.add(job)
            db.commit()
            job_id = job.id
    finally:
        lock.release()

    threading.Thread(target=run_name_speakers, args=(ctx, job_id, runner), daemon=True).start()
    return {"id": job_id}


@router.get("/proposals")
def get_proposals(
    kind: Kind = Query(default="glossary"),
    ctx: ProjectContext = Depends(project_ctx),
) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        job = latest_prepare_job(db)
        job_out = None
        if job is not None:
            log = job.log or []
            job_out = {
                "id": job.id,
                "status": job.status,
                "chunks_done": job.chunks_done,
                "chunks_total": job.chunks_total,
                "started_at": job.started_at,
                "finished_at": job.finished_at,
                "summary": job.summary or {},
                "runner": job.runner or {},
                "errors": len(log),
                "error": log[-1].get("error") if log else None,
            }

        grouped = (
            db.query(Proposal.kind, Proposal.status, func.count(Proposal.id))
            .filter(Proposal.status.in_(NON_DECLINED_STATUSES))
            .group_by(Proposal.kind, Proposal.status)
            .all()
        )

        counts = {"pending": 0, "flagged": 0, "accepted": 0, "rejected": 0}
        pending_by_kind = {k: 0 for k in KINDS}
        flagged_by_kind = {k: 0 for k in KINDS}
        total = 0
        for k, status, count in grouped:
            total += count
            if k == kind and status in counts:
                counts[status] = count
            if status == "pending" and k in pending_by_kind:
                pending_by_kind[k] += count
            elif status == "flagged" and k in flagged_by_kind:  # waits for the owner on the Flagged tab, apart from the pending ones
                flagged_by_kind[k] += count

        props = (
            db.query(Proposal)
            .filter(Proposal.kind == kind, Proposal.status.in_(NON_DECLINED_STATUSES))
            .all()
        )
        items = _proposals_out(db, project, sorted(props, key=_frequency_order))

        return {
            "job": job_out,
            "counts": counts,
            "pending_by_kind": pending_by_kind,
            "flagged_by_kind": flagged_by_kind,
            "total": total,
            "items": items,
        }


@router.post("/proposals/{proposal_id}/accept")
def accept_proposal(
    proposal_id: int,
    body: ProposalEditIn | None = None,
    ctx: ProjectContext = Depends(project_ctx),
) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        proposal = db.get(Proposal, proposal_id)
        if proposal is None:
            raise HTTPException(status_code=404, detail="proposal not found")
        edits = body.model_dump(exclude_unset=True) if body is not None else None
        try:
            accept(db, proposal, edits)
        except ProposalConflict as e:
            raise HTTPException(status_code=409, detail=str(e)) from None
        except ProposalInvalid as e:
            raise HTTPException(status_code=422, detail=str(e)) from None
        if proposal.kind == "glossary":
            recheck_terms(db, [proposal.key], "glossary entry")
        db.commit()
        return _proposal_out(db, project, proposal)


@router.post("/proposals/{proposal_id}/reject")
def reject_proposal(
    proposal_id: int,
    ctx: ProjectContext = Depends(project_ctx),
) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        proposal = db.get(Proposal, proposal_id)
        if proposal is None:
            raise HTTPException(status_code=404, detail="proposal not found")
        try:
            reject(db, proposal)
        except ProposalConflict as e:
            raise HTTPException(status_code=409, detail=str(e)) from None
        db.commit()
        return _proposal_out(db, project, proposal)


@router.post("/proposals/{proposal_id}/restore")
def restore_proposal(
    proposal_id: int,
    ctx: ProjectContext = Depends(project_ctx),
) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        proposal = db.get(Proposal, proposal_id)
        if proposal is None:
            raise HTTPException(status_code=404, detail="proposal not found")
        try:
            restore(db, proposal)
        except ProposalConflict as e:
            raise HTTPException(status_code=409, detail=str(e)) from None
        db.commit()
        return _proposal_out(db, project, proposal)


@router.post("/proposals/{proposal_id}/rollback")
def rollback_proposal(
    proposal_id: int,
    ctx: ProjectContext = Depends(project_ctx),
) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        proposal = db.get(Proposal, proposal_id)
        if proposal is None:
            raise HTTPException(status_code=404, detail="proposal not found")
        try:
            rollback(db, proposal)
        except ProposalConflict as e:
            raise HTTPException(status_code=409, detail=str(e)) from None
        if proposal.kind == "glossary":
            recheck_terms(db, [proposal.key], "glossary entry")
        db.commit()
        return _proposal_out(db, project, proposal)


@router.post("/proposals/accept-all")
def accept_all_proposals(
    ctx: ProjectContext = Depends(project_ctx),
) -> dict:
    with ctx.Session() as db:
        before_keys = {
            p.key
            for p in db.query(Proposal.key)
            .filter(Proposal.kind == "glossary", Proposal.status == "accepted")
            .all()
        }
        accepted, skipped = accept_all(db)
        after_keys = {
            p.key
            for p in db.query(Proposal.key)
            .filter(Proposal.kind == "glossary", Proposal.status == "accepted")
            .all()
        }
        newly_accepted = after_keys - before_keys
        if newly_accepted:
            recheck_terms(db, newly_accepted, "glossary entry")
        db.commit()
        return {"accepted": accepted, "skipped": skipped}


@router.post("/proposals/reject-remaining")
def reject_remaining_proposals(
    ctx: ProjectContext = Depends(project_ctx),
) -> dict:
    with ctx.Session() as db:
        rejected = reject_remaining(db)
        db.commit()
        return {"rejected": rejected}
