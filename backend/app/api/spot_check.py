"""Spot-check routes: audit a sample of accepted lines, submit good/back verdicts."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.lines import _locked_line, line_outs
from app.api.projects import _project, project_ctx
from app.db.models import Project, SpotCheckSample
from app.projects import ProjectContext
from app.spot_check import (
    EmptyPool,
    LineChanged,
    LineNotInSample,
    REASON_MAX,
    current_sample,
    draw_sample,
    judge,
    live_items,
    pool_size,
    tally,
)

router = APIRouter(prefix="/api/projects/{slug}/spot-check")


class VerdictIn(BaseModel):
    verdict: Literal["good", "back"]
    reason: str | None = Field(default=None, max_length=REASON_MAX)


def _sample_dict(db: Session, project: Project, sample: SpotCheckSample | None) -> dict | None:
    if sample is None:
        return None
    pairs = live_items(db, sample)
    counts = tally(pairs)
    lines = [line for _, line in pairs]
    outs = line_outs(db, project, lines)
    items = [
        {"verdict": item.verdict, "reason": item.reason, "line": out}
        for (item, _), out in zip(pairs, outs)
    ]
    return {
        "id": sample.id,
        "created_at": sample.created_at,
        "counts": counts,
        "items": items,
    }


@router.get("")
def get_spot_check(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        sample = current_sample(db)
        return {
            "pool": pool_size(db),
            "sample": _sample_dict(db, project, sample),
        }


@router.post("/sample")
def start_sample(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        try:
            sample = draw_sample(db)
        except EmptyPool:
            raise HTTPException(status_code=409, detail="no accepted lines to sample")
        db.commit()
        return {
            "pool": pool_size(db),
            "sample": _sample_dict(db, project, sample),
        }


@router.post("/lines/{line_id}/verdict")
def set_verdict(
    line_id: int,
    body: VerdictIn,
    ctx: ProjectContext = Depends(project_ctx),
) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        line = _locked_line(db, line_id)
        try:
            item = judge(db, line, body.verdict, body.reason)
        except LineNotInSample:
            raise HTTPException(status_code=404, detail="line is not in the sample")
        except LineChanged:
            raise HTTPException(status_code=409, detail="the line changed since the sample was drawn")
        db.commit()
        out = line_outs(db, project, [line])[0]
        return {
            "verdict": item.verdict,
            "reason": item.reason,
            "line": out,
        }
