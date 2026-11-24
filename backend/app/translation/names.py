"""The `{{characters}}` and `{{glossary}}` blocks of the draft prompt (spec 2.5). Each reads its table once."""

import re
from collections import Counter

from sqlalchemy.orm import Session

from app.characters import character_keys
from app.db.models import Character, GlossaryEntry, GlossaryForm
from app.glossary_forms import KIND_FLEXIBLE, entry_hints
from app.glossary_matching import source_mentioned
from app.translation.chunker import ChunkContext, ContextLine

MAX_CHARACTERS = 25
NOTES_CUT = 300
MIN_MENTION_KEY = 2  # a one-character key (凛) is too common in running text to count as a mention
EMPTY = "(none)"

_HINTS = re.compile(r"\[\[T\d+\]\]|《[^》]*》")  # a placeholder or a ruby reading
_STOPS = (".", "。", "!", "?")


def plain_source(view: str) -> str:
    """The masked view without its placeholders and ruby hints, so `杉《すぎ》並` reads `杉並`."""
    return _HINTS.sub("", view)


def _chunk_text(context: ChunkContext) -> str:
    return "\n".join(plain_source(line.source) for line in context.lines)  # a newline: no match across two lines


def _flat(text: str) -> str:
    return " ".join(text.split())  # one line per character, whatever the notes held


def _sentence(text: str) -> str:
    return text if text.endswith(_STOPS) else text + "."


def _speakers(lines: list[ContextLine]) -> list[int]:
    """Resolved character ids, the one with most lines first (ties in order of appearance)."""
    counts = Counter(line.character_id for line in lines if line.character_id is not None)
    return [character_id for character_id, _ in counts.most_common()]


def _mentioned(character: Character, text: str) -> bool:
    return any(len(key) >= MIN_MENTION_KEY and key in text for key in character_keys(character))


def _character_line(character: Character) -> str:
    name_jp = _flat(character.name_jp)  # VNDB is untrusted: a break in a name must not start a second entry
    if character.name_en:
        line = f"- {name_jp} → {character.name_en}"
    else:
        line = f"- {name_jp} (no English name yet)"
    if character.gender:
        line += f" ({_flat(character.gender)})"
    notes = _flat(character.notes)[:NOTES_CUT]
    style = _flat(character.personality_prompt)[:NOTES_CUT]
    pieces = []
    if notes:
        pieces.append(_sentence(notes))
    if style:
        pieces.append(f"Speaks like: {_sentence(style)}")
    return f"{line}: {' '.join(pieces)}" if pieces else line


def characters_block(db: Session, context: ChunkContext) -> str:
    characters = {c.id: c for c in db.query(Character).order_by(Character.id)}
    text = _chunk_text(context)
    ids = [
        *_speakers(context.lines),
        *_speakers(context.history),
        *(c.id for c in characters.values() if _mentioned(c, text)),
    ]
    chosen = [i for i in dict.fromkeys(ids) if i in characters][:MAX_CHARACTERS]  # dedupe, keeping the order
    return "\n".join(_character_line(characters[i]) for i in chosen) or EMPTY


def hint_suffix(hints: tuple[str, ...]) -> str:
    """The judge's suggestions for an entry; hints are never forms, so QC and the guard ignore them."""
    return f" (hint: {'; '.join(_flat(hint) for hint in hints)})" if hints else ""


def _glossary_line(
    entry: GlossaryEntry, forms: list[GlossaryForm] | None = None, hints: tuple[str, ...] = (), *, show_ids: bool = False
) -> str:
    notes = _flat(entry.notes)[:NOTES_CUT]
    line = f"{_flat(entry.source_term)} → {_flat(entry.target_term)}"
    if entry.kind == KIND_FLEXIBLE:
        forms = forms or []
        main = f"{_flat(entry.target_term)} (when: {notes})" if notes else _flat(entry.target_term)
        alternatives = [
            _flat(form.text)
            + (f" (when: {_flat(form.when_note)})" if form.when_note else "")
            + (" (pending)" if form.status == "pending" else "")
            for form in forms
        ]
        line = f"{_flat(entry.source_term)} → {main}"
        if alternatives:
            line += " | " + " | ".join(alternatives)
        return f"{line}{hint_suffix(hints)} [entry {entry.id}, flexible]"
    return line + (f" ({notes})" if notes else "") + hint_suffix(hints) + (f" [entry {entry.id}, fixed]" if show_ids else "")


def glossary_entries(db: Session, context: ChunkContext) -> list[GlossaryEntry]:
    """The entries the chunk's text mentions, in the order `glossary_block` lists them."""
    text = _chunk_text(context)
    all_entries = db.query(GlossaryEntry).order_by(GlossaryEntry.id).all()
    entries = [e for e in all_entries if source_mentioned(
        text, e.source_term, e.source_exclusions, (other.source_term for other in all_entries)
    )]
    entries.sort(key=lambda e: text.find(e.source_term))  # stable: a tie stays in id order
    return entries


def glossary_block(db: Session, context: ChunkContext, *, show_ids: bool = False) -> str:
    """show_ids puts the id on a fixed entry too, so a stage can name it in a question to the judge."""
    lines = []
    for entry in glossary_entries(db, context):
        forms = (
            db.query(GlossaryForm).filter_by(entry_id=entry.id).filter(GlossaryForm.status.in_(("listed", "pending")))
            .order_by(GlossaryForm.id).all()
            if entry.kind == KIND_FLEXIBLE
            else None
        )
        lines.append(_glossary_line(entry, forms, entry_hints(db, entry), show_ids=show_ids))
    return "\n".join(lines) or EMPTY
