"""The characters and the glossary in the start of a Route review session, read from the database.

Routes with the same start share one base session, so the same data must always give the same text."""

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Character, GlossaryEntry, GlossaryForm, Line
from app.glossary_forms import KIND_FLEXIBLE
from app.importer import ORPHANED
from app.translation.explicit import is_sexual
from app.translation.names import EMPTY

MAIN_CAST_LINES = 20


def _item(text: str) -> str:
    return "- " + " ".join(text.split())  # one line each, whatever a name or note holds


def characters_text(db: Session, line_ids: frozenset[int], *, guard: bool) -> str:
    """Name and sex of each speaker tag with a line among `line_ids` or enough lines in the game, the most lines first.
    With `guard`, a character with a sexual word in any of its names is left out."""
    characters = {c.id: c for c in db.scalars(select(Character))}
    lines = db.execute(
        select(Line.id, Line.speaker_raw, Line.character_id)
        .where(Line.speaker_raw.is_not(None), Line.character_id.is_not(None), Line.status != ORPHANED)
    ).all()  # `line_ids` is compared here: 40,000 ids are more than SQLite takes as parameters
    counts = Counter((tag.strip(), character_id) for _, tag, character_id in lines)
    present = {(tag.strip(), character_id) for line_id, tag, character_id in lines if line_id in line_ids}
    items = []
    for (tag, character_id), count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        character = characters.get(character_id)
        if character is None or (count < MAIN_CAST_LINES and (tag, character_id) not in present):
            continue
        item = _item(
            tag + (f" ({character.name_jp})" if character.name_jp != tag else "")
            + f": {character.name_en or '?'}" + (f", {character.gender}" if character.gender else "")
        )
        others = (character.family_en, character.given_en, character.speaker_en, *(character.aliases or []))
        if not (guard and is_sexual("\n".join((item, *others)))):
            items.append(item)
    return "\n".join(items) or EMPTY


def glossary_text(db: Session, *, guard: bool) -> str:
    """Every entry with its note, a flexible one with its listed forms. With `guard`, an entry with a sexual word in any
    of these is left out."""
    forms: dict[int, list[str]] = {}
    for form in db.scalars(select(GlossaryForm).where(GlossaryForm.status == "listed").order_by(GlossaryForm.id)):
        forms.setdefault(form.entry_id, []).append(form.text + (f" (when: {form.when_note})" if form.when_note else ""))
    items = []
    for entry in db.scalars(select(GlossaryEntry).order_by(GlossaryEntry.id)):
        text = f"{entry.source_term}: {entry.target_term}"
        if entry.kind == KIND_FLEXIBLE:  # a fixed entry may still have forms from before; QC refuses them there
            note = f" (when: {entry.notes})" if entry.notes else ""
            text += note + "".join(f" | {form}" for form in forms.get(entry.id, [])) + " [flexible]"
        elif entry.notes:
            text += f" ({entry.notes})"
        items.append(_item(text))
    return "\n".join(item for item in items if not (guard and is_sexual(item))) or EMPTY
