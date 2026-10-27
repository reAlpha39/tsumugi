"""Fluency stage selection, prompt building, and reply handling (M3b)."""

import json
import re
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import Character, GlossaryEntry, Line, Project, PromptTemplate
from app.engines.kirikiri.ks_parser import ParserConfig
from app.projects import parser_config
from app.queries import needs_polish_filter
from app.translation.chunker import (
    ChunkContext,
    ContextLine,
    _parses,
    build_context,
    with_history,
)
from app.translation.fluency_guard import _normalize_hyphens
from app.translation.names import (
    EMPTY,
    MAX_CHARACTERS,
    NOTES_CUT,
    _flat,
    _sentence,
    _speakers,
)
from app.translation.prompt import LANG_NAMES, render
from app.translation.runners import ChunkRequest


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
        style = _flat(char.personality_prompt or "")[:NOTES_CUT]
        if style:
            line += f": Speaks like: {_sentence(style)}"
        lines.append(line)
    return "\n".join(lines) or EMPTY


def _fluency_glossary_block(db: Session, context: ChunkContext) -> str:
    """English-only glossary block: target terms that occur in the chunk's English translations."""
    chunk_text = "\n".join(cl.translation for cl in context.lines if cl.translation)
    if not chunk_text.strip():
        return EMPTY
    norm_text = _normalize_hyphens(chunk_text)
    entries = db.query(GlossaryEntry).order_by(GlossaryEntry.id).all()
    matched_terms: list[str] = []
    seen: set[str] = set()
    for e in entries:
        if not e.target_term or not e.target_term.strip():
            continue
        raw_term = e.target_term.strip()
        norm_term = _normalize_hyphens(raw_term)
        key = norm_term.lower()
        if key in seen:
            continue
        flags = 0 if norm_term[0].isupper() else re.IGNORECASE
        pattern = rf"(?<!\w){re.escape(norm_term)}(?!\w)"
        if re.search(pattern, norm_text, flags):
            seen.add(key)
            matched_terms.append(_flat(raw_term))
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
) -> ChunkRequest:
    """Renders the active fluency template with the chunk lines, history, preview, characters and glossary.
    The stage sees English only: no line's source text, no Character.name_jp, no GlossaryEntry.source_term."""
    templates = db.query(PromptTemplate).filter_by(stage="fluency", is_active=True).order_by(PromptTemplate.id)
    template = templates.limit(1).one()

    context = build_context(db, chunk, config)
    if history_lines is not None:
        context = with_history(context, history_lines)

    characters_by_id = {c.id: c for c in db.query(Character).order_by(Character.id)}
    characters_text = _fluency_characters_block(context, characters_by_id) if characters else EMPTY
    glossary_text = _fluency_glossary_block(db, context)

    lines_data: list[dict[str, Any]] = []
    for cl in context.lines:
        item: dict[str, Any] = {
            "id": str(cl.id),
            "text": cl.translation or "",
        }
        if cl.character_id is not None and cl.character_id in characters_by_id:
            char = characters_by_id[cl.character_id]
            if char.name_en and char.name_en.strip():
                item["speaker"] = char.name_en.strip()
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
    }

    return ChunkRequest(
        system=render(template.system_prompt, values),
        user=render(template.user_prompt_template, values),
        line_ids=tuple(line.id for line in chunk),
        review=True,
    )
