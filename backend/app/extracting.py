"""Let an agent extract (spec 2.6): the agy CLI works out how to get this game's story scripts into
<workspace>/<slug>/dump/, as an `extract` job. The game folder is read-only for the agent by instruction only: the
app lists it before and after and reports any change. The app also logs the agent's downloads with their SHA-256,
shows its notes as the job's decision, and imports what it left in dump/."""

import atexit
import logging
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Iterable
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import update

from app.api.projects import _project_lock, import_error_body, run_import
from app.core.config import Settings
from app.db.models import Job, Project
from app.db.session import INTERRUPTED_STATUSES  # the statuses of a job that is still live
from app.dumping import SCRIPT_SUFFIXES, dump_dir, seed_dump_from
from app.engines.kirikiri.adapter import OVERRIDE_DIR, KirikiriAdapter, _sha256
from app.projects import ProjectContext, check_inputs
from app.translation.events import record
from app.translation.pipeline import _fails_job_on_error, _finish, _locked_job

STAGE = "extract"
EXTRACT_TIMEOUT_S = 1800
TIMED_OUT = f"The agent timed out after {EXTRACT_TIMEOUT_S // 60} minutes and was stopped."
POLL_S = 1.0  # how often the output is committed and the timeout and a Stop are checked
KILL_WAIT_S = 10  # how long the end of a run waits for agy to exit and for its last output
OUTPUT_MAX = 2000
NOTES_MAX = 4000
AGENT_DIR = "agent-extract"
DOWNLOADS = "downloads"
NOTES = "extract-notes.md"
PROMPT = "Follow INSTRUCTIONS.md in the current folder."

# Spec 2.6, verbatim: the agent starts from tools known to fit instead of searching the web.
KNOWN_TOOLS = """\
| Tool | What it's good for | Notes |
| :--- | :--- | :--- |
| `version.dll` dump mode (KirikiriTools, bundled) | Runtime dump with real names | Only files the game opens (2.2). Proven on D.C.5. |
| [KrkrExtractForCxdecV2](https://github.com/YeLikesss/KrkrExtractForCxdecV2) (AGPL-3.0) | Whole-archive unpack for Wamsoft KrkrZ CxdecV2 / `Hxv4` games (2021.11+), plus runtime filename-hash logs | D.C.5's scheme. Its README: names can be incomplete, one archive at a time, tested on Windows 7 only, and the game's encryption authentication must be removed first. Untested here. |
| [KrkrDump](https://github.com/crskycode/KrkrDump) (GPL-3.0) | Runtime dump through a loader and a JSON config | Only files the game opens. |
| [KrkrzExtract](https://github.com/xmoezzz/KrkrzExtract) | Next-generation KrkrExtract | On D.C.5 it dumped only startup files (`krkrz_dump\\`, before this design). |
| [GARbro](https://github.com/morkt/GARbro) (MIT) | Static archive browser with per-game keys | Probably can't recover `Hxv4` names. |
| [FreeMote](https://github.com/UlyssesWu/FreeMote) | PSB / `.scn` decompile and inspection | For checking `.scn` files, not extraction. |
| VNTextPatch (bundled, 2.1) | `.scn` text extraction | Used by the importer itself. |"""

_INSTRUCTIONS = """\
# Get this game's story scripts out

Work out how to get this game's story scripts out, and do it. Do not play the game.

## Goal

- The story scripts (`.ks` or `.scn`), decrypted and under their real file names, in {dump}
- `{notes}` in this folder: what you tried, what worked and why, and anything left undone (for example "only Dump \
by playing can get the rest").

## The game

- Game folder: {game}
- Game executable: {exe}
- Engine: {engine}
- Archives, in load order, as the app read them ("names hidden": most entries have no file extension, so the index \
does not say which entries are the scripts):
{archives}

## Rules

- Your working folder is {agent_dir}.
- The game folder is read-only. Do not create, change or delete anything in it. The app lists it before and after \
your run and reports every difference.
- You may use {tools}, and tools you download yourself. Put every download in {downloads}.
- Do not change {tool_dirs}; copy what you need into your working folder. Write only in {agent_dir} and {dump}.
- Put the scripts directly in {dump}, one file per name; when archives share a name, keep the one from the later \
archive in the list above.
- Record every download in {notes}: URL, file name, SHA-256 and why.
- You have {minutes} minutes. Then the app stops you.

## Known tools

Start from these instead of searching the web. Nothing here is bundled except where noted.

{known_tools}

The `version.dll` dump mode and KrkrDump need files written into the game folder and the game played, which the \
rules forbid. This app's Dump by playing does that, so do not use those two tools here; say in {notes} that they exist.
"""

# Its own process group, so kill_tree reaches every tool agy started.
_NEW_GROUP = (
    {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {"start_new_session": True}
)
# The agents running now. In its own group, agy never gets the server's Ctrl+C, so the server kills them as it exits.
# ponytail: a server crash still leaves them running; storing the PID on the job and killing it at start would cover it.
_live: set[subprocess.Popen] = set()
logger = logging.getLogger(__name__)


def agy_command(settings: Settings, ctx: ProjectContext, game_path: Path) -> list[str]:
    folders = [str(game_path), str(settings.tool_dir), str(dump_dir(ctx))]
    if settings.user_tools_dir:
        folders.append(settings.user_tools_dir)
    # Unattended, as the approved design has it: nobody is there to approve each step.
    flags = ["-p", PROMPT, "--output-format", "stream-json", "--dangerously-skip-permissions"]
    return [settings.agy_path, *flags, *(arg for folder in folders for arg in ("--add-dir", folder))]


def write_instructions(ctx: ProjectContext, settings: Settings, project: Project) -> Path:
    """Makes the agent's folders and writes INSTRUCTIONS.md, everything the agent is told."""
    agent_dir, game_path = ctx.dir / AGENT_DIR, Path(project.game_path)
    (agent_dir / DOWNLOADS).mkdir(parents=True, exist_ok=True)
    dump_dir(ctx).mkdir(parents=True, exist_ok=True)
    archives = KirikiriAdapter(settings).describe_archives(game_path) or ["none"]
    tools = [f"the bundled tools in {settings.tool_dir}"]
    tool_dirs = [str(settings.tool_dir)]  # the app runs what is in them later, without asking
    if settings.user_tools_dir:
        tools.append(f"the tools the user put in {settings.user_tools_dir}")
        tool_dirs.append(settings.user_tools_dir)
    text = _INSTRUCTIONS.format(
        dump=dump_dir(ctx),
        notes=NOTES,
        game=game_path,
        exe=project.game_exe or "not set",
        engine=project.engine,
        archives="\n".join(f"  - {line}" for line in archives),
        agent_dir=agent_dir,
        tools=", ".join(tools),
        tool_dirs=" or ".join(tool_dirs),
        downloads=agent_dir / DOWNLOADS,
        minutes=EXTRACT_TIMEOUT_S // 60,
        known_tools=KNOWN_TOOLS,
    )
    path = agent_dir / "INSTRUCTIONS.md"
    path.write_text(text, encoding="utf-8")
    return path


def snapshot(game_path: Path) -> dict[str, tuple[int, int]]:
    """The guard's view of the game folder: relative path -> (size, mtime_ns) for each top-level file and everything
    under unencrypted/. Top-level folders count by name only ("name/"), so a new one shows without its contents."""
    found = {f"{p.name}/": (0, 0) for p in game_path.iterdir() if p.is_dir()}
    for path in [*game_path.iterdir(), *(game_path / OVERRIDE_DIR).rglob("*")]:
        if path.is_file():
            stat = path.stat()
            found[path.relative_to(game_path).as_posix()] = (stat.st_size, stat.st_mtime_ns)
    return found


def diff_snapshots(before: dict[str, tuple[int, int]], after: dict[str, tuple[int, int]]) -> list[str]:
    added = [f"added {rel}" for rel in after.keys() - before.keys()]
    removed = [f"removed {rel}" for rel in before.keys() - after.keys()]
    changed = [f"changed {rel}" for rel in before.keys() & after.keys() if before[rel] != after[rel]]
    return sorted(added + removed + changed)


def kill_tree(proc: subprocess.Popen) -> None:
    """Kills agy and every tool it started, which would otherwise outlive a Stop or the timeout."""
    if sys.platform == "win32":
        args = ["taskkill", "/T", "/F", "/PID", str(proc.pid)]
        done = subprocess.run(args, capture_output=True, text=True, errors="replace")
        if done.returncode and proc.poll() is None:  # a failure other than "it already exited"
            raise OSError(f"taskkill failed: {(done.stderr or done.stdout).strip()}")
    else:
        with suppress(ProcessLookupError):  # the whole group already ended
            os.killpg(proc.pid, signal.SIGKILL)  # start_new_session made agy its group's leader


def _kill_live() -> None:
    """Run at exit: kills every agent still running. Never raises, so one failure does not spare the others."""
    for proc in list(_live):
        try:
            kill_tree(proc)
        except Exception:
            logger.exception("could not stop agy (pid %s) as the server exits", proc.pid)


atexit.register(_kill_live)


def start_extract(ctx: ProjectContext, settings: Settings) -> int:
    """Queues the job and starts its run in a daemon thread. Like a run start, it refuses (409) while any job is
    queued, running or paused, and holds the project lock, so no import or other start lands in between."""
    if not settings.agy_path or not Path(settings.agy_path).is_file():
        raise ValueError("set the agy path in Settings")
    with _project_lock(ctx), ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        check_inputs(Path(project.game_path), None, None)
        if project.dump_state is not None:  # the dump's files in the game folder would read as the agent's changes
            raise HTTPException(status_code=409, detail="finish the dump before letting an agent extract")
        if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES)).first():
            raise HTTPException(status_code=409, detail="a run is already active")
        job = Job(stage=STAGE, runner={"name": "agy"}, scope={}, options={"extract": True}, log=[])
        db.add(job)
        db.commit()
    threading.Thread(target=run_extract, args=(ctx, settings, job.id), daemon=True).start()
    return job.id


def run_extract(ctx: ProjectContext, settings: Settings, job_id: int) -> None:
    """The job's run. finished_at is its last write, and a Stop is never overwritten."""
    with _fails_job_on_error(ctx, job_id):
        with ctx.Session() as db:
            # Conditional, so a Stop sent before this thread started is kept, and agy never starts.
            started = update(Job).where(Job.id == job_id, Job.status == "queued")
            db.execute(started.values(status="running", started_at=datetime.now(UTC)))
            db.commit()
            project = db.get_one(Project, ctx.slug)
            status = db.get_one(Job, job_id).status
        outcome = _run(ctx, settings, job_id, project) if status == "running" else "cancelled"
        with ctx.Session() as db:
            job = _locked_job(db, job_id)  # a Stop cannot land between this read and the final status
            _finish(db, job, "cancelled" if job.status == "cancelled" else outcome)


def _run(ctx: ProjectContext, settings: Settings, job_id: int, project: Project) -> str:
    """Runs agy, reports what it left and, if it ended on its own, imports dump/ (spec 2.6 Afterwards).
    A stopped or timed-out agent may have left a half-written script, so its dump/ is not imported."""
    agent_dir, game_path = ctx.dir / AGENT_DIR, Path(project.game_path)
    write_instructions(ctx, settings, project)
    if (agent_dir / NOTES).is_file():  # an earlier run's notes stay, but are never shown as this run's
        (agent_dir / NOTES).replace(agent_dir / f"extract-notes.before-job-{job_id}.md")
    before = snapshot(game_path)
    command = agy_command(settings, ctx, game_path)
    _log(ctx, job_id, "info", "Agent started", {"command": command})
    proc = subprocess.Popen(
        command,
        cwd=agent_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        **_NEW_GROUP,
    )
    outcome = _watch(ctx, job_id, proc)
    _report(ctx, job_id, game_path, before)
    return outcome or _import_dump(ctx, settings, job_id)


def _watch(ctx: ProjectContext, job_id: int, proc: subprocess.Popen) -> str | None:
    """_follow, but agy never outlives an error here (a locked database, a kill that did not take): it would run on
    with no deadline, and the failed job would let a second one start beside it."""
    _live.add(proc)
    try:
        return _follow(ctx, job_id, proc)
    except BaseException:
        _stop_after_error(ctx, job_id, proc)
        raise
    finally:
        _live.discard(proc)


def _stop_after_error(ctx: ProjectContext, job_id: int, proc: subprocess.Popen) -> None:
    """Kills agy; a kill that fails is logged, and never takes the place of the error being raised."""
    try:
        kill_tree(proc)
    except Exception as e:
        logger.exception("could not stop agy (pid %s) after an error", proc.pid)
        with suppress(Exception):  # the database may be what failed
            _log(ctx, job_id, "failed", f"Could not stop the agent: {type(e).__name__}: {e}")


def _follow(ctx: ProjectContext, job_id: int, proc: subprocess.Popen) -> str | None:
    """Commits agy's output as `output` events, one batch per poll, until agy exits; kills it on a Stop or the
    timeout. Returns "cancelled" or "failed" (timed out) when it was killed, None when it ended on its own."""
    pending: queue.SimpleQueue[str] = queue.SimpleQueue()
    reader = threading.Thread(target=_read, args=(proc.stdout, pending), daemon=True)
    reader.start()
    deadline, outcome = time.monotonic() + EXTRACT_TIMEOUT_S, None
    while outcome is None and proc.poll() is None:
        time.sleep(POLL_S)
        status = _flush(ctx, job_id, pending)
        if status == "cancelled" or time.monotonic() >= deadline:
            outcome = "cancelled" if status == "cancelled" else "failed"
            kill_tree(proc)
    proc.wait(KILL_WAIT_S)
    reader.join(KILL_WAIT_S)  # its last lines; a tool still holding the output open is not waited for
    status = _flush(ctx, job_id, pending)
    if outcome == "failed":
        _log(ctx, job_id, "failed", TIMED_OUT)
    return "cancelled" if status == "cancelled" else outcome


def _read(stream: Iterable[str], pending: queue.SimpleQueue) -> None:
    for line in stream:
        if line := line.rstrip():
            pending.put(line[:OUTPUT_MAX])


def _flush(ctx: ProjectContext, job_id: int, pending: queue.SimpleQueue) -> str:
    """Commits the lines read so far in one transaction; returns the job's status, read fresh."""
    with ctx.Session() as db:
        while not pending.empty():
            record(db, job_id, STAGE, "output", pending.get())
        db.commit()
        return db.get_one(Job, job_id).status


def _report(ctx: ProjectContext, job_id: int, game_path: Path, before: dict[str, tuple[int, int]]) -> None:
    """Logs what the run left: changes in the game folder, as a warning; each download with its SHA-256, so the
    record does not rest on the agent's notes alone; and the notes, as the job's decision."""
    agent_dir = ctx.dir / AGENT_DIR
    changes = diff_snapshots(before, snapshot(game_path))
    folder = agent_dir / DOWNLOADS
    downloads = {p.relative_to(folder).as_posix(): _sha256(p) for p in sorted(folder.rglob("*")) if p.is_file()}
    notes = agent_dir / NOTES
    text = notes.read_text(encoding="utf-8-sig", errors="replace")[:NOTES_MAX] if notes.is_file() else ""
    with ctx.Session() as db:
        if changes:
            message = f"The game folder changed during the run: {', '.join(changes)}"
            record(db, job_id, STAGE, "guard", message, data={"changes": changes})
        if downloads:
            listing = "; ".join(f"{name} (SHA-256 {sha})" for name, sha in downloads.items())
            record(db, job_id, STAGE, "info", f"Downloaded: {listing}", data={"downloads": downloads})
        if text:
            record(db, job_id, STAGE, "extracted", f"The agent's notes ({NOTES})", data={"note": text})
        else:
            record(db, job_id, STAGE, "extracted", f"The agent left no {NOTES}.")
        db.commit()


def _import_dump(ctx: ProjectContext, settings: Settings, job_id: int) -> str:
    """With scripts in dump/, makes it the extracted folder and imports, as Finish dump does. Returns the outcome."""
    folder = dump_dir(ctx)
    if not any(p.name.lower().endswith(SCRIPT_SUFFIXES) and p.is_file() for p in folder.rglob("*")):
        _log(ctx, job_id, "failed", "The agent found no scripts. Try Dump by playing.")
        return "done_with_errors"
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        seed_dump_from(Path(project.extracted_dir) if project.extracted_dir else None, folder)
        project.extracted_dir = str(folder)
        db.commit()
    try:  # as for a dump, scripts from an agent mean the game is protected
        summary = run_import(ctx, settings, True, except_job_id=job_id)
    except Exception as e:
        if (reason := _import_failure(e)) is None:
            raise
        _log(ctx, job_id, "failed", f"Import failed: {reason}")
        return "done_with_errors"
    message = "Imported: {new} new, {kept} kept, {moved} moved, {orphaned} orphaned lines".format(**summary)
    _log(ctx, job_id, "info", message, summary)
    return "done"


def _import_failure(e: Exception) -> str | None:
    """Why the import refused or failed, for the log; None for an unexpected error."""
    if isinstance(e, HTTPException):  # the project is busy
        return str(e.detail)
    if (error := import_error_body(e)) is None:
        return None
    body = error[1]
    reason =body.get("message") or body.get("reason") or body["detail"]
    return f"{body['file']}: {reason}" if body.get("file") else reason


def _log(ctx: ProjectContext, job_id: int, kind: str, message: str, data: dict | None = None) -> None:
    with ctx.Session() as db:
        record(db, job_id, STAGE, kind, message, data=data)
        db.commit()
