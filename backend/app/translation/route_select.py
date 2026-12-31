"""Which lines of a run Route review reads, and which ones it leaves to Review, Re-review and Escalate."""

from itertools import groupby

from sqlalchemy.orm import Session

from app.db.models import AiResponse, Job, Line, Project, ScriptFile
from app.importer import ORPHANED
from app.projects import parser_config
from app.qc.rules import blank_source
from app.queries import line_id_in
from app.translation.chunker import _parses, draft_statuses
from app.translation.escalate import escalate_candidates
from app.translation.explicit import GuardRow, kept_out
from app.translation.repeats import held_lines
from app.translation.review import review_candidates, select_review_lines


def _split(db: Session, job: Job) -> tuple[frozenset[int], frozenset[int]]:
    """The live lines of the run's routes, whatever their status or the run's scope: those a session may read, and those
    that stay out of it, as lines of a script the run skips or by the content guard. Judged without their English, so a
    line stays in its group from the start of the run to the end."""
    options = job.options or {}
    scripts = {script for route in options.get("routes") or [] for script in route["scripts"]}
    if not scripts:
        return frozenset(), frozenset()
    rows = (
        db.query(ScriptFile.relative_path, Line.file_id, Line.id, Line.speaker_raw, Line.source_raw)
        .join(Line, Line.file_id == ScriptFile.id)
        .filter(ScriptFile.id.in_(scripts), Line.status != ORPHANED)
        .order_by(Line.file_id, Line.ordinal)
        .all()
    )
    ids = frozenset(row.id for row in rows)
    skip = set(options.get("route_skip") or [])  # a run from before the switch skips nothing
    out = frozenset(row.id for row in rows if row.file_id in skip)
    if options.get("route_guard", True):  # a run that does not say counts as guarded
        out = out.union(*(
            kept_out(path, [GuardRow(row.id, row.speaker_raw, row.source_raw, None) for row in script])
            for path, script in groupby(rows, key=lambda row: row.relative_path)
        ))
    return ids - out, out


def route_line_ids(db: Session, job: Job) -> frozenset[int]:
    """The lines of the run's routes that a session may read: see `_split`."""
    return _split(db, job)[0]


def answered_in_run(db: Session, job: Job, ids: frozenset[int], stage: str) -> frozenset[int]:
    """The lines among `ids` with an answer of the stage from this job. "blocked" is Escalate's row for a refusal."""
    if not ids:
        return ids
    rows = db.query(AiResponse.line_id).filter(
        AiResponse.job_id == job.id, line_id_in(ids, "answered_ids", AiResponse.line_id),
        AiResponse.stage == stage, AiResponse.action != "blocked",
    )
    return frozenset(line_id for (line_id,) in rows)


def select_route_lines(db: Session, job: Job) -> tuple[list[Line], int]:
    """The route lines Review or Escalate would take now, in file and position order, and how many more there are whose
    source no longer parses, without those first Review of this run has already told of. Neither takes a copy of a
    repeated scene: it has no English until the run ends."""
    ids = route_line_ids(db, job)
    if not ids:
        return [], 0
    scope, options = job.scope or {}, job.options or {}
    reviewable = review_candidates(db, scope, options)
    # by id, because Review and Escalate both take an unreviewed line that fails QC
    taken = {line.id: line for line in (*reviewable, *escalate_candidates(db, scope, options)) if line.id in ids}
    config = parser_config(db.query(Project).one())
    lines = {line_id: line for line_id, line in taken.items() if _parses(line, config)}
    # Review counts them only when it has a line to send
    was_told = bool(((job.summary or {}).get("review") or {}).get("selected"))
    told = {line.id for line in reviewable} if was_told else set()
    skipped = len(taken.keys() - lines.keys() - told)
    return sorted(lines.values(), key=lambda line: (line.file_id, line.ordinal)), skipped


def guarded_route_lines(db: Session, job: Job) -> frozenset[int]:
    """The lines Route review would read if nothing kept them out of the session: Review or Escalate would take them
    now, or first Review of this run has already read them."""
    _, out = _split(db, job)
    if not out:
        return out
    scope, options = job.scope or {}, job.options or {}
    config = parser_config(db.query(Project).one())
    taken = (*review_candidates(db, scope, options), *escalate_candidates(db, scope, options))
    left = {line.id for line in taken if line.id in out and _parses(line, config)}
    return answered_in_run(db, job, out, "review") | left


def unread_route_lines(db: Session, job: Job) -> list[Line]:
    """The route lines that still need a first Review: Review would take them and nothing reviewed them in this run
    ("review again" would take the ones already read, too)."""
    ids = route_line_ids(db, job)
    ids -= answered_in_run(db, job, ids, "review")
    if not ids:
        return []
    lines, _ = select_review_lines(db, job.scope or {}, job.options or {})
    return [line for line in lines if line.id in ids]


def stages_with_lines(db: Session, job: Job) -> list[str]:
    """Which of Review and Route review will have lines, asked before the run starts: the lines Draft is about to
    translate and those already waiting. So the list of stages names no stage that then has nothing to do."""
    scope, options = job.scope or {}, job.options or {}
    drafts = db.query(Line.id, Line.source_raw).filter(Line.status.in_(draft_statuses(options)))
    if (file_ids := scope.get("file_ids")) is not None:
        drafts = drafts.filter(Line.file_id.in_(file_ids))
    held = held_lines(db, scope)
    to_review = {row.id: row for row in drafts if row.id not in held and not blank_source(row.source_raw)}
    to_review |= {line.id: line for line in review_candidates(db, scope, options)}
    to_read = to_review | {line.id: line for line in escalate_candidates(db, scope, options)}
    in_routes = route_line_ids(db, job)
    found = {
        "review": (line for line_id, line in to_review.items() if line_id not in in_routes),
        "route_review": (line for line_id, line in to_read.items() if line_id in in_routes),
    }
    config = parser_config(db.query(Project).one())
    return [stage for stage, lines in found.items() if any(_parses(line, config) for line in lines)]


def settled_in_run(db: Session, job: Job) -> frozenset[int]:
    """The route lines a closing message answered in this run: Escalate passes them, "escalate again" or not."""
    return answered_in_run(db, job, route_line_ids(db, job), "escalate")
