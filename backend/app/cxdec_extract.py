"""Start a Cxdec_Tools extraction job."""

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
from app.xp3brute import XP3BRUTE
from app.engines.kirikiri.adapter import DESCRAMBLER
from app.engines.kirikiri.scn import VNTEXTPATCH
from app.db.models import Job, Project
from app.db.session import INTERRUPTED_STATUSES
from app.engines.kirikiri.adapter import archive_order
from app.projects import ProjectContext, check_inputs
from app.queries import active_extract_job_id
from app.extract_checks import _files, _is_link, remove_leftover
from app.dumping import dump_dir
from app.extracting import KILL_WAIT_S, _import_dump, _log
from app.garbro import GARBRO, UNKNOWN_FORMAT, parse_listing
from app.translation.pipeline import _fails_job_on_error, _finish_job, _locked_job

POLL_S = 1.0
CXDEC_TIMEOUT_S = 600
JOB_TIMEOUT_S = 1800
OUTPUT_LINES_KEPT = 20_000
COPY_CHUNK = 64 * 1024 * 1024
OUTPUT_CAP = 300
TAIL_LINES = 10
REMOVE_TRIES = 3
# How a tool outcome ends the job: a timeout is a hard failure, any other tool failure keeps the run's work.
TOOL_OUTCOMES = {"timed_out": "failed", "deadline": "failed", "failed": "done_with_errors"}


def data_archives(game_path: Path) -> list[Path]:
    return sorted((p for p in game_path.iterdir() if p.is_file() and p.name.lower().startswith('data')
                   and p.name.lower().endswith('.xp3')), key=archive_order)


CXDEC = 'Cxdec_Tools/cxdec-tools.exe'
TIMEOUT_MESSAGE = 'Extract with bundled tools timed out after 30 minutes'


def tool_command(settings: Settings, work: Path, mode: str = 'recover') -> list[str]:
    head = ['recover', 'xp3hnp'] if mode == 'recover' else ['dump']
    return [str(tool_path(settings, CXDEC)), *head, str(work / 'in'), str(work / 'out')]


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
        for tool in (GARBRO, CXDEC, VNTEXTPATCH, DESCRAMBLER, XP3BRUTE):  # a missing tool must not surface mid-run
            tool_path(settings, tool)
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


def _cleanup(ctx: ProjectContext, job_id: int, name: str = "cxdec-work") -> tuple[str, str, dict] | None:
    """Removes the old work folder; an event whose data has `left` means it is still there."""
    for attempt in range(REMOVE_TRIES):
        event = remove_leftover(ctx.dir, name)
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
    """outcome: None (finished), "cancelled", "timed_out", "deadline" or "failed"; lines: all output, capped (a listing call keeps every entry line)."""
    outcome: str | None
    tail: list[str]
    summary: dict | None
    lines: list[str]
    returncode: int | None = None


def nonzero_exit(returncode: int, tail: list[str], summary: dict | None) -> bool:
    return returncode != 0


def cxdec_fails(returncode: int, tail: list[str], summary: dict | None) -> bool:
    return returncode != 0 or (summary is not None and summary["restored"] == 0)


def garbro_fails(returncode: int, lines: list[str], summary: dict | None) -> bool:
    # GARbro exits 0 for an archive it cannot open and only says so on stderr (merged into the output).
    return any(UNKNOWN_FORMAT in line and not parse_listing([line]) for line in lines)


def cxdec_failure_message(tail: list[str]) -> str:
    if any("salt pointer pattern not found" in line for line in tail):
        return "Cxdec_Tools does not know this game's encryption (not Hxv4)"
    return "Cxdec_Tools could not extract the archive."


def _run_tool(ctx: ProjectContext, job_id: int, command: list[str], *, label: str, cwd: Path | None = None,
              deadline: float, fails: Callable[[int, list[str], dict | None], bool] = nonzero_exit,
              listing: bool = False, timeout_s: float | None = None, quiet: bool = False,
              decode: Callable[[bytes], str] | None = None,
              scrub_tail: Callable[[list[str]], list[str]] = list) -> ToolRun:
    """Runs one tool; stops at the job deadline or the per-call timeout (default CXDEC_TIMEOUT_S).
    listing: archive listing lines are all kept in `lines` (no cap) and not logged as output.
    quiet: output fills `tail` and `lines` only; no output or "more lines not shown" event is logged.
    decode: turns one raw output line into text (default UTF-8, undecodable bytes replaced).
    scrub_tail: drops lines from `tail`, which a timeout writes to the job log (a tool that prints a key there)."""
    with cxdec_process.launched(command, cwd=cwd) as (proc, job):
        return _follow_tool(ctx, job_id, proc, job, label, deadline, fails, listing, timeout_s, quiet, decode,
                            scrub_tail)


def _decode_utf8(raw: bytes) -> str:
    return raw.decode("utf-8", errors="replace")


def _follow_tool(ctx, job_id, proc, job, label, job_deadline, fails, listing=False, timeout_s=None, quiet=False,
                 decode=None, scrub_tail=list):
    decode = decode or _decode_utf8
    tail = deque(maxlen=TAIL_LINES)
    lines = []
    pending = queue.Queue(maxsize=256)
    abort_reader = threading.Event()
    summary = None
    shown = omitted = 0

    def read():
        nonlocal shown, omitted, summary
        # read bounded pieces: neither a long line nor a chatty process can grow memory without limit.
        buffer = bytearray()
        def line(value):
            nonlocal shown, omitted, summary
            value = re.sub(r"\x1b\[[0-9;]*m", "", value)
            if not value:
                return
            tail.append(value)
            if listing and parse_listing([value]):
                lines.append(value)  # ponytail: bounded by the archive's entry names; stream-parse if that ever matters
                return
            if len(lines) < OUTPUT_LINES_KEPT:
                lines.append(value)
            elif value.startswith("summary total="):
                del lines[OUTPUT_LINES_KEPT:]
                lines.append(value)
            if match := re.search(r"restored_files=(\d+) unrestored_files=(\d+)", value):
                summary = {"restored": int(match[1]), "unrestored": int(match[2])}
            if quiet:  # nobody drains `pending` in a quiet call, so nothing may be put on it
                return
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
        while raw := proc.stdout.buffer.read1(4096):
            for byte in raw:
                if byte in (10, 13):  # \n, \r: neither byte occurs inside a UTF-8 or cp932 character
                    line(decode(bytes(buffer)))
                    buffer.clear()
                elif len(buffer) < 4096:
                    buffer.append(byte)
        line(decode(bytes(buffer)))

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
            call_timeout = CXDEC_TIMEOUT_S if timeout_s is None else timeout_s
            call_deadline = time.monotonic() + call_timeout
            stop_at = min(call_deadline, job_deadline)
            while proc.poll() is None or reader.is_alive():
                flush()
                if _status(ctx, job_id) == "cancelled":
                    outcome = "cancelled"
                    break
                if time.monotonic() >= stop_at:
                    outcome = "timed_out" if call_deadline <= job_deadline else "deadline"
                    break
                wait = min(POLL_S, max(0, stop_at - time.monotonic()))
                if reader.is_alive():
                    reader.join(timeout=wait)  # wakes when the output ends, not after a fixed poll
                else:
                    try:
                        proc.wait(timeout=wait)  # wakes when the process is reaped
                    except subprocess.TimeoutExpired:
                        pass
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
    tail = scrub_tail(list(tail))  # before it is logged: the timeout event carries it into project.db
    if omitted:
        _log(ctx, job_id, "info", f"{omitted} more lines not shown")
    if summary is not None:
        _log(ctx, job_id, "info", f"{label} named {summary['restored']} of {summary['restored'] + summary['unrestored']} entries")
    if outcome == "timed_out":
        _log(ctx, job_id, "failed", f"{label} timed out after {call_timeout / 60:g} minutes", {"detail": "\n".join(tail)})
    if _status(ctx, job_id) == "cancelled":
        outcome = "cancelled"
    if outcome is None and fails(proc.returncode, lines, summary):
        outcome = "failed"
    return ToolRun(outcome, tail, summary, lines, proc.returncode)


def _select_scripts(out: Path, archives: list[Path]) -> tuple[dict[str, Path], str, int]:
    """The scripts under out/<archive name>: `.scn` over `.ks`, one file per name, the later archive winning."""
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
    return {p.name: p for p in selected}, kind, left


def _copy_flat(files: dict[str, Path], dump: Path) -> None:
    dump.mkdir(parents=True, exist_ok=True)
    for name, source in files.items():
        target = dump / name
        if _is_link(target):
            target.unlink()
        shutil.copyfile(source, target)


def run_cxdec(ctx: ProjectContext, settings: Settings, job_id: int) -> None:
    """Run the attempt chain (extract_attempts) and import what the first passing attempt took."""
    from app import extract_attempts  # imports this module, so not at the top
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
                    # Nothing was copied and no tool ran; abort, since a stale archive in in/ would be read.
                    _log(ctx, job_id, "failed", leftover[1])
                    outcome = "failed"
                else:
                    try:
                        outcome = extract_attempts.run_chain(ctx, settings, job_id, started + JOB_TIMEOUT_S, game_path, game_exe)
                    except _ToolStillRunning:
                        cleanup = False
                        raise
                    except OSError as e:
                        _log(ctx, job_id, "failed", f"The bundled tools could not copy or run: {e}")
                        outcome = "done_with_errors"
        finally:
            if cleanup:
                _cleanup(ctx, job_id)
        if outcome == "import":
            outcome = "cancelled" if _status(ctx, job_id) == "cancelled" else _import_dump(ctx, settings, job_id)
        with ctx.Session() as db:
            job = _locked_job(db, job_id)
            _finish_job(db, job, "cancelled" if job.status == "cancelled" else outcome)
