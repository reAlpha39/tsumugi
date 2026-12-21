"""Who speaks on and around a line, as character ids, for the glossary rule's "you" for a form of address."""

from collections.abc import Iterable, Sequence

from sqlalchemy.orm import Session

from app.db.models import Line
from app.engines.kirikiri.ks_parser import ParserConfig
from app.qc.rules import ADDRESS_WINDOW, Address, Issue, QcEnv, qc_env, run_qc


def _expand(character_id: int | None, groups: dict[int, frozenset[int]]) -> frozenset[int]:
    if character_id is None:
        return frozenset()
    return frozenset({character_id}) | groups.get(character_id, frozenset())


def _address(ordinal: int, by_ordinal: dict[int, int | None], groups: dict[int, frozenset[int]]) -> Address:
    own = _expand(by_ordinal.get(ordinal), groups)
    around = frozenset().union(
        *(_expand(by_ordinal.get(o), groups) for o in range(ordinal - ADDRESS_WINDOW, ordinal + ADDRESS_WINDOW + 1) if o != ordinal)
    )
    return Address(speaker=own, present=around)


def _rows(db: Session, file_id: int, low: int, high: int) -> dict[int, int | None]:
    q = db.query(Line.ordinal, Line.character_id).filter(Line.file_id == file_id, Line.ordinal.between(max(low, 0), high))  # orphans are parked at a negative ordinal
    return {o: c for o, c in q}  # (file_id, ordinal) is unique


def address_of(db: Session, line: Line, env: QcEnv) -> Address | None:
    if not env.holders:
        return None
    rows = _rows(db, line.file_id, line.ordinal - ADDRESS_WINDOW, line.ordinal + ADDRESS_WINDOW)
    return _address(line.ordinal, rows, dict(env.holder_groups))


def addresses_of(db: Session, lines: Sequence[Line], env: QcEnv) -> dict[int, Address]:
    if not env.holders:
        return {}
    groups = dict(env.holder_groups)
    by_file: dict[int, list[Line]] = {}
    for line in lines:
        by_file.setdefault(line.file_id, []).append(line)
    out: dict[int, Address] = {}
    for file_id, group in by_file.items():
        ordinals = [l.ordinal for l in group]
        rows = _rows(db, file_id, min(ordinals) - ADDRESS_WINDOW, max(ordinals) + ADDRESS_WINDOW)
        out.update({l.id: _address(l.ordinal, rows, groups) for l in group})
    return out


def line_issues(db: Session, line: Line, text: str | None, config: ParserConfig, env: QcEnv) -> list[Issue]:
    """QC of `text` as the line's translation, the way a save of it would judge it (box, size and who speaks around)."""
    return run_qc(line.source_raw, text, config, line.qc_ignored, env=env, line_type=line.line_type,
                  font_size=line.font_size, address=address_of(db, line, env))


def recheck_address_terms(db: Session, cause: str, extra_terms: Iterable[str] = ()) -> None:
    """Re-check the lines of every held term, plus `extra_terms`: who speaks, and who a term belongs to, decide whether
    a "you" is accepted, so a speaker or link change can leave a stored line stale either way."""
    from app.qc.recheck import recheck_terms  # recheck imports this module

    terms = {t.source for t in qc_env(db).glossary if t.holder is not None} | set(extra_terms)
    if terms:
        recheck_terms(db, terms, cause)
