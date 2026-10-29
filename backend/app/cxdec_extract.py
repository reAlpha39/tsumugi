"""Start a Cxdec_Tools extraction job."""

import math
import shutil
import threading
from pathlib import Path

from fastapi import HTTPException

from app.api.projects import _project_lock
from app.core.config import Settings
from app.core.tools import tool_path
from app.db.models import Job, Project
from app.db.session import INTERRUPTED_STATUSES
from app.engines.kirikiri.adapter import archive_order
from app.projects import ProjectContext, check_inputs
from app.translation.pipeline import _finish_job, _locked_job

POLL_S = 1.0
CXDEC_TIMEOUT_S = 600
COPY_CHUNK = 64 * 1024 * 1024
OUTPUT_CAP = 300
TAIL_LINES = 10
SPACE_FACTOR = 2.2
REMOVE_TRIES = 3


def data_archives(game_path: Path) -> list[Path]:
    return sorted((p for p in game_path.iterdir() if p.is_file() and p.name.lower().startswith('data')
                   and p.name.lower().endswith('.xp3')), key=archive_order)


def tool_command(settings: Settings, work: Path) -> list[str]:
    return [str(tool_path(settings, 'Cxdec_Tools/cxdec-tools.exe')), 'recover', 'xp3hnp',
            str(work / 'in'), str(work / 'out')]


def start_cxdec(ctx: ProjectContext, settings: Settings) -> int:
    with _project_lock(ctx), ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        if project.dump_state is not None:
            raise HTTPException(status_code=409, detail='finish the dump before extracting')
        if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES)).first():
            raise HTTPException(status_code=409, detail='a run is already active')
        if not project.game_exe:
            raise HTTPException(status_code=409, detail='set the game exe first')
        game_path = Path(project.game_path)
        check_inputs(game_path, None, project.game_exe)
        if not (game_path / project.game_exe).is_file():
            raise HTTPException(status_code=409, detail='game exe does not exist')
        archives = data_archives(game_path)
        if not archives:
            raise HTTPException(status_code=409, detail='no data*.xp3 in the game folder')
        tool_path(settings, 'Cxdec_Tools/cxdec-tools.exe')
        required = sum(p.stat().st_size for p in archives) * SPACE_FACTOR
        free = shutil.disk_usage(ctx.dir).free
        if free < required:
            mb = 1024 * 1024
            raise HTTPException(status_code=409, detail=f'need {math.ceil(required / mb)} MB free; {free // mb} MB available')
        job = Job(stage='extract', runner={'name': 'cxdec'}, scope={},
                  options={'extract': True, 'method': 'cxdec'}, log=[])
        db.add(job)
        db.commit()
        job_id = job.id
    threading.Thread(target=run_cxdec, args=(ctx, settings, job_id), daemon=True).start()
    return job_id


def run_cxdec(ctx: ProjectContext, settings: Settings, job_id: int) -> None:
    """Placeholder until the extraction worker is implemented."""
    with ctx.Session() as db:
        job = _locked_job(db, job_id)
        _finish_job(db, job, 'cancelled' if job.status == 'cancelled' else 'done')
