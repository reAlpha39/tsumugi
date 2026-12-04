"""Style guide History and Restore routes."""

from fastapi import APIRouter, Depends, HTTPException

from app.api.projects import project_ctx
from app.db.models import Project
from app.projects import ProjectContext
from app.style_guide_history import history_items, restore_version

router = APIRouter(prefix="/api/projects/{slug}")


@router.get("/style-guide/history")
def history(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        return {"items": history_items(db)}


@router.post("/style-guide/versions/{version_id}/restore")
def restore(version_id: int, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        try:
            restore_version(db, version_id)
        except LookupError:
            raise HTTPException(404, "version not found") from None
        db.commit()
        return {"style_guide": db.query(Project).one().style_guide or "", "items": history_items(db)}
