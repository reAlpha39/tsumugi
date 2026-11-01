"""The project Overview page: one read-only route."""

from fastapi import APIRouter, Depends

from app.api.projects import project_ctx
from app.overview import build_overview
from app.projects import ProjectContext

router = APIRouter(prefix="/api/projects/{slug}/overview")


@router.get("")
def get_overview(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        return build_overview(db, ctx.dir / "build" / "patch.xp3")
