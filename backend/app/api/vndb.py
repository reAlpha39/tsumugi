"""VNDB routes (spec 2.4, 2.7). The session requirement is added where main_app includes the router.

Plain `def` routes, so the blocking VNDB calls run in FastAPI's threadpool. The VNDB module is called as
`vndb.fetch_characters(...)` so tests can replace its functions."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints

from app import vndb
from app.api.projects import _project, project_ctx
from app.projects import ProjectContext
from app.vndb_import import import_characters

router = APIRouter(prefix="/api/projects/{slug}/vndb")

SearchText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
VndbId = Annotated[str, StringConstraints(pattern="^v[0-9]+$")]  # ASCII digits; \d would match other scripts too


class ImportBody(BaseModel):
    vndb_id: VndbId | None = None


@router.get("/search")
def search(q: SearchText) -> list[dict]:
    try:
        return [asdict(hit) for hit in vndb.search_vn(q)]
    except vndb.VndbError as e:
        raise HTTPException(status_code=502, detail=str(e)) from None


@router.post("/import")
def import_novel(body: ImportBody | None = None, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        stored = _project(db, ctx).vndb_id
    if not (vndb_id := (body and body.vndb_id) or stored):
        raise HTTPException(status_code=409, detail="no novel is linked")
    try:
        characters = vndb.fetch_characters(vndb_id)  # no transaction is open while VNDB answers
    except vndb.VndbError as e:
        raise HTTPException(status_code=502, detail=str(e)) from None
    with ctx.Session() as db:  # leaving without the commit rolls everything back
        _project(db, ctx).vndb_id = vndb_id
        counts = import_characters(db, characters)
        db.commit()
    return {"vndb_id": vndb_id, **asdict(counts)}
