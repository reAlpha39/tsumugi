"""DB side of import: upsert script files and match (re-)imported messages to existing lines (spec 4.2)."""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.db.models import Line, ScriptFile
from app.engines.base import ExtractedMessage, ImportResult
from app.glossary_forms import drop_term_notes

ORPHANED = "orphaned"


@dataclass(frozen=True)
class ImportSummary:
    kept: int
    moved: int
    new: int
    orphaned: int


def apply_import(db: Session, result: ImportResult) -> ImportSummary:
    """Runs in the caller's transaction: it flushes but never commits. Line.translation is never touched,
    so no Revision is written. A file missing from `result` orphans all of its lines.

    Files are identified by lowercased basename (Decision 8 makes it unique), so a script that moves
    between archives or into an extracted folder keeps its lines; its relative_path is updated."""
    files = {_file_key(f.relative_path): f for f in db.query(ScriptFile)}
    incoming = {_file_key(f.relative_path): f for f in result.files}
    totals = [0, 0, 0, 0]
    for key in sorted(files.keys() | incoming.keys()):
        extracted = incoming.get(key)
        script = files.get(key)
        if script is None:
            script = ScriptFile(relative_path=extracted.relative_path, source_sha256=extracted.source_sha256)
            db.add(script)
            db.flush()  # assigns script.id
        elif extracted is not None:
            script.relative_path = extracted.relative_path
            script.source_sha256 = extracted.source_sha256
        counts = _match_file(db, script.id, extracted.messages if extracted else [])
        totals = [a + b for a, b in zip(totals, counts)]
    return ImportSummary(*totals)


def _file_key(relative_path: str) -> str:
    return relative_path.rsplit("/", 1)[-1].lower()


def _match_file(db: Session, file_id: int, messages: list[ExtractedMessage]) -> tuple[int, int, int, int]:
    # Orphans are never matched again; their translations are copied over by hand (spec 4.2).
    old = db.query(Line).filter(Line.file_id == file_id, Line.status != ORPHANED).all()
    by_ordinal = {line.ordinal: line for line in old}

    # Rule 1: same ordinal and same hash.
    kept = {
        m.ordinal: by_ordinal[m.ordinal]
        for m in messages
        if m.ordinal in by_ordinal and by_ordinal[m.ordinal].source_hash == m.source_hash
    }
    kept_ids = {line.id for line in kept.values()}
    by_hash: dict[str, list[Line]] = {}
    for line in old:
        if line.id not in kept_ids:
            by_hash.setdefault(line.source_hash, []).append(line)

    # Rule 2: same hash, nearest old ordinal. ponytail: greedy in new-ordinal order, not a global optimum.
    moved: dict[int, Line] = {}
    for m in messages:
        if m.ordinal not in kept and (candidates := by_hash.get(m.source_hash)):
            line = min(candidates, key=lambda c: (abs(c.ordinal - m.ordinal), c.ordinal))
            candidates.remove(line)
            moved[m.ordinal] = line
    matched_ids = kept_ids | {line.id for line in moved.values()}
    orphans = [line for line in old if line.id not in matched_ids]

    # Decisions 10/11: park movers and orphans at -id first. Ids are unique, so no parked ordinal can hit
    # another parked line or an older orphan under UNIQUE(file_id, ordinal); only kept lines stay >= 0.
    for line in [*moved.values(), *orphans]:
        line.ordinal = -line.id
    for line in orphans:
        line.status = ORPHANED
    drop_term_notes(db, [line.id for line in orphans])
    db.flush()

    new = 0
    for m in messages:
        line = kept.get(m.ordinal) or moved.get(m.ordinal)
        if line is None:  # Rule 3
            new += 1
            db.add(
                Line(
                    file_id=file_id,
                    ordinal=m.ordinal,
                    line_type=m.line_type,
                    speaker_raw=m.speaker_raw,
                    source_raw=m.source_raw,
                    source_hash=m.source_hash,
                    font_size=m.font_size,
                    translation=None,
                    status="untranslated",
                )
            )
        else:
            line.ordinal = m.ordinal
            line.line_type = m.line_type
            line.speaker_raw = m.speaker_raw
            line.source_raw = m.source_raw
            line.font_size = m.font_size
    db.flush()
    return len(kept), len(moved), new, len(orphans)
