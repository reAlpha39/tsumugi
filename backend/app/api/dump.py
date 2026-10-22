"""Dump by playing routes: status, start and finish (spec 2.2).
The session requirement is added where main_app includes the router."""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from app import dumping
from app.api.patch import _host_action
from app.api.projects import _project_lock, import_error_body, project_ctx, run_import
from app.core.security import require_host
from app.dumping import DumpLocked, DumpRefused
from app.projects import ProjectContext

router = APIRouter(prefix="/api/projects/{slug}/dump")


@router.get("")
def get_status(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    return dumping.dump_status(ctx)


@router.post("/start", dependencies=[Depends(require_host)])
def start(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    try:
        with _project_lock(ctx):
            return _host_action(dumping.start_dump, ctx, request)
    except DumpRefused as e:
        raise HTTPException(status_code=409, detail=str(e)) from None


@router.post("/finish", dependencies=[Depends(require_host)])
def finish(request: Request, ctx: ProjectContext = Depends(project_ctx)):
    try:
        with _project_lock(ctx):  # released before the import takes it
            counts = _host_action(dumping.finish_dump, ctx, request)
    except DumpRefused as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    except DumpLocked:
        return JSONResponse({"detail": "close the game first"}, status_code=409)
    try:  # scripts from a dump mean the game is protected: an unreadable archive index is expected, not a question
        return {"dump": counts, "import": run_import(ctx, request.app.state.settings, True)}
    except Exception as e:
        if (error := import_error_body(e)) is None:
            raise
        return JSONResponse(error[1], status_code=error[0])
