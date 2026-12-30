"""What the Patch page and Overview say about the patch on disk. `patching` must not import this module."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.build_policy import (build_policy_matches, is_building, project_policy, read_errors_left_out,
                              read_export_digest, read_font_lowered)
from app.core.config import Settings
from app.db.models import Line, Project, Revision
from app.engines.archive_swap import BACKUP_SUFFIX
from app.engines.kirikiri import krkrpatch
from app.importer import ORPHANED
from app.patching import EXPORTED_STATUSES, export_digest, patch_path
from app.queries import needs_you_filter


def built_time(project: Project, patch_file: Path) -> datetime:
    if project.patch_built_at is not None:
        return project.patch_built_at
    return datetime.fromtimestamp(patch_file.stat().st_mtime, UTC)  # a build older than the saved time


def build_state(db: Session, patch_file: Path) -> Literal["not_built", "stale", "current"]:
    build_dir = patch_file.parent
    # a loose-script export makes the patch folder before its tool runs, so the folder alone proves nothing
    if not patch_file.exists() or is_building(build_dir):
        return "not_built"
    project = db.scalars(select(Project)).one()
    mapping, masking_context = project_policy(project)
    if not build_policy_matches(build_dir, engine=project.engine, mapping=mapping,
                                masking_context=masking_context, built_at=project.patch_built_at):
        return "stale"
    digest = read_export_digest(build_dir)
    if digest is not None:
        return "current" if digest == export_digest(db, project) else "stale"
    newest = db.scalar(select(Revision.created_at).order_by(Revision.id.desc()).limit(1))
    return "stale" if newest is not None and newest > built_time(project, patch_file) else "current"


def ships(db: Session) -> dict[str, int]:
    """What a build would take now: each live line counts once, under the first rule that fits."""
    rules = {
        "errors": Line.qc_status == "error",
        "untranslated": or_(Line.translation.is_(None), Line.status.not_in(EXPORTED_STATUSES)),
        "triage": needs_you_filter(db),
        "accepted": Line.status == "accepted",
        "approved": Line.status == "approved",
        "edited": Line.status == "reviewed",
        "drafted": Line.status == "drafted",
    }
    first = case(*((rule, name) for name, rule in rules.items())).label("first")  # asks each rule once per line
    query = select(first, func.count()).select_from(Line).where(Line.status != ORPHANED).group_by("first")
    found = {name: n for name, n in db.execute(query)}
    counts = {name: found.get(name, 0) for name in rules}
    return counts | {"english": sum(n for key, n in counts.items() if key not in ("errors", "untranslated"))}


def install_state(project: Project) -> Literal["none", "installed", "older"]:
    if not project.installed_patch_name:
        return "none"
    older = project.installed_built_at is not None and project.installed_built_at != project.patch_built_at
    return "older" if older else "installed"


def _installed_name(project: Project) -> str | None:
    if project.installed_patch_name == krkrpatch.RECORD_NAME:
        return "patch.xp3 (KrkrPatch)"
    if project.installed_patch_name == "advhd":  # its record names no file; the archives are the recorded keys
        return ", ".join(sorted(key for key in project.installed_files if not key.endswith(BACKUP_SUFFIX)))
    return project.installed_patch_name


def _changed_lines(db: Session, since: datetime) -> int:
    query = (select(func.count(Revision.line_id.distinct())).join(Line, Revision.line_id == Line.id)
             .where(Line.status != ORPHANED, Revision.created_at > since))
    return db.scalar(query)


def patch_facts(db: Session, build_dir: Path, settings: Settings) -> dict:
    """`ships`, `build` and `install` of the readiness reply."""
    project = db.scalars(select(Project)).one()
    patch = patch_path(build_dir, project.engine, settings)
    state = build_state(db, patch)
    built = None if state == "not_built" else built_time(project, patch)
    mapping, masking_context = project_policy(project)
    installable = patch.exists() and build_policy_matches(
        build_dir, engine=project.engine, mapping=mapping, masking_context=masking_context,
        built_at=project.patch_built_at)
    return {
        "ships": ships(db),
        "build": {
            "state": state,
            "installable": installable,
            "built_at": built and built.isoformat(),
            "changed_lines": _changed_lines(db, built) if state == "stale" else 0,
            "file": str(patch) if built else None,
            "errors_left_out": read_errors_left_out(build_dir) if built else None,
            "font_lowered": read_font_lowered(build_dir) if built else None,
        },
        "install": {
            "state": install_state(project),
            "name": _installed_name(project),
            "removable": bool(project.installed_patch_name or project.installed_dll),
            "folder": project.game_path,
            "exe": project.game_exe,
        },
    }
