"""The project Overview page: one read-only route."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from app.api.projects import project_ctx
from app.db.models import Project
from app.overview import build_overview
from app.patching import adapter_for
from app.projects import ProjectContext

router = APIRouter(prefix="/api/projects/{slug}/overview")


@router.get("")
def get_overview(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        engine = db.scalar(select(Project.engine))  # the build's artefact name follows the engine
        patch = ctx.dir / "build" / adapter_for(engine)(request.app.state.settings).patch_filename()
        return build_overview(db, patch)
