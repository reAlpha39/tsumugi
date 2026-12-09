"""Finds a family name the text gives a character that has only a given name (`常坂一登` for a character `一登`).

No model call: a known family name followed by a given-name-only character's key, in MIN_LINES lines or more, becomes
a `family_name` proposal. Accepting it is app.proposals' business."""

from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.characters import MIN_NAME_PART, NAME_PART_SPLIT
from app.db.models import Character, GlossaryEntry, Line, Proposal
from app.engines.kirikiri.ks_parser import ParseError, ParserConfig
from app.importer import ORPHANED
from app.person_names import is_group, name_part, owners, strip_honorifics
from app.proposals import OPEN_STATUSES
from app.translation.candidates import MIN_LINES, SAMPLES, plain_text

FAMILY_KIND = "family_name"
_ALL_STATUSES = ("pending", "flagged", "accepted", "rejected", "declined")
_OWNER_EDITS = ("name_jp", "family_en")


def _given_only(characters: Sequence[Character]) -> list[Character]:
    return [
        c
        for c in characters
        if not NAME_PART_SPLIT.search(c.name_jp)
        and len(c.name_jp) >= MIN_NAME_PART
        and not (c.family_en or "").strip()
        and not set(c.user_edited_fields or []) & set(_OWNER_EDITS)
        and not is_group(c, characters)
    ]


def _known_families(db: Session, characters: Sequence[Character]) -> dict[str, str]:
    """Family name -> English. Unowned `person` rows first, then the two-part characters' own family_en over them."""
    families: dict[str, str] = {}
    for entry in db.query(GlossaryEntry).filter(GlossaryEntry.category == "person").order_by(GlossaryEntry.id):
        english = (entry.target_term or "").strip()
        term = entry.source_term
        if english and not strip_honorifics(term)[1] and not owners(term, characters):
            families[term] = english
    for c in characters:
        parts = [p for p in NAME_PART_SPLIT.split(c.name_jp) if p]
        family_en = (c.family_en or "").strip()
        if len(parts) == 2 and family_en and name_part(c, parts[0]) == "family" and not is_group(c, characters):
            families[parts[0]] = family_en
    return families


def _texts(lines: Sequence[Line], config: ParserConfig) -> list[tuple[int, str]]:
    """The plain text of each line the Reference run reads, as `_collect_terms` skips them."""
    texts: list[tuple[int, str]] = []
    for line in lines:
        if line.status == ORPHANED or line.line_type == "choice":
            continue
        try:
            texts.append((line.id, plain_text(line, config)))
        except ParseError:
            continue
    return texts


def _skipped(db: Session) -> tuple[set[str], set[int]]:
    """The keys any earlier run settled, and the characters with a proposal still open."""
    rows = db.query(Proposal).filter(Proposal.kind == FAMILY_KIND, Proposal.status.in_(_ALL_STATUSES)).all()
    keys = {p.key for p in rows}
    open_ids = {(p.payload or {}).get("character_id") for p in rows if p.status in OPEN_STATUSES}
    return keys, open_ids


def propose_family_names(db: Session, lines: Sequence[Line], config: ParserConfig, job_id: int) -> list[Proposal]:
    """Adds one proposal per given-name-only character, for the family found before its key in the most lines (at
    least MIN_LINES), and returns them. The session is not committed."""
    characters = db.query(Character).all()
    families = _known_families(db, characters)
    decided, open_ids = _skipped(db)
    texts = _texts(lines, config)
    proposals: list[Proposal] = []
    for given in _given_only(characters):
        if given.id in open_ids:
            continue
        holding = [(line_id, text) for line_id, text in texts if given.name_jp in text]
        found: dict[str, list[int]] = defaultdict(list)
        for family in families:
            found[family] = [line_id for line_id, text in holding if family + given.name_jp in text]
        counts = {family: ids for family, ids in found.items() if len(ids) >= MIN_LINES}
        if not counts:
            continue
        family = max(sorted(counts), key=lambda f: len(counts[f]))
        key = family + given.name_jp
        if key in decided:
            continue
        ids = counts[family]
        proposal = Proposal(
            kind=FAMILY_KIND,
            key=key,
            status="pending",
            payload={
                "character_id": given.id,
                "name_jp": given.name_jp,
                "family_jp": family,
                "family_en": families[family],
                "line_count": len(ids),
                "sample_line_ids": ids[:SAMPLES],
            },
            note=f'"{key}" appears in {len(ids)} lines.',
            job_id=job_id,
        )
        db.add(proposal)
        proposals.append(proposal)
    return proposals
