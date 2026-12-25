"""Imports a Hibiki, CatSystem2, NScripter2 or TyranoScript game as a streamed extract job: the adapter reads the
scripts straight from the game's own files and archives, and every step it logs is written to the job's live log as it
happens.

There is no external tool and no staging folder of raw scripts: the adapter stages `source.new/`, `run_import` applies it
and only then does `source/` replace. Stop is the job's `cancelled` status, which the adapter polls between scripts.
"""

import threading
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import update

from app.api.projects import _project_lock, run_import
from app.core.config import Settings
from app.db.models import Job, Project
from app.db.session import INTERRUPTED_STATUSES
from app.engines.base import ImportFailed
from app.engines.import_log import ImportCancelled
from app.extracting import import_result
from app.projects import ProjectContext, check_inputs
from app.queries import active_extract_job_id
from app.translation.events import record
from app.translation.pipeline import _fails_job_on_error, _finish_job, _locked_job


def start_stream_import(ctx: ProjectContext, settings: Settings) -> int:
    with _project_lock(ctx), ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES)).first() or active_extract_job_id(db) is not None:
            raise HTTPException(status_code=409, detail="a run is already active")
        check_inputs(Path(project.game_path), None, None)
        job = Job(stage="extract", runner={"name": "cxdec"}, scope={}, options={"extract": True, "method": "cxdec"}, log=[])
        db.add(job)
        db.commit()
        job_id = job.id
    threading.Thread(target=run_stream_import, args=(ctx, settings, job_id), daemon=True).start()
    return job_id


def run_stream_import(ctx: ProjectContext, settings: Settings, job_id: int) -> None:
    with _fails_job_on_error(ctx, job_id):
        failed = False

        def _emit(ev: dict) -> None:
            nonlocal failed
            with ctx.Session() as db:
                record(db, job_id, "extract", ev["kind"], ev["message"], data=ev.get("data"),
                       decision=bool(ev.get("decision")))
                db.commit()
            failed = failed or ev["kind"] == "failed"

        def _is_cancelled() -> bool:
            with ctx.Session() as db:
                return db.get(Job, job_id).status == "cancelled"

        with ctx.Session() as db:
            db.execute(update(Job).where(Job.id == job_id, Job.status == "queued")
                       .values(status="running", started_at=datetime.now(UTC)))
            db.commit()
        try:
            summary = run_import(ctx, settings, None, except_job_id=job_id, on_event=_emit, cancelled=_is_cancelled)
        except ImportCancelled:
            outcome = "cancelled"
        except ImportFailed as e:
            if not failed:  # the adapter usually logged the reason already; only an early refusal needs one here
                where = f"{e.relative_path}:{e.line_no}" if e.line_no else e.relative_path
                _emit({"kind": "failed", "message": f"{where}: {e.reason}" if where else e.reason})
            outcome = "failed"
        else:
            if _is_cancelled():  # Stop landed after the import committed: the lines stay, the job is cancelled
                outcome = "cancelled"
            else:
                _emit({"kind": "info", "decision": True,
                       "data": {k: v for k, v in summary.items() if k != "events"},
                       "message": "Imported: {new} new, {kept} kept, {moved} moved, {orphaned} orphaned lines".format(**summary)})
                outcome = "done"
        with ctx.Session() as db:
            job = _locked_job(db, job_id)
            if outcome == "done":
                job.summary = {**(job.summary or {}), "import": import_result(summary)}
            _finish_job(db, job, "cancelled" if job.status == "cancelled" else outcome)
