"""Approval cards for programs downloaded by the extraction agent."""

import time

from fastapi import HTTPException
from sqlalchemy import func, update

from app.db.models import Job
from app.projects import ProjectContext
from app.translation.events import record
from .run_tool import Prepared


def wait_for_answer(ctx: ProjectContext, job_id: int, prepared: Prepared, *, poll_s: float = 1.0) -> tuple[str, float]:
    started = time.monotonic()
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        previous = (job.summary or {}).get('approval') or {}
        card = {'id': previous.get('id', 0) + 1, 'program': str(prepared.program), 'sha256': prepared.sha256,
                'url': prepared.source_url, 'args': prepared.command[1:], 'reason': prepared.reason, 'state': 'pending'}
        job.summary = {**(job.summary or {}), 'approval': card}
        record(db, job_id, 'extract', 'approval', f"Approval requested: {prepared.program}", data=card)
        db.commit()
    while True:
        with ctx.Session() as db:
            job = db.get(Job, job_id)
            card = job.summary['approval']
            if job.status == 'cancelled':
                job.summary = {**job.summary, 'approval': {**card, 'state': 'cancelled'}}
                db.commit()
                return 'cancelled', time.monotonic() - started
            if card['state'] in ('allowed', 'denied'):
                state = card['state']
                record(db, job_id, 'extract', 'tool', f"{state.capitalize()}: {prepared.program}")
                db.commit()
                return ('allow' if state == 'allowed' else 'deny'), time.monotonic() - started
        time.sleep(poll_s)


def answer(ctx: ProjectContext, job_id: int, approval_id: int, allow: bool) -> None:
    with ctx.Session() as db:
        result = db.execute(update(Job).where(
            Job.id == job_id, Job.status != 'cancelled',
            Job.summary['approval']['id'].as_integer() == approval_id,
            Job.summary['approval']['state'].as_string() == 'pending',
        ).values(summary=func.json_set(Job.summary, '$.approval.state', 'allowed' if allow else 'denied')))
        if not result.rowcount:
            raise HTTPException(status_code=409, detail='no pending approval with that id')
        db.commit()
