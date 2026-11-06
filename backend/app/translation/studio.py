"""Render a single line and select renderable examples for Prompt Studio."""

import random

from sqlalchemy.orm import Session

from app.db.models import Line, Project
from app.projects import parser_config
from app.translation.autofix import build_autofix_request
from app.translation.escalate import build_escalate_request
from app.translation.fluency import build_fluency_request
from app.translation.pipeline import build_request
from app.translation.judge import ASKING_STAGES
from app.translation.prompt import TemplateText
from app.translation.review import build_review_request
from app.translation.runners import ChunkRequest

STUDIO_STAGES = ("draft", "review", "fluency", "autofix", "escalate")
_BUILDERS = dict(zip(STUDIO_STAGES, (build_request, build_review_request, build_fluency_request,
                                    build_autofix_request, build_escalate_request)))


class NotRenderable(ValueError):
    pass


def build_studio_request(db: Session, project: Project, stage: str, line: Line, template: TemplateText) -> ChunkRequest:
    if not line.source_raw:
        raise NotRenderable("line has no source")
    if stage != "draft" and not line.translation:
        raise NotRenderable("line has no translation")
    kwargs = {"template": template}
    if stage in ASKING_STAGES:
        kwargs["judge_on"] = bool((project.stage_runners or {}).get("judge"))
    if stage == "review":
        kwargs["ignore_reviews"] = True
    return _BUILDERS[stage](db, project, [line], parser_config(project), **kwargs)


def random_line_ids(db: Session, stage: str, count: int = 5, rng: random.Random | None = None) -> list[int]:
    if stage not in STUDIO_STAGES:
        raise ValueError(f"unknown stage: {stage}")
    # Every example must be renderable, including when its stage predicate is broader.
    lines = db.query(Line).filter(Line.source_raw != "").all()
    pool = [line.id for line in lines if
            (stage == "draft" or bool(line.translation)) and
            (stage not in ("autofix", "escalate") or
             (stage == "autofix" and line.qc_status != "clean") or
             (stage == "escalate" and line.status == "drafted" and (line.flags or line.qc_status != "clean")))]
    return (rng or random).sample(pool, min(max(count, 0), 5, len(pool)))
