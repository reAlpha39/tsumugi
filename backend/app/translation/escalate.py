"""Escalate stage selection and request building (M3c)."""

import json

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.semantic_macros import with_semantic_rules
from app.db.models import Line, Project
from app.glossary_forms import notes_for_lines
from app.engines.kirikiri.ks_parser import ParserConfig
from app.projects import parser_config
from app.wrap import box_for
from app.qc.rules import qc_label
from app.queries import line_id_in, needs_escalation_filter
from app.translation.agy_runner import MAX_PROMPT_CHARS
from app.translation.chunker import HISTORY_LINES, PREVIEW_LINES, ContextLine, _parses, build_context, format_context
from app.translation.earlier import restore_block
from app.translation.ladder import Step
from app.translation.names import EMPTY, characters_block, glossary_block
from app.translation.prompt import LANG_NAMES, TemplateText, active_template, render, term_rule_text
from app.translation.response_schemas import review_item, typed
from app.translation.runners import ChunkRequest

# The stages whose flags an Escalate keep or rewrite clears; a "spot-check" flag is the owner's and stays.
AGENT_FLAG_STAGES = ("review", "fluency", "escalate")
BLOCKED_KIND = "blocked"

# The wide window around the one line a call decides: its ceiling, and the normal budget floor (what Review sends).
ESCALATE_BEFORE, ESCALATE_AFTER = 150, 50
ESCALATE_MIN_BEFORE, ESCALATE_MIN_AFTER = HISTORY_LINES, PREVIEW_LINES
ESCALATE_CHUNK_SIZE = 1
# A grouped call: at most ESCALATE_GROUP_MAX lines of one file, the first to the last at most ESCALATE_GROUP_SPAN apart.
ESCALATE_GROUP_SPAN = 20
ESCALATE_GROUP_MAX = 5
ESCALATE_PROMPT_BUDGET = MAX_PROMPT_CHARS - 1_500  # margin for command-line escaping
ESCALATE_TOO_LONG = (
    "the escalate prompt is too long even with 10 lines before and 3 after; shorten the style guide or the glossary"
)
ESCALATE_STEPS: tuple[Step, ...] = (
    Step("50 lines before and 16 after", 50, True),
    Step("10 lines before and 3 after", 10, True),
    Step("10 lines before and 3 after and no characters block", 10, False),
    Step("3 lines before and 0 after", 3, True, "(Answered with 3 lines before and 0 after.)"),
    Step("no context and no characters block", 0, False, "(Answered with no context.)"),
)


def make_escalate_chunks(lines: list[Line], size: int, span: int = ESCALATE_GROUP_SPAN) -> list[list[Line]]:
    """Lines in file and position order, grouped within one file: at most `size` lines, the last at most `span`
    ordinals after the first (inclusive)."""
    groups: list[list[Line]] = []
    for line in sorted(lines, key=lambda line: (line.file_id, line.ordinal)):
        group = groups[-1] if groups else None
        if group and group[0].file_id == line.file_id and line.ordinal - group[0].ordinal <= span and len(group) < size:
            group.append(line)
        else:
            groups.append([line])
    return groups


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


def window_caps(history_lines: int | None) -> tuple[int, int]:
    """(lines before, lines after) a ladder step asks for: None is the ceiling, a step's history value n keeps
    a third of it after the line unless below the floor, where it keeps exactly n before and none after."""
    if history_lines is None:
        return ESCALATE_BEFORE, ESCALATE_AFTER
    if history_lines < ESCALATE_MIN_BEFORE:
        return history_lines, 0
    return (
        max(history_lines, ESCALATE_MIN_BEFORE),
        min(ESCALATE_AFTER, max(ESCALATE_MIN_AFTER, history_lines // 3)),
    )


def _cost(line: ContextLine) -> int:
    return len(format_context([line], with_translation=True)) + 1  # the line and the newline that joins it


def over_budget(request: ChunkRequest) -> bool:
    return request.prompt_chars > ESCALATE_PROMPT_BUDGET


def build_escalate_request(
    db: Session,
    project: Project,
    chunk: list[Line],
    config: ParserConfig,
    *,
    history_lines: int | None = None,
    characters: bool = True,
    template: TemplateText | None = None,
    judge_on: bool = False,
) -> ChunkRequest:
    """Renders the oldest active escalate template for the one line in chunk, with a wide window of its file.
    The window is up to window_caps(history_lines), then trimmed from the far end (the farthest lines before, then
    the farthest lines after, never under 10 and 3 or the requested window if smaller) until the prompt fits
    ESCALATE_PROMPT_BUDGET. The restore block (from earlier.restore_block) is part of the prompt that budget measures,
    so context is trimmed to make room for it. It never raises
    when the floor is still over budget: the caller checks over_budget()."""
    template = template or active_template(db, "escalate")
    before_cap, after_cap = window_caps(history_lines)
    context = build_context(db, chunk, config, engine=project.engine, history_lines=before_cap, preview_lines=after_cap)
    target = chunk[0]
    (target_line,) = context.lines
    term_notes = notes_for_lines(db, [target_line.id]).get(target_line.id, [])

    base = {
        "source_lang": LANG_NAMES.get(project.source_lang, project.source_lang),
        "target_lang": LANG_NAMES.get(project.target_lang, project.target_lang),
        "style_guide": project.style_guide or "",
        "characters": characters_block(db, context) if characters else EMPTY,
        "glossary": glossary_block(db, context, show_ids=judge_on),
        "box": "{} characters per row, {} rows".format(
            *box_for(project.chars_per_line, project.lines_per_box, config.bgi_default_font_size, target.font_size)
        ),
        "term_rule": term_rule_text("escalate", judge_on),
        "lines": json.dumps(
            [
                {
                    "id": str(target_line.id),
                    "speaker": target_line.speaker,
                    "text": target_line.source,
                    "draft": target_line.translation or "",
                    **({"term_notes": [{"entry": entry_id, "note": note} for entry_id, note in term_notes]} if term_notes else {}),
                    "flags": [
                        {"stage": flag.get("stage"), "author": flag.get("author"), "note": flag.get("note")}
                        for flag in target.flags or []
                        if flag.get("kind") != BLOCKED_KIND
                    ],
                    "issues": [
                        {"label": qc_label(issue), "message": issue.get("message", "")}
                        for issue in target.qc_issues or []
                    ],
                }
            ],
            ensure_ascii=False,
        ),
    }

    restored = restore_block(db, [target], config, engine=project.engine)

    def render_request(history: list[ContextLine], preview: list[ContextLine]) -> ChunkRequest:
        values = {
            **base,
            "history": format_context(history, with_translation=True),
            "preview": format_context(preview, with_translation=True),
        }
        return ChunkRequest(
            system=with_semantic_rules(render(template.system, values), config),
            user=render(template.user, values) + restored,
            line_ids=(target.id,),
            review=True,
            note_optional=True,
            window=(len(history), len(preview)),
        )

    room = ESCALATE_PROMPT_BUDGET - render_request([], []).prompt_chars
    history, preview = context.history, context.preview
    total = sum(_cost(line) for line in [*history, *preview])
    keep_before, keep_after = min(len(history), ESCALATE_MIN_BEFORE), min(len(preview), ESCALATE_MIN_AFTER)
    while total > room and len(history) > keep_before:
        total -= _cost(history[0])
        history = history[1:]
    while total > room and len(preview) > keep_after:
        total -= _cost(preview[-1])
        preview = preview[:-1]
    return typed(render_request(history, preview), review_item(restore=False, judge_on=judge_on, new_form=not judge_on))
