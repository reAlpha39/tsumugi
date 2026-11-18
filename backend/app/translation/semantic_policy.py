"""Capture and compare the meaning of placeholders across runner calls."""
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.db.models import Line, Project
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import effective_config
from app.projects import parser_config
from app.semantic_macros import masking_context_key


@dataclass(frozen=True)
class PolicyStamp:
    engine: str
    line_type: str
    mapping: tuple[tuple[str, str], ...]
    masking_context: tuple


def _stamp(engine: str, line_type: str, config: ParserConfig) -> PolicyStamp:
    config = effective_config(config, engine=engine, line_type=line_type)
    return PolicyStamp(engine, line_type, tuple(sorted(config.semantic_macros.items())), masking_context_key(config))


def capture_policy(project: Project, line: Line) -> PolicyStamp:
    return _stamp(project.engine, line.line_type, parser_config(project))


def policy_matches(db: Session, line_id: int, expected: PolicyStamp) -> bool:
    line_type = db.query(Line.line_type).filter(Line.id == line_id).scalar()
    project = db.query(Project.engine, Project.parser_config).one_or_none()
    if line_type is None or project is None:
        return False
    return _stamp(project.engine, line_type, ParserConfig.from_dict(project.parser_config or {})) == expected
