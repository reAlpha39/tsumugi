"""Read, save and preview stage prompts."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.projects import _project, project_ctx
from app.core.agy import AgyPathError
from app.db.models import Line, PromptTemplate
from app.projects import ProjectContext
from app.queries import refuse_if_pipeline_running
from app.translation.pipeline import prompt_limit, runner_named
from app.translation.prompt import CHIP_VARIABLES, DEFAULT_TEMPLATES, TemplateError, TemplateText, active_template, check_template
from app.translation.studio import STUDIO_STAGES, NeedsFluencyChange, NotRenderable, build_studio_request, random_line_ids
from app.translation.studio_try import get_try, start_try, stop_try, try_belongs_to

router = APIRouter(prefix="/api/projects/{slug}/prompts")
# SQLite integers are 64-bit signed; a larger id from a client would raise OverflowError in the query.
LineId = Annotated[int, Field(ge=1, le=2**63 - 1)]


class TemplateBody(BaseModel):
    system: str
    user: str


class RenderBody(TemplateBody):
    line_id: LineId
    runner: str | None = None


def _stage(stage: str) -> None:
    if stage not in STUDIO_STAGES:
        raise HTTPException(status_code=404, detail="unknown stage")


def _check(stage: str, body: TemplateBody) -> None:
    try:
        check_template(stage, body.system, body.user)
    except TemplateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _escalate_capped(settings, project) -> bool:
    """Capped unless the project's Escalate slot names a runner with no prompt cap; an empty or missing slot is capped."""
    name = (project.stage_runners or {}).get("escalate")
    try:
        return not name or prompt_limit(settings, name) is not None
    except LookupError:
        return True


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
            project = _project(db, ctx)
            # the runner the owner picked decides the cap; with none picked, the Escalate slot does
            capped = limit is not None if body.runner is not None else _escalate_capped(request.app.state.settings, project)
            result = build_studio_request(db, project, stage, line, TemplateText(body.system, body.user), capped)
        except NeedsFluencyChange as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except NotRenderable as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"system": result.system, "user": result.user, "chars": result.prompt_chars, "limit": limit}


@router.get("/{stage}/random-lines")
def random_lines(stage: str, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    _stage(stage)
    with ctx.Session() as db:
        return {"line_ids": random_line_ids(db, stage)}


class TryBody(BaseModel):
    line_ids: list[LineId]
    runner: str
    templates: list[TemplateBody]


@router.post("/{stage}/try")
def create_try(stage: str, body: TryBody, request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    _stage(stage)
    ids = list(dict.fromkeys(body.line_ids))
    if not 1 <= len(ids) <= 20:
        raise HTTPException(status_code=422, detail="choose 1 to 20 lines")
    if not 1 <= len(body.templates) <= 2:
        raise HTTPException(status_code=422, detail="choose 1 or 2 templates")
    for template in body.templates:
        _check(stage, template)
    with ctx.Session() as db:
        for line_id in ids:
            line = db.get(Line, line_id)
            if line is None:
                raise HTTPException(status_code=404, detail="line not found")
            if not line.source_raw:
                raise HTTPException(status_code=409, detail=f"#{line_id}: line has no source")
            if stage != "draft" and not line.translation:
                raise HTTPException(status_code=409, detail=f"#{line_id}: line has no translation")
    try:
        runner = runner_named(request.app.state.settings, body.runner)
    except AgyPathError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    templates = [TemplateText(t.system, t.user) for t in body.templates]
    return {"id": start_try(ctx, stage, ids, runner, templates)}


@router.get("/{stage}/try/{try_id}")
def poll_try(stage: str, try_id: str, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    _stage(stage)
    result = get_try(try_id) if try_belongs_to(try_id, ctx.slug, stage) else None
    if result is None:
        raise HTTPException(status_code=404, detail="try not found")
    return result


@router.post("/{stage}/try/{try_id}/stop")
def cancel_try(stage: str, try_id: str, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    _stage(stage)
    if not try_belongs_to(try_id, ctx.slug, stage) or not stop_try(try_id):
        raise HTTPException(status_code=404, detail="try not found")
    return {"stopped": True}
