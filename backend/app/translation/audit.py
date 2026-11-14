"""Term audit: candidate terms and their evidence over already translated lines (spec 2026-11-14, Part 2)."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.db.models import GlossaryEntry, Line
from app.engines.kirikiri.ks_parser import ParseError, ParserConfig
from app.importer import ORPHANED
from app.qc.rules import glossary_source
from app.translation.candidates import MIN_LINES, Candidate, find_candidates, pick_lines, plain_text
from app.translation.names import _flat

AUDIT_MIN_LINES = 2
AUDIT_SAMPLES = 12
AUDIT_CAP: int | None = None
NAME_SUFFIXES: tuple[str, ...] = (
    "山", "島", "家", "部", "会", "学園", "学院", "高校", "神社", "寺", "町", "村", "駅", "店",
    "屋", "湖", "川", "橋", "院", "堂", "館", "荘", "亭", "号", "団", "組", "祭",
)  # fmt: skip


@dataclass(frozen=True)
class ContextLine:
    source: str
    english: str


@dataclass(frozen=True)
class AuditSample:
    line_id: int
    source: str
    english: str
    before: ContextLine | None
    after: ContextLine | None


@dataclass(frozen=True)
class AuditTerm:
    term: str
    line_ids: tuple[int, ...]
    samples: tuple[AuditSample, ...]


def audit_min_lines(term: str, kinds: tuple[str, ...]) -> int:
    """2 lines for katakana runs and kanji runs ending in a name suffix (longer than it); else MIN_LINES."""
    if "katakana" in kinds:
        return AUDIT_MIN_LINES
    if "kanji" in kinds and any(term.endswith(s) and len(term) > len(s) for s in NAME_SUFFIXES):
        return AUDIT_MIN_LINES
    return MIN_LINES


def is_covered(term: str, entries: Sequence[GlossaryEntry]) -> bool:
    """True when an entry's source term equals, sits inside or contains the term, or an exclusion contains it."""
    return any(
        e.source_term in term
        or term in e.source_term
        or any(term in x for x in (e.source_exclusions or ()))
        for e in entries
    )


def _translated(line: Line) -> bool:
    return line.status != ORPHANED and bool((line.translation or "").strip())


def audit_candidates(
    lines: Sequence[Line],
    config: ParserConfig,
    names: set[str],
    entries: Sequence[GlossaryEntry],
    skip: set[str],
) -> tuple[list[Candidate], int]:
    """Candidates over translated, non-orphaned lines that no glossary entry already covers."""
    return find_candidates(
        [line for line in lines if _translated(line)],
        config,
        names,
        skip,
        cap=AUDIT_CAP,
        min_lines_for=audit_min_lines,
        skip_if=lambda term: is_covered(term, entries),
    )


def _context(line: Line | None, config: ParserConfig) -> ContextLine | None:
    if line is None or line.status == ORPHANED:
        return None
    try:
        return ContextLine(plain_text(line, config), _flat(line.translation) if line.translation else "")
    except ParseError:
        return None


def audit_terms(candidates: Sequence[Candidate], lines: Sequence[Line], config: ParserConfig) -> list[AuditTerm]:
    """Every translated line holding each term (what recheck_terms matches), and up to AUDIT_SAMPLES of them with neighbours."""
    by_id = {line.id: line for line in lines}
    by_place = {(line.file_id, line.ordinal): line for line in lines}
    ordered = sorted((line for line in lines if _translated(line)), key=lambda l: (l.file_id, l.ordinal))
    holders = [(line, glossary_source(line.source_raw, config)) for line in ordered]
    result: list[AuditTerm] = []
    for candidate in candidates:
        term_ids = tuple(line.id for line, text in holders if text is not None and candidate.term in text)
        picked = pick_lines(replace(candidate, line_ids=term_ids), by_id, AUDIT_SAMPLES)
        samples = tuple(
            AuditSample(
                line_id=line.id,
                source=plain_text(line, config),
                english=_flat(line.translation) if line.translation else "",
                before=_context(by_place.get((line.file_id, line.ordinal - 1)), config),
                after=_context(by_place.get((line.file_id, line.ordinal + 1)), config),
            )
            for line in picked
        )
        result.append(AuditTerm(candidate.term, term_ids, samples))
    return result
