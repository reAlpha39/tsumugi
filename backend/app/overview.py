"""The Overview page's progress, waiting, last run, reference and files sections (read-only)."""

from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.build_policy import build_policy_matches, project_policy
from app.db.models import Character, GlossaryEntry, Line, Project, Revision, ScriptFile
from app.importer import ORPHANED
from app.queries import latest_pipeline_job, needs_you_filter, pending_proposal_count
from app.spot_check import current_sample, live_items, tally
from app.overview_usage import usage
from app.translation.events import event_figures

_LIVE = Line.status != ORPHANED


def _segments(db: Session) -> tuple[ColumnElement[bool], dict[str, ColumnElement[bool]]]:
    """Mutually exclusive line sets: a line in triage is in triage only, whatever its status."""
    triage = needs_you_filter(db)
    not_triage = triage.is_not(True)  # NULL-safe
    sets = {
        "triage": triage,
        "accepted": (Line.status == "accepted") & not_triage,
        "approved": (Line.status == "approved") & not_triage,
        "edited": (Line.status == "reviewed") & not_triage,
        "drafted": (Line.status == "drafted") & not_triage,
        "untranslated": (Line.status == "untranslated") & not_triage,
    }
    return triage, sets


def progress_segments(db: Session) -> dict[str, int]:
    _, sets = _segments(db)
    columns = [func.count(Line.id)] + [func.count().filter(cond) for cond in sets.values()]
    row = db.execute(select(*columns).where(_LIVE)).one()
    result = {"total": row[0], **dict(zip(sets, row[1:]))}
    return {**result, "done": result["accepted"] + result["approved"] + result["edited"]}


def _patch_item(db: Session, patch_file: Path) -> dict | None:
    if not db.scalar(select(Line.id).where(_LIVE, func.length(Line.translation) > 0).limit(1)):
        return None
    if not patch_file.exists():  # a file for Kirikiri, a folder of loose scripts for BGI
        return {"kind": "patch", "count": None, "reason": "not_built"}
    project = db.scalars(select(Project)).first()
    mapping, masking_context = project_policy(project)
    if not build_policy_matches(patch_file.parent, engine=project.engine, mapping=mapping,
                                masking_context=masking_context, built_at=project.patch_built_at):
        return {"kind": "patch", "count": None, "reason": "stale"}
    built_at = project.patch_built_at
    if built_at is None:  # a build older than the saved time
        built_at = datetime.fromtimestamp(patch_file.stat().st_mtime, UTC)
    newest = db.scalar(select(Revision.created_at).order_by(Revision.id.desc()).limit(1))
    if newest is not None and newest > built_at:
        return {"kind": "patch", "count": None, "reason": "stale"}
    return None


def waiting(db: Session, patch_file: Path) -> list[dict]:
    items = []
    triage = db.scalar(select(func.count()).where(needs_you_filter(db)))  # orphans included, as on the Triage page
    if triage:
        items.append({"kind": "triage", "count": triage, "reason": None})
    pending = pending_proposal_count(db)
    if pending:
        items.append({"kind": "reference", "count": pending, "reason": None})
    sample = current_sample(db)
    to_check = tally(live_items(db, sample))["to_check"] if sample else 0
    if to_check:
        items.append({"kind": "spot_check", "count": to_check, "reason": None})
    patch = _patch_item(db, patch_file)
    return items + [patch] if patch else items


def last_run(db: Session) -> dict | None:
    job = latest_pipeline_job(db)
    if job is None:
        return None
    figures = (job.summary or {}).get("figures")
    if figures is None:
        figures = event_figures(db, job.id)
    return {
        "id": job.id, "status": job.status, "created_at": job.created_at,
        "started_at": job.started_at, "finished_at": job.finished_at,
        "lines": sum((job.summary or {}).get("files", {}).values()),
        "tokens_in": figures.get("tokens_in"), "tokens_out": figures.get("tokens_out"),
    }


def reference(db: Session) -> dict:
    guide = db.scalar(select(Project.style_guide)) or ""
    return {
        "characters": db.scalar(select(func.count(Character.id))) or 0,
        "auto_named": db.scalar(select(func.count(Character.id)).where(Character.auto_named.is_(True))) or 0,
        "glossary": db.scalar(select(func.count(GlossaryEntry.id))) or 0,
        "style_guide_chars": len(guide),
    }


def file_rows(db: Session) -> list[dict]:
    triage, sets = _segments(db)
    done = sets["accepted"] | sets["approved"] | sets["edited"]
    query = (
        select(
            ScriptFile.id, ScriptFile.relative_path,
            func.count(Line.id), func.count().filter(Line.id.is_not(None), done),
            func.count().filter(Line.id.is_not(None), triage),
        )
        .outerjoin(Line, (Line.file_id == ScriptFile.id) & _LIVE)
        .group_by(ScriptFile.id)
    )
    rows = [
        {"id": fid, "path": path, "lines": lines, "done": n_done, "triage": n_triage}
        for fid, path, lines, n_done, n_triage in db.execute(query)
    ]
    return sorted(rows, key=lambda r: (r["triage"] == 0, r["path"]))


def build_overview(db: Session, patch_file: Path) -> dict:
    return {
        "progress": progress_segments(db),
        "usage": usage(db),
        "waiting": waiting(db, patch_file),
        "last_run": last_run(db),
        "reference": reference(db),
        "files": file_rows(db),
    }
