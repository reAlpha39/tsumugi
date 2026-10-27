"""Review stage selection and request building (M3a)."""

import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AiResponse, Line, Project, PromptTemplate
from app.engines.kirikiri.ks_parser import ParserConfig
from app.projects import parser_config
from app.queries import needs_review_filter
from app.translation.chunker import _parses, build_context, format_context, with_history
from app.translation.names import EMPTY, characters_block, glossary_block
from app.translation.prompt import LANG_NAMES, render
from app.translation.runners import ChunkRequest


def select_review_lines(
    db: Session,
    scope: dict,
    options: dict,
    *,
    repaired_in_job: int | None = None,
) -> tuple[list[Line], int]:
    """Selects drafted lines (and accepted lines if options["review_accepted"]) with a translation,
    holding no flags, that still need review, inside scope["file_ids"] when given, whose source parses.
    repaired_in_job limits to lines with a 'fixed' autofix AiResponse in that job.
    Returns (lines, skipped_unparseable_count)."""
    statuses = ["drafted"]
    if options.get("review_accepted"):
        statuses.append("accepted")

    query = db.query(Line).filter(
        Line.status.in_(statuses),
        Line.translation.isnot(None),
        func.coalesce(func.json_array_length(Line.flags), 0) == 0,
    )
    if not options.get("review_again"):
        query = query.filter(needs_review_filter())
    if (file_ids := scope.get("file_ids")) is not None:
        query = query.filter(Line.file_id.in_(file_ids))
    if repaired_in_job is not None:
        fixed_in_job = (
            select(AiResponse.line_id)
            .where(
                AiResponse.job_id == repaired_in_job,
                AiResponse.stage == "autofix",
                AiResponse.action == "fixed",
            )
        )
        query = query.filter(Line.id.in_(fixed_in_job))

    candidates = query.order_by(Line.file_id, Line.ordinal).all()
    project = db.query(Project).one()
    config = parser_config(project)
    lines = [line for line in candidates if _parses(line, config)]
    return lines, len(candidates) - len(lines)


def build_review_request(
    db: Session,
    project: Project,
    chunk: list[Line],
    config: ParserConfig,
    *,
    history_lines: int | None = None,
    characters: bool = True,
) -> ChunkRequest:
    """Renders the oldest active review template with the chunk lines, history, preview, characters and glossary.
    history_lines and characters can shorten the prompt as part of the retry ladder."""
    templates = db.query(PromptTemplate).filter_by(stage="review", is_active=True).order_by(PromptTemplate.id)
    template = templates.limit(1).one()

    context = build_context(db, chunk, config)
    if history_lines is not None:
        context = with_history(context, history_lines)

    characters_text = characters_block(db, context) if characters else EMPTY
    glossary_text = glossary_block(db, context)

    lines_data = [
        {
            "id": str(cl.id),
            "speaker": cl.speaker,
            "text": cl.source,
            "draft": cl.translation or "",
        }
        for cl in context.lines
    ]

    values = {
        "source_lang": LANG_NAMES.get(project.source_lang, project.source_lang),
        "target_lang": LANG_NAMES.get(project.target_lang, project.target_lang),
        "style_guide": project.style_guide or "",
        "characters": characters_text,
        "glossary": glossary_text,
        "history": format_context(context.history, with_translation=True),
        "preview": format_context(context.preview, with_translation=False),
        "lines": json.dumps(lines_data, ensure_ascii=False),
        "box": f"{project.chars_per_line} characters per row, {project.lines_per_box} rows",
    }
    return ChunkRequest(
        system=render(template.system_prompt, values),
        user=render(template.user_prompt_template, values),
        line_ids=tuple(line.id for line in chunk),
    )
