"""What the Patch page and Overview say about the patch on disk. `patching` must not import this module."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.build_policy import build_policy_matches, is_building, project_policy, read_export_digest
from app.db.models import Project, Revision
from app.patching import export_digest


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
