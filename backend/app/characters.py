"""Characters and the speaker resolve pass (spec 2.1, 2.2). Nothing here commits: the caller owns the transaction."""

from sqlalchemy import func, or_, update
from sqlalchemy.orm import Session

from app.db.models import Character, Line

EDITABLE_FIELDS = ("name_jp", "name_en", "aliases", "gender", "notes", "personality_prompt")
FORBIDDEN_IN_NAME = "[]\r\n"  # name_en is written into scripts


class KeyConflict(Exception):
    """A key (a name_jp or an alias) that another character already holds."""

    def __init__(self, key: str, owner: str):
        super().__init__(f"{key!r} already belongs to {owner}")
        self.key = key
        self.owner = owner  # the holder's name_jp


def character_keys(character: Character) -> list[str]:
    return [character.name_jp, *(character.aliases or [])]  # aliases is None until the INSERT


def _key_owners(db: Session, exclude_id: int | None = None) -> dict[str, Character]:
    owners: dict[str, Character] = {}
    for character in db.query(Character).filter(Character.id != exclude_id).order_by(Character.id):
        for key in character_keys(character):
            owners.setdefault(key, character)
    return owners


def check_keys(db: Session, keys: list[str], exclude_id: int | None = None) -> None:
    """Raises KeyConflict for the first of `keys` that a character other than `exclude_id` holds."""
    owners = _key_owners(db, exclude_id)
    for key in keys:
        if key in owners:
            raise KeyConflict(key, owners[key].name_jp)


def resolve_speakers(db: Session) -> int:
    """Sets Line.character_id on every line from the characters' keys, null where none matches (spec 2.2).
    Returns how many lines changed; a second call returns 0. Only the changed rows are written."""
    owners = _key_owners(db)
    changed = 0
    for key, character in owners.items():
        result = db.execute(
            update(Line)
            .where(Line.speaker_raw == key, or_(Line.character_id.is_(None), Line.character_id != character.id))
            .values(character_id=character.id)
        )
        changed += result.rowcount
    unheld = or_(Line.speaker_raw.is_(None), Line.speaker_raw.not_in(list(owners)))
    result = db.execute(update(Line).where(Line.character_id.is_not(None), unheld).values(character_id=None))
    return changed + result.rowcount


def unassigned_speakers(db: Session) -> list[tuple[str, int]]:
    """Each speaker_raw no character holds, with its line count: most lines first, then by name."""
    held = _key_owners(db).keys()
    count = func.count()
    rows = (
        db.query(Line.speaker_raw, count)
        .filter(Line.speaker_raw.is_not(None))
        .group_by(Line.speaker_raw)
        .order_by(count.desc(), Line.speaker_raw)
    )
    return [(speaker, n) for speaker, n in rows if speaker not in held]
