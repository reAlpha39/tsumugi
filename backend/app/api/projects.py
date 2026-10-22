"""Projects and import routes. The session requirement is added where main_app includes the router."""

import shutil
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, BeforeValidator, Field
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import require_host
from app.core.tools import ToolMissing
from app.db.models import Job, Line, Project
from app.db.session import INTERRUPTED_STATUSES  # the statuses of a job that is still live
from app.engines import detect
from app.engines.base import (
    EncryptedArchive,
    EngineAdapter,
    ImportFailed,
    ImportResult,
    NeedsEncryptionAnswer,
    promote_source,
)
from app.engines.kirikiri.adapter import _is_ours
from app.engines.kirikiri.ks_parser import ParserConfig
from app.importer import ORPHANED, ImportSummary, apply_import
from app.projects import ProjectContext, check_inputs, create_project, list_projects, open_project, parser_config
from app.qc.rules import apply_qc
from app.queries import latest_pipeline_job, progress

router = APIRouter(prefix="/api/projects")

ENCRYPTED_MESSAGE = (
    "The game's scripts are encrypted. Get them with Dump by playing or Let an agent extract, "
    "or extract them with GARbro or KrkrExtract and set the extracted folder."
)
_HIDDEN_COLUMNS = {"installed_patch_sha256", "dump_state"}

# One lock per project, held by import, run start, patch build, install and uninstall.
# ponytail: in-process locks, enough for the single-worker server.
BUSY = "the project is busy with an import, a run start or a patch build or install; try again shortly"
_import_locks: dict[Path, threading.Lock] = {}
_import_locks_guard = threading.Lock()


def _unquoted(value: object) -> object:
    """Drops the quotes Windows "Copy as path" puts around a path, and stray spaces."""
    return value.strip().strip('"').strip() if isinstance(value, str) else value


PathText = Annotated[str, BeforeValidator(_unquoted)]


class ProjectIn(BaseModel):
    title: str = Field(min_length=1)
    game_path: PathText = Field(min_length=1)
    extracted_dir: PathText | None = None
    game_exe: PathText | None = None


class ProjectPatch(BaseModel):
    chars_per_line: int | None = Field(default=None, ge=1)
    lines_per_box: int | None = Field(default=None, ge=1)
    parser_config: dict | None = None
    stage_runners: dict[str, str] | None = None
    style_guide: str | None = None


class GamePatch(BaseModel):
    game_path: PathText | None = None
    extracted_dir: PathText | None = None  # null or "" clears it
    game_exe: PathText | None = None  # null or "" clears it


class ImportIn(BaseModel):
    encrypted: bool | None = None


def project_ctx(slug: str, request: Request) -> ProjectContext:
    try:
        return open_project(request.app.state.settings, slug)
    except KeyError:
        raise HTTPException(status_code=404, detail="project not found") from None


def _project(db: Session, ctx: ProjectContext) -> Project:
    if (project := db.get(Project, ctx.slug)) is None:
        raise HTTPException(status_code=404, detail="project not found")
    return project


def project_out(db: Session, project: Project) -> dict:
    job = latest_pipeline_job(db)
    columns = {c.key: getattr(project, c.key) for c in Project.__table__.columns if c.key not in _HIDDEN_COLUMNS}
    last_run = None
    if job:
        last_run = {"id": job.id, "status": job.status, "created_at": job.created_at, "finished_at": job.finished_at}
    return {**columns, "progress": progress(db), "last_run": last_run}


def _checked_adapter(
    settings: Settings, game_path: Path, extracted_dir: Path | None, game_exe: str | None
) -> EngineAdapter:
    try:
        check_inputs(game_path, extracted_dir, game_exe)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    if (adapter := detect(settings, game_path)) is None:
        raise HTTPException(status_code=422, detail="no supported engine detected")
    return adapter


@router.get("")
def list_all(request: Request) -> list[dict]:
    settings = request.app.state.settings
    out = []
    for project in list_projects(settings):
        with open_project(settings, project.id).Session() as db:
            out.append(project_out(db, project))
    return out


@router.post("", status_code=201, dependencies=[Depends(require_host)])
def create(body: ProjectIn, request: Request) -> dict:
    settings = request.app.state.settings
    game_path = Path(body.game_path)
    extracted_dir = Path(body.extracted_dir) if body.extracted_dir else None
    game_exe = body.game_exe or None
    _checked_adapter(settings, game_path, extracted_dir, game_exe)
    ctx = create_project(
        settings, title=body.title, game_path=game_path, extracted_dir=extracted_dir, game_exe=game_exe
    )
    with ctx.Session() as db:
        return project_out(db, _project(db, ctx))


@router.get("/{slug}")
def get_one(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        return project_out(db, _project(db, ctx))


@router.patch("/{slug}")
def update(body: ProjectPatch, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    changes = body.model_dump(exclude_none=True)
    if "parser_config" in changes:
        try:
            ParserConfig.from_dict(changes["parser_config"])
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from None
    with ctx.Session() as db:
        project = _project(db, ctx)
        for key, value in changes.items():
            setattr(project, key, value)
        if "parser_config" in changes:  # QC depends on the tag classes, and changing them needs no re-import
            _recheck_qc(_translated_lines(db), project)
        db.commit()
        return project_out(db, project)


@router.patch("/{slug}/game", dependencies=[Depends(require_host)])
def update_game(body: GamePatch, request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        fields = {"game_path": project.game_path, "extracted_dir": project.extracted_dir, "game_exe": project.game_exe}
        fields |= {key: value or None for key, value in body.model_dump(exclude_unset=True).items()}
        if fields["game_path"] is None:
            raise HTTPException(status_code=422, detail="game_path cannot be empty")
        extracted_dir = Path(fields["extracted_dir"]) if fields["extracted_dir"] else None
        _checked_adapter(request.app.state.settings, Path(fields["game_path"]), extracted_dir, fields["game_exe"])
        for key, value in fields.items():
            setattr(project, key, value)
        db.commit()
        return project_out(db, project)


@router.post("/{slug}/import")
def import_scripts(body: ImportIn, request: Request, ctx: ProjectContext = Depends(project_ctx)):
    lock = _import_lock(ctx.dir)
    if not lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail=BUSY)
    try:
        return _import(ctx, request.app.state.settings, body.encrypted)
    except NeedsEncryptionAnswer:
        return JSONResponse({"detail": "needs_encryption_answer"}, status_code=409)
    except EncryptedArchive:
        return JSONResponse({"detail": "encrypted", "message": ENCRYPTED_MESSAGE}, status_code=409)
    except ImportFailed as e:  # line_no 0 means no line: a duplicate script name, no scripts, a failed VNTextPatch run
        error = {"detail": "parse_error", "file": e.relative_path, "line": e.line_no or None, "reason": e.reason}
        return JSONResponse(error, status_code=422)
    except ToolMissing as e:
        raise HTTPException(status_code=424, detail=str(e)) from None
    except OSError as e:  # unreadable game files, a full disk, a tool that cannot run on this OS
        raise HTTPException(status_code=422, detail=f"import could not read or write files: {e}") from None
    finally:
        lock.release()


def _import_lock(folder: Path) -> threading.Lock:
    with _import_locks_guard:
        return _import_locks.setdefault(folder, threading.Lock())


def _import(ctx: ProjectContext, settings: Settings, encrypted: bool | None) -> dict:
    """Spec 4.2 step 4: the adapter stages into source.new/; the DB changes commit in one transaction;
    only then does source.new/ replace source/. Any failure before that leaves the DB and source/ as they were."""
    with ctx.Session() as db:
        project = _project(db, ctx)
        _refuse_if_job_active(db)
        game_path = Path(project.game_path)
        extracted_dir = Path(project.extracted_dir) if project.extracted_dir else None
        adapter = _checked_adapter(settings, game_path, extracted_dir, project.game_exe)
        # Only while the file is still ours: an updater may have replaced it with an official patch of that name.
        name = project.installed_patch_name
        ours = name is not None and _is_ours(game_path / name, project.installed_patch_sha256)
        excluded = frozenset([name]) if ours else frozenset()
        result = adapter.import_scripts(game_path, extracted_dir, ctx.dir, project.parser_config, excluded, encrypted)
        try:
            _refuse_if_job_active(db)  # a job may have been queued while the scripts were staged
            summary = _apply(db, project, result)
            db.commit()
        except BaseException:
            db.rollback()
            shutil.rmtree(ctx.dir / "source.new", ignore_errors=True)
            raise
    promote_source(ctx.dir)
    return {**asdict(summary), "needs_unencrypted_dll": result.needs_unencrypted_dll}


def _refuse_if_job_active(db: Session) -> None:
    """A running job could write translations into lines this import moves or orphans."""
    if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES)).first():
        raise HTTPException(
            status_code=409, detail="a job is queued, running or paused; stop it or let it finish before importing"
        )


def _apply(db: Session, project: Project, result: ImportResult) -> ImportSummary:
    """Flushes, never commits. Translated lines whose source text changed get QC re-run, so qc_status stays current."""
    translated = _translated_lines(db)
    old_source = {line.id: line.source_raw for line in translated}
    summary = apply_import(db, result)  # updates these same session objects in place
    project.needs_unencrypted_dll = result.needs_unencrypted_dll
    changed = [line for line in translated if line.status != ORPHANED and line.source_raw != old_source[line.id]]
    _recheck_qc(changed, project)
    return summary


def _translated_lines(db: Session) -> list[Line]:
    return db.query(Line).filter(Line.translation.is_not(None), Line.status != ORPHANED).all()


def _recheck_qc(lines: list[Line], project: Project) -> None:
    config = parser_config(project)
    for line in lines:
        apply_qc(line, config)
