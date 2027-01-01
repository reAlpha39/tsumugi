"""Projects and import routes. The session requirement is added where main_app includes the router."""

import os
import shutil
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, BeforeValidator, Field
from sqlalchemy import and_, func, or_, update as sql_update
from sqlalchemy.orm import Session

from app.characters import resolve_speakers
from app.core.config import Settings
from app.core.security import require_host_action
from app.core.tools import ToolMissing
from app.db.models import Character, Job, Line, Project, ScriptFile
from app.db.session import INTERRUPTED_STATUSES, close_db  # the statuses of a job that is still live
from app.dumping import dump_dir
from app.engines import CatSystem2Adapter, HibikiAdapter, NScripter2Adapter, TyranoScriptAdapter, detect
from app.engines.base import (
    EncryptedArchive,
    EngineAdapter,
    ImportFailed,
    ImportResult,
    NeedsEncryptionAnswer,
    NeedsExtraction,
    promote_source,
)
from app.engines.bgi import root_flow
from app.engines.bgi.encoding import unstorable
from app.engines.kirikiri import krkrpatch
from app.engines.kirikiri.adapter import _is_ours
from app.engines.kirikiri.detect import SPEAKER_KEYS, detect_speakers
from app.engines.kirikiri.ks_parser import NotText, ParseError, ParserConfig, decode_script, parse
from app.engines.kirikiri.tags import semantic_collisions
from app.engines.siglus import scene_flow
from app.engines.yuris import script_flow
from app.explicit_scripts import names_in_game
from app.importer import ORPHANED, ImportSummary, _file_key, apply_import
from app.project_paths import full_extracted, stored_extracted
from app.projects import ProjectContext, check_inputs, create_project, list_projects, open_project, parser_config
from app.qc.recheck import recheck_lines, translated_lines
from app.queries import latest_pipeline_job, pending_proposal_count, progress
from app.reference_counts import reference_waiting
from app.routes import StoryRoute, check_routes, suggest_routes
from app.script_links import read_links
from app.semantic_macros import masking_context_key
from app.style_guide_history import record_version
from app.translation.escalate import ESCALATE_GROUP_MAX
from app.translation.order_check import has_active_check
from app.translation.studio_try import has_active_try

router = APIRouter(prefix="/api/projects")

NEEDS_EXTRACTION_MESSAGE = (
    "This game's raw scripts have not been extracted yet. Use Extract with bundled tools to get them."
)
ENCRYPTED_MESSAGE = (
    "The game's raw scripts are encrypted. Get them with Dump by playing or Let an agent extract, "
    "or extract them with GARbro or KrkrExtract and set the extracted folder."
)
LIST_THREADS = 4  # eight were hardly faster, and a run may need the processor
_HIDDEN_COLUMNS = {
    "installed_patch_sha256",
    "installed_files",
    "installed_built_at",  # the Patch page reads it as install.state on /patch/readiness
    "dump_state",
    "assistant_mode",
    "extract_mode",
    "assistant_usage",
    "style_guide",  # no screen reads it here (Style guide reads /style-guide/history), and it was most of each read
}

# One lock per project, held by import, run start, patch build, install, uninstall and dump start and finish.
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
    style_guide_source: Literal["owner", "assistant"] | None = None
    fluency_guard_standalone_honorifics: bool | None = None
    check_rereview_restores: bool | None = None
    quota_action: Literal["ask", "wait", "fallback"] | None = None
    quota_max_wait_min: int | None = Field(default=None, ge=5, le=360)
    escalate_group_size: int | None = Field(default=None, ge=1, le=ESCALATE_GROUP_MAX)
    install_method: Literal["version_dll", "krkrpatch"] | None = None
    route_review: bool | None = None
    route_explicit: bool | None = None
    routes: list[StoryRoute] | None = None  # [] clears them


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


def project_out(ctx: ProjectContext, db: Session, project: Project, *, with_reference: bool = True) -> dict:
    job = latest_pipeline_job(db)
    columns = {c.key: getattr(project, c.key) for c in Project.__table__.columns if c.key not in _HIDDEN_COLUMNS}
    last_run = None
    if job:
        last_run = {"id": job.id, "status": job.status, "created_at": job.created_at, "finished_at": job.finished_at}
    extracted = full_extracted(ctx.dir, project.extracted_dir)
    return {
        **columns,
        "extracted_dir": str(extracted) if extracted else None,
        "progress": progress(db),
        "last_run": last_run,
        "pending_proposals": pending_proposal_count(db),
        **({"reference_waiting": reference_waiting(db)} if with_reference else {}),
        "reads_ks": project.engine == "kirikiri"
        and db.query(ScriptFile.id).filter(~func.lower(ScriptFile.relative_path).endswith(".scn")).first() is not None,
    }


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

    def counted(project: Project) -> dict:
        ctx = open_project(settings, project.id)
        with ctx.Session() as db:
            return project_out(ctx, db, project, with_reference=False)

    # Each project is its own database, and SQLite counts outside Python's lock, so threads do help here.
    with ThreadPoolExecutor(LIST_THREADS) as pool:
        return list(pool.map(counted, list_projects(settings)))


@router.post("", status_code=201, dependencies=[Depends(require_host_action)])
def create(body: ProjectIn, request: Request) -> dict:
    settings = request.app.state.settings
    game_path = Path(body.game_path)
    extracted_dir = Path(body.extracted_dir) if body.extracted_dir else None
    game_exe = body.game_exe or None
    adapter = _checked_adapter(settings, game_path, extracted_dir, game_exe)
    ctx = create_project(
        settings, title=body.title, game_path=game_path, extracted_dir=extracted_dir, game_exe=game_exe,
        engine=adapter.engine_name(),
    )
    with ctx.Session() as db:
        return project_out(ctx, db, _project(db, ctx))


@router.get("/{slug}")
def get_one(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        return project_out(ctx, db, _project(db, ctx))


def _ks_texts(source: Path, config: ParserConfig) -> tuple[list[str], int]:
    """The decoded `.ks` scripts staged in source/ that the parser can read, and how many it cannot."""
    texts, skipped = [], 0
    for path in sorted(p for p in source.rglob("*") if p.suffix.lower() == ".ks" and p.is_file()):
        try:
            text, _ = decode_script(path.read_bytes())
            parse(text, config)
        except (NotText, ParseError, OSError):
            skipped += 1
            continue
        texts.append(text)
    return texts, skipped


@router.get("/{slug}/speakers/detect")
def detect_speakers_again(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    """What the first import would decide for the speaker convention, read from source/. Writes nothing."""
    with ctx.Session() as db:
        project = _project(db, ctx)
        engine, stored, config = project.engine, dict(project.parser_config), parser_config(project)
    answer = {"applies": False, "keys": {}, "messages": 0, "named": 0, "names": 0, "summary": "", "skipped": 0,
              "reason": None}
    if engine != "kirikiri":
        return {**answer, "reason": "this game's engine has no .ks scripts"}
    if any(key in stored for key in SPEAKER_KEYS):  # present with any value, null included: the owner chose
        return {**answer, "reason": "set by hand"}
    texts, skipped = _ks_texts(ctx.dir / "source", config)
    if not texts:
        return {**answer, "skipped": skipped, "reason": "no .ks scripts in the project's source"}
    finding = detect_speakers(texts, config)
    return {**answer, **asdict(finding), "applies": True, "skipped": skipped}


@router.get("/{slug}/routes/suggest")
def suggest_story_routes(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    """The routes the script names, the jumps between the scripts and their speakers suggest. Writes nothing."""
    source = ctx.dir / "source"
    with ctx.Session() as db:
        engine = _project(db, ctx).engine
        live = and_(Line.file_id == ScriptFile.id, Line.status != ORPHANED)
        rows = (db.query(ScriptFile.id, ScriptFile.relative_path, func.count(Line.id))
                .outerjoin(Line, live).group_by(ScriptFile.id))
        scripts = [(i, path, lines) for i, path, lines in rows]
        speakers = _lines_by_speaker(db)
    paths = {i: path for i, path, _ in scripts}
    if engine == "yuris":  # its scripts are only numbers, and the game keeps their names in a list
        names = names_in_game(source, engine, paths)
        named = [(i, names[i], lines) for i, _, lines in scripts]
        scripts = [script for script in named if not script[1].endswith(".yst")]  # the engine's own
        links = script_flow.read_flow(source, {i: paths[i] for i, _, _ in scripts})
    elif engine == "siglus":
        links = scene_flow.read_flow(source, paths)
    else:
        links = read_links(source, paths)
    flow = root_flow.read_flow(dump_dir(ctx) / root_flow.FLOW_DIR, paths) if engine == "bgi" else None
    return {"routes": suggest_routes(scripts, links, speakers, flow)}


def _lines_by_speaker(db: Session) -> dict[int, dict[str, int]]:
    """{script: {name: lines}}, by the character's English given name where there is one."""
    names = {c.id: c.given_en or c.name_en or c.name_jp for c in db.query(Character)}
    spoken: dict[int, dict[str, int]] = {}
    rows = (db.query(Line.file_id, Line.character_id, Line.speaker_raw, func.count(Line.id))
            .filter(Line.status != ORPHANED, Line.speaker_raw.is_not(None))
            .group_by(Line.file_id, Line.character_id, Line.speaker_raw))
    for script, character, tag, lines in rows:
        if name := names.get(character) or tag.strip():
            in_script = spoken.setdefault(script, {})
            in_script[name] = in_script.get(name, 0) + lines
    return spoken


@router.delete("/{slug}", status_code=204, dependencies=[Depends(require_host_action)])
def delete_project(request: Request, ctx: ProjectContext = Depends(project_ctx)) -> None:
    with _project_lock(ctx):
        turns = request.app.state.assistant_turns
        if turns.running(ctx.slug) or turns.winding_down(ctx.slug) or has_active_try(ctx.slug) or has_active_check(ctx.slug):
            raise HTTPException(status_code=409, detail='an assistant, a prompt try or a Link routes check is still running')
        if ctx.dir.is_symlink() or ctx.dir.is_junction():
            raise HTTPException(status_code=409, detail='project workspace is a link')
        with ctx.Session() as db:
            project = _project(db, ctx)
            live = or_(Job.status.in_(INTERRUPTED_STATUSES), and_(Job.status == 'cancelled', Job.finished_at.is_(None)))
            if db.query(Job.id).filter(live).first():
                raise HTTPException(status_code=409, detail='a job is still running or stopping')
            if project.dump_state is not None:
                raise HTTPException(status_code=409, detail='finish Dump by playing before deleting the project')
            game, extracted = Path(project.game_path), full_extracted(ctx.dir, project.extracted_dir)
            for path in (game, extracted):
                if path:
                    folder, workspace = path.resolve(), ctx.dir.resolve()
                    dump = ctx.dir / 'dump'
                    if (path == extracted and path != game
                            and path.absolute() == dump.absolute()
                            and not dump.is_symlink() and not dump.is_junction()):
                        continue
                    if folder.is_relative_to(workspace) or workspace.is_relative_to(folder):
                        raise HTTPException(status_code=409, detail='game or extracted folder overlaps the workspace')
        close_db(ctx.dir / 'project.db')
        try:
            # Keep the database until all other contents are gone, so a failed cleanup remains visible and retryable.
            database_files = {'project.db', 'project.db-wal', 'project.db-shm'}
            for entry in ctx.dir.iterdir():
                if entry.name in database_files:
                    continue
                if entry.is_symlink():
                    entry.unlink()
                elif entry.is_junction():
                    os.rmdir(entry)
                elif entry.is_dir():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()
            for name in ('project.db-wal', 'project.db-shm', 'project.db'):
                (ctx.dir / name).unlink(missing_ok=True)
            ctx.dir.rmdir()
        except OSError as exc:
            raise HTTPException(status_code=500, detail=f'could not delete project workspace: {exc}') from exc


@router.patch("/{slug}")
def update(body: ProjectPatch, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    changes = body.model_dump(exclude_none=True)
    guide_source = changes.pop("style_guide_source", None)
    if "parser_config" in changes:
        try:
            ParserConfig.from_dict(changes["parser_config"])
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from None
    with ctx.Session() as db, ExitStack() as locks:
        project = _locked_project(db, ctx) if "parser_config" in changes else _project(db, ctx)
        holds_lock = False
        if "parser_config" in changes:
            config = ParserConfig.from_dict(changes["parser_config"])
            old_config = parser_config(project)
            if (config.semantic_macros, masking_context_key(config)) != (
                old_config.semantic_macros, masking_context_key(old_config)
            ):
                locks.enter_context(_project_lock(ctx))
                holds_lock = True
                _refuse_semantic_activity(db, ctx)
                _check_semantic_engine(config, project.engine)
                if config.semantic_macros:
                    rows = db.query(Line, ScriptFile.relative_path).join(ScriptFile).filter(
                        Line.status != ORPHANED, Line.line_type.in_(("dialogue", "narration")))
                    for line, path in rows:
                        _check_collision(line.source_raw, config, path, line.ordinal)
        if "install_method" in changes and changes["install_method"] != project.install_method:
            if not holds_lock:  # the route takes the non-blocking project lock once
                locks.enter_context(_project_lock(ctx))
                db.refresh(project)  # read installed/dump state as written under the lock
            _check_install_method(project, changes["install_method"])
        if body.routes is not None:
            try:
                check_routes(body.routes, {i for (i,) in db.query(ScriptFile.id)})
            except ValueError as e:
                raise HTTPException(status_code=422, detail=str(e)) from None
        old_cpl = project.chars_per_line
        old_lpb = project.lines_per_box
        for key, value in changes.items():
            setattr(project, key, value)
        if "style_guide" in changes:
            record_version(db, project.style_guide, event="edit", source=guide_source or "owner")
        box_changed = (
            ("chars_per_line" in changes and project.chars_per_line != old_cpl)
            or ("lines_per_box" in changes and project.lines_per_box != old_lpb)
        )
        if "parser_config" in changes:  # QC depends on the tag classes, and changing them needs no re-import
            recheck_lines(db, translated_lines(db), "parser settings")
        elif box_changed:
            recheck_lines(db, translated_lines(db), "box settings")
        db.commit()
        return project_out(ctx, db, project)


@router.patch("/{slug}/game", dependencies=[Depends(require_host_action)])
def update_game(body: GamePatch, request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    def state(project: Project) -> tuple:
        return (project.game_path, project.extracted_dir, project.game_exe, project.engine,
                project.installed_patch_name, project.dump_state, project.parser_config)

    with ctx.Session() as db, ExitStack() as locks:
        # Detection can walk the whole game tree, so it runs before the SQLite write lock; a change made meanwhile
        # is refused below rather than overwritten.
        project = _project(db, ctx)
        seen = state(project)
        fields = {"game_path": project.game_path, "extracted_dir": full_extracted(ctx.dir, project.extracted_dir),
                  "game_exe": project.game_exe}
        fields |= {key: value or None for key, value in body.model_dump(exclude_unset=True).items()}
        if fields["game_path"] is None:
            raise HTTPException(status_code=422, detail="game_path cannot be empty")
        if project.dump_state is not None and Path(fields["game_path"]) != Path(project.game_path):
            raise HTTPException(status_code=409, detail="finish the dump before changing the game folder")
        # The patch stays in the old folder, and uninstall would look for it in the new one and forget it.
        if project.installed_patch_name is not None and Path(fields["game_path"]) != Path(project.game_path):
            raise HTTPException(status_code=409, detail="uninstall the patch before changing the game folder")
        # KrkrPatch.json names the exe; a changed exe would leave it stale.
        if project.installed_patch_name == krkrpatch.RECORD_NAME and (
            (Path(fields["game_exe"]) if fields["game_exe"] else None)
            != (Path(project.game_exe) if project.game_exe else None)
        ):
            raise HTTPException(status_code=409, detail="uninstall the patch before changing the game exe")
        extracted_dir = Path(fields["extracted_dir"]) if fields["extracted_dir"] else None
        adapter = _checked_adapter(
            request.app.state.settings, Path(fields["game_path"]), extracted_dir, fields["game_exe"]
        )
        project = _locked_project(db, ctx)
        if state(project) != seen:
            raise HTTPException(status_code=409, detail="the project changed while the game folder was checked; try again")
        if project.parser_config.get("semantic_macros"):
            _check_semantic_engine(parser_config(project), adapter.engine_name())
        # An engine change alters the macro policy; a folder change would strand a patch an Install is copying.
        if adapter.engine_name() != project.engine or Path(fields["game_path"]) != Path(project.game_path):
            locks.enter_context(_project_lock(ctx))
        for key, value in {**fields, "extracted_dir": stored_extracted(ctx.dir, extracted_dir)}.items():
            setattr(project, key, value)
        project.engine = adapter.engine_name()  # a project pointed at a different game follows its engine
        db.commit()
        return project_out(ctx, db, project)


@router.post("/{slug}/import")
def import_scripts(body: ImportIn, request: Request, ctx: ProjectContext = Depends(project_ctx)):
    try:
        return run_import(ctx, request.app.state.settings, body.encrypted)
    except Exception as e:
        if (error := import_error_body(e)) is None:
            raise
        return JSONResponse(error[1], status_code=error[0])


def run_import(
    ctx: ProjectContext,
    settings: Settings,
    encrypted: bool | None,
    *,
    except_job_id: int | None = None,
    on_event: Callable[[dict], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    """The import under the project lock (409 BUSY while it is held). `except_job_id` is a job that runs the import
    itself, so it does not count as one the import must wait for. `on_event`/`cancelled` are the streamed import job's
    hooks (Hibiki, CatSystem2, NScripter2, TyranoScript); other engines ignore them."""
    with _project_lock(ctx):
        return _import(ctx, settings, encrypted, except_job_id, on_event=on_event, cancelled=cancelled)


def file_error(e: OSError) -> str:
    """What the system said and about which file, without the `[Errno 2]` and doubled backslashes of `str(e)`."""
    if not e.strerror:
        return str(e)
    files = " -> ".join(str(name) for name in (e.filename, e.filename2) if name is not None)
    return f"{e.strerror}: {files}" if files else e.strerror


def import_error_body(e: Exception) -> tuple[int, dict] | None:
    """The status and body the import route answers an import's own failure with; None for any other exception."""
    match e:
        case NeedsEncryptionAnswer():
            return 409, {"detail": "needs_encryption_answer"}
        case NeedsExtraction():
            return 409, {"detail": "needs_extraction", "message": NEEDS_EXTRACTION_MESSAGE}
        case EncryptedArchive():
            return 409, {"detail": "encrypted", "message": ENCRYPTED_MESSAGE}
        case ImportFailed():  # line_no 0 means no line: the failure is about a whole script, archive or folder
            line = e.line_no or None
            body = {"detail": "parse_error", "file": e.relative_path, "line": line, "reason": e.reason}
            if e.events:
                body["events"] = e.events
            return 422, body
        case ToolMissing():
            return 424, {"detail": str(e)}
        case OSError():  # unreadable game files, a full disk, a tool that cannot run on this OS
            return 422, {"detail": f"import could not read or write files: {file_error(e)}"}
    return None


def _import_lock(folder: Path) -> threading.Lock:
    with _import_locks_guard:
        return _import_locks.setdefault(folder, threading.Lock())


@contextmanager
def _project_lock(ctx: ProjectContext) -> Iterator[None]:
    """Only one of import, run start, build, install, uninstall or a dump step at a time: two installs would both
    pick a free name and leave one copy of our patch untracked, and a build must not read source/ mid-import."""
    lock = _import_lock(ctx.dir)
    if not lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail=BUSY)
    try:
        yield
    finally:
        lock.release()


def _import(
    ctx: ProjectContext,
    settings: Settings,
    encrypted: bool | None,
    except_job_id: int | None,
    *,
    on_event: Callable[[dict], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    """Spec 4.2 step 4: the adapter stages into source.new/; the DB changes commit in one transaction;
    only then does source.new/ replace source/. Any failure before that leaves the DB and source/ as they were."""
    with ctx.Session() as db:
        project = _project(db, ctx)
        _refuse_if_job_active(db, except_job_id)
        game_path = Path(project.game_path)
        extracted_dir = full_extracted(ctx.dir, project.extracted_dir)
        adapter = _checked_adapter(settings, game_path, extracted_dir, project.game_exe)
        if project.parser_config.get("semantic_macros"):
            _check_semantic_engine(parser_config(project), adapter.engine_name())
        project.engine = adapter.engine_name()  # detection wins: the row follows the game folder, not the reverse
        # Only while the file is still ours: an updater may have replaced it with an official patch of that name.
        name = project.installed_patch_name
        if name == krkrpatch.RECORD_NAME:  # four files are ours; only patch.xp3 is an archive the import could read
            excluded = krkrpatch.our_archives(game_path, project.installed_files)
        else:
            ours = name is not None and _is_ours(game_path / name, project.installed_patch_sha256)
            excluded = frozenset([name]) if ours else frozenset()
        hooks = ({"on_event": on_event, "cancelled": cancelled, "installed_files": dict(project.installed_files or {})}
                 if isinstance(adapter, (HibikiAdapter, CatSystem2Adapter, NScripter2Adapter, TyranoScriptAdapter))
                 else {})
        result = adapter.import_scripts(game_path, extracted_dir, ctx.dir, project.parser_config, excluded, encrypted,
                                        db.query(Line.id).first() is None, **hooks)
        try:
            _refuse_if_job_active(db, except_job_id)  # a job may have been queued while the scripts were staged
            if project.parser_config.get("semantic_macros"):
                config = parser_config(project)
                for file in result.files:
                    for message in file.messages:
                        if message.line_type in ("dialogue", "narration"):
                            _check_collision(message.source_raw, config, file.relative_path, message.ordinal)
            if on_event is not None:
                on_event({
                    "id": 0,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "stage": "import",
                    "kind": "info",
                    "decision": False,
                    "message": f"saving {len(result.files)} script(s), "
                               f"{sum(len(f.messages) for f in result.files)} line(s) to the project",
                    "line_ids": [],
                    "data": {},
                })
            _refuse_unreadable(db, result)
            summary = _apply(db, project, result, adapter)
            db.commit()
        except BaseException:
            db.rollback()
            shutil.rmtree(ctx.dir / "source.new", ignore_errors=True)
            raise
    promote_source(ctx.dir)
    answer = {
        **asdict(summary),
        "needs_unencrypted_dll": result.needs_unencrypted_dll,
        "unreadable": list(result.unreadable),  # always present: an import must not look complete while dropping scenes
    }
    if result.parser_note is not None:
        answer["parser_note"] = result.parser_note
    if result.events:
        answer["events"] = result.events
    return answer


def _locked_project(db: Session, ctx: ProjectContext) -> Project:
    # Open a SQLite write transaction before reading the full config, just as _locked_line does.
    db.execute(sql_update(Project).where(Project.id == ctx.slug).values(parser_config=Project.parser_config),
               execution_options={"synchronize_session": False})
    if (project := db.get(Project, ctx.slug, populate_existing=True)) is None:
        raise HTTPException(status_code=404, detail="project not found")
    return project


def _check_install_method(project: Project, method: str) -> None:
    if method == "krkrpatch" and project.engine != "kirikiri":
        raise HTTPException(status_code=422, detail="KrkrPatch is for Kirikiri games only")
    if project.installed_patch_name is not None or project.installed_dll:
        raise HTTPException(status_code=409, detail="uninstall the patch before changing the loader")
    if project.dump_state is not None:
        raise HTTPException(status_code=409, detail="finish the dump before changing the loader")


def _check_semantic_engine(config: ParserConfig, engine: str) -> None:
    if config.semantic_macros and engine != "hibiki":
        raise HTTPException(status_code=422, detail="invalid value for parser_config key: semantic_macros (clear it before using a non-Hibiki game)")


def _check_collision(raw: str, config: ParserConfig, path: str, ordinal: int) -> None:
    if "⟪SELF" in raw:
        raise HTTPException(status_code=422, detail=f"invalid value for parser_config key: semantic_macros (reserved ⟪SELF marker in {path}, line {ordinal})")
    try:
        collisions = semantic_collisions(raw, config)
    except ParseError:
        return  # this line already waits for a re-import, and is never masked or exported until it parses

    if collisions:
        raise HTTPException(status_code=422, detail=f"invalid value for parser_config key: semantic_macros (collision in {path}, line {ordinal}: {collisions[0]})")


def _refuse_semantic_activity(db: Session, ctx: ProjectContext) -> None:
    if db.query(Job.id).filter(or_(Job.status.in_((*INTERRUPTED_STATUSES, "stopping")),
                                   and_(Job.status == "cancelled", Job.finished_at.is_(None)))).first():
        raise HTTPException(status_code=409, detail="stop the active job before changing semantic_macros")
    if has_active_try(ctx.slug):
        raise HTTPException(status_code=409, detail="stop the active Prompt Studio try before changing semantic_macros")


def _refuse_if_job_active(db: Session, except_job_id: int | None = None) -> None:
    """A running job could write translations into lines this import moves or orphans.
    With no except_job_id, `Job.id != None` is IS NOT NULL, so every job counts."""
    if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES), Job.id != except_job_id).first():
        raise HTTPException(
            status_code=409, detail="a job is queued, running or paused; stop it or let it finish before importing"
        )


def _refuse_unreadable(db: Session, result: ImportResult) -> None:
    """`apply_import` orphans every line of a file the result lacks, and orphans are never matched again: a script
    that could not be read must stop the import while the project has lines from it."""
    query = db.query(ScriptFile.relative_path).join(Line, Line.file_id == ScriptFile.id)
    with_lines = {_file_key(path) for (path,) in query.filter(Line.status != ORPHANED).distinct()}
    for rel, reason in result.unreadable_reasons.items():
        if _file_key(rel) in with_lines:
            raise ImportFailed(rel, 0, f"{reason}. The project has lines from this script, so nothing was imported.")


def _apply(db: Session, project: Project, result: ImportResult, adapter: EngineAdapter) -> ImportSummary:
    """Flushes, never commits. Stores the keys the import found, and re-runs QC on the translated lines whose source text
    or font size changed, or that the game's own symbols now make storable or unstorable."""
    translated = translated_lines(db)
    # A changed font size changes the box a line is checked against only when the game's default size is set.
    # Read from the raw dict: a stored config with a key ParserConfig does not know must not fail the import.
    sized = (project.parser_config or {}).get("bgi_default_font_size") is not None

    config = {**(project.parser_config or {}), **result.parser_keys}
    symbols, new_symbols = ((adapter.game_symbols(project.parser_config or {}), adapter.game_symbols(config))
                            if result.parser_keys else ("", ""))

    symbols_changed = symbols != new_symbols

    def state(line: Line, symbols: str) -> tuple:
        # Of the Japanese too: QC asks for a heart only where the game can store the one in the source.
        refused = [unstorable(text, symbols) for text in (line.source_raw, line.translation)] if symbols_changed else None
        return (line.source_raw, line.font_size if sized else None, refused)

    old_state = {line.id: state(line, symbols) for line in translated}
    if result.parser_keys:
        project.parser_config = config  # before any QC below, which judges with it
    summary = apply_import(db, result)  # updates these same session objects in place
    resolve_speakers(db)  # a re-import can change speaker_raw, and new lines start with none
    project.needs_unencrypted_dll = result.needs_unencrypted_dll
    # The row must name the engine the import actually read, or build and install pick the wrong adapter.
    project.engine = adapter.engine_name()
    changed = [line for line in translated if line.status != ORPHANED and state(line, new_symbols) != old_state[line.id]]
    recheck_lines(db, changed, "re-import")
    return summary
