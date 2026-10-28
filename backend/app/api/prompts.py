"""Read, save and preview stage prompts."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.projects import _project, project_ctx
from app.db.models import Line, PromptTemplate
from app.projects import ProjectContext
from app.queries import refuse_if_pipeline_running
from app.translation.pipeline import prompt_limit
from app.translation.prompt import CHIP_VARIABLES, DEFAULT_TEMPLATES, TemplateError, TemplateText, active_template, check_template
from app.translation.studio import STUDIO_STAGES, NotRenderable, build_studio_request, random_line_ids

router = APIRouter(prefix="/api/projects/{slug}/prompts")


class TemplateBody(BaseModel):
    system: str
    user: str


class RenderBody(TemplateBody):
    line_id: int
    runner: str | None = None


def _stage(stage: str) -> None:
    if stage not in STUDIO_STAGES:
        raise HTTPException(status_code=404, detail="unknown stage")


def _check(stage: str, body: TemplateBody) -> None:
    try:
        check_template(stage, body.system, body.user)
    except TemplateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _entry(db: Session, stage: str) -> dict:
    template = active_template(db, stage)
    _, default_system, default_user = DEFAULT_TEMPLATES[stage]
    return {"system": template.system, "user": template.user, "default_system": default_system,
            "default_user": default_user, "is_default": template == TemplateText(default_system, default_user),
            "variables": list(CHIP_VARIABLES[stage])}


@router.get("")
def list_prompts(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        return {"stages": {stage: _entry(db, stage) for stage in STUDIO_STAGES}}


@router.put("/{stage}")
def save_prompt(stage: str, body: TemplateBody, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    _stage(stage)
    with ctx.Session() as db:
        refuse_if_pipeline_running(db)
        _check(stage, body)
        row = db.query(PromptTemplate).filter_by(stage=stage, is_active=True).order_by(PromptTemplate.id).first()
        if row is None:
            raise HTTPException(status_code=409, detail=f"no active template for {stage}")
        row.system_prompt, row.user_prompt_template = body.system, body.user
        db.commit()
        return _entry(db, stage)


@router.post("/{stage}/render")
def render_prompt(stage: str, body: RenderBody, request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    _stage(stage)
    _check(stage, body)
    try:
        limit = prompt_limit(request.app.state.settings, body.runner) if body.runner is not None else None
    except LookupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    with ctx.Session() as db:
        line = db.get(Line, body.line_id)
        if line is None:
            raise HTTPException(status_code=404, detail="line not found")
        try:
            result = build_studio_request(db, _project(db, ctx), stage, line, TemplateText(body.system, body.user))
        except NotRenderable as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"system": result.system, "user": result.user, "chars": result.prompt_chars, "limit": limit}


@router.get("/{stage}/random-lines")
def random_lines(stage: str, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    _stage(stage)
    with ctx.Session() as db:
        return {"line_ids": random_line_ids(db, stage)}
