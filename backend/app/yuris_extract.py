"""Extract with bundled tools for a Yu-ris game: our own readers unpack the `.ypf` archives and read each script, and
the tree lands in dump/ for the shared import: `<entry>` and `<entry>.json` at the entry's own path
(`ysbin/yst00001.ybn`), the command list `ysc.ybn`, and `archives.json` naming the archives the build reads from.

The tree is staged first and copied into dump/ only after the last script, so a Stop or a failure leaves dump/ and the
extracted folder as they were. Nothing is written to the game folder, and no program is run.
"""

import json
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
from app.core.proc import ToolStillRunning
from app.db.models import Job, Project
from app.db.session import INTERRUPTED_STATUSES
from app.dumping import dump_dir
from app.engines import unpack
from app.engines.base import ImportFailed
from app.engines.bgi.adapter import named
from app.engines.yuris import extract
from app.engines.yuris.adapter import MANIFEST, YurisAdapter, _is_ours
from app.extracting import _import_dump, _log
from app.projects import ProjectContext, check_inputs
from app.queries import active_extract_job_id
from app.translation.pipeline import _fails_job_on_error, _finish_job, _locked_job

WORK = "yuris-work"


def start_yuris_extract(ctx: ProjectContext, settings: Settings) -> int:
    with _project_lock(ctx), ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES)).first() or active_extract_job_id(db) is not None:
            raise HTTPException(status_code=409, detail="a run is already active")
        game_path = Path(project.game_path)
        check_inputs(game_path, None, None)
        if not YurisAdapter(settings).identify(game_path):
            raise HTTPException(status_code=409, detail="no .ypf archive in the game folder")
        job = Job(stage="extract", runner={"name": "cxdec"}, scope={}, options={"extract": True, "method": "cxdec"}, log=[])
        db.add(job)
        db.commit()
        job_id = job.id
    threading.Thread(target=run_yuris_extract, args=(ctx, settings, job_id), daemon=True).start()
    return job_id


def _excluded(ctx: ProjectContext, game_path: Path) -> frozenset[str]:
    """Our installed slot is not the game's own script: read only while it is no longer ours, as the import does."""
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        name, sha = project.installed_patch_name, project.installed_patch_sha256
    return frozenset([name]) if name is not None and _is_ours(game_path / name, sha) else frozenset()


def _write_stage(stage: Path, got: extract.Extracted) -> None:
    """The job's folder layout, entry names being already validated and `/`-separated.

    A script that cannot be read is written too, without a JSON: the import then says why, and refuses when the
    project has lines from it. Left out, its lines would be orphaned, or an older copy in dump/ would pass as it."""
    files = {**got.scripts, **got.raw_unreadable, got.command_list[0]: got.command_list[1]}
    for rel, data in files.items():
        target = stage / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    for rel, entries in got.entries.items():  # `[]` for a script with no text: the import reads that as "parsed"
        (stage / f"{rel}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    (stage / MANIFEST).write_text(json.dumps({"archives": [str(p.resolve()) for p in got.archives]}), encoding="utf-8")


def _copy_tree(stage: Path, dump: Path) -> None:
    """The stage into dump/, subfolders kept. A target that is a link is replaced, never written through, and nothing
    may resolve outside dump/."""
    dump.mkdir(parents=True, exist_ok=True)
    root = dump.resolve()
    for source in sorted(p for p in stage.rglob("*") if p.is_file()):
        rel = source.relative_to(stage)
        target = dump / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.parent.resolve().is_relative_to(root):
            raise OSError(f"{rel.as_posix()} would land outside dump/")
        if cx._is_link(target):
            target.unlink()
        shutil.copyfile(source, target)


def _extract(ctx: ProjectContext, settings: Settings, job_id: int, game_path: Path, work: Path) -> tuple[str, list[str]]:
    """Reads the scripts and moves the tree into dump/. Returns "import" (dump/ is ready) or a final status, and the
    names that could not be read."""
    def log(message: str) -> None:
        _log(ctx, job_id, "info", message)

    try:
        got = extract.extract_scripts(game_path, _excluded(ctx, game_path), log,
                                      unpack.with_tools(settings, work / "tools", job_runner(ctx, job_id), log))
    except ImportFailed as e:
        _log(ctx, job_id, "failed", f"{e.relative_path}: {e.reason}" if e.relative_path else e.reason)
        return "done_with_errors", []
    messages = sum(len(entries) for entries in got.entries.values())
    _log(ctx, job_id, "info", f"Read {messages} messages from {len(got.scripts)} scripts")
    if got.unreadable:
        _log(ctx, job_id, "guard", f"{len(got.unreadable)} could not be read: {named(got.unreadable)}",
             {"unreadable": list(got.unreadable)})
    if got.by_tool:
        _log(ctx, job_id, "guard", unpack.build_refuses(got.by_tool))
    stage = work / "stage"
    _write_stage(stage, got)
    if cx._status(ctx, job_id) == "cancelled":
        return "cancelled", got.unreadable
    _copy_tree(stage, dump_dir(ctx))
    return "import", got.unreadable


def run_yuris_extract(ctx: ProjectContext, settings: Settings, job_id: int) -> None:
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
                    except ToolStillRunning:
                        cleanup = False
                        raise
                    except OSError as e:
                        _log(ctx, job_id, "failed", f"The scripts could not be read or saved: {e}")
                        outcome = "done_with_errors"
        finally:
            if cleanup:
                cx._cleanup(ctx, job_id, WORK)
        if outcome == "import":
            outcome = "cancelled" if cx._status(ctx, job_id) == "cancelled" else _import_dump(ctx, settings, job_id, unreadable=unreadable)
        with ctx.Session() as db:
            job = _locked_job(db, job_id)
            _finish_job(db, job, "cancelled" if job.status == "cancelled" else outcome)
