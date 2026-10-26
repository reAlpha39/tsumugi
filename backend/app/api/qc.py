"""QC API routes: re-check preview and apply."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.projects import project_ctx
from app.db.models import Job
from app.db.session import INTERRUPTED_STATUSES
from app.projects import ProjectContext
from app.qc.recheck import preview, recheck_lines, translated_lines
from app.queries import PIPELINE_RUN

router = APIRouter(prefix="/api/projects/{slug}")


def _refuse_if_pipeline_running(db: Session) -> None:
    if db.scalars(select(Job.id).where(PIPELINE_RUN, Job.status.in_(INTERRUPTED_STATUSES))).first():
        raise HTTPException(status_code=409, detail="a run is in progress; wait for it to finish")


@router.post("/qc/recheck/preview")
def preview_qc_recheck(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        _refuse_if_pipeline_running(db)
        report = preview(db)
        return {
            "checked": report.checked,
            "would_send_back": report.sent_back,
            "by_reason": report.by_reason,
            "samples": report.samples,
        }


@router.post("/qc/recheck")
def apply_qc_recheck(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        _refuse_if_pipeline_running(db)
        report = recheck_lines(db, translated_lines(db), cause="Re-check QC")
        db.commit()
        return {
            "checked": report.checked,
            "sent_back": report.sent_back,
            "by_reason": report.by_reason,
        }
