"""Finds whose form of address a glossary term is (`いっくん`, `兄さん`, `常坂君`) by who answers when it is called out.

No model call. The owner decides whether glossary QC accepts "you" for the term (app.qc.address), so a Reference run
links the terms no character holds by name. An entry is linked once: `link_settled` keeps the owner's own change."""

from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass
import re

from sqlalchemy.orm import Session

from app.db.models import Character, GlossaryEntry, Line, Proposal
from app.engines.kirikiri.ks_parser import ParserConfig
from app.importer import ORPHANED
from app.person_names import all_owners, is_group, name_key_map, strip_honorifics
from app.proposals import OPEN_STATUSES
from app.qc.rules import ADDRESS_WINDOW, glossary_source
from app.translation.style_scope import is_mask_tag

MIN_CALLS = 5
MIN_SHARE = 0.7  # of the answered calls
MAX_OWN_USE = 0.03  # of the lines that hold the term: nobody calls themselves so
_CATEGORIES = ("person", "other")
_EDGE = r"[\s、。，．・！？!?…―～〜「」『』（）()]"


@dataclass(frozen=True)
class CallLink:
    term: str
    name: str
    answers: int
    calls: int


@dataclass(frozen=True)
class _Speech:
    ordinal: int
    speaker: int | None  # None: no single character the app knows
    text: str


@dataclass(frozen=True)
class _Found:
    character_id: int
    answers: int
    calls: int


def _scenes(db: Session, config: ParserConfig, known: Collection[int]) -> list[list[_Speech]]:
    """The spoken lines of each file in order. Speech without a name tag is a narration row that opens with a quote."""
    scenes: dict[int, list[_Speech]] = {}
    rows = (
        db.query(Line.file_id, Line.ordinal, Line.line_type, Line.character_id, Line.source_raw)
        .filter(Line.status != ORPHANED, Line.line_type != "choice")
        .order_by(Line.file_id, Line.ordinal)
    )
    for file_id, ordinal, line_type, character_id, source_raw in rows:
        text = (glossary_source(source_raw, config) or "").strip()
        if line_type == "dialogue" or text.startswith(("「", "『")):
            speaker = character_id if character_id in known else None
            scenes.setdefault(file_id, []).append(_Speech(ordinal, speaker, text))
    return list(scenes.values())


def _answer(scene: Sequence[_Speech], at: int) -> _Speech | None:
    """The next speech by somebody else within the window."""
    call = scene[at]
    for speech in scene[at + 1 :]:
        if speech.ordinal > call.ordinal + ADDRESS_WINDOW:
            return None
        if speech.speaker != call.speaker:
            return speech
    return None


def _owner(term: str, scenes: Sequence[Sequence[_Speech]]) -> _Found | None:
    called = re.compile(f"(?:^|{_EDGE}){re.escape(term)}(?:{_EDGE}|$)")
    said: Counter[int] = Counter()
    exchanges: set[tuple[str, str, int | None]] = set()  # a scene the game stores twice counts once
    for scene in scenes:
        for at, speech in enumerate(scene):
            if speech.speaker is None or term not in speech.text:
                continue
            said[speech.speaker] += 1
            if speech.text.startswith(("（", "(")) or not called.search(speech.text):
                continue
            if (answer := _answer(scene, at)) is not None:
                exchanges.add((speech.text, answer.text, answer.speaker))
    calls = len(exchanges)
    if calls < MIN_CALLS:
        return None
    [(who, answers)] = Counter(speaker for _, _, speaker in exchanges).most_common(1)
    if who is None or answers < MIN_SHARE * calls or said[who] > MAX_OWN_USE * said.total():
        return None
    return _Found(who, answers, calls)


def _follow(db: Session, entry: GlossaryEntry) -> None:
    """The accepted proposal takes the entry's new category, or its Roll back would read the link as the owner's edit."""
    for prop in db.query(Proposal).filter_by(key=entry.source_term, status="accepted"):
        if prop.kind in ("glossary", "audit") and (prop.payload or {}).get("category") == entry.category:
            prop.payload = {**prop.payload, "category": "person"}


def link_call_owners(db: Session, config: ParserConfig) -> list[CallLink]:
    """Links the glossary entries and waiting proposals whose owner the script shows. The session is not committed."""
    characters = db.query(Character).all()
    keys = name_key_map(characters)

    def is_open(term: str, category: str) -> bool:
        address = category == "person" or bool(strip_honorifics(term)[1])
        return category in _CATEGORIES and address and len(all_owners(term, characters, keys)) != 1

    entries = [
        e for e in db.query(GlossaryEntry).filter_by(character_id=None, link_settled=False).order_by(GlossaryEntry.id)
        if is_open(e.source_term, e.category)
    ]
    waiting = [
        p for p in db.query(Proposal).filter(Proposal.kind == "glossary", Proposal.status.in_(OPEN_STATUSES)).order_by(Proposal.id)
        if "character_id" not in (p.payload or {}) and is_open(p.key, (p.payload or {}).get("category", "other"))
    ]
    if not entries and not waiting:
        return []
    names = {c.id: c.name_jp for c in characters if not is_mask_tag(c.name_jp) and not is_group(c, characters)}
    scenes = _scenes(db, config, names.keys())
    terms = dict.fromkeys([*(e.source_term for e in entries), *(p.key for p in waiting)])
    found = {term: owner for term in terms if (owner := _owner(term, scenes)) is not None}
    for entry in entries:
        if owner := found.get(entry.source_term):
            _follow(db, entry)
            entry.category, entry.character_id, entry.link_settled = "person", owner.character_id, True
    for prop in waiting:
        if owner := found.get(prop.key):
            reason = f"({names[owner.character_id]} answers {owner.answers} of {owner.calls} calls)"
            prop.payload = {**prop.payload, "category": "person", "character_id": owner.character_id}
            prop.note = f"{prop.note or ''} {reason}".strip()
    return [CallLink(term, names[o.character_id], o.answers, o.calls) for term, o in found.items()]
