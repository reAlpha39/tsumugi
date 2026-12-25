"""Extraction jobs, approval cards and extract settings."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, StrictBool

from app import advhd_extract, artemis_extract, bgi_extract, cxdec_extract, extracting, siglus_extract, stream_import, yuris_extract
from app.api.patch import _host_action
from app.api.projects import _project_lock, project_ctx
from app.core.security import require_host_action
from app.db.models import Job, Project
from app.engines import extraction_refusal
from app.extract_agent.approval import answer
from app.projects import ProjectContext
from app.queries import active_extract

router = APIRouter(prefix="/api/projects/{slug}")


class ApprovalIn(BaseModel):
    job_id: int
    approval_id: int
    allow: StrictBool


class ModeIn(BaseModel):
    mode: Literal['approval', 'yolo']


class RunnerIn(BaseModel):
    runner: str | None


@router.get('/extract')
def active(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        job_id, method = active_extract(db)
        project = db.get(Project, ctx.slug)
        job = db.get(Job, job_id) if job_id else None
        card = (job.summary or {}).get('approval') if job and job.status != 'cancelled' else None
        return {'job_id': job_id, 'method': method, 'mode': project.extract_mode or 'approval',
                'runner': (project.stage_runners or {}).get('extract'),
                'approval': card if card and card.get('state') == 'pending' else None}


@router.post('/extract/approval', dependencies=[Depends(require_host_action)])
def approve(body: ApprovalIn, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    answer(ctx, body.job_id, body.approval_id, body.allow)
    return {'state': 'allowed' if body.allow else 'denied'}


@router.put('/extract/mode', dependencies=[Depends(require_host_action)])
def set_mode(body: ModeIn, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        db.get(Project, ctx.slug).extract_mode = body.mode
        db.commit()
    return {'mode': body.mode}


@router.put('/extract/runner')
def set_runner(body: RunnerIn, request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with _project_lock(ctx), ctx.Session() as db:
        if active_extract(db)[0] is not None:
            raise HTTPException(status_code=409, detail='an extract is running')
        if body.runner is not None and not any(r.name == body.runner for r in request.app.state.settings.runners):
            raise HTTPException(status_code=422, detail='unknown runner')
        project = db.get(Project, ctx.slug)
        stages = dict(project.stage_runners or {})
        if body.runner is None:
            stages.pop('extract', None)
        else:
            stages['extract'] = body.runner
        project.stage_runners = stages
        db.commit()
    return {'runner': body.runner}


@router.post('/extract', status_code=201, dependencies=[Depends(require_host_action)])
def start(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    return {'job_id': _host_action(extracting.start_extract, ctx, request)}


@router.post('/extract/cxdec', status_code=201)
def start_cxdec(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    """Extract with bundled tools. BGI, Yu-ris, Artemis, Siglus and AdvHD read archives in place and touch nothing but
    the project folder, so any session may start them; Kirikiri's chain runs tools against the game folder and keeps the
    host-action gate."""
    with ctx.Session() as db:
        engine = db.get_one(Project, ctx.slug).engine
    if engine == 'bgi':
        return {'job_id': _host_action(bgi_extract.start_bgi_extract, ctx, request)}
    if engine == 'yuris':
        return {'job_id': _host_action(yuris_extract.start_yuris_extract, ctx, request)}
    if engine == 'artemis':
        return {'job_id': _host_action(artemis_extract.start_artemis_extract, ctx, request)}
    if engine == 'siglus':
        return {'job_id': _host_action(siglus_extract.start_siglus_extract, ctx, request)}
    if engine == 'advhd':
        return {'job_id': _host_action(advhd_extract.start_advhd_extract, ctx, request)}
    # Hibiki, CatSystem2, NScripter2 and TyranoScript run the streamed import job, with no host-action gate: it
    # touches nothing but the project folder.
    if engine in ('hibiki', 'catsystem2', 'nscripter2', 'tyranoscript'):
        return {'job_id': _host_action(stream_import.start_stream_import, ctx, request)}
    if reason := extraction_refusal(engine):  # an engine with no bundled-tool chain has nothing to extract
        raise HTTPException(status_code=409, detail=reason)
    require_host_action(request)
    return {'job_id': _host_action(cxdec_extract.start_cxdec, ctx, request)}
