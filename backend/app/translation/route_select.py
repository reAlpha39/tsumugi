"""Which lines of a run Route review reads, and which ones it leaves to Review, Re-review and Escalate."""

from itertools import groupby

from sqlalchemy.orm import Session

from app.db.models import AiResponse, Job, Line, ScriptFile
from app.importer import ORPHANED
from app.translation.escalate import select_escalate_lines
from app.translation.explicit import GuardRow, kept_out
from app.translation.repeats import held_lines
from app.translation.review import select_review_lines


def route_line_ids(db: Session, job: Job) -> frozenset[int]:
    """The live lines of the run's routes that are not kept from Codex, whatever their status or the run's scope.
    Judged without their English, so a line stays in its group from the start of the run to the end."""
    options = job.options or {}
    scripts = {script for route in options.get("routes") or [] for script in route["scripts"]}
    if not scripts:
        return frozenset()
    rows = (
        db.query(ScriptFile.relative_path, Line.id, Line.speaker_raw, Line.source_raw)
        .join(Line, Line.file_id == ScriptFile.id)
        .filter(ScriptFile.id.in_(scripts), Line.status != ORPHANED)
        .order_by(Line.file_id, Line.ordinal)
        .all()
    )
    ids = frozenset(row.id for row in rows)
    if not options.get("route_guard", True):  # a run that does not say counts as guarded
        return ids
    return ids.difference(*(
        kept_out(path, [GuardRow(row.id, row.speaker_raw, row.source_raw, None) for row in script])
        for path, script in groupby(rows, key=lambda row: row.relative_path)
    ))


def _answered(db: Session, job: Job, ids: frozenset[int], stage: str) -> frozenset[int]:
    """The lines among `ids` with an answer of the stage from this job. "blocked" is Escalate's row for a refusal."""
    if not ids:
        return ids
    rows = db.query(AiResponse.line_id).filter(
        AiResponse.job_id == job.id, AiResponse.stage == stage, AiResponse.action != "blocked"
    )
    return ids.intersection(line_id for (line_id,) in rows)


def select_route_lines(db: Session, job: Job) -> list[Line]:
    """The route lines Review or Escalate would take now, in file and position order, without the copies of repeated
    scenes, which get their English when the run ends."""
    ids = route_line_ids(db, job)
    if not ids:
        return []
    scope, options = job.scope or {}, job.options or {}
    held = held_lines(db, scope) if options.get("pipeline") else {}
    # by id, because Review and Escalate both take an unreviewed line that fails QC
    taken = {
        line.id: line
        for select in (select_review_lines, select_escalate_lines)
        for line in select(db, scope, options)[0]
        if line.id in ids and line.id not in held
    }
    return sorted(taken.values(), key=lambda line: (line.file_id, line.ordinal))


def unread_route_lines(db: Session, job: Job) -> list[Line]:
    """The route lines that still need a first Review: Review would take them and nothing reviewed them in this run
    ("review again" would take the ones already read, too). One that fails QC is left to Escalate."""
    ids = route_line_ids(db, job)
    ids -= _answered(db, job, ids, "review")
    if not ids:
        return []
    lines, _ = select_review_lines(db, job.scope or {}, job.options or {})
    return [line for line in lines if line.id in ids and line.qc_status == "clean"]


def settled_in_run(db: Session, job: Job) -> frozenset[int]:
    """The route lines a closing message answered in this run: Escalate passes them, "escalate again" or not."""
    return _answered(db, job, route_line_ids(db, job), "escalate")
