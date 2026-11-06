"""QC API routes: re-check preview and apply, punctuation fix, dialogue quotes fix, and per-issue dismiss."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.lines import _locked_line, expect_unchanged, line_outs
from app.api.projects import _project, project_ctx
from app.db.models import AiResponse, Project, Revision
from app.engines.kirikiri.ks_parser import ParserConfig
from app.importer import ORPHANED
from app.projects import ProjectContext, parser_config
from app.qc.punctuation import to_ascii, with_dialogue_quotes
from app.qc.recheck import preview, recheck_lines, translated_lines
from app.qc.rules import GLOSSARY_CONSISTENCY, QcEnv, apply_qc, qc_env
from app.queries import refuse_if_pipeline_running
from app.translation.pipeline import LOCKED

router = APIRouter(prefix="/api/projects/{slug}")


class QCIssueDismiss(BaseModel):
    rule: str
    key: str = ""


def _settings(db: Session, ctx: ProjectContext) -> tuple[Project, ParserConfig, QcEnv]:
    project = _project(db, ctx)
    return project, parser_config(project), qc_env(db)


@router.post("/qc/recheck/preview")
def preview_qc_recheck(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        refuse_if_pipeline_running(db)
        report = preview(db)
        return {
            "checked": report.checked,
            "would_send_back": report.sent_back,
            "by_reason": report.by_reason,
            "samples": report.samples,
        }


@router.post("/qc/recheck")
def apply_qc_recheck(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        refuse_if_pipeline_running(db)
        report = recheck_lines(db, translated_lines(db), cause="Re-check QC")
        db.commit()
        return {
            "checked": report.checked,
            "sent_back": report.sent_back,
            "by_reason": report.by_reason,
        }


@router.post("/qc/fix-dialogue-quotes")
def fix_dialogue_quotes(ctx: ProjectContext = Depends(project_ctx)) -> dict:
    """One pass over lines translated before every stage kept a speech's quote marks. A line a person reviewed or
    approved is theirs and stays as it is."""
    with ctx.Session() as db:
        refuse_if_pipeline_running(db)
        _, config, env = _settings(db, ctx)
        fixed: list[int] = []
        for line in translated_lines(db):
            text = with_dialogue_quotes(line.source_raw, line.translation)
            if line.status in LOCKED or text == line.translation:
                continue
            line.translation = text
            rev = Revision(line_id=line.id, stage="qc", author="rule", text=text)
            db.add(rev)
            db.flush()
            db.add(AiResponse(line_id=line.id, stage="qc", author="rule", action="fixed",
                              note="Added the speech's quote marks", revision_id=rev.id))
            apply_qc(line, config, env)
            fixed.append(line.id)
        db.commit()
        return {"fixed": len(fixed), "line_ids": fixed}


@router.post("/lines/{line_id}/qc/fix-punctuation")
def fix_punctuation(line_id: int, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    return fix_punctuation_line(line_id, ctx)


def fix_punctuation_line(line_id: int, ctx: ProjectContext, expect: dict | None = None) -> dict:
    with ctx.Session() as db:
        line = _locked_line(db, line_id)
        expect_unchanged(line, expect)
        project, config, env = _settings(db, ctx)  # read under the lock, so a save that landed first is seen
        if line.status == ORPHANED or line.file_id is None:
            raise HTTPException(status_code=409, detail="orphaned lines cannot be edited")
        if not line.translation:
            raise HTTPException(status_code=409, detail="line has no translation")
        fixed, changes = to_ascii(line.translation)
        if not changes or fixed == line.translation:
            raise HTTPException(status_code=409, detail="no punctuation changes to fix")

        line.translation = fixed
        line.qc_ignored = []
        rev = Revision(line_id=line.id, stage="qc", author="rule", text=fixed)
        db.add(rev)
        db.flush()
        db.add(
            AiResponse(
                line_id=line.id,
                stage="qc",
                author="rule",
                action="fixed",
                note="Fixed punctuation: " + ", ".join(changes),
                revision_id=rev.id,
            )
        )
        apply_qc(line, config, env)
        db.commit()
        return line_outs(db, project, [line])[0]


@router.post("/lines/{line_id}/qc/dismiss")
def dismiss_issue(
    line_id: int,
    body: QCIssueDismiss,
    ctx: ProjectContext = Depends(project_ctx),
) -> dict:
    with ctx.Session() as db:
        line = _locked_line(db, line_id)
        project, config, env = _settings(db, ctx)  # read under the lock, so a save that landed first is seen
        if line.status == ORPHANED or line.file_id is None:
            raise HTTPException(status_code=409, detail="orphaned lines cannot be modified")
        if body.rule == GLOSSARY_CONSISTENCY and not body.key:  # one entry at a time, so a later term still shows
            raise HTTPException(status_code=409, detail="a glossary issue is dismissed per entry: key is required")
        token = f"{body.rule}:{body.key}" if body.key else body.rule
        if token in (line.qc_ignored or []):
            raise HTTPException(status_code=409, detail="issue already dismissed")
        matching_issues = [
            i
            for i in (line.qc_issues or [])
            if i.get("rule") == body.rule and (not body.key or i.get("key") == body.key)
        ]
        if not matching_issues:
            raise HTTPException(status_code=409, detail="issue not found on line")
        if any(i.get("severity") == "error" for i in matching_issues):
            raise HTTPException(status_code=409, detail="cannot dismiss error issues")

        line.qc_ignored = list(line.qc_ignored or []) + [token]
        apply_qc(line, config, env)
        db.commit()
        return line_outs(db, project, [line])[0]
