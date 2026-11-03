"""Extract with bundled tools for a Siglus game: `siglus-ssu` verifies the game's `Scene.pck`, unpacks it and writes a
text map beside each scene, and the tree lands in dump/ for the shared import: `<stem>.ss` + `<stem>.dat.csv` per scene,
the `.inc` global tables, `暗号.dat`, the game's own `Scene.pck` as `Scene.original.pck` (part 2's key source and
comparison baseline), and `Gameexe.ini`, which the import leaves behind.

Same shape as the BGI and Yu-ris jobs: stop-aware tool calls, the tree staged first and copied into dump/ only after the
last Stop check, and a Stop that lands inside that copy removes what the job just wrote, so a Stop or a failure leaves
dump/ and the extracted folder as they were. Nothing is written to the game folder. There is no job deadline: a call
that hangs ends at its own 600 s.
"""

import os
import shutil
import threading
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import update

from app import cxdec_extract as cx
from app.api.projects import _project_lock
from app.bgi_extract import Stopped, job_runner
from app.core.config import Settings
from app.db.models import Job, Project
from app.db.session import INTERRUPTED_STATUSES
from app.dumping import dump_dir
from app.engines.base import ImportFailed
from app.engines.siglus import extract, tool
from app.engines.siglus.adapter import ORIGINAL_PCK, SiglusAdapter, siglus_files
from app.extracting import _import_dump, _log
from app.projects import ProjectContext, check_inputs
from app.queries import active_extract_job_id
from app.translation.pipeline import _fails_job_on_error, _finish_job, _locked_job
from app.yuris_extract import _copy_tree

WORK = "siglus-work"


def start_siglus_extract(ctx: ProjectContext, settings: Settings) -> int:
    with _project_lock(ctx), ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES)).first() or active_extract_job_id(db) is not None:
            raise HTTPException(status_code=409, detail="a run is already active")
        game_path = Path(project.game_path)
        check_inputs(game_path, None, None)
        if not SiglusAdapter(settings).identify(game_path):
            raise HTTPException(status_code=409, detail="no SiglusEngine.exe and Scene.pck in the game folder")
        tool.ensure_installed()  # a missing tool must not surface mid-run
        job = Job(stage="extract", runner={"name": "cxdec"}, scope={}, options={"extract": True, "method": "cxdec"}, log=[])
        db.add(job)
        db.commit()
        job_id = job.id
    threading.Thread(target=run_siglus_extract, args=(ctx, settings, job_id), daemon=True).start()
    return job_id


def _scene_pck(game_path: Path) -> Path:
    """The archive the game reads. Detection already said there is one."""
    found = siglus_files(game_path)
    if found is None:  # the folder changed since detection
        raise ImportFailed("", 0, "no SiglusEngine.exe and Scene.pck in the game folder")
    return found[1]


def _copy_original(pck: Path, dump: Path) -> None:
    """The game's own `Scene.pck`, byte for byte. Written beside then moved in, so a failure leaves no half copy, and a
    link at the target is replaced rather than written through."""
    target = dump / ORIGINAL_PCK
    partial = target.with_name(f"{ORIGINAL_PCK}.part")
    for path in (partial, target):  # neither may be written through
        if cx._is_link(path):
            path.unlink()
    try:
        shutil.copyfile(pck, partial)
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)  # a failed copy leaves no half file beside the real name


def _store_profile(ctx: ProjectContext, profile: int) -> None:
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        project.parser_config = {**project.parser_config, "siglus_const_profile": profile}
        db.commit()


def _publish(stage: Path, dump: Path) -> list[Path]:
    """The staged tree into dump/, returning the files written so a Stop can undo them. dump/ itself may not be a link:
    a junction there would send the tree into the game folder."""
    if cx._is_link(dump):
        raise OSError(f"{dump} is a link; remove it so the scenes can be written there")
    dump.mkdir(parents=True, exist_ok=True)
    written = [dump / p.relative_to(stage) for p in stage.rglob("*") if p.is_file()]  # what `_copy_tree` writes
    _copy_tree(stage, dump)
    return written


def _unpublish(dump: Path, written: list[Path], made: bool) -> None:
    """Undo what this job wrote into dump/ when a Stop lands mid-publish. A folder it did not create keeps the rest."""
    for target in written:
        target.unlink(missing_ok=True)
    if made:
        shutil.rmtree(dump, ignore_errors=True)


def _extract(ctx: ProjectContext, job_id: int, game_path: Path, work: Path) -> str:
    """Runs the tools and moves the tree into dump/. Returns "import" (dump/ is ready) or a final status."""
    pck = _scene_pck(game_path)
    got = extract.extract_scenes(
        pck, work / "tmp", lambda message: _log(ctx, job_id, "info", message), job_runner(ctx, job_id)
    )
    if cx._status(ctx, job_id) == "cancelled":
        return "cancelled"
    dump, made = dump_dir(ctx), not dump_dir(ctx).exists()
    written = _publish(got.folder, dump)
    if cx._status(ctx, job_id) == "cancelled":
        _unpublish(dump, written, made)
        return "cancelled"
    _copy_original(pck, dump)
    if cx._status(ctx, job_id) == "cancelled":
        _unpublish(dump, [*written, dump / ORIGINAL_PCK], made)
        return "cancelled"
    _store_profile(ctx, got.profile)
    return "import"


def run_siglus_extract(ctx: ProjectContext, settings: Settings, job_id: int) -> None:
    with _fails_job_on_error(ctx, job_id):
        cleanup, outcome = True, "cancelled"
        try:
            with ctx.Session() as db:
                db.execute(update(Job).where(Job.id == job_id, Job.status == "queued").values(status="running", started_at=datetime.now(UTC)))
                db.commit()
                game_path = Path(db.get_one(Project, ctx.slug).game_path)
            if cx._status(ctx, job_id) != "cancelled":
                if leftover := cx._cleanup(ctx, job_id, WORK):
                    _log(ctx, job_id, "failed", leftover[1])  # a stale report.json would be read as this run's
                    outcome = "failed"
                else:
                    try:
                        outcome = _extract(ctx, job_id, game_path, ctx.dir / WORK)
                    except Stopped:
                        outcome = "cancelled"
                    except cx._ToolStillRunning:
                        cleanup = False
                        raise
                    except ImportFailed as e:
                        _log(ctx, job_id, "failed", e.reason)
                        outcome = "done_with_errors"
                    except OSError as e:
                        _log(ctx, job_id, "failed", f"The bundled tools could not run: {e}")
                        outcome = "done_with_errors"
        finally:
            if cleanup:
                cx._cleanup(ctx, job_id, WORK)
        if outcome == "import":
            outcome = "cancelled" if cx._status(ctx, job_id) == "cancelled" else _import_dump(ctx, settings, job_id)
        with ctx.Session() as db:
            job = _locked_job(db, job_id)
            _finish_job(db, job, "cancelled" if job.status == "cancelled" else outcome)
