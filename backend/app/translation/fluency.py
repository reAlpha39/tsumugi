"""Fluency stage selection, prompt building, and reply handling (M3b)."""

from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
import json
import re
from typing import Any, Literal, Sequence

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.qc.punctuation import with_dialogue_quotes
from app.semantic_macros import with_semantic_rules
from app.db.models import AiResponse, Character, GlossaryEntry, GlossaryForm, Line, Project, Revision
from app.glossary_forms import KIND_FLEXIBLE, entry_hints, forms_of, guarded_entries, notes_for_lines, parse_new_form, check_new_form, add_pending_form
from app.glossary_matching import source_mentioned
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import effective_config, mask_for_line, mask_translation, unmask
from app.projects import parser_config
from app.qc.address import line_issues
from app.qc.rules import apply_qc, blank_source, glossary_source, qc_env, qc_label, with_form
from app.queries import needs_polish_filter
from app.translation.autofix import _issue_id, issue_ids
from app.translation.chunker import (
    ChunkContext,
    ContextLine,
    FLUENCY_HISTORY,
    FLUENCY_PREVIEW,
    PREVIEW_LINES,
    _parses,
    build_context,
    with_history,
)
from app.translation.fluency_guard import _normalize_hyphens, check_rewrite
from app.translation.names import (
    EMPTY,
    MAX_CHARACTERS,
    _flat,
    _sentence,
    _glossary_line,
    _chunk_text,
    _speakers,
)
from app.translation.prompt import LANG_NAMES, TemplateText, active_template, render, stable_chars, term_rule_text
from app.translation.response_schemas import review_item, typed
from app.translation.runners import ChunkRequest, Reply, with_answered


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

    # a source with no text is kept as itself at Draft (pipeline._keep_blank_sources) and never sent to a runner
    candidates = [line for line in query.order_by(Line.file_id, Line.ordinal) if not blank_source(line.source_raw)]
    project = db.query(Project).one()
    config = parser_config(project)
    lines = [line for line in candidates if _parses(line, config)]
    return lines, len(candidates) - len(lines)


def _format_fluency_context(lines: list[ContextLine], characters: dict[int, Character]) -> str:
    """Formats history or preview context for fluency: English translations only, leaving out untranslated neighbours."""
    out = []
    for cl in lines:
        if not cl.translation or not cl.translation.strip():
            continue
        speaker_en = None
        if cl.character_id is not None and cl.character_id in characters:
            char = characters[cl.character_id]
            if char.name_en and char.name_en.strip():
                speaker_en = char.name_en.strip()
        if speaker_en:
            out.append(f"{speaker_en}: {cl.translation}")
        else:
            out.append(cl.translation)
    return "\n".join(out)


def _fluency_characters_block(context: ChunkContext, characters: dict[int, Character]) -> str:
    """English-only characters block: English name, gender, and speaking style for speakers of chunk and history."""
    speaker_ids = [
        *_speakers(context.lines),
        *_speakers(context.history),
    ]
    chosen_ids = [
        cid
        for cid in dict.fromkeys(speaker_ids)
        if cid in characters and characters[cid].name_en and characters[cid].name_en.strip()
    ][:MAX_CHARACTERS]
    lines = []
    for cid in chosen_ids:
        char = characters[cid]
        name = _flat(char.name_en)
        line = f"- {name}"
        if char.gender and char.gender.strip():
            line += f" ({_flat(char.gender)})"
        style = _flat(char.personality_prompt or "")  # the owner's own text, in full
        if style:
            line += f": Speaks like: {_sentence(style)}"
        lines.append(line)
    return "\n".join(lines) or EMPTY


def _fluency_glossary_block(db: Session, context: ChunkContext, *, show_ids: bool = False) -> str:
    """Relevant English terms with their source and contextual usage notes."""
    chunk_text = "\n".join(cl.translation for cl in context.lines if cl.translation)
    if not chunk_text.strip():
        return EMPTY
    norm_text = _normalize_hyphens(chunk_text)
    entries = db.query(GlossaryEntry).order_by(GlossaryEntry.id).all()
    source_text = _chunk_text(context)
    matched_terms: list[str] = []
    seen: set[str] = set()
    for e in entries:
        if not e.target_term or not e.target_term.strip():
            continue
        if e.source_term in source_text and not source_mentioned(
            source_text, e.source_term, e.source_exclusions, (other.source_term for other in entries)
        ):
            continue
        terms = forms_of(db, e) if e.kind == KIND_FLEXIBLE else (e.target_term,)
        normalized = [_normalize_hyphens(term.strip()) for term in terms if term and term.strip()]
        def occurs(term: str) -> bool:  # a flexible form in any case, as the guard matches it
            flags = re.IGNORECASE if e.kind == KIND_FLEXIBLE or not term[0].isupper() else 0
            return bool(re.search(rf"(?<!\w){re.escape(term)}(?!\w)", norm_text, flags))
        if any(occurs(term) for term in normalized):
            if e.kind == KIND_FLEXIBLE:
                key = f"entry:{e.id}"
                if key not in seen:
                    seen.add(key)
                    forms = db.query(GlossaryForm).filter_by(entry_id=e.id).filter(
                        GlossaryForm.status.in_(("listed", "pending"))
                    ).order_by(GlossaryForm.id).all()
                    matched_terms.append(_glossary_line(e, forms, entry_hints(db, e), show_ids=show_ids))
            else:
                key = f"entry:{e.id}"
                if key not in seen:
                    seen.add(key)
                    matched_terms.append(_glossary_line(e, hints=entry_hints(db, e), show_ids=show_ids))
    if not matched_terms:
        return EMPTY
    return "\n".join(f"- {term}" for term in matched_terms)


def build_fluency_request(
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
    """Renders the active fluency template with the chunk lines, history, preview, characters and glossary.
    The stage sees each edited line's source and English, plus bilingual glossary usage notes."""
    template = template or active_template(db, "fluency")

    context = build_context(db, chunk, config, engine=project.engine,
                            history_lines=FLUENCY_HISTORY, preview_lines=FLUENCY_PREVIEW)
    if history_lines is not None:  # a ladder step: the old preview size too, so a blocked prompt can still shrink
        context = replace(with_history(context, history_lines), preview=context.preview[:PREVIEW_LINES])

    characters_by_id = {c.id: c for c in db.query(Character).order_by(Character.id)}
    characters_text = _fluency_characters_block(context, characters_by_id) if characters else EMPTY
    glossary_text = _fluency_glossary_block(db, context, show_ids=judge_on)

    lines_data: list[dict[str, Any]] = []
    term_notes_by_line = notes_for_lines(db, [line.id for line in context.lines])
    for cl in context.lines:
        item: dict[str, Any] = {
            "id": str(cl.id),
            "source": cl.source,
            "text": cl.translation or "",
        }
        if cl.character_id is not None and cl.character_id in characters_by_id:
            char = characters_by_id[cl.character_id]
            if char.name_en and char.name_en.strip():
                item["speaker"] = char.name_en.strip()
        if (term_notes := term_notes_by_line.get(cl.id)):
            item["term_notes"] = [{"entry": entry_id, "note": note} for entry_id, note in term_notes]
        lines_data.append(item)

    values = {
        "source_lang": LANG_NAMES.get(project.source_lang, project.source_lang),
        "target_lang": LANG_NAMES.get(project.target_lang, project.target_lang),
        "style_guide": project.style_guide or "(none)",
        "characters": characters_text,
        "glossary": glossary_text,
        "history": _format_fluency_context(context.history, characters_by_id),
        "preview": _format_fluency_context(context.preview, characters_by_id),
        "lines": json.dumps(lines_data, ensure_ascii=False),
        "term_rule": term_rule_text("fluency", judge_on),
    }

    request = ChunkRequest(
        system=with_semantic_rules(render(template.system, values), config),
        user=render(template.user, values),
        stable_chars=stable_chars(template.user, values),
        line_ids=tuple(line.id for line in chunk),
        review=True,
        window=(len(context.history), len(context.preview)),
    )
    return typed(request, review_item(restore=False, judge_on=judge_on, new_form=not judge_on))


@dataclass(frozen=True)
class FluencyOutcome:
    action: Literal["kept", "rewrote", "flagged"]
    note: str | None
    before: str
    after: str


def guard_source(db: Session, line: Line, config: ParserConfig) -> str | None:
    """The plain source the fluency guard matches glossary entries in, read as glossary QC reads it."""
    engine = db.query(Project.engine).scalar() or "kirikiri"
    return glossary_source(line.source_raw, effective_config(config, engine=engine, line_type=line.line_type))


def apply_fluency(
    db: Session,
    line: Line,
    reply: Reply,
    *,
    selected: str,
    author: str,
    job_id: int | None,
    config: ParserConfig,
    include_accepted: bool,
    glossary_targets: Sequence[str],
    form_groups: Sequence[tuple[str, ...]] = (),
    standalone_honorifics: bool,
) -> FluencyOutcome | None:
    """Applies a fluency reply to a line with the cultural guard and a QC strict-subset check."""
    valid_statuses = ("drafted", "accepted") if include_accepted else ("drafted",)
    if not selected or line.status not in valid_statuses or line.translation != selected:
        return None

    raw_action = getattr(reply, "action", None) or reply.extra.get("action")
    action = raw_action.strip() if isinstance(raw_action, str) else ""
    if action not in ("keep", "rewrite", "flag"):
        return None
    note = with_answered(reply.note, reply)
    if action == "rewrite" and not (reply.text and reply.text.strip()):
        return None
    if action == "flag" and not (reply.note and reply.note.strip()):
        return None

    if action == "keep":
        ai_resp = AiResponse(
            line_id=line.id,
            job_id=job_id,
            stage="fluency",
            author=author,
            action="kept",
            note=note,
            revision_id=None,
        )
        db.add(ai_resp)
        return FluencyOutcome(
            action="kept",
            note=note,
            before=selected,
            after=selected,
        )

    if action == "rewrite":
        masked = mask_for_line(line, config, engine=db.query(Project.engine).scalar())
        masked_selected = mask_translation(selected, masked)
        text = with_dialogue_quotes(line.source_raw, unmask(reply.text, masked), line.speaker_raw)

        if text == selected or reply.text == masked_selected:
            ai_resp = AiResponse(
                line_id=line.id,
                job_id=job_id,
                stage="fluency",
                author=author,
                action="kept",
                note=note,
                revision_id=None,
            )
            db.add(ai_resp)
            return FluencyOutcome(
                action="kept",
                note=note,
                before=selected,
                after=selected,
            )

        proposed_form = parse_new_form(reply.extra)
        proposed_entry = db.get(GlossaryEntry, proposed_form.entry_id) if proposed_form else None
        refusal = check_new_form(db, line, proposed_form, text) if proposed_form else None
        guard_groups = form_groups
        if proposed_form and proposed_entry:
            # The proposed entry stays: its Draft note can sit on a line whose neighbour holds the Japanese.
            guarded = guarded_entries(db, guard_source(db, line, config))
            entries = [*guarded, *([] if proposed_entry in guarded else [proposed_entry])]
            guard_groups = tuple(
                (*forms_of(db, entry), proposed_form.form) if entry.id == proposed_entry.id else forms_of(db, entry)
                for entry in entries if entry.kind == KIND_FLEXIBLE
            )
        if refusal:
            guard = None
        else:
            guard = check_rewrite(
                masked_selected, reply.text, glossary_targets,
                standalone_honorifics=standalone_honorifics,
                form_groups=guard_groups,
            )
        if refusal or not guard.ok:
            dropped_desc = f"New form refused: {refusal}" if refusal else f"Dropped {', '.join(guard.dropped)}"
            guard_note = with_answered(f"{dropped_desc}; proposed: {reply.text}", reply)
            now = datetime.now(UTC)

            if line.status == "drafted":
                flag = {
                    "stage": "fluency",
                    "author": author,
                    "note": guard_note,
                    "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
                line.flags = [*list(line.flags or []), flag]
                ai_resp = AiResponse(
                    line_id=line.id,
                    job_id=job_id,
                    stage="fluency",
                    author=author,
                    action="flagged",
                    note=guard_note,
                    revision_id=None,
                    created_at=now,
                )
                db.add(ai_resp)
                return FluencyOutcome(
                    action="flagged",
                    note=guard_note,
                    before=selected,
                    after=selected,
                )

            # line.status == "accepted": Option B (no flag, keep accepted, AiResponse kept, outcome flagged)
            ai_resp = AiResponse(
                line_id=line.id,
                job_id=job_id,
                stage="fluency",
                author=author,
                action="kept",
                note=guard_note,
                revision_id=None,
                created_at=now,
            )
            db.add(ai_resp)
            return FluencyOutcome(
                action="flagged",
                note=guard_note,
                before=selected,
                after=selected,
            )

        # Guard passed: check QC strict-subset before mutating line
        env = qc_env(db)
        if proposed_form:
            entry = db.get(GlossaryEntry, proposed_form.entry_id)
            env = with_form(env, entry.source_term, proposed_form.form)
        candidate_issues = [asdict(i) for i in line_issues(db, line, text, config, env)]
        candidate_counts = issue_ids(candidate_issues)
        current_counts = issue_ids(line.qc_issues or [])
        if not (candidate_counts <= current_counts):
            added_counts = candidate_counts - current_counts
            added_items: list[str] = []
            for issue in candidate_issues:
                iid = _issue_id(issue)
                if added_counts[iid] > 0:
                    label = qc_label(issue)
                    rule = issue.get("rule", "")
                    if label and label != rule:
                        added_items.append(f"{label} ({rule})")
                    else:
                        added_items.append(rule or label)
                    added_counts[iid] -= 1
            qc_note = with_answered(f"QC: would add {', '.join(added_items)}", reply)
            ai_resp = AiResponse(
                line_id=line.id,
                job_id=job_id,
                stage="fluency",
                author=author,
                action="kept",
                note=qc_note,
                revision_id=None,
            )
            db.add(ai_resp)
            return FluencyOutcome(
                action="kept",
                note=qc_note,
                before=selected,
                after=selected,
            )

        # Guard and QC passed: apply rewrite
        if proposed_form:
            add_pending_form(db, line, proposed_form, "fluency")
        now = datetime.now(UTC)
        revision = Revision(
            line_id=line.id,
            stage="fluency",
            author=author,
            job_id=job_id,
            text=text,
            created_at=now,
        )
        db.add(revision)
        db.flush()

        line.translation = text
        line.status = "drafted"
        line.updated_at = now
        apply_qc(line, config, env=env)

        ai_resp = AiResponse(
            line_id=line.id,
            job_id=job_id,
            stage="fluency",
            author=author,
            action="rewrote",
            note=note,
            revision_id=revision.id,
            created_at=now,
        )
        db.add(ai_resp)
        return FluencyOutcome(
            action="rewrote",
            note=note,
            before=selected,
            after=text,
        )

    # action == "flag"
    now = datetime.now(UTC)
    if line.status == "drafted":
        flag = {
            "stage": "fluency",
            "author": author,
            "note": note,
            "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        line.flags = [*list(line.flags or []), flag]
        ai_resp = AiResponse(
            line_id=line.id,
            job_id=job_id,
            stage="fluency",
            author=author,
            action="flagged",
            note=note,
            revision_id=None,
            created_at=now,
        )
        db.add(ai_resp)
        return FluencyOutcome(
            action="flagged",
            note=note,
            before=selected,
            after=selected,
        )

    # action == "flag" on line.status == "accepted" (Option B)
    ai_resp = AiResponse(
        line_id=line.id,
        job_id=job_id,
        stage="fluency",
        author=author,
        action="kept",
        note=note,
        revision_id=None,
        created_at=now,
    )
    db.add(ai_resp)
    return FluencyOutcome(
        action="flagged",
        note=note,
        before=selected,
        after=selected,
    )
