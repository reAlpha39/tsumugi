"""Setup and proposal routes: prepare job, proposal lists and triage actions."""

import threading
from collections import Counter
from collections.abc import Sequence
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, StrictBool
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.projects import BUSY, _import_lock, _project, project_ctx
from app.core.agy import AgyPathError
from app.db.models import Character, GlossaryEntry, GlossaryForm, Job, Line, Project, Proposal, ScriptFile
from app.db.session import INTERRUPTED_STATUSES
from app.glossary_forms import NOTE_ORIGIN
from app.projects import ProjectContext, parser_config
from app.proposals import (
    AUDIT_KIND,
    CONTEXT_KIND,
    KINDS,
    OPEN_STATUSES,
    ProposalConflict,
    ProposalInvalid,
    accept,
    accept_all,
    glossary_fields_edited,
    overlapping_glossary_entry,
    reject,
    reject_remaining,
    restore,
    rollback,
)
from app.qc.recheck import recheck_terms
from app.queries import latest_audit_job, latest_prepare_job
from app.reference_counts import TABS, reference_counts, reference_in_use
from app.routes import StoryRoute, check_routes
from app.translation.audit_job import run_audit
from app.translation.candidates import plain_text
from app.translation.events import runner_record
from app.translation.family_detect import FAMILY_KIND
from app.translation.identity_detect import IDENTITY_KIND
from app.translation.name_job import run_name_speakers, speaker_lines
from app.translation.order_check import get_check, start_check, stop_check
from app.translation.pipeline import is_guarded, runner_for
from app.translation.prepare import prepare_runner_for, run_prepare
from app.translation.prepare_style import base_style_guide_text
from app.translation.runners import Runner
from app.translation.speakers import unnamed_tags

router = APIRouter(prefix="/api/projects/{slug}")

NO_CHECK = "This check has ended, or another one took its place."

NON_DECLINED_STATUSES = ("pending", "flagged", "accepted", "rejected")
Kind = Literal["glossary", "character", "style_guide", "family_name", "identity", "context"]


class PrepareIn(BaseModel):
    include_declined: StrictBool = False  # strict: pydantic's lax bool would read "yes" as true


class ProposalEditIn(BaseModel):
    kind: str | None = None
    english: str | None = None
    category: str | None = None
    entry_note: str | None = None
    forms: list[str] | None = None
    name: str | None = None
    style: str | None = None
    text: str | None = None
    rules: list[str] | None = None
    family_en: str | None = None
    note_a: str | None = None
    note_b: str | None = None


def _frequency_order(prop: Proposal) -> tuple[int, int]:
    """Most frequent term first, then the older row: batches finish in any order, so ids do not say which is common."""
    payload = prop.payload or {}
    evidence = payload.get("evidence")
    term_lines = evidence.get("term_lines") if isinstance(evidence, dict) else None
    count = term_lines if term_lines is not None else payload.get("line_count")
    return -(count or 0), prop.id


def _entry_live(entry: GlossaryEntry, forms: Sequence[GlossaryForm]) -> dict:
    return {
        "id": entry.id,
        "source_term": entry.source_term,
        "target_term": entry.target_term,
        "category": entry.category,
        "notes": entry.notes or "",
        "kind": entry.kind,
        "source_exclusions": entry.source_exclusions,
        "forms": [
            {"text": f.text, "when_note": f.when_note, "status": f.status, "origin": f.origin} for f in forms
        ],
    }


def _live_forms(db: Session, entry_ids: Sequence[int]) -> dict[int, list[GlossaryForm]]:
    out: dict[int, list[GlossaryForm]] = {i: [] for i in entry_ids}
    if not entry_ids:
        return out
    rows = (
        db.query(GlossaryForm)
        .filter(GlossaryForm.entry_id.in_(entry_ids), GlossaryForm.status.in_(("listed", "pending")))
        .order_by(GlossaryForm.id)
    )
    for form in rows:
        out[form.entry_id].append(form)
    return out


class _LiveReader:
    """What an accepted glossary or style guide proposal reads against now: the glossary is read once per request."""

    def __init__(self, db: Session, project: Project, props: Sequence[Proposal]):
        self.db = db
        self.project = project
        keys = {p.key for p in props if p.kind in ("glossary", AUDIT_KIND) and p.status == "accepted"}
        self.entries = {e.source_term: e for e in db.query(GlossaryEntry).filter(GlossaryEntry.source_term.in_(keys))} if keys else {}
        self.forms = _live_forms(db, [e.id for e in self.entries.values()])

    def glossary(self, prop: Proposal) -> dict:
        payload = prop.payload or {}
        entry = self.entries.get(prop.key)
        if entry is not None:
            edited = glossary_fields_edited(entry, payload) or any(
                f.status == "listed" and f.origin != NOTE_ORIGIN for f in self.forms[entry.id]
            )
            return {"state": "edited" if edited else "same", "entry": _entry_live(entry, self.forms[entry.id])}
        # A renamed entry is still the owner's edit: the one that now covers or sits inside the term.
        if other := overlapping_glossary_entry(self.db, prop.key):
            return {"state": "edited", "entry": _entry_live(other, _live_forms(self.db, [other.id])[other.id])}
        return {"state": "missing"}

    def style_guide(self, prop: Proposal) -> dict:
        same = (self.project.style_guide or "") == (prop.payload or {}).get("text")
        return {"state": "same" if same else "edited"}

    def of(self, prop: Proposal) -> dict | None:
        if prop.status != "accepted":
            return None
        if prop.kind in ("glossary", AUDIT_KIND):
            return self.glossary(prop)
        return self.style_guide(prop) if prop.kind == "style_guide" else None


def _proposals_out(db: Session, project: Project, props: Sequence[Proposal], *, with_samples: bool = True) -> list[dict]:
    """The proposals as the API sends them; without `with_samples` the items carry no `samples` and no line is read."""
    config = parser_config(project)
    all_sample_ids: set[int] = set()
    for prop in props if with_samples else ():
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

    live = _LiveReader(db, project, props)
    outs: list[dict] = []
    for prop in props:
        payload = prop.payload
        if (state := live.of(prop)) is not None:
            payload = {**payload, "live": state}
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
            **({"samples": samples} if with_samples else {}),
            "created_at": prop.created_at.isoformat(),
            "decided_at": prop.decided_at.isoformat() if prop.decided_at else None,
        })
    return outs


def _proposal_out(db: Session, project: Project, prop: Proposal) -> dict:
    return _proposals_out(db, project, [prop])[0]


def _job_out(job: Job) -> dict:
    log = job.log or []
    return {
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


SLOT_LABELS = {"reading_order": "Link routes"}  # where the id is not the name in Settings


def _optional_runner(request: Request, project: Project, stage: str) -> Runner | None:
    if not (project.stage_runners or {}).get(stage):
        return None
    try:
        return runner_for(request.app.state.settings, project, stage)
    except AgyPathError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    except LookupError:
        raise HTTPException(status_code=409, detail=f"no {SLOT_LABELS.get(stage, stage)} runner") from None


def _prepare_runners(request: Request, project: Project) -> tuple[Runner, Runner | None, Runner | None]:
    """The Reference runner, the project's Fallback and its Judge (None when unset); a Scan and an audit read them alike."""
    try:
        runner = prepare_runner_for(request.app.state.settings, project)
    except AgyPathError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    except LookupError:
        raise HTTPException(status_code=409, detail="no prepare runner") from None
    return runner, _optional_runner(request, project, "fallback"), _optional_runner(request, project, "judge")


class RoutesIn(BaseModel):
    routes: list[StoryRoute]


@router.post("/routes/order")
def check_reading_order(body: RoutesIn, request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    """Starts asking the Link routes runner (the Reference runner when that slot is empty) what these routes, saved or
    not, still have to read first. Writes nothing."""
    with ctx.Session() as db:
        project = _project(db, ctx)
        try:
            check_routes(body.routes, {i for (i,) in db.query(ScriptFile.id)})
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from None
        runner = _optional_runner(request, project, "reading_order") or _prepare_runners(request, project)[0]
    return {"id": start_check(ctx, body.routes, runner, guard=is_guarded(request.app.state.settings, runner))}


@router.get("/routes/order/{check_id}")
def poll_reading_order(check_id: str, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    if (state := get_check(ctx.slug, check_id)) is None:
        raise HTTPException(status_code=404, detail=NO_CHECK)
    return state


@router.post("/routes/order/{check_id}/stop")
def stop_reading_order(check_id: str, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    if not stop_check(ctx.slug, check_id):
        raise HTTPException(status_code=404, detail=NO_CHECK)
    return {"stopped": True}


def _queue_reference_job(
    request: Request, ctx: ProjectContext, stage: str, flag: str, extra_options: dict, context: Runner | None = None,
) -> tuple[int, Runner, Runner | None, Runner | None]:
    """Refuses a busy project, then records the queued Scan or audit job with the runners it will use (`context`:
    the Scan's Context runner, when its slot is set)."""
    lock = _import_lock(ctx.dir)
    if not lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail=BUSY)
    try:
        with ctx.Session() as db:
            project = _project(db, ctx)
            if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES)).first():
                raise HTTPException(status_code=409, detail="a run is already active")
            runner, fallback, judge = _prepare_runners(request, project)
            runners = (
                {"prepare": runner_record(runner)}
                | ({"fallback": runner_record(fallback)} if fallback else {})
                | ({"judge": runner_record(judge)} if judge else {})
                | ({"context": runner_record(context)} if context else {})
            )
            job = Job(
                stage=stage,
                runner={"name": getattr(runner, "name", "unknown"), "model": getattr(runner, "model", "unknown")},
                scope={},
                summary={"runners": runners},
                options={flag: True} | extra_options | {"fallback": fallback is not None},
                log=[],
            )
            db.add(job)
            db.commit()
            return job.id, runner, fallback, judge
    finally:
        lock.release()


@router.post("/prepare", status_code=201)
def start_prepare(
    request: Request,
    body: PrepareIn | None = None,
    ctx: ProjectContext = Depends(project_ctx),
) -> dict:
    include_declined = body.include_declined if body else False
    with ctx.Session() as db:
        context = _optional_runner(request, _project(db, ctx), "context")
    job_id, runner, fallback, judge = _queue_reference_job(
        request, ctx, "prepare", "prepare", {"include_declined": include_declined}, context,
    )
    base_style = base_style_guide_text(request.app.state.settings)
    threading.Thread(
        target=run_prepare, args=(ctx, job_id, runner, fallback, base_style, judge), kwargs={"context": context}, daemon=True
    ).start()
    return {"id": job_id}


@router.post("/audit", status_code=201)
def start_audit(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    job_id, runner, fallback, judge = _queue_reference_job(request, ctx, "audit", "audit", {})
    base_style = base_style_guide_text(request.app.state.settings)
    threading.Thread(target=run_audit, args=(ctx, job_id, runner, fallback, base_style, judge), daemon=True).start()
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
        job_out = _job_out(job) if job is not None else None

        grouped = (
            db.query(Proposal.kind, Proposal.status, func.count(Proposal.id))
            .filter(Proposal.status.in_(NON_DECLINED_STATUSES), Proposal.kind != AUDIT_KIND)
            .group_by(Proposal.kind, Proposal.status)
            .all()
        )

        counts = {"pending": 0, "flagged": 0, "accepted": 0, "rejected": 0}
        pending_by_kind = {k: 0 for k in (*KINDS, FAMILY_KIND, IDENTITY_KIND, CONTEXT_KIND)}
        flagged_by_kind = {k: 0 for k in (*KINDS, FAMILY_KIND, IDENTITY_KIND, CONTEXT_KIND)}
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


@router.get("/reference/state")
def get_reference_state(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        job, audit_job = latest_prepare_job(db), latest_audit_job(db)
        counts = reference_counts(db)
        return {
            "job": _job_out(job) if job is not None else None,
            "audit_job": _job_out(audit_job) if audit_job is not None else None,
            "tabs": {tab: counts[tab] for tab in TABS},
            "in_use": reference_in_use(db),
            "accept_all": counts["accept_all"],
            "reject_all": counts["reject_all"],
            "declined": counts["declined"],
        }


def _audit_order(prop: Proposal) -> tuple[bool, int, int]:
    """Waiting rows first, then the term in the most lines, then the older row."""
    return prop.status not in OPEN_STATUSES, -(prop.payload or {}).get("term_lines", 0), prop.id


AuditStatus = Literal["pending", "flagged", "accepted", "declined", "rejected"]


@router.get("/audit")
def get_audit(ctx: ProjectContext = Depends(project_ctx), status: AuditStatus | None = None) -> dict:
    """Every audit proposal, or those in one status; `counts` always covers the whole project."""
    with ctx.Session() as db:
        project = _project(db, ctx)
        job = latest_audit_job(db)
        props = sorted(db.query(Proposal).filter(Proposal.kind == AUDIT_KIND).all(), key=_audit_order)
        by_status = Counter(p.status for p in props)
        return {
            "job": _job_out(job) if job is not None else None,
            "counts": {
                "waiting": sum(by_status[s] for s in OPEN_STATUSES),
                "accepted": by_status["accepted"],
                "declined": by_status["declined"],
                "rejected": by_status["rejected"],
            },
            "items": _proposals_out(db, project, [p for p in props if status is None or p.status == status], with_samples=False),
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
        if proposal.kind in ("glossary", AUDIT_KIND):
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
        if proposal.kind in ("glossary", AUDIT_KIND):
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
