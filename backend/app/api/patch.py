"""Patch routes: readiness, build, install, uninstall and launch.
The session requirement is added where main_app includes the router."""

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from app import patching
from app.api.projects import _project_lock, file_error, project_ctx
from app.build_policy import read_errors_left_out, read_font_lowered
from app.core.config import Settings
from app.core.security import require_host, require_host_action
from app.core.tools import ToolMissing
from app.engines.base import InstallConflict, StaleExport
from app.engines.bgi.encoding import MAX_NAMED, UnencodableText
from app.patch_state import patch_facts
from app.projects import ProjectContext

router = APIRouter(prefix="/api/projects/{slug}")


def _readiness(ctx: ProjectContext, settings: Settings) -> dict:
    with ctx.Session() as db:
        return {**patching.readiness(db), **patch_facts(db, ctx.dir / "build", settings)}


@router.get("/patch/readiness")
def get_readiness(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    return _readiness(ctx, request.app.state.settings)


@router.post("/patch/build")
def build(request: Request, ctx: ProjectContext = Depends(project_ctx)):
    try:
        patch = patching.build(ctx, request.app.state.settings)
    except StaleExport as e:
        return JSONResponse({"detail": "stale", "file": e.relative_path}, status_code=409)
    except UnencodableText as e:  # `lines` for the page; `detail` is what the assistant's tool reports
        lines = [f"{rel}:{ordinal}" for rel, ordinal in e.lines[:MAX_NAMED]]
        return JSONResponse({"detail": str(e), "lines": lines, "total": len(e.lines)}, status_code=422)
    except (ValueError, ToolMissing, RuntimeError) as e:  # Xp3Pack is missing or failed; the message carries its output
        if str(e) == "nothing to export":  # a ValueError or a RuntimeError, depending on the engine
            return JSONResponse({"detail": "nothing_to_export"}, status_code=409)
        raise HTTPException(status_code=409 if isinstance(e, ValueError) else 424, detail=str(e)) from None
    except OSError as e:  # the workspace could not be read or written
        raise HTTPException(status_code=422, detail=file_error(e)) from None
    reply = {"patch": str(patch), "readiness": _readiness(ctx, request.app.state.settings)}
    font_lowered = read_font_lowered(ctx.dir / "build")
    return reply if font_lowered is None else reply | {"font_lowered": font_lowered}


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
        raise HTTPException(status_code=422, detail=file_error(e)) from None


@router.post("/patch/install", dependencies=[Depends(require_host_action)])
def install(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    name = _host_action(patching.install, ctx, request).name
    errors_left_out = read_errors_left_out(ctx.dir / "build")
    return {"name": name} if errors_left_out is None else {"name": name, "errors_left_out": errors_left_out}


@router.post("/patch/uninstall", status_code=204, dependencies=[Depends(require_host_action)])
def uninstall(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> None:
    with _project_lock(ctx):
        _host_action(patching.uninstall, ctx, request)


@router.post("/launch", status_code=204, dependencies=[Depends(require_host)])
def launch(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> None:
    _host_action(patching.launch, ctx, request)
