"""Escalate stage selection (M3c)."""

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.db.models import Line, Project
from app.projects import parser_config
from app.queries import line_id_in, needs_escalation_filter
from app.translation.chunker import _parses

# The stages whose flags an Escalate keep or rewrite clears; a "spot-check" flag is the owner's and stays.
AGENT_FLAG_STAGES = ("review", "fluency", "escalate")


def select_escalate_lines(
    db: Session,
    scope: dict,
    options: dict,
) -> tuple[list[Line], int]:
    """Selects drafted lines with a translation that hold a flag or have qc_status != "clean", inside
    scope["file_ids"] when given, whose source parses, and (unless options["escalate_again"]) that
    needs_escalation_filter() accepts. Returns (lines, skipped_unparseable_count)."""
    query = db.query(Line.id).filter(
        Line.status == "drafted",
        Line.translation.isnot(None),
        or_(func.coalesce(func.json_array_length(Line.flags), 0) > 0, Line.qc_status != "clean"),
    )
    if (file_ids := scope.get("file_ids")) is not None:
        query = query.filter(Line.file_id.in_(file_ids))
    ids = [row.id for row in query]

    # The correlated filter runs only over the few flagged or failing lines, never over every line.
    candidates = db.query(Line).filter(line_id_in(ids, "escalate_candidate_ids"))
    if not options.get("escalate_again"):
        candidates = candidates.filter(needs_escalation_filter())
    candidates = candidates.order_by(Line.file_id, Line.ordinal).all()

    config = parser_config(db.query(Project).one())
    lines = [line for line in candidates if _parses(line, config)]
    return lines, len(candidates) - len(lines)
