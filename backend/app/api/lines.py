"""Lines routes: the Scripts window, the Triage queue and detail, human edit and approve.
The session requirement is added where main_app includes the router."""

import re
from collections import Counter, defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import and_, func, update
from sqlalchemy.orm import Session

from app.answer_stages import answer_stages
from app.api.line_scope import latest_stage_subquery, scope_query
from app.api.projects import _project, project_ctx
from app.core.agy import AgyPathError
from app.db.models import AiResponse, GlossaryEntry, Line, Project, Revision, ScriptFile
from app.engines.kirikiri.ks_parser import ParseError, ParserConfig
from app.engines.kirikiri.tags import Masked, clean, mask_for_line, mask_translation, unmask
from app.engines.nscripter2 import english
from app.importer import ORPHANED
from app.line_history import build_history
from app.needs_reasons import GLOSSARY_GROUP, GROUP_LABELS, SENT_BACK_STAGE, group_counts, line_groups
from app.patching import adapter_for, speaker_names
from app.projects import ProjectContext, parser_config
from app.qc.rules import EMPTY_TRANSLATION, GLOSSARY_CONSISTENCY, REIMPORT_NEEDED, apply_qc, qc_label
from app.queries import latest_pipeline_job, line_id_in, needs_you_filter
from app.translation.semantic_policy import capture_policy, policy_matches
from app.translation.autofix import apply_fix, build_autofix_request
from app.translation.escalate import BLOCKED_KIND
from app.translation.pipeline import build_request, runner_for, save_translation
from app.translation.runners import RunnerError
from app.wrap import box_for, wrap_lines

router = APIRouter(prefix="/api/projects/{slug}")

MAX_LIMIT = 500
ORPHANED_MESSAGE = "Its source line disappeared on re-import."
REIMPORT_DETAIL = "re-import needed: the source no longer parses with the parser settings"
# Job.log error prefixes; anything else is an invalid reply
_FAILURE_LABELS = ("Runner error", "Review failed", "Fluency failed", "Not copied", REIMPORT_NEEDED)
_TAG = re.compile(r"(\[\[)|\[[^\]\r\n]*\]")  # app.wrap's atoms; an escaped `[[` is kept


class LineEdit(BaseModel):
    translation: str


def _masked(line: Line, config: ParserConfig, engine: str) -> Masked | None:
    try:
        return mask_for_line(line, config, engine=engine)
    except ParseError:  # parser_config changed since the import; QC reports "Re-import needed"
        return None


def _views(line: Line, config: ParserConfig, engine: str) -> tuple[str, str | None]:
    """Masked source and translation views; the raw text when the source no longer parses."""
    masked = _masked(line, config, engine)
    if masked is None:
        return line.source_raw, line.translation
    translation = None if line.translation is None else mask_translation(line.translation, masked)
    return masked.view, translation


def _preview(translation: str | None, project: Project, config: ParserConfig, font_size: int | None,
             line_type: str) -> dict:
    """The game window for a line: wrapped to the box the line is drawn in (its own at a larger font size).
    `longest_row` is in the game's cells where overflow stops the game, else in characters."""
    cpl, lpb = box_for(project.chars_per_line, project.lines_per_box, config.bgi_default_font_size, font_size)
    measure = len
    if adapter_for(project.engine).overflow_stops_game():
        measure = english.cells
        if line_type == "choice":  # one row the game never wraps
            answer = english.answer(translation or "")
            lines, fits = [answer] if answer else [], True
        else:
            lines = english.rows(translation or "", cpl)
            fits = len(lines) <= lpb and all(english.cells(row) <= cpl for row in lines)
    else:
        text = _TAG.sub(r"\1", translation or "")
        lines = [line.replace("[[", "[") for line in wrap_lines(text, cpl)]
        fits = len(lines) <= lpb
    return {"lines": lines, "fits": fits, "chars_per_line": cpl, "lines_per_box": lpb,
            "longest_row": max(map(measure, lines), default=0)}


def _failures(db: Session) -> dict[int, list[str]]:
    """Errors of the latest pipeline run, per line id."""
    job = latest_pipeline_job(db)
    out: dict[int, list[str]] = defaultdict(list)
    for entry in job.log if job else []:
        for line_id in entry["line_ids"]:
            out[line_id].append(entry["error"])
    return out


def _reasons(line: Line, failures: dict[int, list[str]]) -> list[dict]:
    reasons = [
        {
            "kind": "qc",
            "label": qc_label(i),
            "message": i["message"],
            "rule": i["rule"],
            "key": i.get("key", ""),
            "severity": i.get("severity", "error"),
        }
        for i in line.qc_issues
    ]
    reasons += [
        {
            "kind": "flag",
            "label": ("Blocked by prompt filter" if f.get("kind") == BLOCKED_KIND
                      else "Sent back" if f.get("stage") == SENT_BACK_STAGE else "Flag"),
            "message": f["note"],
        }
        for f in line.flags
    ]
    for error in failures.get(line.id, []):
        label = next((p for p in _FAILURE_LABELS if error.startswith(f"{p}:")), "Invalid reply")
        reasons.append({"kind": "failed", "label": label, "message": error})
    if line.status == ORPHANED:
        reasons.append({"kind": "orphaned", "label": "Orphaned", "message": ORPHANED_MESSAGE})
    return reasons


def queue_reasons(db: Session) -> dict[int, list[str]]:
    failures = _failures(db)
    return {line.id: [r["label"] for r in _reasons(line, failures)] for line in db.query(Line).filter(needs_you_filter(db))}


def queue_terms(db: Session) -> dict[int, set[str]]:
    """The glossary terms (source side) each queue line breaks."""
    return {
        line_id: {i["key"] for i in issues if i["rule"] == GLOSSARY_CONSISTENCY and i.get("key")}
        for line_id, issues in db.query(Line.id, Line.qc_issues).filter(needs_you_filter(db))
    }


def _term_counts(db: Session) -> list[dict]:
    """The queue's glossary terms, the one holding the most lines back first, with the entry that decides them."""
    counts = Counter(term for terms in queue_terms(db).values() for term in terms)
    entries = {e.source_term: e for e in db.query(GlossaryEntry)}
    out = []
    for term, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        entry = entries.get(term)
        out.append({"term": term, "count": count, "entry_id": entry.id if entry else None,
                    "target": entry.target_term if entry else None, "category": entry.category if entry else None})
    return out


def line_outs(db: Session, project: Project, lines: list[Line], with_reasons: bool = False) -> list[dict]:
    config = parser_config(project)
    file_ids = {line.file_id for line in lines}
    paths = dict(db.query(ScriptFile.id, ScriptFile.relative_path).filter(ScriptFile.id.in_(file_ids)))
    line_ids = [line.id for line in lines]
    responses = db.query(AiResponse.line_id, AiResponse.note).filter(
        AiResponse.line_id.in_(line_ids), AiResponse.note.isnot(None)
    )
    notes = dict(responses.order_by(AiResponse.id))  # dict() keeps the last, so the latest non-empty note
    names = speaker_names(db)
    latest = latest_stage_subquery(db)
    answers = answer_stages(db, line_ids)
    wrote = {answer.revision_id: answer.stage for answer in answers}
    stages = {line_id: wrote.get(revision_id, stage)
              for revision_id, line_id, stage in db.query(latest).filter(latest.c.line_id.in_(line_ids))}
    raised = {(answer.line_id, answer.saved_stage, answer.note): answer.stage for answer in answers}
    failures = _failures(db) if with_reasons else {}
    out = []
    for line in lines:
        source, translation = _views(line, config, project.engine)
        out.append({
            "id": line.id,
            "character_id": line.character_id,
            "file_id": line.file_id,
            "file_path": paths[line.file_id],
            "ordinal": line.ordinal,
            "line_type": line.line_type,
            "speaker_raw": line.speaker_raw,
            "speaker_en": names.get(line.speaker_raw.strip()) if line.speaker_raw else None,
            "last_stage": stages.get(line.id),
            "source": source,
            "translation": translation,
            "status": line.status,
            "qc_status": line.qc_status,
            "qc_issues": line.qc_issues,
            "flags": [{**flag, "stage": raised.get((line.id, flag.get("stage"), flag.get("note")), flag.get("stage"))}
                      for flag in line.flags or []],
            "note": notes.get(line.id),
            "reasons": [r["label"] for r in _reasons(line, failures)] if with_reasons else [],
            "preview": _preview(line.translation, project, config, line.font_size, line.line_type),
        })
    return out


def _line(db: Session, line_id: int) -> Line:
    if (line := db.get(Line, line_id)) is None:
        raise HTTPException(status_code=404, detail="line not found")
    return line


def _locked_line(db: Session, line_id: int) -> Line:
    """The line, read in a transaction that a no-op write opened: it holds SQLite's write lock until the commit,
    so an import cannot orphan the line between the checks on this read and the write."""
    no_op = update(Line).where(Line.id == line_id).values(status=Line.status)
    db.execute(no_op, execution_options={"synchronize_session": False})
    if (line := db.get(Line, line_id, populate_existing=True)) is None:
        raise HTTPException(status_code=404, detail="line not found")
    return line


CHANGED_MESSAGE = "the line changed while the assistant worked; nothing was written"


def expect_unchanged(line: Line, expect: dict | None) -> None:
    """The assistant's write is refused if a person touched the line since its `{status, translation}` snapshot.
    Called under `_locked_line` right before the write, so nothing can land between the check and the write.
    The plain routes pass no expectation and keep replacing a person's edit made while the runner worked."""
    if expect is not None and (line.status, line.translation) != (expect.get("status"), expect.get("translation")):
        raise HTTPException(status_code=409, detail=CHANGED_MESSAGE)


@router.get("/files")
def files(ctx: ProjectContext = Depends(project_ctx)) -> list[dict]:
    with ctx.Session() as db:
        live = and_(Line.file_id == ScriptFile.id, Line.status != ORPHANED)
        rows = (
            db.query(ScriptFile.id, ScriptFile.relative_path, func.count(Line.id))
            .outerjoin(Line, live)
            .group_by(ScriptFile.id)
            .order_by(ScriptFile.relative_path)
        )
        statuses: dict[int, dict[str, int]] = defaultdict(dict)
        for file_id, status, count in (db.query(Line.file_id, Line.status, func.count(Line.id))
                                       .filter(Line.status != ORPHANED).group_by(Line.file_id, Line.status)):
            statuses[file_id][status] = count
        triage = dict(db.query(Line.file_id, func.count(Line.id))
                      .filter(needs_you_filter(db)).group_by(Line.file_id))
        return [{"id": i, "relative_path": path, "lines": n, "by_status": statuses[i],
                 "triage": triage.get(i, 0)} for i, path, n in rows]


MAX_IDS = 50


def _parse_ids(raw: str) -> list[int]:
    try:
        ids = [int(part) for part in raw.split(",")]
    except ValueError:
        raise HTTPException(status_code=422, detail="ids must be line ids") from None
    if len(ids) > MAX_IDS:
        raise HTTPException(status_code=422, detail=f"at most {MAX_IDS} ids")
    return ids


@router.get("/lines")
def window(
    offset: int = Query(0, ge=0),
    limit: int = Query(200, ge=1),
    file_id: int | None = None,
    speaker: str | None = None,
    status: str | None = None,
    qc: str | None = None,
    q: str | None = None,
    agent: bool = False,
    character_id: int | None = None,
    source: str | None = None,
    needs_you: bool = False,
    reason: str | None = None,
    term: str | None = None,
    ids: str | None = None,
    ctx: ProjectContext = Depends(project_ctx),
) -> dict:
    wanted_ids = _parse_ids(ids) if ids is not None else None
    if reason is not None:
        if not needs_you:
            raise HTTPException(status_code=422, detail="reason needs needs_you")
        if reason not in GROUP_LABELS:
            raise HTTPException(status_code=422, detail="unknown reason")
    if term is not None and reason != GLOSSARY_GROUP:
        raise HTTPException(status_code=422, detail="term needs the glossary reason")
    with ctx.Session() as db:
        project = _project(db, ctx)
        if needs_you:
            query = scope_query(db, file_id=file_id, speaker=speaker, status=status, qc=qc, q=q,
                                character_id=character_id, source=source, include_orphans=True).filter(needs_you_filter(db))
            if reason is not None:
                matching_ids = [id for id, labels in queue_reasons(db).items() if reason in line_groups(labels)]
                query = query.filter(line_id_in(matching_ids, "reason_line_ids"))
            if term is not None:
                query = query.filter(line_id_in([id for id, terms in queue_terms(db).items() if term in terms], "term_line_ids"))
        else:
            query = scope_query(db, file_id=file_id, speaker=speaker, status=status, qc=qc, q=q, agent=agent,
                                character_id=character_id, source=source)
        if wanted_ids is not None:
            query = query.filter(line_id_in(wanted_ids, "wanted_line_ids"))
        page = query.order_by(ScriptFile.relative_path, Line.ordinal).offset(offset).limit(min(limit, MAX_LIMIT))
        return {"total": query.count(), "items": line_outs(db, project, page.all(), with_reasons=needs_you)}


@router.get("/lines/counts")
def line_counts(file_id: int | None = None, q: str | None = None,
                ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        scope = scope_query(db, file_id=file_id, q=q)
        statuses = dict(scope.with_entities(Line.status, func.count(Line.id)).group_by(Line.status))
        statuses[ORPHANED] = scope_query(db, file_id=file_id, q=q, status=ORPHANED).count()
        qc = {"clean": 0, "warning": 0, "error": 0}
        qc.update(dict(scope.with_entities(Line.qc_status, func.count(Line.id)).group_by(Line.qc_status)))
        files = dict(scope.with_entities(Line.file_id, func.count(Line.id)).group_by(Line.file_id)) if q else {}
        return {"total": scope.count(), "status": statuses, "qc": qc,
                "agent": scope_query(db, file_id=file_id, q=q, agent=True).count(), "files": files}


@router.get("/triage/counts")
def needs_you_counts(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        by_line = queue_reasons(db)
        return {"total": len(by_line), "groups": group_counts(by_line), "terms": _term_counts(db)}


@router.get("/lines/{line_id}/detail")
def detail(line_id: int, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        config = parser_config(project)
        line = _line(db, line_id)
        live = db.query(Line).filter(Line.file_id == line.file_id, Line.status != ORPHANED)
        before = live.filter(Line.ordinal < line.ordinal).order_by(Line.ordinal.desc()).limit(2).all()[::-1]
        # The row index in the Scripts window filtered to this file (to Orphaned, for an orphan), so a link can scroll to it.
        same_kind = Line.status == ORPHANED if line.status == ORPHANED else Line.status != ORPHANED
        position = db.query(Line).filter(Line.file_id == line.file_id, same_kind, Line.ordinal < line.ordinal).count()
        after = live.filter(Line.ordinal > line.ordinal).order_by(Line.ordinal).limit(1).all()

        def context(other: Line) -> dict:
            source, translation = _views(other, config, project.engine)
            return {"id": other.id, "speaker_raw": other.speaker_raw, "source": source, "translation": translation}

        return {
            "line": line_outs(db, project, [line])[0],
            "before": [context(other) for other in before],
            "after": [context(other) for other in after],
            "reasons": _reasons(line, _failures(db)),
            "position": position,
        }


@router.get("/lines/{line_id}/history")
def history(line_id: int, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        config = parser_config(project)
        line = _line(db, line_id)
        masked = _masked(line, config, project.engine)
        view = (lambda t: t) if masked is None else (lambda t: mask_translation(t, masked))
        return {"entries": build_history(db, line, view)}


@router.patch("/lines/{line_id}")
def edit(line_id: int, body: LineEdit, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    return edit_line_text(ctx, line_id, body.translation)


@router.post("/lines/{line_id}/preview")
def preview_line(line_id: int, body: LineEdit, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        line = _line(db, line_id)
        config = parser_config(project)
        masked = _masked(line, config, project.engine)
        if masked is None:
            raise HTTPException(status_code=409, detail=REIMPORT_DETAIL)
        return _preview(unmask(body.translation, masked), project, config, line.font_size, line.line_type)


def edit_line_text(ctx: ProjectContext, line_id: int, translation: str, note: str | None = None,
                   expect: dict | None = None) -> dict:
    """The owner's edit. The assistant passes a `note` (History shows it) and the snapshot it was approved against."""
    with ctx.Session() as db:
        project = _project(db, ctx)
        config = parser_config(project)
        line = _locked_line(db, line_id)
        expect_unchanged(line, expect)
        if line.status == ORPHANED:  # only a discard, and no parse: orphans often predate the parser settings
            if clean(translation, tuple(config.tag_classes.get("reflow", ()))):
                # a translation would bring it back to life at its parked ordinal
                raise HTTPException(status_code=409, detail="an orphaned line can only have its translation discarded")
            text = ""
        else:
            if (masked := _masked(line, config, project.engine)) is None:
                raise HTTPException(status_code=409, detail=REIMPORT_DETAIL)
            text = unmask(translation, masked)
            line.status = "reviewed" if text else "untranslated"
        line.translation = text or None
        line.flags = []
        line.qc_ignored = []
        revision = Revision(line_id=line.id, stage="human", author="human", text=text)
        db.add(revision)
        if note is not None:
            db.flush()
            db.add(AiResponse(line_id=line.id, stage="human", author="human", action="edited", note=note,
                              revision_id=revision.id))
        apply_qc(line, config)
        db.commit()
        return line_outs(db, project, [line])[0]


@router.post("/lines/{line_id}/approve")
def approve(line_id: int, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    return approve_line(ctx, line_id)


def approve_line(ctx: ProjectContext, line_id: int, expect: dict | None = None) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        line = _locked_line(db, line_id)
        expect_unchanged(line, expect)
        if line.status == ORPHANED:
            raise HTTPException(status_code=409, detail="orphaned lines cannot be approved")
        if line.translation is None:
            raise HTTPException(status_code=409, detail="line has no translation")
        line.status = "approved"
        line.flags = []
        db.commit()
        return line_outs(db, project, [line])[0]


def _editable(line: Line, config: ParserConfig, engine: str) -> None:
    """A translation can be written to the line: it is live and its source still parses."""
    if line.status == ORPHANED:  # a translation would bring it back to life at its parked ordinal
        raise HTTPException(status_code=409, detail="an orphaned line cannot be re-translated")
    if _masked(line, config, engine) is None:
        raise HTTPException(status_code=409, detail=REIMPORT_DETAIL)


@router.post("/lines/{line_id}/retranslate")
def retranslate(line_id: int, request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    """One line through the draft runner, now. A person asked for it, so it replaces a reviewed or approved
    translation too (the Lock invariant binds jobs); it is no job, so job_id is None."""
    return retranslate_line(line_id, request.app, ctx)


def retranslate_line(line_id: int, app, ctx: ProjectContext, expect: dict | None = None) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        config = parser_config(project)
        line = _line(db, line_id)
        _editable(line, config, project.engine)
        expect_unchanged(line, expect)  # no runner call is wasted on a line that is already off limits
        policy = capture_policy(project, line)
        try:
            runner = runner_for(app.state.settings, project, "draft")
        except AgyPathError as e:
            raise HTTPException(status_code=409, detail=str(e)) from None
        except LookupError:
            raise HTTPException(status_code=409, detail="no draft runner") from None
        try:
            result = runner.translate(build_request(db, project, [line], config))
        except RunnerError as e:  # retries are exhausted
            raise HTTPException(status_code=502, detail=f"Runner error: {e}") from None
        if (reply := result.replies.get(line.id)) is None:
            raise HTTPException(status_code=502, detail="Invalid reply: no valid entry for the line")
        line = _locked_line(db, line_id)  # an import may have orphaned it while the runner worked
        if not policy_matches(db, line_id, policy):
            raise HTTPException(status_code=409, detail="settings changed while translating; try again")
        _editable(line, config, project.engine)
        expect_unchanged(line, expect)
        save_translation(db, line, reply, stage="draft", author=runner.author, job_id=None, config=config)
        db.commit()
        return line_outs(db, project, [line])[0]


@router.post("/lines/{line_id}/autofix")
def autofix(line_id: int, request: Request, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    """One line through the autofix runner, now. A person asked for it, so it replaces a reviewed or approved
    translation too if it makes strict QC progress; it is no job, so job_id is None."""
    return autofix_line(line_id, request.app, ctx)


def autofix_line(line_id: int, app, ctx: ProjectContext, expect: dict | None = None) -> dict:
    with ctx.Session() as db:
        project = _project(db, ctx)
        config = parser_config(project)
        line = _line(db, line_id)
        _editable(line, config, project.engine)
        expect_unchanged(line, expect)
        policy = capture_policy(project, line)
        if line.qc_status == "clean":
            raise HTTPException(status_code=409, detail="nothing to fix")
        try:
            runner = runner_for(app.state.settings, project, "autofix")
        except AgyPathError as e:
            raise HTTPException(status_code=409, detail=str(e)) from None
        except LookupError:
            raise HTTPException(status_code=409, detail="no autofix runner") from None
        try:
            result = runner.translate(build_autofix_request(db, project, [line], config))
        except RunnerError as e:  # retries are exhausted
            raise HTTPException(status_code=502, detail=f"Runner error: {e}") from None
        if (reply := result.replies.get(line.id)) is None:
            raise HTTPException(status_code=502, detail="Invalid reply: no valid entry for the line")
        line = _locked_line(db, line_id)  # an import may have orphaned it while the runner worked
        if not policy_matches(db, line_id, policy):
            raise HTTPException(status_code=409, detail="settings changed while translating; try again")
        _editable(line, config, project.engine)
        expect_unchanged(line, expect)
        if line.qc_status == "clean":  # fixed or dismissed meanwhile, say by a second Alt+Q
            raise HTTPException(status_code=409, detail="nothing to fix")
        outcome = apply_fix(db, line, reply, author=runner.author, job_id=None, config=config)
        db.commit()
        return {"line": line_outs(db, project, [line])[0], "outcome": outcome.action, "note": outcome.note}

