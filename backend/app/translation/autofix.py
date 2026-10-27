"""Auto-fix selection, request building, strict-subset guard and saving (M2f)."""

from dataclasses import asdict, dataclass, replace
import json
from typing import Literal

from sqlalchemy.orm import Session

from app.db.models import AiResponse, Line, Project, PromptTemplate, Revision
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask, mask_translation, unmask
from app.importer import ORPHANED
from app.projects import parser_config
from app.qc.rules import TAG_PRESERVATION, apply_qc, qc_env, qc_label, run_qc
from app.translation.chunker import ChunkContext, _parses, context_line
from app.translation.names import EMPTY, characters_block, glossary_block
from app.translation.prompt import LANG_NAMES, render
from app.translation.runners import ChunkRequest, Reply

BEFORE_LINES = 2


def select_autofix_lines(db: Session, scope: dict) -> tuple[list[Line], int]:
    """Lines with status == "drafted", a translation, qc_status != "clean", inside scope["file_ids"] when given,
    whose source parses; ordered by file then ordinal; the second value counts lines skipped because the source
    no longer parses."""
    query = db.query(Line).filter(
        Line.status == "drafted",
        Line.translation.isnot(None),
        Line.qc_status != "clean",
    )
    if (file_ids := scope.get("file_ids")) is not None:
        query = query.filter(Line.file_id.in_(file_ids))
    candidates = query.order_by(Line.file_id, Line.ordinal).all()
    project = db.query(Project).one()
    config = parser_config(project)
    lines = [line for line in candidates if _parses(line, config)]
    return lines, len(candidates) - len(lines)


def _issue_id(issue: dict) -> tuple[str, str, str]:
    rule = issue.get("rule", "")
    key = issue.get("key", "")
    msg = issue.get("message", "") if rule == TAG_PRESERVATION else ""
    return (rule, key, msg)


def issue_ids(issues: list[dict]) -> frozenset[tuple[str, str, str]]:
    return frozenset(_issue_id(i) for i in issues)


def is_progress(old: list[dict], new: list[dict]) -> bool:
    """True if new issues are a strict proper subset of old issues."""
    return issue_ids(new) < issue_ids(old)


def build_autofix_request(
    db: Session,
    project: Project,
    chunk: list[Line],
    config: ParserConfig,
    *,
    before_lines: int = BEFORE_LINES,
    characters: bool = True,
) -> ChunkRequest:
    """Renders the active autofix template with the chunk lines, issues, before context, characters and glossary.
    The blocked-prompt ladder asks for fewer before lines and no characters block."""
    # limit(1).one(): the oldest active row, and NoResultFound when there is none (a duplicate never raises)
    templates = db.query(PromptTemplate).filter_by(stage="autofix", is_active=True).order_by(PromptTemplate.id)
    template = templates.limit(1).one()
    holders = dict(db.query(Line.id, Line.character_id).filter(Line.id.in_([line.id for line in chunk])))
    context_lines = [
        replace(context_line(line, config), character_id=holders.get(line.id, line.character_id)) for line in chunk
    ]
    context = ChunkContext(history=[], lines=context_lines, preview=[])

    characters_text = characters_block(db, context) if characters else EMPTY
    glossary_text = glossary_block(db, context)
    box_text = f"{project.chars_per_line} characters per row, {project.lines_per_box} rows"

    lines_data = []
    for line in chunk:
        masked = mask(line.source_raw, config)
        draft_masked = mask_translation(line.translation, masked) if line.translation else ""
        before_candidates = (
            db.query(Line)
            .filter(
                Line.file_id == line.file_id,
                Line.status != ORPHANED,
                Line.ordinal < line.ordinal,
            )
            .order_by(Line.ordinal.desc())
            .limit(before_lines)
            .all()
            if before_lines > 0
            else []
        )
        before_data = []
        for bl in reversed(before_candidates):
            if not _parses(bl, config):
                continue
            cl = context_line(bl, config)
            before_data.append({"speaker": cl.speaker, "text": cl.source, "translation": cl.translation})

        issues_data = [issue["message"] for issue in (line.qc_issues or [])]
        lines_data.append(
            {
                "id": str(line.id),
                "speaker": line.speaker_raw,
                "text": masked.view,
                "draft": draft_masked,
                "issues": issues_data,
                "before": before_data,
            }
        )

    values = {
        "source_lang": LANG_NAMES.get(project.source_lang, project.source_lang),
        "target_lang": LANG_NAMES.get(project.target_lang, project.target_lang),
        "style_guide": project.style_guide or "",
        "characters": characters_text,
        "glossary": glossary_text,
        "box": box_text,
        "lines": json.dumps(lines_data, ensure_ascii=False),
        "history": "",
        "preview": "",
    }
    return ChunkRequest(
        system=render(template.system_prompt, values),
        user=render(template.user_prompt_template, values),
        line_ids=tuple(line.id for line in chunk),
    )


@dataclass(frozen=True)
class FixOutcome:
    action: Literal["fixed", "kept"]
    note: str | None
    before: str
    after: str
    cleared: list[str]
    remaining: list[str]


def apply_fix(
    db: Session,
    line: Line,
    reply: Reply,
    *,
    author: str,
    job_id: int | None,
    config: ParserConfig,
) -> FixOutcome:
    """Applies a fix candidate to a line if it makes strict progress; otherwise keeps the old text. The caller commits."""
    masked = mask(line.source_raw, config)
    text = unmask(reply.text, masked)
    env = qc_env(db)
    old_issues = line.qc_issues or []
    new_issues_raw = run_qc(line.source_raw, text, config, line.qc_ignored, env=env)
    new_issues = [asdict(i) for i in new_issues_raw]

    before = line.translation or ""

    if is_progress(old_issues, new_issues):
        old_ids = issue_ids(old_issues)
        new_ids = issue_ids(new_issues)
        cleared_issues = [i for i in old_issues if _issue_id(i) not in new_ids]
        cleared = [qc_label(i) for i in cleared_issues]
        remaining = [qc_label(i) for i in new_issues]

        revision = Revision(
            line_id=line.id,
            stage="autofix",
            author=author,
            job_id=job_id,
            text=text,
        )
        db.add(revision)
        db.flush()

        line.translation = text
        line.status = "drafted"
        apply_qc(line, config, env=env)

        db.add(
            AiResponse(
                line_id=line.id,
                job_id=job_id,
                stage="autofix",
                author=author,
                action="fixed",
                note=reply.note,
                revision_id=revision.id,
            )
        )
        return FixOutcome(
            action="fixed",
            note=reply.note,
            before=before,
            after=text,
            cleared=cleared,
            remaining=remaining,
        )
    else:
        old_ids = issue_ids(old_issues)
        added_issues = [i for i in new_issues if _issue_id(i) not in old_ids]
        still_open = [qc_label(i) for i in old_issues]
        added = [qc_label(i) for i in added_issues]

        note = f"Kept the old text. Still open: {', '.join(still_open)}"
        if added:
            note += f" The rewrite also added: {', '.join(added)}"

        db.add(
            AiResponse(
                line_id=line.id,
                job_id=job_id,
                stage="autofix",
                author=author,
                action="flagged",
                note=note,
                revision_id=None,
            )
        )
        return FixOutcome(
            action="kept",
            note=note,
            before=before,
            after=before,
            cleared=[],
            remaining=still_open,
        )
