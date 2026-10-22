"""Patch routes: readiness, build, install, uninstall and launch.
The session requirement is added where main_app includes the router."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from app import patching
from app.api.projects import BUSY, _import_lock, project_ctx
from app.core.config import Settings
from app.core.security import require_host
from app.core.tools import ToolMissing
from app.engines.base import InstallConflict, StaleExport
from app.projects import ProjectContext

router = APIRouter(prefix="/api/projects/{slug}")


@contextmanager
def _project_lock(ctx: ProjectContext) -> Iterator[None]:
    """Only one of import, run start, build, install or uninstall at a time: two installs would both pick
    a free name and leave one copy of our patch untracked, and a build must not read source/ mid-import."""
    lock = _import_lock(ctx.dir)
    if not lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail=BUSY)
    try:
        yield
    finally:
        lock.release()


@router.get("/patch/readiness")
def get_readiness(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        return patching.readiness(db)


@router.post("/patch/build")
def build(request: Request, ctx: ProjectContext = Depends(project_ctx)):
    try:
        with _project_lock(ctx):
            patch = patching.build(ctx, request.app.state.settings)
    except StaleExport as e:
        return JSONResponse({"detail": "stale", "file": e.relative_path}, status_code=409)
    except ValueError:  # nothing translated yet, and Xp3Pack refused the empty folder
        return JSONResponse({"detail": "nothing_to_export"}, status_code=409)
    except (ToolMissing, RuntimeError) as e:  # Xp3Pack is missing or failed; the message carries its output
        raise HTTPException(status_code=424, detail=str(e)) from None
    except OSError as e:  # the workspace could not be read or written
        raise HTTPException(status_code=422, detail=str(e)) from None
    with ctx.Session() as db:
        return {"patch": str(patch), "readiness": patching.readiness(db)}


def _host_action(action: Callable[[ProjectContext, Settings], Any], ctx: ProjectContext, request: Request) -> Any:
    try:
        return action(ctx, request.app.state.settings)
    except InstallConflict as e:
        raise HTTPException(status_code=409, detail=e.message) from None
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    except ToolMissing as e:
        raise HTTPException(status_code=424, detail=str(e)) from None
    except OSError as e:  # a read-only game folder, a missing Locale Emulator
        raise HTTPException(status_code=422, detail=str(e)) from None


@router.post("/patch/install", dependencies=[Depends(require_host)])
def install(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with _project_lock(ctx):
        return {"name": _host_action(patching.install, ctx, request).name}


@router.post("/patch/uninstall", status_code=204, dependencies=[Depends(require_host)])
def uninstall(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> None:
    with _project_lock(ctx):
        _host_action(patching.uninstall, ctx, request)


@router.post("/launch", status_code=204, dependencies=[Depends(require_host)])
def launch(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> None:
    _host_action(patching.launch, ctx, request)
