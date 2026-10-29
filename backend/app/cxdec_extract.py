"""Start a Cxdec_Tools extraction job."""

import codecs
import math
import re
import subprocess
import time
from collections import deque
from datetime import UTC, datetime
import shutil
import threading
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import update

from app.api.projects import _project_lock
from app.core.config import Settings
from app.core import proc as procs
from app.core.tools import tool_path
from app.db.models import Job, JobEvent, Project
from app.db.session import INTERRUPTED_STATUSES
from app.engines.kirikiri.adapter import archive_order
from app.projects import ProjectContext, check_inputs
from app.extract_checks import remove_leftover
from app.extracting import _log
from app.translation.pipeline import _fails_job_on_error, _finish_job, _locked_job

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


def _status(ctx: ProjectContext, job_id: int) -> str:
    with ctx.Session() as db:
        return db.get_one(Job, job_id).status


def _cleanup(ctx: ProjectContext, job_id: int) -> bool:
    for attempt in range(REMOVE_TRIES):
        event = remove_leftover(ctx.dir, "cxdec-work")
        if event is None or not event[2].get("left"):
            if event:
                _log(ctx, job_id, *event)
            return True
        if attempt + 1 < REMOVE_TRIES:
            time.sleep(POLL_S)
    _log(ctx, job_id, *event)
    return False


def _copy_inputs(ctx: ProjectContext, job_id: int, game_exe: Path, archives: list[Path], into: Path) -> bool:
    into.mkdir(parents=True)
    for source in [game_exe, *archives]:
        with source.open("rb") as src, (into / source.name).open("wb") as dst:
            while True:
                if _status(ctx, job_id) == "cancelled":
                    return False
                chunk = src.read(COPY_CHUNK)
                if not chunk:
                    break
                dst.write(chunk)
    names = " and ".join([game_exe.name, ", ".join(p.name for p in archives)])
    size = round(sum(p.stat().st_size for p in [game_exe, *archives]) / (1024 * 1024))
    _log(ctx, job_id, "info", f"Copied {names} ({size} MB) into the work folder; other archives are not read")
    return _status(ctx, job_id) != "cancelled"


class _ToolStillRunning(OSError):
    """Cleanup must not remove files held by a process that could not be killed."""


def _run_tool(ctx: ProjectContext, job_id: int, command: list[str]) -> tuple[str | None, list[str], dict | None]:
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", **procs.NEW_GROUP)
    tail = deque(maxlen=TAIL_LINES)
    pending = []
    summary = None
    shown = warnings = omitted = 0
    lock = threading.Lock()

    def read():
        nonlocal shown, warnings, omitted, summary
        # read bounded pieces: neither a long line nor a chatty process can grow memory without limit.
        buffer = ""
        def line(value):
            nonlocal shown, warnings, omitted, summary
            value = re.sub(r"\x1b\[[0-9;]*m", "", value)
            if not value:
                return
            with lock:
                tail.append(value)
                if match := re.search(r"restored_files=(\d+) unrestored_files=(\d+)", value):
                    summary = {"restored": int(match[1]), "unrestored": int(match[2])}
                if shown < OUTPUT_CAP:
                    pending.append(value)
                    shown += 1
                elif "warn" in value.lower() and warnings < OUTPUT_CAP:
                    pending.append(value)
                    warnings += 1
                else:
                    omitted += 1
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        while raw := proc.stdout.buffer.read1(4096):
            piece = decoder.decode(raw)
            for char in piece:
                if char in "\r\n":
                    line(buffer)
                    buffer = ""
                elif len(buffer) < 4096:
                    buffer += char
        buffer += decoder.decode(b"", final=True)
        line(buffer)

    def flush():
        with lock:
            lines = pending[:]
            pending.clear()
        for line in lines:
            _log(ctx, job_id, "output", line)

    outcome = None
    with procs.tracked(proc):
        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        try:
            deadline = time.monotonic() + CXDEC_TIMEOUT_S
            while proc.poll() is None:
                flush()
                if _status(ctx, job_id) == "cancelled":
                    outcome = "cancelled"
                    break
                if time.monotonic() >= deadline:
                    outcome = "failed"
                    break
                time.sleep(POLL_S)
            if outcome:
                procs.kill_tree(proc)
            proc.wait()
            reader.join()
        except BaseException:
            if proc.poll() is None:
                try:
                    procs.kill_tree(proc)
                except OSError as e:
                    raise _ToolStillRunning(str(e)) from e
            proc.wait()
            reader.join()
            raise
    flush()
    if omitted:
        _log(ctx, job_id, "info", f"{omitted} more lines not shown")
    if summary is not None:
        _log(ctx, job_id, "info", f"Cxdec_Tools named {summary['restored']} of {summary['restored'] + summary['unrestored']} entries")
    if outcome == "failed":
        _log(ctx, job_id, "failed", f"Cxdec_Tools timed out after {CXDEC_TIMEOUT_S // 60} minutes")
    if _status(ctx, job_id) == "cancelled":
        outcome = "cancelled"
    if outcome is None and (proc.returncode != 0 or (summary is not None and summary["restored"] == 0)):
        _log(ctx, job_id, "failed", "Cxdec_Tools could not extract the archive. Try Let an agent extract or Dump by playing.", {"detail": list(tail)})
        outcome = "failed"
    return outcome, list(tail), summary


def run_cxdec(ctx: ProjectContext, settings: Settings, job_id: int) -> None:
    """Copy inputs and run the tool; Task 4 will import the tool's output."""
    work = ctx.dir / "cxdec-work"
    with _fails_job_on_error(ctx, job_id):
        cleanup = True
        try:
            with ctx.Session() as db:
                db.execute(update(Job).where(Job.id == job_id, Job.status == "queued").values(status="running", started_at=datetime.now(UTC)))
                db.commit()
                project = db.get_one(Project, ctx.slug)
                game_path, game_exe = Path(project.game_path), project.game_exe
            outcome = "cancelled"
            if _status(ctx, job_id) != "cancelled":
                if not _cleanup(ctx, job_id):
                    outcome = "done_with_errors"
                else:
                    try:
                        archives = data_archives(game_path)
                        if _copy_inputs(ctx, job_id, game_path / game_exe, archives, work / "in"):
                            (work / "out").mkdir()
                            outcome, _, _ = _run_tool(ctx, job_id, tool_command(settings, work))
                            if outcome == "failed":
                                with ctx.Session() as db:
                                    timed_out = db.query(JobEvent.id).filter_by(job_id=job_id, kind="failed").filter(
                                        JobEvent.message.like("Cxdec_Tools timed out after%")
                                    ).first()
                                outcome = "failed" if timed_out else "done_with_errors"
                            outcome = outcome or "done"
                    except _ToolStillRunning:
                        cleanup = False
                        raise
                    except OSError as e:
                        _log(ctx, job_id, "failed", f"Cxdec_Tools could not copy or run: {e}")
                        outcome = "done_with_errors"
        finally:
            if cleanup:
                _cleanup(ctx, job_id)
        with ctx.Session() as db:
            job = _locked_job(db, job_id)
            _finish_job(db, job, "cancelled" if job.status == "cancelled" else outcome)
