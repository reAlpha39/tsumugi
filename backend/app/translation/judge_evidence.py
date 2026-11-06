"""What the judge is shown about a glossary entry: how each form was used in accepted lines (Part 2)."""

from collections.abc import Collection, Sequence

from sqlalchemy.orm import Session

from app.db.models import GlossaryEntry, Line
from app.glossary_forms import forms_of
from app.translation.names import EMPTY, plain_source

SAMPLES = 3
SAMPLE_CUT = 150


def _count(n: int) -> str:
    return f"{n} accepted line" + ("" if n == 1 else "s")


def _cut(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= SAMPLE_CUT else text[:SAMPLE_CUT]


def _spread(lines: list[Line]) -> list[Line]:
    """One line per file before a second from the same file, in id order within each round."""
    by_file: dict[int, list[Line]] = {}
    for line in lines:
        by_file.setdefault(line.file_id, []).append(line)
    rounds = max(map(len, by_file.values()), default=0)
    return [files[i] for i in range(rounds) for files in by_file.values() if i < len(files)]


def _entry_evidence(db: Session, entry: GlossaryEntry, exclude: Collection[int]) -> str:
    head = f"{entry.source_term} (entry {entry.id}, {entry.kind})"
    # ponytail: LIKE on source_raw, so a term split by ruby or a tag in the raw text is missed; mask first if that bites
    candidates = (
        db.query(Line)
        .filter(Line.status == "accepted", Line.translation.is_not(None), Line.source_raw.contains(entry.source_term, autoescape=True))
        .filter(Line.id.not_in(exclude))
        .order_by(Line.id)
        .all()
    )
    candidates = [line for line in candidates if entry.source_term in plain_source(line.source_raw)]
    forms = [form for form in forms_of(db, entry) if form.strip()]
    uses = {form: [line for line in candidates if form.casefold() in line.translation.casefold()] for form in forms}
    used = {line.id: line for found in uses.values() for line in found}
    if not used:
        return f"{head}\nno accepted lines yet"
    rows = [f"{form}: {_count(len(found))}" for form, found in uses.items()]
    samples = [
        f"- #{line.id} {_cut(plain_source(line.source_raw))} → {_cut(line.translation)}"
        for line in _spread(sorted(used.values(), key=lambda line: line.id))[:SAMPLES]
    ]
    return "\n".join([head, *rows, *samples])


def judge_evidence(db: Session, entries: Sequence[GlossaryEntry], exclude_line_ids: Collection[int]) -> str:
    """Per entry: each form's accepted-line count and up to three sample lines from different scenes.
    The lines being judged are left out of both."""
    return "\n\n".join(_entry_evidence(db, entry, exclude_line_ids) for entry in entries) or EMPTY
