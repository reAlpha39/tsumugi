"""Gives a glossary entry the longer phrase its term nearly always stands in (大塔 becomes 星の大塔), so the entry stops
asking for its English in the lines that mean something else by the short term.

No model call: the English stays. Only an entry the judge accepted and nobody edited since is changed."""

from sqlalchemy.orm import Session

from app.db.models import Character, GlossaryEntry, Line, Proposal
from app.engines.kirikiri.ks_parser import ParserConfig
from app.importer import ORPHANED
from app.person_names import name_term_filter
from app.proposals import glossary_edited_since_accept
from app.translation.candidates import long_phrases


def _judge_accepted(prop: Proposal) -> bool:
    return ((prop.payload or {}).get("judged") or {}).get("verdict") in ("accept", "edit")


def lengthen_entries(db: Session, config: ParserConfig) -> list[tuple[str, str]]:
    """Each changed entry's old and new term. Its proposal is renamed with it, so Roll back still finds the entry; a
    phrase that already has an entry or a proposal leaves both alone. The session is not committed."""
    entries = {e.source_term: e for e in db.query(GlossaryEntry)}
    proposals = {p.key: p for p in db.query(Proposal).filter_by(kind="glossary")}
    chosen = {
        term for term, entry in entries.items()
        if (prop := proposals.get(term)) is not None and prop.status == "accepted" and _judge_accepted(prop)
        and not glossary_edited_since_accept(db, entry, prop.payload)
    }
    if not chosen:
        return []
    lines = db.query(Line).filter(Line.status != ORPHANED).all()
    phrases = long_phrases(lines, config, name_term_filter(db.query(Character).all()), chosen)
    changed = []
    for term, (phrase, _) in phrases.items():
        if phrase in entries or phrase in proposals:
            continue
        entries[term].source_term = proposals[term].key = phrase
        changed.append((term, phrase))
    db.flush()
    return changed
