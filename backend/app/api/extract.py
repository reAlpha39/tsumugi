"""Let an agent extract: starts the `extract` job (spec 2.6) and tells which one is running. Its live log and Stop are
the jobs routes'.
The session requirement is added where main_app includes the router."""

from fastapi import APIRouter, Depends, Request

from app import cxdec_extract, extracting
from app.api.patch import _host_action
from app.api.projects import project_ctx
from app.core.security import require_host_action
from app.projects import ProjectContext
from app.queries import active_extract

router = APIRouter(prefix="/api/projects/{slug}")


@router.get("/extract")
def active(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    """The running extract job, so a page opened later can follow it. It is no pipeline run: /jobs/latest has none."""
    with ctx.Session() as db:
        job_id, method = active_extract(db)
        return {"job_id": job_id, "method": method}


@router.post("/extract", status_code=201, dependencies=[Depends(require_host_action)])
def start(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    return {"job_id": _host_action(extracting.start_extract, ctx, request)}


@router.post("/extract/cxdec", status_code=201, dependencies=[Depends(require_host_action)])
def start_cxdec(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    return {"job_id": _host_action(cxdec_extract.start_cxdec, ctx, request)}
