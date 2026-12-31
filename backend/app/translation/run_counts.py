"""How many lines a run started now would have work for, per script. Too low is the worst fault (a route would look
finished while a run still sends lines of it), so a doubtful line counts."""

from collections import Counter
from collections.abc import Collection
from typing import TypedDict

from sqlalchemy import ColumnElement, false, func
from sqlalchemy.orm import Session

from app.db.models import Line, Project, ScriptFile
from app.engines.kirikiri.ks_parser import ParserConfig
from app.importer import ORPHANED
from app.projects import parser_config
from app.qc.rules import blank_source
from app.queries import needs_polish_filter, needs_review_filter
from app.translation.autofix import select_autofix_lines
from app.translation.chunker import _parses
from app.translation.escalate import select_escalate_lines

_UNFLAGGED = func.coalesce(func.json_array_length(Line.flags), 0) == 0


class ScriptCount(TypedDict):
    id: int
    left: int
    review: int
    polish: int
    both: int
    blocks: bool


def script_counts(db: Session, project: Project, skip: Collection[int] = ()) -> list[ScriptCount]:
    """Every script by id, also those with nothing to do. Read-through leaves the scripts in `skip` out,
    so they hold no later route back."""
    config = parser_config(project)
    slots = project.stage_runners or {}
    untranslated = _untranslated(db, config)
    clean = _clean_drafts(db)
    taken = Counter(_taken_drafts(db, project, config, skip).values())
    accepted = _needing(db, slots, config, Line.status == "accepted")
    review = Counter(file_id for file_id, needs_review, _ in accepted.values() if needs_review)
    polish = Counter(file_id for file_id, _, needs_polish in accepted.values() if needs_polish)
    both = Counter(file_id for file_id, _, _ in accepted.values())
    blocked = untranslated.keys() - _scripts_in_english(db)
    return [
        ScriptCount(
            id=i, left=untranslated[i] + clean.get(i, 0) + taken[i], review=review[i], polish=polish[i],
            both=both[i], blocks=i in blocked and i not in skip,
        )
        for (i,) in db.query(ScriptFile.id).order_by(ScriptFile.id)
    ]


def _untranslated(db: Session, config: ParserConfig) -> Counter[int]:
    """The lines Draft takes; one with no text too."""
    rows = db.query(Line.file_id, Line.source_raw).filter(Line.status == "untranslated")
    return Counter(row.file_id for row in rows if _parses(row, config))


def _clean_drafts(db: Session) -> dict[int, int]:
    """Waiting for a stage or only to be accepted. accept_clean does not parse the source, so nothing is left out."""
    query = db.query(Line.file_id, func.count()).filter(Line.status == "drafted", Line.qc_status == "clean", _UNFLAGGED)
    return dict(query.group_by(Line.file_id).all())


def _taken_drafts(db: Session, project: Project, config: ParserConfig, skip: Collection[int]) -> dict[int, int]:
    """The flagged or failing drafts some stage still takes, as {line id: script id}."""
    slots = project.stage_runners or {}
    lines = [*select_autofix_lines(db, {})[0], *_escalated(db, project, skip)]
    taken = {line.id: line.file_id for line in lines}
    # flagged lines are not Review's or Fluency's, so only the failing ones are left to ask about
    failing = _needing(db, slots, config, Line.status == "drafted", Line.qc_status != "clean")
    return taken | {line_id: file_id for line_id, (file_id, _, _) in failing.items()}


def _escalated(db: Session, project: Project, skip: Collection[int]) -> list[Line]:
    """What Escalate takes, or with it off what Read-through reads of the same lines: those in a route."""
    if (project.stage_runners or {}).get("escalate"):
        return select_escalate_lines(db, {}, {})[0]
    if not project.route_review:
        return []
    scripts = [script for route in project.routes or [] for script in route["scripts"] if script not in skip]
    return select_escalate_lines(db, {"file_ids": scripts}, {})[0]


def _needing(
    db: Session, slots: dict, config: ParserConfig, *where: ColumnElement[bool]
) -> dict[int, tuple[int, bool, bool]]:
    """The unflagged translated lines Review or Fluency still takes among `where`, as
    {line id: (script id, Review takes it, Fluency takes it)}. A stage with no runner takes none. Each needs filter is
    asked for once: its subqueries are what costs."""
    review = needs_review_filter() if slots.get("review") else false()
    polish = needs_polish_filter() if slots.get("fluency") else false()
    if not (slots.get("review") or slots.get("fluency")):
        return {}
    rows = db.query(
        Line.id, Line.file_id, Line.source_raw, review.label("review"), polish.label("polish")
    ).filter(Line.translation.is_not(None), _UNFLAGGED, *where)
    return {
        row.id: (row.file_id, bool(row.review), bool(row.polish))
        for row in rows
        if (row.review or row.polish) and not blank_source(row.source_raw) and _parses(row, config)
    }


def _scripts_in_english(db: Session) -> set[int]:
    query = db.query(Line.file_id).filter(Line.status != ORPHANED, Line.translation.is_not(None)).distinct()
    return {file_id for (file_id,) in query}
