"""The project Overview page: one read-only route."""

from fastapi import APIRouter, Depends

from app.api.projects import project_ctx
from app.db.models import Project
from app.overview import build_overview
from app.patching import patch_path
from app.projects import ProjectContext

router = APIRouter(prefix="/api/projects/{slug}/overview")


@router.get("")
def get_overview(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        engine = db.get_one(Project, ctx.slug).engine
        return build_overview(db, patch_path(ctx.dir / "build", engine))
