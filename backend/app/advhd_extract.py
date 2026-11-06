"""Extract with bundled tools for an AdvHD game: our own reader unpacks each script archive, VNTextPatch reads each
script, and the pairs land in dump/ for the shared import at `<archive stem>/<name>.ws2` + `.json`, with
`archives.json` naming the archives the build will repack and the folder each one's scripts sit in.

Same shape as the BGI and Yu-ris jobs: stop-aware tool calls, the tree staged first and copied into dump/ only after
the last call, so a Stop or a failure leaves dump/ and the extracted folder as they were. Nothing is written to the
game folder. There is no job deadline: a call that hangs ends at its own 600 s.
"""

import hashlib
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
from app.engines import archive_swap
from app.engines.advhd import extract
from app.engines.advhd.adapter import script_archives
from app.engines.base import ImportFailed
from app.engines.bgi.adapter import named
from app.engines.kirikiri.scn import VNTEXTPATCH
from app.extracting import _import_dump, _log
from app.projects import ProjectContext, check_inputs
from app.queries import active_extract_job_id
from app.siglus_extract import _publish
from app.translation.pipeline import _fails_job_on_error, _finish_job, _locked_job

WORK = "advhd-work"
MANIFEST = "archives.json"


def start_advhd_extract(ctx: ProjectContext, settings: Settings) -> int:
    with _project_lock(ctx), ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES)).first() or active_extract_job_id(db) is not None:
            raise HTTPException(status_code=409, detail="a run is already active")
        game_path = Path(project.game_path)
        check_inputs(game_path, None, None)
        if not script_archives(game_path):  # reads each archive's index only, so it is cheap inside the request
            raise HTTPException(status_code=409, detail="no .ws2 script in any .arc archive")
        tool_path(settings, VNTEXTPATCH)  # a missing tool must not surface mid-run
        job = Job(stage="extract", runner={"name": "cxdec"}, scope={}, options={"extract": True, "method": "cxdec"}, log=[])
        db.add(job)
        db.commit()
        job_id = job.id
    threading.Thread(target=run_advhd_extract, args=(ctx, settings, job_id), daemon=True).start()
    return job_id


def _check_stage_keys(got: extract.Extracted) -> None:
    """A key is written as a file and needs every parent as a folder, so one key may not be another's folder; an
    archive's copy (`<stem>.arc`) may not be another archive's folder; and `archives.json` is the manifest, so no
    archive folder may take its name. All three would lose a file silently."""
    keys = set(got.scripts)
    folders = {key.split("/")[0].lower() for key in keys}  # case-insensitively: Windows reads Rio.arc and rio.ARC as one
    for copy in got.originals:
        if f"{copy}.arc".lower() in folders:
            raise ImportFailed(f"{copy}.arc", 0,
                               f"the copy of {copy}.arc is also the folder {copy}.arc/ holds its scripts in")
    for key in sorted(keys):
        parts = key.split("/")
        for i in range(1, len(parts)):  # every folder this key needs
            prefix = "/".join(parts[:i])
            if prefix in keys:
                raise ImportFailed(key, 0, f"{prefix!r} is a script and a folder of {key!r}")
        if parts[0].lower() == MANIFEST:
            raise ImportFailed(key, 0, f"the archive folder {parts[0]!r} is the manifest's own name")


def _write_stage(stage: Path, got: extract.Extracted, game_path: Path) -> None:
    """The job's folder layout: each script at `<archive stem>/<entry name>` with its JSON beside it (`[]` for a script
    with no text, which the import reads as parsed), a byte copy of each archive that was read, and the archive
    record naming that copy's game-folder path and hash for the build to check against."""
    stage.mkdir(parents=True, exist_ok=True)
    for key, data in got.scripts.items():
        target = stage / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        (stage / f"{key}.json").write_text(json.dumps(got.entries.get(key, []), ensure_ascii=False), encoding="utf-8")
    record = []
    for archive in got.archives:
        raw = got.originals.get(archive.stem)
        if raw is None:  # every script of it was unreadable: nothing to repack
            continue
        (stage / f"{archive.stem}.arc").write_bytes(raw)
        record.append({"path": str(archive.resolve()), "folder": archive.stem,
                       "rel": archive.relative_to(game_path).as_posix(), "sha256": hashlib.sha256(raw).hexdigest()})
    (stage / MANIFEST).write_text(json.dumps({"archives": record}), encoding="utf-8")


def _store_reader(ctx: ProjectContext, reader: str) -> None:
    """Merges the game's reader into `parser_config` (a new dict: every other key stays)."""
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        project.parser_config = {**project.parser_config, "advhd_reader": reader}
        db.commit()


def _extract(ctx: ProjectContext, settings: Settings, job_id: int, game_path: Path, work: Path,
             installed_files: dict) -> tuple[str, list[str]]:
    """Runs the tool and moves the tree into dump/. Returns "import" (dump/ is ready) or a final status, and the names
    that could not be read. Each archive is read from the game's own copy: while our patch is installed the archive
    itself holds our English, and extracting that would orphan every Japanese line."""

    def read_from(archive: Path) -> Path:
        rel = archive.relative_to(game_path).as_posix()
        return archive_swap.original_for_read(archive, installed_files.get(rel), rel)

    try:
        got = extract.extract_scripts(
            settings, game_path, work / "tmp",
            lambda message: _log(ctx, job_id, "info", message), job_runner(ctx, job_id), read_from,
        )
    except ImportFailed as e:
        _log(ctx, job_id, "failed", f"{e.relative_path}: {e.reason}" if e.relative_path else e.reason)
        return "done_with_errors", []
    messages = sum(len(entries) for entries in got.entries.values())
    _log(ctx, job_id, "info", f"Read {messages} messages from {len(got.scripts)} scripts")
    if got.unreadable:  # not written: a raw `.ws2` with no JSON beside it would be a script nobody can import
        _log(ctx, job_id, "guard", f"{len(got.unreadable)} could not be read: {named(got.unreadable)}",
             {"unreadable": list(got.unreadable)})
    try:
        _check_stage_keys(got)
    except ImportFailed as e:  # logged and not written: the stage tree would lose a file
        _log(ctx, job_id, "failed", e.reason)
        return "done_with_errors", got.unreadable
    stage = work / "stage"
    _write_stage(stage, got, game_path)
    if cx._status(ctx, job_id) == "cancelled":
        return "cancelled", got.unreadable
    # `_publish` swaps the whole tree in, so a re-extraction leaves no stale archive folder or pair behind.
    if not _publish(stage, dump_dir(ctx), ctx, job_id):
        return "cancelled", got.unreadable
    _store_reader(ctx, got.reader)  # only now: a failed or stopped run leaves the project's reader as it was
    return "import", got.unreadable


def run_advhd_extract(ctx: ProjectContext, settings: Settings, job_id: int) -> None:
    with _fails_job_on_error(ctx, job_id):
        cleanup, outcome, unreadable = True, "cancelled", []
        try:
            with ctx.Session() as db:
                db.execute(update(Job).where(Job.id == job_id, Job.status == "queued").values(status="running", started_at=datetime.now(UTC)))
                db.commit()
                project = db.get_one(Project, ctx.slug)
                game_path, installed_files = Path(project.game_path), dict(project.installed_files or {})
            if cx._status(ctx, job_id) != "cancelled":
                if leftover := cx._cleanup(ctx, job_id, WORK):
                    _log(ctx, job_id, "failed", leftover[1])  # a stale stage/ would be copied into dump/
                    outcome = "failed"
                else:
                    try:
                        outcome, unreadable = _extract(ctx, settings, job_id, game_path, ctx.dir / WORK, installed_files)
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
