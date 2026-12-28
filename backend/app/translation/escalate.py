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
from app.importer import ORPHANED
from app.translation.chunker import (
    HISTORY_LINES,
    PREVIEW_LINES,
    ChunkContext,
    ContextLine,
    _parses,
    build_context,
    context_line,
    format_context,
)
from app.translation.earlier import restore_block
from app.translation.ladder import Step
from app.translation.names import EMPTY, characters_block, glossary_block
from app.translation.prompt import LANG_NAMES, TemplateText, active_template, render, stable_chars, term_rule_text
from app.translation.response_schemas import review_item, typed
from app.translation.runners import ChunkRequest

# The stages whose flags an Escalate keep or rewrite clears; a "spot-check" flag is the owner's and stays.
AGENT_FLAG_STAGES = ("review", "fluency", "escalate")
BLOCKED_KIND = "blocked"

# The wide window around the one line a call decides: its ceiling, and the normal budget floor (what Review sends).
ESCALATE_BEFORE, ESCALATE_AFTER = 150, 50
ESCALATE_MIN_BEFORE, ESCALATE_MIN_AFTER = HISTORY_LINES, PREVIEW_LINES
# A grouped call: at most ESCALATE_GROUP_MAX lines of one file, the first to the last at most ESCALATE_GROUP_SPAN apart.
ESCALATE_GROUP_SPAN = 20
ESCALATE_GROUP_MAX = 5
ESCALATE_PROMPT_BUDGET = MAX_PROMPT_CHARS - 1_500  # margin for command-line escaping
# The ceiling for a grouped call on a runner with no prompt cap, where a group keeps a single line's context.
ESCALATE_GROUP_MAX_CHARS = 60_000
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


def escalate_candidates(db: Session, scope: dict, options: dict) -> list[Line]:
    """What `select_escalate_lines` chooses from: also the lines whose source no longer parses."""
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
    return candidates.order_by(Line.file_id, Line.ordinal).all()


def select_escalate_lines(
    db: Session,
    scope: dict,
    options: dict,
) -> tuple[list[Line], int]:
    """Selects drafted lines with a translation that hold a flag or have qc_status != "clean", inside
    scope["file_ids"] when given, whose source parses, and (unless options["escalate_again"]) that
    needs_escalation_filter() accepts. Returns (lines, skipped_unparseable_count)."""
    candidates = escalate_candidates(db, scope, options)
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


def over_budget(request: ChunkRequest, limit: int = ESCALATE_PROMPT_BUDGET) -> bool:
    return request.prompt_chars > limit


def runner_prompt_cap(runner) -> int | None:
    """The most prompt characters the runner can send (agy on the command line), or None when it has no cap."""
    return getattr(runner, "prompt_cap", None)


def build_escalate_request(
    db: Session,
    project: Project,
    chunk: list[Line],
    config: ParserConfig,
    *,
    history_lines: int | None = None,
    characters: bool = True,
    template: TemplateText | None = None,
    group_template: TemplateText | None = None,
    judge_on: bool = False,
    capped: bool = True,
) -> ChunkRequest:
    """Renders the oldest active escalate template for the one line in chunk, with a wide window of its file.
    The window is up to window_caps(history_lines), then trimmed from the far end (the farthest lines before, then
    the farthest lines after, never under 10 and 3 or the requested window if smaller) until the prompt fits
    ESCALATE_PROMPT_BUDGET. The restore block (from earlier.restore_block) is part of the prompt that budget measures,
    so context is trimmed to make room for it. It never raises
    when the floor is still over budget: the caller checks over_budget().

    A chunk of two or more lines of one file is one grouped request (_build_group_request); group_template and
    capped apply to it only."""
    if len(chunk) > 1:
        return _build_group_request(
            db, project, chunk, config, history_lines=history_lines, characters=characters, template=template,
            group_template=group_template, judge_on=judge_on, capped=capped,
        )
    render_request, context = _one_line(
        db, project, chunk[0], config, history_lines=history_lines, characters=characters,
        template=template or active_template(db, "escalate"), judge_on=judge_on,
    )
    room = ESCALATE_PROMPT_BUDGET - render_request([], []).prompt_chars
    return typed(render_request(*_trim(context.history, context.preview, room)), _reply_item(judge_on))


def _one_line(db, project, target, config, *, history_lines, characters, template, judge_on):
    """(render_request(history, preview), context) for the one-line request of target."""
    before_cap, after_cap = window_caps(history_lines)
    context = build_context(db, [target], config, engine=project.engine, history_lines=before_cap, preview_lines=after_cap)
    (target_line,) = context.lines
    term_notes = notes_for_lines(db, [target_line.id]).get(target_line.id, [])
    base = {
        **_shared_values(db, project, context, characters=characters, judge_on=judge_on),
        "box": _box(project, config, target.font_size),
        "lines": json.dumps([_item(target, target_line, term_notes)], ensure_ascii=False),
    }
    restored = restore_block(db, [target], config, engine=project.engine)
    return _renderer(template, base, restored, config, (target.id,)), context


def _build_group_request(db, project, chunk, config, *, history_lines, characters, template, group_template, judge_on,
                         capped) -> ChunkRequest:
    """One view of the scene for the group: history before the first line, a span block from the first line to the
    last with each line to decide marked [#id], preview after the last. `lines` lists every target with its own box.
    History and preview are trimmed from the far ends as for one line. Capped (agy on the command line), the whole
    prompt is fitted under ESCALATE_PROMPT_BUDGET; uncapped, history and preview get the room the group's first line
    would get alone, and the span, the extra items and restore blocks come on top."""
    before_cap, after_cap = window_caps(history_lines)
    first, last = chunk[0], chunk[-1]
    context = build_context(db, chunk, config, engine=project.engine, history_lines=before_cap, preview_lines=after_cap)
    ids = {line.id for line in chunk}
    span_rows = (
        db.query(Line)
        .filter(Line.file_id == first.file_id, Line.status != ORPHANED, Line.ordinal.between(first.ordinal, last.ordinal))
        .order_by(Line.ordinal)
        .all()
    )
    span = [context_line(line, config, engine=project.engine) for line in span_rows if line.id in ids or _parses(line, config)]
    span_text = "\n".join(
        (f"[#{line.id}] " if line.id in ids else "") + format_context([line], with_translation=True) for line in span
    )
    view = ChunkContext(
        history=context.history + [line for line in span if line.id not in ids], lines=context.lines, preview=context.preview
    )
    notes = notes_for_lines(db, list(ids))
    by_id = {line.id: line for line in chunk}
    items = [
        {**_item(by_id[ctx.id], ctx, notes.get(ctx.id, [])), "box": _box(project, config, by_id[ctx.id].font_size)}
        for ctx in context.lines
    ]
    base = {
        **_shared_values(db, project, view, characters=characters, judge_on=judge_on),
        "box": _box(project, config, None),
        "lines": json.dumps(items, ensure_ascii=False),
        "span": span_text,
    }
    restored = restore_block(db, chunk, config, engine=project.engine)
    render_request = _renderer(
        group_template or active_template(db, "escalate_group"), base, restored, config, tuple(line.id for line in chunk)
    )
    if capped:
        fixed = render_request([], [])
    else:
        single, _ = _one_line(
            db, project, first, config, history_lines=history_lines, characters=characters,
            template=template or active_template(db, "escalate"), judge_on=judge_on,
        )
        fixed = single([], [])
    room = ESCALATE_PROMPT_BUDGET - fixed.prompt_chars
    return typed(render_request(*_trim(context.history, context.preview, room)), _reply_item(judge_on))


def _shared_values(db, project, context, *, characters, judge_on) -> dict:
    return {
        "source_lang": LANG_NAMES.get(project.source_lang, project.source_lang),
        "target_lang": LANG_NAMES.get(project.target_lang, project.target_lang),
        "style_guide": project.style_guide or "",
        "characters": characters_block(db, context) if characters else EMPTY,
        "glossary": glossary_block(db, context, show_ids=judge_on),
        "term_rule": term_rule_text("escalate", judge_on),
    }


def _box(project, config, font_size) -> str:
    return "{} characters per row, {} rows".format(
        *box_for(project.chars_per_line, project.lines_per_box, config.bgi_default_font_size, font_size)
    )


def _item(line: Line, masked: ContextLine, term_notes) -> dict:
    return {
        "id": str(masked.id),
        "speaker": masked.speaker,
        "text": masked.source,
        "draft": masked.translation or "",
        **({"term_notes": [{"entry": entry_id, "note": note} for entry_id, note in term_notes]} if term_notes else {}),
        "flags": [
            {"stage": flag.get("stage"), "author": flag.get("author"), "note": flag.get("note")}
            for flag in line.flags or []
            if flag.get("kind") != BLOCKED_KIND
        ],
        "issues": [{"label": qc_label(issue), "message": issue.get("message", "")} for issue in line.qc_issues or []],
    }


def _renderer(template: TemplateText, base: dict, restored: str, config: ParserConfig, line_ids: tuple[int, ...]):
    def render_request(history: list[ContextLine], preview: list[ContextLine]) -> ChunkRequest:
        values = {
            **base,
            "history": format_context(history, with_translation=True),
            "preview": format_context(preview, with_translation=True),
        }
        return ChunkRequest(
            system=with_semantic_rules(render(template.system, values), config),
            user=render(template.user, values) + restored,
            stable_chars=stable_chars(template.user, values),
            line_ids=line_ids,
            review=True,
            note_optional=True,
            window=(len(history), len(preview)),
        )

    return render_request


def _trim(history: list[ContextLine], preview: list[ContextLine], room: int) -> tuple[list[ContextLine], list[ContextLine]]:
    """Drops the farthest lines before, then the farthest after, until history and preview fit room; never under
    ESCALATE_MIN_BEFORE and ESCALATE_MIN_AFTER (or what there is)."""
    total = sum(_cost(line) for line in [*history, *preview])
    keep_before, keep_after = min(len(history), ESCALATE_MIN_BEFORE), min(len(preview), ESCALATE_MIN_AFTER)
    while total > room and len(history) > keep_before:
        total -= _cost(history[0])
        history = history[1:]
    while total > room and len(preview) > keep_after:
        total -= _cost(preview[-1])
        preview = preview[:-1]
    return history, preview


def _reply_item(judge_on: bool) -> dict:
    return review_item(restore=False, judge_on=judge_on, new_form=not judge_on)
