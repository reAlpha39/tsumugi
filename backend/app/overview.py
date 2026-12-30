"""The Overview page's progress, waiting, last run, reference and files sections (read-only)."""

from collections import defaultdict
from pathlib import Path

from sqlalchemy import ColumnElement, case, func, select
from sqlalchemy.orm import Session

from app.db.models import Character, GlossaryEntry, Line, Project, ScriptFile
from app.importer import ORPHANED
from app.patch_state import build_state
from app.queries import latest_pipeline_job, needs_you_filter, pending_proposal_count
from app.spot_check import current_sample, live_items, tally
from app.overview_usage import usage
from app.translation.events import event_figures

_LIVE = Line.status != ORPHANED


# The status behind each segment; a line in triage is in triage only, whatever its status.
_STATUS = {"accepted": "accepted", "approved": "approved", "edited": "reviewed", "drafted": "drafted",
           "untranslated": "untranslated"}


def _segment(db: Session) -> ColumnElement[str | None]:
    """The one segment a line counts in; group by its name, "segment". A CASE asks the Triage rule once per line, but a
    filter for each status, or the CASE itself in GROUP BY, asks it again, which took SQLite 3.50 ten times as long."""
    by_status = [(Line.status == status, name) for name, status in _STATUS.items()]
    return case((needs_you_filter(db), "triage"), *by_status).label("segment")


def _done(counts: dict[str | None, int]) -> int:
    return sum(counts.get(name, 0) for name in ("accepted", "approved", "edited"))


def progress_segments(db: Session) -> dict[str, int]:
    query = select(_segment(db), func.count()).select_from(Line).where(_LIVE).group_by("segment")
    counts = {name: n for name, n in db.execute(query)}
    shown = {name: counts.get(name, 0) for name in ("triage", *_STATUS)}
    return {"total": sum(counts.values()), **shown, "done": _done(counts)}


def _patch_item(db: Session, patch_file: Path) -> dict | None:
    if not db.scalar(select(Line.id).where(_LIVE, func.length(Line.translation) > 0).limit(1)):
        return None
    state = build_state(db, patch_file)
    return None if state == "current" else {"kind": "patch", "count": None, "reason": state}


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
    query = select(Line.file_id, _segment(db), func.count()).where(_LIVE).group_by(Line.file_id, "segment")
    by_file: defaultdict[int, dict[str | None, int]] = defaultdict(dict)
    for file_id, name, n in db.execute(query):
        by_file[file_id][name] = n
    rows = [
        {"id": fid, "path": path, "lines": sum(by_file[fid].values()), "done": _done(by_file[fid]),
         "triage": by_file[fid].get("triage", 0)}
        for fid, path in db.execute(select(ScriptFile.id, ScriptFile.relative_path))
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
