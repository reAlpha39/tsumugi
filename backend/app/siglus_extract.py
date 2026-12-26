"""Extract with bundled tools for a Siglus game: `siglus-ssu` verifies the game's `Scene.pck`, unpacks it and writes a
text map beside each scene, and the tree lands in dump/ for the shared import: `<stem>.ss` + `<stem>.dat.csv` per scene,
the `.inc` global tables, `暗号.dat`, the game's own `Scene.pck` as `Scene.original.pck` (part 2's key source and
comparison baseline), and `Gameexe.ini`, which the import leaves behind.

Same shape as the BGI and Yu-ris jobs: stop-aware tool calls, and the whole tree staged inside the work folder (the
game's own `Scene.pck` included) so that dump/ is written only after the last Stop check and never needs undoing. A
cancelled job therefore leaves dump/ exactly as it found it, and so does a failure: the tree is built whole in
dump.new and swapped into place with two renames, so no half tree is ever published and no previous tree is written
over. The one window left is those two renames, which no code can close. Nothing is written to the game folder.
There is no job deadline: a call that hangs ends at its own 600 s.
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
from app.engines.siglus.adapter import (
    ORIGINAL_PCK, SiglusAdapter, _sha256, original_gameexe, original_scene_pck, siglus_files,
)
from app.engines.siglus.gameexe import GAMEEXE, GAMEEXE_ORIGINAL, check_font_name, font_name, restore_ini
from app.extracting import _import_dump, _log
from app.projects import ProjectContext, check_inputs
from app.queries import active_extract_job_id
from app.translation.pipeline import _fails_job_on_error, _finish_job, _locked_job
from app.yuris_extract import _copy_tree

WORK = "siglus-work"


def siglus_runner(ctx: ProjectContext, job_id: int) -> extract.Run:
    """`job_runner` with `tool.scrub` on the tail a timeout logs: `siglus-ssu` prints the game's key on every `-x` and
    `-m`, and BGI's runner is shared, so only this engine scrubs."""
    run = job_runner(ctx, job_id)
    return lambda command, cwd: run(command, cwd, scrub_tail=tool.scrub)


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


def _scene_pck(ctx: ProjectContext, game_path: Path) -> Path:
    """The archive to read: the game's own `Scene.pck`, or the backup of it while our patch is installed."""
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        installed_name, installed_sha = project.installed_patch_name, project.installed_patch_sha256
    return original_scene_pck(game_path, installed_name, installed_sha)


def _copy_original(pck: Path, stage: Path, expected: str, name: str = ORIGINAL_PCK) -> None:
    """The game's own `Scene.pck` (or, by `name`, `Gameexe.dat`), byte for byte, into the staged tree so it publishes with the rest. Written beside
    then moved in, so a failure leaves no half copy, and a link at the target is replaced rather than written
    through. `expected` is the hash the tools read: install and uninstall take no project lock, so an install landing
    mid-job would make the published baseline a different archive from the one they verified and unpacked."""
    if _sha256(pck) != expected:
        raise ImportFailed("", 0, "the game folder changed during extraction; run it again")
    target = stage / name
    partial = target.with_name(f"{name}.part")
    for path in (partial, target):  # neither may be written through
        if cx._is_link(path):
            path.unlink()
    try:
        shutil.copyfile(pck, partial)
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)  # a failed copy leaves no half file beside the real name


def _installed_files(ctx: ProjectContext) -> dict[str, str] | None:
    with ctx.Session() as db:
        return db.get_one(Project, ctx.slug).installed_files


def _restore_with_either_key(ctx: ProjectContext, job_id: int, game_path: Path, pck: Path, dat: Path,
                             work: Path) -> str:
    """`dat` restored with the `Scene.pck` key, or, when that fails, with the game's own `SiglusEngine.exe` (some
    games encrypt `Gameexe.dat` with the exe's key). Only the font is read this way: writing needs the archive key."""
    run = siglus_runner(ctx, job_id)
    try:
        return restore_ini(dat, pck, work / "gameexe", run)
    except RuntimeError:
        files = siglus_files(game_path)
        if files is None:
            raise
        return restore_ini(dat, files[0], work / "gameexe", run)


def _stage_gameexe(ctx: ProjectContext, job_id: int, game_path: Path, pck: Path, stage: Path, work: Path) -> str | None:
    """The game's own `Gameexe.dat` into the staged tree, and the font it names, read from that staged copy (the file
    the dump keeps), so the font and the file always agree. None when it names no usable font or the tool cannot read
    it: one info line, never a failed job. `_copy_original` checks the hash taken here, so the copy is the file hashed."""
    installed = _installed_files(ctx)
    dat = original_gameexe(game_path, installed)
    if dat is None:
        if any(rel.rpartition("/")[2].lower() == GAMEEXE.lower() for rel in installed or {}):
            _log(ctx, job_id, "info", f"The game's {GAMEEXE} is ours and its backup is missing, so the message font "
                 "needs the original put back.")
        return None
    _copy_original(dat, stage, _sha256(dat), name=GAMEEXE_ORIGINAL)
    try:
        font = font_name(_restore_with_either_key(ctx, job_id, game_path, pck, stage / GAMEEXE_ORIGINAL, work))
        if font is not None:
            check_font_name(font)  # `parser_config` refuses a blank one on every later read
    except (RuntimeError, ValueError, OSError) as e:  # a tool failure, bytes that are not UTF-8, an unreadable file;
        _log(ctx, job_id, "info", f"The font of {dat.name} could not be read: {e}")  # `Stopped` is none of these
        return None
    if font is None:
        _log(ctx, job_id, "info", f"{dat.name} names no single message font")
    return font


def _store_profile(ctx: ProjectContext, profile: int, game_font: str | None = None) -> None:
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        kept = {k: v for k, v in project.parser_config.items() if k != "siglus_game_font"}  # a stale font goes too
        extra = {} if game_font is None else {"siglus_game_font": game_font}
        project.parser_config = {**kept, "siglus_const_profile": profile, **extra}
        db.commit()


def _publish(stage: Path, dump: Path, ctx: ProjectContext, job_id: int) -> bool:
    """The staged tree into dump/, the last write the job does. It is built whole in dump.new, checked once more,
    then swapped in with two renames (dump/ aside as dump.old, dump.new in, the old tree removed), so a Stop before
    the swap leaves the previous dump/ byte for byte and no half tree is ever published. False when the check sees a
    Stop. The two renames are a window no code can close. Neither dump/ nor dump.new may be a link: a junction there
    survives an rmtree and would send the tree into the game folder."""
    fresh, old = dump.with_name(f"{dump.name}.new"), dump.with_name(f"{dump.name}.old")
    for path in (dump, fresh):
        if cx._is_link(path):
            raise OSError(f"{path} is a link; remove it so the scenes can be written there")
    for path in (fresh, old):  # leftovers of a run that was killed mid-swap
        if cx._is_link(path):
            path.unlink()
        else:
            shutil.rmtree(path, ignore_errors=True)
    swapped = False
    try:
        _copy_tree(stage, fresh)
        if cx._status(ctx, job_id) == "cancelled":
            return False
        if dump.exists():
            os.replace(dump, old)
        os.replace(fresh, dump)
        swapped = True
        return True
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
        if swapped:  # only once the new tree is in place; a failed swap keeps the old one at dump.old
            shutil.rmtree(old, ignore_errors=True)


def _extract(ctx: ProjectContext, job_id: int, game_path: Path, work: Path) -> str:
    """Runs the tools and stages the whole tree in the work folder, then publishes it. Returns "import" (dump/ is
    ready) or a final status, which leaves dump/ as it found it."""
    pck = _scene_pck(ctx, game_path)
    digest = _sha256(pck)  # what the tools read; the file is hashed again before it is published
    got = extract.extract_scenes(
        pck, work / "tmp", lambda message: _log(ctx, job_id, "info", message), siglus_runner(ctx, job_id)
    )
    _copy_original(pck, got.folder, digest)  # staged with the scenes, not written into dump/
    game_font = _stage_gameexe(ctx, job_id, game_path, pck, got.folder, work)
    if cx._status(ctx, job_id) == "cancelled":
        return "cancelled"
    if not _publish(got.folder, dump_dir(ctx), ctx, job_id):
        return "cancelled"
    # After the publish, so a refused or failed publish stores no profile for a dump/ that is not there.
    _store_profile(ctx, got.profile, game_font)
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
                        _log(ctx, job_id, "failed", f"{e.relative_path}: {e.reason}" if e.relative_path else e.reason)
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
