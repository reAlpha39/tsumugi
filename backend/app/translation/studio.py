"""Render a single line and select renderable examples for Prompt Studio."""

import random

from sqlalchemy.orm import Session

from app.db.models import GlossaryEntry, Line, Project
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask_for_line, mask_translation
from app.projects import parser_config
from app.translation.autofix import build_autofix_request
from app.translation.earlier import earlier_text
from app.translation.escalate import build_escalate_request
from app.translation.fluency import build_fluency_request
from app.translation.pipeline import build_request
from app.translation.judge import ASKING_STAGES, Ask, Option, build_judge_request
from app.translation.names import plain_source
from app.translation.prompt import TemplateText
from app.translation.review import build_review_request
from app.translation.rereview_check import CheckCase, build_check_request
from app.translation.runners import ChunkRequest

STUDIO_STAGES = ("draft", "review", "fluency", "autofix", "escalate", "judge", "rereview_check")
_BUILDERS = dict(zip(STUDIO_STAGES, (build_request, build_review_request, build_fluency_request,
                                    build_autofix_request, build_escalate_request,
                                    lambda db, project, lines, config, template: build_judge_studio_request(
                                        db, project, lines[0], template, config),
                                    lambda db, project, lines, config, template: build_check_studio_request(
                                        db, project, lines[0], template))))


NO_ENTRY = "(no entry in this line)"


class NotRenderable(ValueError):
    pass


class NeedsFluencyChange(NotRenderable):
    pass


def _fluency_earlier(db: Session, line: Line):
    earlier = earlier_text(db, line, ignore_reviews=True)  # like the Review tab: a finished line still has an example
    return earlier if earlier is not None and earlier.changed_by == "Fluency" else None


def build_check_studio_request(db: Session, project: Project, line: Line, template: TemplateText) -> ChunkRequest:
    """The check about one line whose only earlier change is Fluency's: the earlier English against the current."""
    earlier = _fluency_earlier(db, line)
    if earlier is None:
        raise NeedsFluencyChange("choose a Fluency-changed line: the check compares a line with the English Fluency replaced")
    case = CheckCase(line.id, earlier.text, line.translation)
    return build_check_request(db, project, line, case, frozenset({line.id}), template)


def build_judge_studio_request(
    db: Session, project: Project, line: Line, template: TemplateText, config: ParserConfig | None = None
) -> ChunkRequest:
    """One sample question about the line: its translation as the baseline, the same sentence as the one option,
    about the first glossary entry its source holds. Without one the entry is id 0 and the glossary reads
    `(no entry in this line)`, so the template still renders in full."""
    config = config or parser_config(project)
    masked = mask_for_line(line, config, engine=project.engine)
    source = plain_source(masked.view)
    entry = next((e for e in db.query(GlossaryEntry).order_by(GlossaryEntry.id) if e.source_term and e.source_term in source), None)
    translation = mask_translation(line.translation, masked) if masked.semantic_active else line.translation
    form = (entry.target_term if entry and entry.target_term else translation)
    ask = Ask(line.id, entry.id if entry else 0, translation, (Option(translation, form, "sample question"),))
    return build_judge_request(db, project, [line], [ask], config, template, no_entry=NO_ENTRY)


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
             (stage == "escalate" and line.status == "drafted" and (line.flags or line.qc_status != "clean")))
            and (stage != "rereview_check" or _fluency_earlier(db, line) is not None)]
    return (rng or random).sample(pool, min(max(count, 0), 5, len(pool)))
