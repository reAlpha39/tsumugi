"""Extract with bundled tools for a BGI game: GARbro unpacks the story scripts, `engines.bgi.script` reads each one,
the pairs `<entry>.bgi` + `<entry>.bgi.json` land in dump/ and the shared import follows.

GARbro runs as stop-aware calls (`cxdec_extract._run_tool`), so Stop kills it. Pairs are written to a staging folder
first and move into dump/ only after every script is read, so a Stop or a failure leaves dump/ and the extracted folder
as they were. Nothing is written to the game folder. There is no job deadline: a call that hangs ends at its own 600 s.
"""

import json
import math
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import update

from app import cxdec_extract as cx
from app.api.projects import _project_lock
from app.core.config import Settings
from app.core.tools import TOOL_TIMEOUT_S, tool_path
from app.db.models import Job, Project
from app.db.session import INTERRUPTED_STATUSES
from app.dumping import dump_dir
from app.engines.base import ImportFailed
from app.engines.bgi import extract
from app.engines.bgi.adapter import _nothing_read, bgi_archives, named
from app.engines.bgi.root_flow import FLOW_DIR
from app.engines.kirikiri.adapter import _check_unique_basenames
from app.extracting import _import_dump, _log
from app.garbro import GARBRO
from app.projects import ProjectContext, check_inputs
from app.queries import active_extract_job_id
from app.translation.pipeline import _fails_job_on_error, _finish_job, _locked_job

WORK = "bgi-work"


class Stopped(Exception):
    """The job was stopped; no further tool may start."""


def job_runner(ctx: ProjectContext, job_id: int) -> extract.Run:
    """The `run(command, cwd)` callback for `extract_scripts`: one stop-aware tool call, output not logged.
    `scrub_tail` is passed through to `_run_tool` (a tool that prints a key on the timeout path); the default is none."""

    def run(command: list[str], cwd: Path, scrub_tail: Callable[[list[str]], list[str]] = list) -> tuple[int, list[str]]:
        if cx._status(ctx, job_id) == "cancelled":
            raise Stopped
        done = cx._run_tool(
            ctx, job_id, command, label=Path(command[0]).stem, cwd=cwd, deadline=math.inf,
            timeout_s=TOOL_TIMEOUT_S, quiet=True, listing=True, fails=lambda *a: False, decode=extract._decode,
            scrub_tail=scrub_tail,
        )
        if done.outcome == "cancelled":
            raise Stopped
        if done.outcome == "timed_out":
            return -1, []  # a failed call, as `subprocess_run` reports it; the timeout is already logged
        return done.returncode, done.lines

    return run


def start_bgi_extract(ctx: ProjectContext, settings: Settings) -> int:
    with _project_lock(ctx), ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES)).first() or active_extract_job_id(db) is not None:
            raise HTTPException(status_code=409, detail="a run is already active")
        game_path = Path(project.game_path)
        check_inputs(game_path, None, None)
        if not bgi_archives(game_path):
            raise HTTPException(status_code=409, detail="no BGI archive in the game folder")
        tool_path(settings, GARBRO)  # a missing tool must not surface mid-run
        job = Job(stage="extract", runner={"name": "cxdec"}, scope={}, options={"extract": True, "method": "cxdec"}, log=[])
        db.add(job)
        db.commit()
        job_id = job.id
    threading.Thread(target=run_bgi_extract, args=(ctx, settings, job_id), daemon=True).start()
    return job_id


def _write_pairs(stage: Path, pairs: dict[str, list[dict]], scripts: dict[str, extract.Script]) -> dict[str, Path]:
    stage.mkdir(parents=True)
    files = {}
    for name, entries in pairs.items():
        script, sidecar = stage / f"{name}.bgi", stage / f"{name}.bgi.json"
        script.write_bytes(scripts[name].data)
        sidecar.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
        files[script.name], files[sidecar.name] = script, sidecar
    return files


def _write_flow(stage: Path, flow: dict[str, bytes]) -> dict[str, Path]:
    """The scripts without text, which say what is played after what: Suggest routes reads them, the import does not."""
    stage.mkdir()
    for name, data in flow.items():
        (stage / name).write_bytes(data)
    return {name: stage / name for name in flow}


def _extract(ctx: ProjectContext, settings: Settings, job_id: int, game_path: Path, work: Path) -> tuple[str, list[str]]:
    """Runs the tools and moves the pairs into dump/. Returns "import" (dump/ is ready) or a final status, and the
    names that could not be read."""
    scripts, unreadable = extract.extract_scripts(
        settings, game_path, work / "tmp", lambda message: _log(ctx, job_id, "info", message), job_runner(ctx, job_id)
    )
    messages = sum(len(s.entries) for s in scripts.values())
    _log(ctx, job_id, "info", f"Read {messages} messages from {len(scripts)} scripts")
    if unreadable:
        _log(ctx, job_id, "guard", f"{len(unreadable)} could not be read: {named(unreadable)}", {"unreadable": list(unreadable)})
    pairs, flow = {}, {}
    for name, script in scripts.items():
        if "/" in name or "\\" in name:  # the pair would land in a folder of dump/, which the import does not read
            _log(ctx, job_id, "guard", f"{name} has a folder in its name and was not written")
            unreadable = [*unreadable, name]
        elif script.entries:  # a script with no strings has nothing to translate or patch
            pairs[name] = script.entries
        else:
            flow[f"{name}.bgi"] = script.data
    if not pairs:
        _log(ctx, job_id, "failed", _nothing_read(unreadable))
        return "done_with_errors", unreadable
    try:
        _check_unique_basenames(f"{name}.bgi" for name in pairs)  # two names differing only in case land on one file
    except ImportFailed as e:
        _log(ctx, job_id, "failed", e.reason)
        return "failed", unreadable
    files = _write_pairs(work / "stage", pairs, scripts)
    if cx._status(ctx, job_id) == "cancelled":
        return "cancelled", unreadable
    cx._copy_flat(files, dump_dir(ctx))
    if flow:
        cx._copy_flat(_write_flow(work / FLOW_DIR, flow), dump_dir(ctx) / FLOW_DIR)
    return "import", unreadable


def run_bgi_extract(ctx: ProjectContext, settings: Settings, job_id: int) -> None:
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
