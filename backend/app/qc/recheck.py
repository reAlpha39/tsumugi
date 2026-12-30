"""QC batch re-check and preview engine."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.db.models import Line, Project
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import effective_config
from app.importer import ORPHANED
from app.needs_reasons import GROUP_LABELS, line_groups, reason_group
from app.projects import parser_config
from app.qc.address import addresses_of
from app.qc.rules import apply_qc, glossary_source, qc_env, qc_label, run_qc

SAMPLE_COUNT = 10


@dataclass(frozen=True)
class RecheckReport:
    checked: int
    sent_back: int
    by_reason: dict[str, int]
    samples: list[dict]


def translated_lines(db: Session) -> list[Line]:
    return db.query(Line).filter(Line.translation.is_not(None), Line.status != ORPHANED).all()


def _reason(label: str) -> str:
    """The Triage group a label counts under. A label Triage does not group (Encoding) keeps its own name."""
    group = reason_group(label)
    return label if group is None else GROUP_LABELS[group]


def preview(db: Session) -> RecheckReport:
    """Run QC over all translated lines, returning would_send_back counts and samples without modifying DB."""
    lines = translated_lines(db)
    if not lines:
        return RecheckReport(checked=0, sent_back=0, by_reason={}, samples=[])

    project = db.query(Project).one_or_none()
    config = parser_config(project) if project is not None else ParserConfig()
    env = qc_env(db)
    addresses = addresses_of(db, lines, env)

    checked = len(lines)
    would_send_back = 0
    by_reason: Counter[str] = Counter()
    candidates_by_reason: dict[str, list[dict]] = defaultdict(list)

    for line in lines:
        issues = run_qc(line.source_raw, line.translation, config, line.qc_ignored, env=env, line_type=line.line_type, font_size=line.font_size, address=addresses.get(line.id))
        if line.status == "accepted" and issues:
            would_send_back += 1
            labels = [qc_label(asdict(iss)) for iss in issues]
            by_reason.update({_reason(label) for label in labels})
            for iss, label in zip(issues, labels, strict=True):
                candidates_by_reason[_reason(label)].append(
                    {
                        "line_id": line.id,
                        "label": label,
                        "reason": _reason(label),
                        "message": iss.message,
                        "translation": line.translation,
                    }
                )

    samples: list[dict] = []
    seen_line_ids: set[int] = set()
    groups = list(candidates_by_reason.keys())
    indices = {g: 0 for g in groups}

    while len(samples) < SAMPLE_COUNT and groups:
        added = False
        for g in groups:
            cand_list = candidates_by_reason[g]
            idx = indices[g]
            while idx < len(cand_list):
                cand = cand_list[idx]
                idx += 1
                if cand["line_id"] not in seen_line_ids:
                    seen_line_ids.add(cand["line_id"])
                    samples.append(cand)
                    added = True
                    indices[g] = idx
                    break
            indices[g] = idx
            if len(samples) == SAMPLE_COUNT:
                break
        if not added:
            break

    return RecheckReport(
        checked=checked,
        sent_back=would_send_back,
        by_reason=dict(by_reason),
        samples=samples,
    )


def recheck_lines(db: Session, lines: list[Line], cause: str) -> RecheckReport:
    """Run apply_qc on each line, demote accepted lines with issues, and record on project if any moved."""
    if not lines:
        return RecheckReport(checked=0, sent_back=0, by_reason={}, samples=[])

    project = db.query(Project).one_or_none()
    config = parser_config(project) if project is not None else ParserConfig()
    env = qc_env(db)
    addresses = addresses_of(db, lines, env)

    checked = len(lines)
    sent_back = 0
    by_reason: Counter[str] = Counter()

    for line in lines:
        was_accepted = line.status == "accepted"
        apply_qc(line, config, env, address=addresses.get(line.id))
        if was_accepted and line.status == "drafted":
            sent_back += 1
            labels = [qc_label(iss) for iss in line.qc_issues]
            for grp in line_groups(labels):
                by_reason[GROUP_LABELS[grp]] += 1

    if sent_back > 0 and project is not None:
        project.last_qc_recheck = {
            "at": datetime.now(UTC).isoformat(),
            "cause": cause,
            "checked": checked,
            "sent_back": sent_back,
            "by_reason": dict(by_reason),
        }

    db.flush()
    return RecheckReport(
        checked=checked,
        sent_back=sent_back,
        by_reason=dict(by_reason),
        samples=[],
    )


def recheck_terms(db: Session, terms: Iterable[str], cause: str) -> RecheckReport:
    """Re-check translated lines whose masked plain source (what the glossary rule matches) contains any non-empty term."""
    clean_terms = [t for t in terms if t]
    if not clean_terms:
        return RecheckReport(checked=0, sent_back=0, by_reason={}, samples=[])

    project = db.query(Project).one_or_none()
    config = parser_config(project) if project is not None else ParserConfig()

    def matches(line: Line) -> bool:
        line_config = effective_config(config, engine=project.engine if project is not None else "kirikiri",
                                       line_type=line.line_type)
        source = glossary_source(line.source_raw, line_config)
        return source is not None and any(term in source for term in clean_terms)

    return recheck_lines(db, [line for line in translated_lines(db) if matches(line)], cause)
