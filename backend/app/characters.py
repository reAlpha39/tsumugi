"""Characters and the speaker resolve pass (spec 2.1, 2.2). Nothing here commits: the caller owns the transaction."""

import re
from collections.abc import Iterable, Sequence

from sqlalchemy import func, or_, update
from sqlalchemy.orm import Session

from app.db.models import Character, Line

EDITABLE_FIELDS = (
    "name_jp", "name_en", "family_en", "given_en", "speaker_en", "aliases", "gender", "notes", "personality_prompt"
)
# The English names are written into scripts: a tag form and the 【】 form. The line ends are every one str.splitlines
# knows besides \x1c-\x1e, so a name never splits across lines whatever reads it.
FORBIDDEN_IN_NAME = "[]【】\r\n\x0b\x0c\x85\u2028\u2029"
NAME_PART_SPLIT = re.compile(r"[・･ \u3000]+")  # the middle dots, ASCII space and U+3000
MIN_NAME_PART = 2


def join_name(family: str, given: str) -> str:
    return " ".join(part for part in (family, given) if part)


def derive_parts(name_en: str, name_jp: str) -> tuple[str, str]:
    """(family, given) from a name that arrives whole. Exactly two parts in both the English and the Japanese name
    (split() also splits on U+3000) read as family then given; any other shape is a given name alone."""
    english = name_en.split()
    if len(english) == 2 and len(name_jp.split()) == 2:
        return english[0], english[1]
    return "", name_en.strip()


def apply_english_name(
    character: Character, *, name_en: str | None = None, family_en: str | None = None, given_en: str | None = None
) -> None:
    """The one write rule for the three English name fields (values arrive trimmed; None means not supplied).
    A part rebuilds name_en from both parts, a part left out keeping its stored value, and a name_en in the same
    write is ignored. A name_en alone is stored and its parts derived, unless it equals the stored one."""
    if family_en is not None or given_en is not None:
        family = (character.family_en or "") if family_en is None else family_en
        given = (character.given_en or "") if given_en is None else given_en
        character.family_en, character.given_en = family, given
        character.name_en = join_name(family, given)
    elif name_en is not None and name_en != (character.name_en or ""):
        family, given = derive_parts(name_en, character.name_jp)
        character.family_en, character.given_en = family, given
        character.name_en = join_name(family, given)  # one space, whatever separated the two words


def mark_edited(character: Character, fields: Iterable[str]) -> None:
    """Adds the fields to user_edited_fields, sorted in EDITABLE_FIELDS order, unknown names last."""
    edited = {*(character.user_edited_fields or []), *fields}
    order = {f: i for i, f in enumerate(EDITABLE_FIELDS)}
    character.user_edited_fields = sorted(edited, key=lambda f: (order.get(f, len(order)), f))


def fill_name_parts(db: Session) -> int:
    """Gives a character an older build saved, with a name_en and no parts, its parts. Returns how many it filled;
    a second call returns 0."""
    filled = 0
    for character in db.query(Character).filter(Character.family_en == "", Character.given_en == ""):
        if character.name_en.strip():
            character.family_en, character.given_en = derive_parts(character.name_en, character.name_jp)
            filled += 1
    return filled


def clear_stale_speaker_names(db: Session) -> int:
    """Clears a speaker_en the first speaker-name build's VNDB import filled with the given name. Only that import
    wrote a speaker_en the editor did not list, so an unlisted one equal to given_en is stale: given_en drives the
    export now and a later edit of it must not be shadowed. Returns how many it cleared; a second call returns 0."""
    cleared = 0
    for character in db.query(Character).filter(Character.speaker_en != ""):
        if character.speaker_en == character.given_en and "speaker_en" not in (character.user_edited_fields or []):
            character.speaker_en = ""
            cleared += 1
    return cleared


def export_speaker(speaker_en: str, given_en: str, name_en: str) -> str | None:
    """What the game's name box shows: the first non-blank of the three, else None (the original speaker stays)."""
    return next((name for name in (speaker_en.strip(), given_en.strip(), name_en.strip()) if name), None)


class KeyConflict(Exception):
    """A key (a name_jp or an alias) that another character already holds."""

    def __init__(self, key: str, owner: str):
        super().__init__(f"{key!r} already belongs to {owner}")
        self.key = key
        self.owner = owner  # the holder's name_jp


def character_keys(character: Character) -> list[str]:
    return [character.name_jp, *(character.aliases or [])]  # aliases is None until the INSERT


def name_part_english(character: Character, key: str) -> str | None:
    """The English `key` must have when it is a real part of this character's name: the family part, the given part
    or the whole name (with or without the space). A nickname alias, a foreign key or a missing English gives None."""
    parts = character.name_jp.split()  # split() also splits on U+3000
    if len(parts) == 2:
        family, given = parts
        english = {family: character.family_en, given: character.given_en}.get(key)
        if english is None and "".join(key.split()) == family + given:
            english = character.name_en
    else:
        english = character.name_en if key == character.name_jp else None
    return (english or "").strip() or None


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


TAG_TRIM = " \t　"  # space, tab and U+3000


def _tag():
    """The speaker tag as the keys see it: the editor trims keys, so a tag compares without the space, tab or
    U+3000 around it (spec 2.2). NULL stays NULL. Line.speaker_raw itself is never changed."""
    return func.trim(Line.speaker_raw, TAG_TRIM)


def resolve_speakers(db: Session, *, recheck: bool = True) -> int:
    """Sets Line.character_id on every line from the characters' keys, null where none matches (spec 2.2).
    Returns how many lines changed; a second call returns 0. Only the changed rows are written. `recheck` False leaves
    the address terms' lines to the caller (a batch re-checks once at its end)."""
    owners = _key_owners(db)
    tag = _tag()
    changed = 0
    for key, character in owners.items():
        result = db.execute(
            update(Line)
            .where(tag == key, or_(Line.character_id.is_(None), Line.character_id != character.id))
            .values(character_id=character.id)
        )
        changed += result.rowcount
    unheld = or_(Line.speaker_raw.is_(None), tag.not_in(list(owners)))
    result = db.execute(update(Line).where(Line.character_id.is_not(None), unheld).values(character_id=None))
    if recheck:
        from app.qc.address import recheck_address_terms  # qc imports this module

        recheck_address_terms(db, "Speakers")  # who speaks decides whether a held term may read "you"
    return changed + result.rowcount


def unassigned_speakers(db: Session, *, skip_orphans: bool = False) -> list[tuple[str, int]]:
    """Each trimmed speaker tag no character holds, with its line count: most lines first, then by name.
    skip_orphans leaves out orphaned lines, so a tag that only orphans carry is not listed."""
    held = _key_owners(db).keys()
    tag, count = _tag(), func.count()
    query = db.query(tag, count).filter(Line.speaker_raw.is_not(None))
    if skip_orphans:
        query = query.filter(Line.status != "orphaned")  # importer.ORPHANED; importing it here is circular
    rows = query.group_by(tag).order_by(count.desc(), tag)
    return [(speaker, n) for speaker, n in rows if speaker not in held]


def name_part_holder(characters: Sequence[Character], tag: str) -> Character | None:
    """The one character with `tag` as a part of its name_jp (`ニコラ` of `ニコラ・ケフェウス`, `一登` of `常坂 一登`).
    None when the tag is shorter than MIN_NAME_PART, is already a character's key, or is a part of no name or of more
    than one (siblings' shared family name names no one)."""
    if len(tag) < MIN_NAME_PART or any(tag in character_keys(c) for c in characters):
        return None
    holders = [c for c in characters if tag in NAME_PART_SPLIT.split(c.name_jp)]
    return holders[0] if len(holders) == 1 else None


def attach_name_parts(db: Session) -> tuple[list[tuple[str, Character]], list[tuple[str, Character]]]:
    """Adds each unheld tag that is a part of one character's name to that character's aliases, then resolves the
    lines. Not the owner's edit, so user_edited_fields is unchanged; a holder whose aliases the owner edited is left
    alone. Returns (attached, skipped) as (tag, holder) pairs; a second call returns two empty lists."""
    characters = db.query(Character).order_by(Character.id).all()
    attached: list[tuple[str, Character]] = []
    skipped: list[tuple[str, Character]] = []
    for tag, _ in unassigned_speakers(db):
        if (holder := name_part_holder(characters, tag)) is None:
            continue
        if "aliases" in (holder.user_edited_fields or []):
            skipped.append((tag, holder))
            continue
        holder.aliases = [*(holder.aliases or []), tag]  # a new list: the JSON column sees no in-place append
        attached.append((tag, holder))
    if attached:
        resolve_speakers(db)
    return attached, skipped
