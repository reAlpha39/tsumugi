"""Let an agent extract: starts the `extract` job (spec 2.6). Its live log and Stop are the jobs routes'.
The session requirement is added where main_app includes the router."""

from fastapi import APIRouter, Depends, Request

from app import extracting
from app.api.patch import _host_action
from app.api.projects import project_ctx
from app.core.security import require_host
from app.projects import ProjectContext

router = APIRouter(prefix="/api/projects/{slug}")


@router.post("/extract", status_code=201, dependencies=[Depends(require_host)])
def start(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    return {"job_id": _host_action(extracting.start_extract, ctx, request)}
