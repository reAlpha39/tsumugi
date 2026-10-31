"""Start a Cxdec_Tools extraction job."""

import codecs
import math
import re
import queue
import subprocess
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
import shutil
import threading
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import update

from app.api.projects import _project_lock
from app import cxdec_process
from app.core.config import Settings
from app.core import proc as procs
from app.core.tools import tool_path
from app.db.models import Job, Project
from app.db.session import INTERRUPTED_STATUSES
from app.engines.kirikiri.adapter import archive_order
from app.projects import ProjectContext, check_inputs
from app.queries import active_extract_job_id
from app.extract_checks import _files, _is_link, remove_leftover, scan_unnamed, SCAN_LIMIT
from app.dumping import count_scripts, dump_dir
from app.extracting import KILL_WAIT_S, _import_dump, _log
from app.garbro import UNKNOWN_FORMAT
from app.translation.pipeline import _fails_job_on_error, _finish_job, _locked_job

POLL_S = 1.0
CXDEC_TIMEOUT_S = 600
JOB_TIMEOUT_S = 1800
OUTPUT_LINES_KEPT = 20_000
COPY_CHUNK = 64 * 1024 * 1024
OUTPUT_CAP = 300
TAIL_LINES = 10
SPACE_FACTOR = 2.2
REMOVE_TRIES = 3
# How a tool outcome ends the job: a timeout is a hard failure, any other tool failure keeps the run's work.
TOOL_OUTCOMES = {"timed_out": "failed", "deadline": "failed", "failed": "done_with_errors"}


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
        if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES)).first() or active_extract_job_id(db) is not None:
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


def _cleanup(ctx: ProjectContext, job_id: int) -> tuple[str, str, dict] | None:
    """Removes the old work folder; an event whose data has `left` means it is still there."""
    for attempt in range(REMOVE_TRIES):
        event = remove_leftover(ctx.dir, "cxdec-work")
        if event is None or not event[2].get("left"):
            if event:
                _log(ctx, job_id, *event)
            return None
        if attempt + 1 < REMOVE_TRIES:
            time.sleep(POLL_S)
    _log(ctx, job_id, *event)
    return event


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
    copies = [game_exe.name, *(p.name for p in archives)]
    names = " and ".join([", ".join(copies[:-1]), copies[-1]]) if len(copies) > 1 else copies[0]
    size = round(sum(p.stat().st_size for p in [game_exe, *archives]) / (1024 * 1024))
    _log(ctx, job_id, "info", f"Copied {names} ({size} MB) into the work folder; other archives are not read")
    return _status(ctx, job_id) != "cancelled"


class _ToolStillRunning(OSError):
    """Cleanup must not remove files held by a process that could not be killed."""


@dataclass(frozen=True)
class ToolRun:
    """outcome: None (finished), "cancelled", "timed_out", "deadline" or "failed"; lines: all output, capped."""
    outcome: str | None
    tail: list[str]
    summary: dict | None
    lines: list[str]


def nonzero_exit(returncode: int, tail: list[str], summary: dict | None) -> bool:
    return returncode != 0


def cxdec_fails(returncode: int, tail: list[str], summary: dict | None) -> bool:
    return returncode != 0 or (summary is not None and summary["restored"] == 0)


def garbro_fails(returncode: int, tail: list[str], summary: dict | None) -> bool:
    # GARbro exits 0 for an archive it cannot open and only says so on stderr.
    return any(UNKNOWN_FORMAT in line for line in tail)


def cxdec_failure_message(tail: list[str]) -> str:
    if any("salt pointer pattern not found" in line for line in tail):
        return "Cxdec_Tools does not know this game's encryption (not Hxv4)"
    return "Cxdec_Tools could not extract the archive."


def _run_tool(ctx: ProjectContext, job_id: int, command: list[str], *, label: str, cwd: Path | None = None,
              deadline: float, fails: Callable[[int, list[str], dict | None], bool] = nonzero_exit) -> ToolRun:
    """Runs one tool; stops at min(now + CXDEC_TIMEOUT_S, deadline), a monotonic time."""
    with cxdec_process.launched(command, cwd=cwd) as (proc, job):
        return _follow_tool(ctx, job_id, proc, job, label, deadline, fails)


def _follow_tool(ctx, job_id, proc, job, label, job_deadline, fails):
    tail = deque(maxlen=TAIL_LINES)
    lines = []
    pending = queue.Queue(maxsize=256)
    abort_reader = threading.Event()
    summary = None
    shown = omitted = 0

    def read():
        nonlocal shown, omitted, summary
        # read bounded pieces: neither a long line nor a chatty process can grow memory without limit.
        buffer = ""
        def line(value):
            nonlocal shown, omitted, summary
            value = re.sub(r"\x1b\[[0-9;]*m", "", value)
            if not value:
                return
            tail.append(value)
            if len(lines) < OUTPUT_LINES_KEPT:
                lines.append(value)
            if match := re.search(r"restored_files=(\d+) unrestored_files=(\d+)", value):
                summary = {"restored": int(match[1]), "unrestored": int(match[2])}
            if shown < OUTPUT_CAP:
                shown += 1
            elif not any(word in value.lower() for word in ("error", "warn", "fail", "summary")):
                omitted += 1
                return
            while not abort_reader.is_set():
                try:
                    pending.put(value, timeout=0.1)
                    break
                except queue.Full:
                    pass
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
        # A bounded batch keeps status and deadline checks responsive under continuous output.
        for _ in range(pending.maxsize):
            try:
                value = pending.get_nowait()
            except queue.Empty:
                break
            _log(ctx, job_id, "output", value)

    def kill_and_wait():
        try:
            # Also kill the group when its leader exited but a child holds stdout open.
            cxdec_process.kill(proc, job)
            proc.wait(timeout=KILL_WAIT_S)
        except (OSError, subprocess.TimeoutExpired) as e:
            abort_reader.set()
            raise _ToolStillRunning(str(e)) from e
        end = time.monotonic() + KILL_WAIT_S
        while reader.is_alive() and time.monotonic() < end:
            flush()
            reader.join(timeout=min(POLL_S, max(0, end - time.monotonic())))
        if reader.is_alive():
            abort_reader.set()
            raise _ToolStillRunning(f"{label} output is still open after stopping its process tree")

    outcome = None
    with procs.tracked(proc):
        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        try:
            call_deadline = time.monotonic() + CXDEC_TIMEOUT_S
            stop_at = min(call_deadline, job_deadline)
            while proc.poll() is None or reader.is_alive():
                flush()
                if _status(ctx, job_id) == "cancelled":
                    outcome = "cancelled"
                    break
                if time.monotonic() >= stop_at:
                    outcome = "timed_out" if call_deadline <= job_deadline else "deadline"
                    break
                time.sleep(min(POLL_S, max(0, stop_at - time.monotonic())))
            if outcome:
                kill_and_wait()
            else:
                proc.wait(timeout=KILL_WAIT_S)
                reader.join(timeout=KILL_WAIT_S)
        except _ToolStillRunning:
            raise
        except BaseException:
            kill_and_wait()
            raise
    flush()
    if omitted:
        _log(ctx, job_id, "info", f"{omitted} more lines not shown")
    if summary is not None:
        _log(ctx, job_id, "info", f"{label} named {summary['restored']} of {summary['restored'] + summary['unrestored']} entries")
    if outcome == "timed_out":
        _log(ctx, job_id, "failed", f"{label} timed out after {CXDEC_TIMEOUT_S // 60} minutes", {"detail": "\n".join(tail)})
    if _status(ctx, job_id) == "cancelled":
        outcome = "cancelled"
    if outcome is None and fails(proc.returncode, list(tail), summary):
        outcome = "failed"
    return ToolRun(outcome, list(tail), summary, lines)


def _take_scripts(out: Path, archives: list[Path], dump: Path) -> tuple[int, str, int]:
    folders = {}
    if out.is_dir() and not _is_link(out):
        for folder in sorted(out.iterdir()):
            if not _is_link(folder) and folder.is_dir():
                folders[folder.name.lower()] = folder
    scripts = []
    for archive in archives:
        folder = folders.get(archive.name.lower())
        if folder:
            scripts.extend(sorted(_files(folder)))
    scn = [p for p in scripts if p.name.lower().endswith('.scn')]
    ks = [p for p in scripts if p.name.lower().endswith('.ks')]
    selected, kind, left = (scn, '.scn', len(ks)) if scn else (ks, '.ks', 0)
    taken = {}
    if selected:
        # One name is one file in dump: the same basename in two archives is taken once, the later archive winning.
        taken = {p.name: p for p in selected}
        dump.mkdir(parents=True, exist_ok=True)
        for name, source in taken.items():
            target = dump / name
            if _is_link(target):
                target.unlink()
            shutil.copyfile(source, target)
    return len(taken), kind, left


def run_cxdec(ctx: ProjectContext, settings: Settings, job_id: int) -> None:
    """Copy inputs, run the tool, and import its scripts."""
    work = ctx.dir / "cxdec-work"
    started = time.monotonic()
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
                leftover = _cleanup(ctx, job_id)
                if leftover:
                    # Nothing was copied and the tool never ran; abort, since a stale archive in in/ would be read.
                    _log(ctx, job_id, "failed", leftover[1])
                    outcome = "failed"
                else:
                    try:
                        archives = data_archives(game_path)
                        if _copy_inputs(ctx, job_id, game_path / game_exe, archives, work / "in"):
                            (work / "out").mkdir()
                            run = _run_tool(ctx, job_id, tool_command(settings, work), label="Cxdec_Tools", cwd=None,
                                            deadline=started + JOB_TIMEOUT_S, fails=cxdec_fails)
                            outcome, tail = run.outcome, run.tail
                            if outcome == "failed":
                                _log(ctx, job_id, "failed", f"{cxdec_failure_message(tail)} Try Let an agent extract or Dump by playing.", {"detail": "\n".join(tail)})
                            if outcome in TOOL_OUTCOMES:
                                outcome = TOOL_OUTCOMES[outcome]
                            if outcome is None and _status(ctx, job_id) != "cancelled":
                                dump = dump_dir(ctx)
                                existing = count_scripts(dump)
                                if existing:
                                    _log(ctx, job_id, "info", f"{existing} script{'s were' if existing != 1 else ' was'} already in dump\\")
                                taken, kind, left = _take_scripts(work / "out", archives, dump)
                                count, capped = scan_unnamed(work / "out")
                                if count:
                                    message = f"{count} possible scenes were left without a name in cxdec-work"
                                    if capped:
                                        message += f" (stopped counting at {SCAN_LIMIT:,} files)"
                                    _log(ctx, job_id, "guard", message, {"unnamed_scenes": count})
                                if taken:
                                    message = f"{taken} {kind} taken"
                                    if left:
                                        message += f"; {left} .ks left out (a game with .scn keeps its story there)"
                                    _log(ctx, job_id, "info", message)
                                    outcome = "import"
                                else:
                                    _log(ctx, job_id, "failed", f"{cxdec_failure_message(tail)} Try Let an agent extract or Dump by playing.", {"detail": "\n".join(tail)})
                                    outcome = "done_with_errors"
                            elif outcome is None:
                                outcome = "cancelled"
                    except _ToolStillRunning:
                        cleanup = False
                        raise
                    except OSError as e:
                        _log(ctx, job_id, "failed", f"Cxdec_Tools could not copy or run: {e}")
                        outcome = "done_with_errors"
        finally:
            if cleanup:
                _cleanup(ctx, job_id)
        if outcome == "import":
            outcome = "cancelled" if _status(ctx, job_id) == "cancelled" else _import_dump(ctx, settings, job_id)
        with ctx.Session() as db:
            job = _locked_job(db, job_id)
            _finish_job(db, job, "cancelled" if job.status == "cancelled" else outcome)
