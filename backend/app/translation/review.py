"""Review stage selection and request building (M3a)."""

from collections.abc import Collection
from dataclasses import dataclass, replace
from datetime import UTC, datetime
import json
from typing import Literal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.qc.punctuation import with_dialogue_quotes
from app.semantic_macros import with_semantic_rules
from app.db.models import AiResponse, Line, Project, Revision
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask_for_line, mask_translation, unmask
from app.importer import ORPHANED
from app.projects import parser_config
from app.qc.rules import apply_qc, blank_source, qc_env
from app.queries import needs_review_filter
from app.translation.chunker import _parses, build_context, format_context, with_history
from app.translation.earlier import earlier_text
from app.translation.names import EMPTY, characters_block, glossary_block
from app.translation.prompt import LANG_NAMES, TemplateText, active_template, certainty_rule_text, render, stable_chars, term_rule_text
from app.translation.response_schemas import review_item, typed
from app.translation.runners import ChunkRequest, Reply, with_answered



def review_candidates(
    db: Session, scope: dict, options: dict, *, repaired_in_job: int | None = None
) -> list[Line]:
    """What `select_review_lines` chooses from: also the lines whose source no longer parses."""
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
        repaired_in_job_sub = (
            select(AiResponse.line_id)
            .where(
                AiResponse.job_id == repaired_in_job,
                or_(
                    and_(AiResponse.stage == "autofix", AiResponse.action == "fixed"),
                    and_(AiResponse.stage == "fluency", AiResponse.action == "rewrote"),
                ),
            )
        )
        query = query.filter(Line.id.in_(repaired_in_job_sub))

    # a source with no text is kept as itself at Draft (pipeline._keep_blank_sources) and never sent to a runner
    return [line for line in query.order_by(Line.file_id, Line.ordinal) if not blank_source(line.source_raw)]


def select_review_lines(
    db: Session,
    scope: dict,
    options: dict,
    *,
    repaired_in_job: int | None = None,
) -> tuple[list[Line], int]:
    """Selects drafted lines (and accepted lines if options["review_accepted"]) with a translation,
    holding no flags, that still need review, inside scope["file_ids"] when given, whose source parses.
    repaired_in_job limits to lines with a 'fixed' autofix or 'rewrote' fluency AiResponse in that job.
    Returns (lines, skipped_unparseable_count)."""
    candidates = review_candidates(db, scope, options, repaired_in_job=repaired_in_job)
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
    ignore_reviews: bool = False,
    first_look: Collection[int] = (),
    template: TemplateText | None = None,
    judge_on: bool = False,
) -> ChunkRequest:
    """Renders the oldest active review template with the chunk lines, history, preview, characters and glossary.
    history_lines and characters can shorten the prompt as part of the retry ladder. The lines in first_look
    get no earlier text: a first review has nothing to restore."""
    template = template or active_template(db, "review")

    context = build_context(db, chunk, config, engine=project.engine)
    if history_lines is not None:
        context = with_history(context, history_lines)

    characters_text = characters_block(db, context) if characters else EMPTY
    glossary_text = glossary_block(db, context, show_ids=judge_on)

    lines_data = [
        {
            "id": str(cl.id),
            "speaker": cl.speaker,
            "text": cl.source,
            "draft": cl.translation or "",
        }
        for cl in context.lines
    ]
    for line, data in zip(chunk, lines_data, strict=True):
        earlier = None if line.id in first_look else earlier_text(db, line, ignore_reviews=ignore_reviews)
        if earlier is not None:
            data["earlier"] = mask_translation(earlier.text, mask_for_line(line, config, engine=project.engine))
            data["changed_by"] = earlier.changed_by

    values = {
        "source_lang": LANG_NAMES.get(project.source_lang, project.source_lang),
        "target_lang": LANG_NAMES.get(project.target_lang, project.target_lang),
        "style_guide": project.style_guide or "",
        "characters": characters_text,
        "glossary": glossary_text,
        "history": format_context(context.history, with_translation=True),
        "preview": format_context(context.preview, with_translation=False),
        "lines": json.dumps(lines_data, ensure_ascii=False),
        "term_rule": term_rule_text("review", judge_on),
        "certainty_rule": certainty_rule_text(lines_data),
    }
    request = ChunkRequest(
        system=with_semantic_rules(render(template.system, values), config),
        user=render(template.user, values),
        stable_chars=stable_chars(template.user, values),
        line_ids=tuple(line.id for line in chunk),
        review=True,
        restore=True,
    )
    return typed(request, review_item(restore=request.restore, judge_on=judge_on))


@dataclass(frozen=True)
class ReviewOutcome:
    action: Literal["kept", "rewrote", "flagged", "restored"]
    note: str | None
    before: str
    after: str
    changed_by: str | None = None


def apply_review(
    db: Session,
    line: Line,
    reply: Reply,
    *,
    selected: str,
    author: str,
    job_id: int | None,
    config: ParserConfig,
    include_accepted: bool,
    ignore_reviews: bool = False,
    first_look: bool = False,
) -> ReviewOutcome | None:
    """Applies a review result to a line. Returns None if the line changed or cannot receive review. A rewrite of a line
    that Fluency or Auto-fix changed becomes a flag, except on a first look, where it is applied."""
    valid_statuses = ("drafted", "accepted") if include_accepted else ("drafted",)
    if line.status not in valid_statuses or line.status == ORPHANED or line.translation != selected:
        return None

    action = reply.extra.get("action")
    if action not in ("keep", "rewrite", "flag", "restore"):  # no action, no result: the line stays unreviewed
        return None
    earlier = None if first_look else earlier_text(db, line, ignore_reviews=ignore_reviews)
    if action == "restore" and earlier is None:
        return None
    if action == "rewrite" and earlier is not None:
        action = "flag"
        note = reply.note or "Rewrote a changed line instead of keeping or restoring it."
        reply = replace(reply, note=f"{note} Proposed: {reply.text}")
    note = with_answered(reply.note, reply)
    if action in ("rewrite", "restore"):
        if action == "restore":
            text = earlier.text
        else:
            masked = mask_for_line(line, config, engine=db.query(Project.engine).scalar())
            text = with_dialogue_quotes(line.source_raw, unmask(reply.text, masked), line.speaker_raw)
        if action == "rewrite" and text == selected:
            ai_resp = AiResponse(
                line_id=line.id,
                job_id=job_id,
                stage="review",
                author=author,
                action="kept",
                note=note,
                revision_id=None,
            )
            db.add(ai_resp)
            return ReviewOutcome(
                action="kept",
                note=note,
                before=selected,
                after=selected,
            )

        revision = Revision(
            line_id=line.id,
            stage="review",
            author=author,
            job_id=job_id,
            text=text,
            rejected_autofix={"source": line.source_raw, "candidate": selected}
            if action == "restore" and "auto-fix" in earlier.changed_by.casefold() else None,
        )
        db.add(revision)
        db.flush()

        line.translation = text
        line.status = "drafted"
        apply_qc(line, config, env=qc_env(db))

        ai_resp = AiResponse(
            line_id=line.id,
            job_id=job_id,
            stage="review",
            author=author,
            action="restored" if action == "restore" else "rewrote",
            note=note,
            revision_id=revision.id,
        )
        db.add(ai_resp)
        return ReviewOutcome(
            action="restored" if action == "restore" else "rewrote",
            note=note,
            before=selected,
            after=text,
            changed_by=earlier.changed_by if action == "restore" else None,
        )

    if action == "flag":
        now = datetime.now(UTC)
        flag = {
            "stage": "review",
            "author": author,
            "note": note,
            "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        line.flags = [*list(line.flags or []), flag]
        line.status = "drafted"

        ai_resp = AiResponse(
            line_id=line.id,
            job_id=job_id,
            stage="review",
            author=author,
            action="flagged",
            note=note,
            revision_id=None,
        )
        db.add(ai_resp)
        return ReviewOutcome(
            action="flagged",
            note=note,
            before=selected,
            after=selected,
        )

    # action == "keep"
    ai_resp = AiResponse(
        line_id=line.id,
        job_id=job_id,
        stage="review",
        author=author,
        action="kept",
        note=note,
        revision_id=None,
    )
    db.add(ai_resp)
    return ReviewOutcome(
        action="kept",
        note=note,
        before=selected,
        after=selected,
    )

