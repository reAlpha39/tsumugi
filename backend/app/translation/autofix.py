"""Auto-fix selection, request building, strict-subset guard and saving (M2f)."""

from collections import Counter
from dataclasses import asdict, dataclass, replace
import json
from typing import Literal

from sqlalchemy import bindparam
from sqlalchemy.orm import Session

from app.qc.repair import repaired, with_hearts
from app.semantic_macros import with_semantic_rules
from app.db.models import AiResponse, Line, Project, Revision
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask_for_line, mask_translation, unmask
from app.importer import ORPHANED
from app.projects import parser_config
from app.qc.address import line_issues
from app.qc.rules import BOX_OVERFLOW, MISSING_SYMBOL, TAG_PRESERVATION, apply_qc, qc_env, qc_label
from app.translation.chunker import ChunkContext, _parses, context_line
from app.translation.earlier import restore_block, restores
from app.translation.explicit import is_explicit
from app.translation.names import EMPTY, characters_block, glossary_block
from app.translation.prompt import LANG_NAMES, TemplateText, active_template, render, stable_chars
from app.translation.response_schemas import translation_item, typed
from app.translation.runners import ChunkRequest, Reply, with_answered
from app.wrap import visible_len

BEFORE_LINES = 2


def kept_state(line: Line) -> dict:
    """What an Auto-fix keep is tied to: the line's text and its QC issue ids."""
    return {"text": line.translation, "issues": sorted(map(list, issue_ids(line.qc_issues or []).elements()))}


def _tried(db: Session, lines: list[Line]) -> set[int]:
    """Ids of the lines Auto-fix already kept with the same text and QC issues they hold now."""
    if not lines:
        return set()
    rows = db.query(AiResponse.line_id, AiResponse.kept_state).filter(
        AiResponse.stage == "autofix",
        AiResponse.kept_state.isnot(None),
        AiResponse.line_id.in_(bindparam("tried_ids", [l.id for l in lines], expanding=True, literal_execute=True)),
    )
    states: dict[int, list[dict]] = {}
    for line_id, state in rows:
        states.setdefault(line_id, []).append(state)
    return {l.id for l in lines if kept_state(l) in states.get(l.id, [])}


def select_autofix_lines(db: Session, scope: dict, *, retry_tried: bool = False) -> tuple[list[Line], int]:
    """Lines with status == "drafted", a translation, qc_status != "clean", inside scope["file_ids"] when given,
    whose source parses and (unless retry_tried) that Auto-fix has not already kept with the same text and QC
    issues; ordered by file then ordinal; the second value counts lines skipped because the source no longer
    parses."""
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
    skipped = len(candidates) - len(lines)
    if not retry_tried:
        tried = _tried(db, lines)
        lines = [line for line in lines if line.id not in tried]
    return lines, skipped


def repair_hearts(db: Session, scope: dict, job_id: int | None) -> list[Line]:
    """Puts hearts back into the drafted lines QC found without theirs, before a model is asked about them. Saved as a
    rule's work, which needs no Re-review. Returns the lines changed. The caller commits."""
    config = parser_config(db.query(Project).one())
    env = qc_env(db)
    changed: list[Line] = []
    for line in select_autofix_lines(db, scope, retry_tried=True)[0]:
        if all(issue["rule"] != MISSING_SYMBOL for issue in line.qc_issues or []):
            continue
        text = with_hearts(db, line, line.translation, config, env)
        if text == line.translation:
            continue
        revision = Revision(line_id=line.id, stage="qc", author="rule", job_id=job_id, text=text)
        db.add(revision)
        db.flush()
        line.translation = text
        apply_qc(line, config, env=env)
        db.add(AiResponse(line_id=line.id, job_id=job_id, stage="qc", author="rule", action="fixed",
                          note="Put back the hearts of the Japanese", revision_id=revision.id))
        changed.append(line)
    return changed


def make_autofix_chunks(db: Session, lines: list[Line], size: int) -> list[list[Line]]:
    """Calls packed across files, in file and line order: each line carries its own context, so a call needs no
    single scene. Lines the content guard would hold (their own text or the lines shown before them) are packed
    apart, so they do not take clean lines to the fallback with them."""
    before: dict[int, list[bool]] = {}
    explicit: set[int] = set()
    rows = (
        db.query(Line.id, Line.file_id, Line.source_raw, Line.translation)
        .filter(Line.file_id.in_({line.file_id for line in lines}), Line.status != ORPHANED)
        .order_by(Line.file_id, Line.ordinal)
    )
    for line_id, file_id, source, translation in rows:
        seen = before.setdefault(file_id, [])
        seen.append(is_explicit(f"{source} {translation or ''}"))
        if any(seen[-(BEFORE_LINES + 1):]):
            explicit.add(line_id)
    ordered = sorted(lines, key=lambda line: (line.file_id, line.ordinal))
    groups = [line for line in ordered if line.id not in explicit], [line for line in ordered if line.id in explicit]
    return [group[i : i + size] for group in groups for i in range(0, len(group), size)]


def _issue_id(issue: dict) -> tuple[str, str, str]:
    rule = issue.get("rule", "")
    key = issue.get("key", "")
    msg = issue.get("message", "") if rule == TAG_PRESERVATION else ""
    return (rule, key, msg)


def issue_ids(issues: list[dict]) -> Counter[tuple[str, str, str]]:
    """The ids of the issues as a multiset: two identical "Missing tag [l]" problems are two."""
    return Counter(_issue_id(i) for i in issues)


def _has_error(issues: list[dict]) -> bool:
    return any(issue.get("severity") == "error" for issue in issues)


def is_progress(old: list[dict], new: list[dict]) -> bool:
    """True if the new issues are a strict sub-multiset of the old ones. A lost heart does not count against a rewrite that
    clears the last error: a line with an error stays Japanese in the game, one without a heart does not."""
    if _has_error(old) and not _has_error(new):
        new = [issue for issue in new if issue["rule"] != MISSING_SYMBOL]
    old_ids, new_ids = issue_ids(old), issue_ids(new)
    return new_ids <= old_ids and new_ids != old_ids


def _minus(issues: list[dict], others: list[dict]) -> list[dict]:
    """The issues left once each of `others` has cancelled one issue with the same id."""
    spare = issue_ids(others)
    left = []
    for issue in issues:
        if spare[issue_id := _issue_id(issue)] > 0:
            spare[issue_id] -= 1
        else:
            left.append(issue)
    return left


def build_autofix_request(
    db: Session,
    project: Project,
    chunk: list[Line],
    config: ParserConfig,
    *,
    before_lines: int = BEFORE_LINES,
    characters: bool = True,
    template: TemplateText | None = None,
    feedback: dict[int, dict] | None = None,
) -> ChunkRequest:
    """Renders the active autofix template with the chunk lines, issues, before context, characters and glossary.
    The blocked-prompt ladder asks for fewer before lines and no characters block."""
    template = template or active_template(db, "autofix")
    holders = dict(db.query(Line.id, Line.character_id).filter(Line.id.in_([line.id for line in chunk])))
    context_lines = [
        replace(context_line(line, config, engine=project.engine), character_id=holders.get(line.id, line.character_id)) for line in chunk
    ]
    context = ChunkContext(history=[], lines=context_lines, preview=[])

    characters_text = characters_block(db, context) if characters else EMPTY
    glossary_text = glossary_block(db, context)
    box_text = f"{project.chars_per_line} characters per row, {project.lines_per_box} rows"

    lines_data = []
    for line in chunk:
        masked = mask_for_line(line, config, engine=project.engine)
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
            cl = context_line(bl, config, engine=project.engine)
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
    user = render(template.user, values) + restore_block(db, chunk, config, engine=project.engine)
    if feedback:
        rejected = [{"id": str(line.id), **feedback[line.id]} for line in chunk if line.id in feedback]
        user += (
            "\n\nOne retry after a rejected shortening attempt. These candidates were not applied because "
            "BOX_OVERFLOW remains. Revise once more, preserving every source fact, meaningful qualifier, "
            "glossary term and style rule. Do not add manual line breaks. Use the same reply format requested above.\n"
            + json.dumps(rejected, ensure_ascii=False)
        )
    request = ChunkRequest(
        system=with_semantic_rules(render(template.system, values), config),
        user=user,
        stable_chars=stable_chars(template.user, values),
        line_ids=tuple(line.id for line in chunk),
    )
    return typed(request, translation_item())


@dataclass(frozen=True)
class FixOutcome:
    action: Literal["fixed", "kept"]
    note: str | None
    before: str
    after: str
    cleared: list[str]
    remaining: list[str]


def _was_restored(db: Session, line: Line, candidate: str) -> bool:
    return any(r.candidate == candidate for r in restores(db, line))


def _overflows_only(issues: list[dict]) -> bool:
    """Too long and nothing else, a lost heart aside: shortening is what drops one."""
    return {issue["rule"] for issue in issues} - {MISSING_SYMBOL} == {BOX_OVERFLOW}


def overflow_feedback(db: Session, line: Line, reply: Reply, config: ParserConfig) -> dict | None:
    """Only an ordinary, overflow-only rejection earns another shortening attempt."""
    if reply.answered_by or reply.answered_with:
        return None
    old = line.qc_issues or []
    if not _overflows_only(old):
        return None
    masked = mask_for_line(line, config, engine=db.query(Project.engine).scalar())
    text = repaired(db, line, unmask(reply.text, masked), config)
    new = [asdict(i) for i in line_issues(db, line, text, config, qc_env(db))]
    if not _overflows_only(new) or is_progress(old, new):
        return None
    if _was_restored(db, line, text):
        return None
    return {"rejected_candidate": mask_translation(text, masked), "failed_qc": [i["message"] for i in new]}


def fix_note(before: str, after: str, cleared: list[str]) -> str:
    """The note recorded when the runner left its own empty: what the fix cleared and how much it shortened."""
    what = f"Cleared {', '.join(cleared)}" if cleared else "Fewer QC issues"
    return f"{what}: {visible_len(before)} to {visible_len(after)} characters."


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
    masked = mask_for_line(line, config, engine=db.query(Project.engine).scalar())
    text = repaired(db, line, unmask(reply.text, masked), config)
    env = qc_env(db)
    old_issues = line.qc_issues or []
    new_issues_raw = line_issues(db, line, text, config, env)
    new_issues = [asdict(i) for i in new_issues_raw]

    before = line.translation or ""
    rejected = _was_restored(db, line, text)

    if text != before and not rejected and is_progress(old_issues, new_issues):
        cleared = [qc_label(i) for i in _minus(old_issues, new_issues)]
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

        note = with_answered(reply.note if reply.note and reply.note.strip() else fix_note(before, text, cleared), reply)
        db.add(
            AiResponse(
                line_id=line.id,
                job_id=job_id,
                stage="autofix",
                author=author,
                action="fixed",
                note=note,
                revision_id=revision.id,
            )
        )
        return FixOutcome(
            action="fixed",
            note=note,
            before=before,
            after=text,
            cleared=cleared,
            remaining=remaining,
        )
    else:
        still_open = [qc_label(i) for i in old_issues]
        added = [qc_label(i) for i in _minus(new_issues, old_issues)]

        note = f"Kept the old text. Still open: {', '.join(still_open)}"
        if rejected:
            note += " Review already restored this exact Auto-fix candidate for the same source and wording."
        if added:
            note += f" The rewrite also added: {', '.join(added)}"
        note = with_answered(note, reply)

        db.add(
            AiResponse(
                line_id=line.id,
                job_id=job_id,
                stage="autofix",
                author=author,
                action="flagged",
                note=note,
                revision_id=None,
                kept_state=kept_state(line),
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
