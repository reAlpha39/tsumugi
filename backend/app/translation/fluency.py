"""Fluency stage selection, prompt building, and reply handling (M3b)."""

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import Line, Project
from app.projects import parser_config
from app.queries import needs_polish_filter
from app.translation.chunker import _parses


def select_fluency_lines(
    db: Session,
    scope: dict,
    options: dict,
) -> tuple[list[Line], int]:
    """Selects drafted lines (and accepted lines if options["fluency_accepted"]) with a translation,
    holding no flags, that still need polish, inside scope["file_ids"] when given, whose source parses.
    Returns (lines, skipped_unparseable_count)."""
    statuses = ["drafted"]
    if options.get("fluency_accepted"):
        statuses.append("accepted")

    query = db.query(Line).filter(
        Line.status.in_(statuses),
        Line.translation.isnot(None),
        func.coalesce(func.json_array_length(Line.flags), 0) == 0,
    )
    if not options.get("fluency_again"):
        query = query.filter(needs_polish_filter())
    if (file_ids := scope.get("file_ids")) is not None:
        query = query.filter(Line.file_id.in_(file_ids))

    candidates = query.order_by(Line.file_id, Line.ordinal).all()
    project = db.query(Project).one()
    config = parser_config(project)
    lines = [line for line in candidates if _parses(line, config)]
    return lines, len(candidates) - len(lines)
