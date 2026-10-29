from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import select

from app.db.models import Job
from app.translation.events import record


def assistant_job_id(db) -> int:
    job = db.scalars(select(Job).where(Job.stage == 'assistant', Job.options['assistant'].as_boolean().is_(True))).first()
    if job is None:
        job = Job(stage='assistant', options={'assistant': True}, status='done', finished_at=datetime.now(timezone.utc))
        db.add(job)
        db.flush()
    return job.id


def short_args(args: dict) -> str:
    return ', '.join(f'{key}={str(value)[:60]}' for key, value in args.items() if key != 'reason')[:200]


def record_action(db, tool, args, reason, result, via: Literal['approved', 'yolo']) -> None:
    job_id = assistant_job_id(db)
    message = f'Assistant: {tool.label}: {short_args(args)}'
    data = {'tool': tool.name, 'args': {k: v for k, v in args.items() if k != 'reason'},
            'note': reason, 'via': via, 'job_id': result.job_id}
    record(db, job_id, 'assistant', 'assistant', message, line_ids=result.line_ids, data=data)
    if result.job_id is not None and result.job_id != job_id:
        record(db, result.job_id, 'assistant', 'assistant', message, line_ids=result.line_ids, data=data)
