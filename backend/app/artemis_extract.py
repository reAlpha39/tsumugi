"""Extract with bundled tools for an Artemis game: GARbro lists and unpacks each `.pfs` archive, VNTextPatch reads each
`.ast` and the Lua reader parses each `scenario/*.lua` in-process, and the tree lands in dump/ for the shared import:
`<rel>` and `<rel>.json` at the entry's own path (`script/scene_a.ast`, `scenario/01/a.lua`).

Same shape as the Yu-ris job (`yuris_extract`): stop-aware tool calls, the tree staged first and copied into dump/ only
after the last call, so a Stop or a failure leaves dump/ and the extracted folder as they were. Nothing is written to
the game folder, which is why the route needs no host action. There is no job deadline: a call that hangs ends at its
own 600 s.
"""

import json
import threading
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import update

from app import cxdec_extract as cx
from app.api.projects import _project_lock
from app.bgi_extract import Stopped, job_runner
from app.core.config import Settings
from app.core.tools import tool_path
from app.db.models import Job, Project
from app.db.session import INTERRUPTED_STATUSES
from app.dumping import dump_dir
from app.engines.artemis.adapter import ArtemisAdapter
from app.engines.artemis.extract import Extracted, extract_scripts
from app.engines.base import ImportFailed
from app.engines.bgi.adapter import named
from app.engines.kirikiri.scn import VNTEXTPATCH
from app.extracting import _import_dump, _log
from app.garbro import GARBRO
from app.projects import ProjectContext, check_inputs
from app.queries import active_extract_job_id
from app.translation.pipeline import _fails_job_on_error, _finish_job, _locked_job
from app.yuris_extract import _copy_tree

WORK = "artemis-work"


def start_artemis_extract(ctx: ProjectContext, settings: Settings) -> int:
    with _project_lock(ctx), ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES)).first() or active_extract_job_id(db) is not None:
            raise HTTPException(status_code=409, detail="a run is already active")
        game_path = Path(project.game_path)
        check_inputs(game_path, None, None)
        if not ArtemisAdapter(settings).identify(game_path):
            raise HTTPException(status_code=409, detail="no .pfs archive in the game folder")
        for tool in (GARBRO, VNTEXTPATCH):  # a missing tool must not surface mid-run
            tool_path(settings, tool)
        job = Job(stage="extract", runner={"name": "cxdec"}, scope={}, options={"extract": True, "method": "cxdec"}, log=[])
        db.add(job)
        db.commit()
        job_id = job.id
    threading.Thread(target=run_artemis_extract, args=(ctx, settings, job_id), daemon=True).start()
    return job_id


def _write_stage(stage: Path, got: Extracted) -> None:
    """The job's folder layout, entry names being already validated and `/`-separated; a `.lua` is written exactly as
    an `.ast` is, its sidecar holding the entries the Lua reader parsed."""
    for rel, data in got.scripts.items():
        target = stage / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    for rel, entries in got.entries.items():  # `[]` for a script with no text: the import reads that as "parsed"
        (stage / f"{rel}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")


def _extract(ctx: ProjectContext, settings: Settings, job_id: int, game_path: Path, work: Path) -> tuple[str, list[str]]:
    """Runs the tools and moves the tree into dump/. Returns "import" (dump/ is ready) or a final status, and the names
    that could not be read."""
    try:
        got = extract_scripts(
            settings, game_path, work / "tmp", lambda message: _log(ctx, job_id, "info", message), job_runner(ctx, job_id)
        )
    except ImportFailed as e:
        _log(ctx, job_id, "failed", f"{e.relative_path}: {e.reason}" if e.relative_path else e.reason)
        return "done_with_errors", []
    messages = sum(len(entries) for entries in got.entries.values())
    _log(ctx, job_id, "info", f"Read {messages} messages from {len(got.scripts)} scripts")
    if got.unreadable:  # not written: a raw `.ast` with no JSON beside it would be a script nobody can import
        _log(ctx, job_id, "guard", f"{len(got.unreadable)} could not be read: {named(got.unreadable)}",
             {"unreadable": list(got.unreadable)})
    stage = work / "stage"
    _write_stage(stage, got)
    if cx._status(ctx, job_id) == "cancelled":
        return "cancelled", got.unreadable
    _copy_tree(stage, dump_dir(ctx))
    return "import", got.unreadable


def run_artemis_extract(ctx: ProjectContext, settings: Settings, job_id: int) -> None:
    with _fails_job_on_error(ctx, job_id):
        cleanup, outcome, unreadable = True, "cancelled", []
        try:
            with ctx.Session() as db:
                db.execute(update(Job).where(Job.id == job_id, Job.status == "queued").values(status="running", started_at=datetime.now(UTC)))
                db.commit()
                game_path = Path(db.get_one(Project, ctx.slug).game_path)
            if cx._status(ctx, job_id) != "cancelled":
                if leftover := cx._cleanup(ctx, job_id, WORK):
                    _log(ctx, job_id, "failed", leftover[1])  # a stale stage/ would be copied into dump/
                    outcome = "failed"
                else:
                    try:
                        outcome, unreadable = _extract(ctx, settings, job_id, game_path, ctx.dir / WORK)
                    except Stopped:
                        outcome = "cancelled"
                    except cx._ToolStillRunning:
                        cleanup = False
                        raise
                    except OSError as e:
                        _log(ctx, job_id, "failed", f"The bundled tools could not run: {e}")
                        outcome = "done_with_errors"
        finally:
            if cleanup:
                cx._cleanup(ctx, job_id, WORK)
        if outcome == "import":
            outcome = "cancelled" if cx._status(ctx, job_id) == "cancelled" else _import_dump(ctx, settings, job_id, unreadable=unreadable)
        with ctx.Session() as db:
            job = _locked_job(db, job_id)
            _finish_job(db, job, "cancelled" if job.status == "cancelled" else outcome)
