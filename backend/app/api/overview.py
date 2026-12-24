"""The project Overview page: one read-only route."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from app.api.jobs import is_pausing
from app.api.projects import project_ctx
from app.db.models import Project
from app.overview import build_overview
from app.patching import patch_path
from app.projects import ProjectContext

router = APIRouter(prefix="/api/projects/{slug}/overview")


@router.get("")
def get_overview(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        engine = db.get_one(Project, ctx.slug).engine  # the build's artefact name follows the engine
        out = build_overview(db, patch_path(ctx.dir / "build", engine, request.app.state.settings))
    run = out["last_run"]
    return {**out, "last_run": run and {**run, "pausing": is_pausing(ctx.slug, run["id"], run["status"])}}
