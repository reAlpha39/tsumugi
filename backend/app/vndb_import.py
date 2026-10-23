"""Imports VNDB characters into the character table (spec 2.4). Nothing here commits: the caller owns that."""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from app.characters import FORBIDDEN_IN_NAME, character_keys, resolve_speakers
from app.db.models import Character
from app.vndb import VndbCharacter

_JAPANESE = re.compile("[぀-ヿ㐀-䶿一-鿿]")  # hiragana, katakana, CJK ideographs
_NO_FORBIDDEN = str.maketrans("", "", FORBIDDEN_IN_NAME)


@dataclass(frozen=True)
class ImportCounts:
    added: int
    updated: int  # matched by VNDB id, and a field or an alias changed
    linked: int  # hand-made characters now tied to a VNDB id
    skipped: int  # no Japanese name, or a name already taken
    ambiguous_keys: int  # keys two characters would both add, and keys another character already holds
    lines_resolved: int


@dataclass
class _Entry:
    vndb: VndbCharacter
    character: Character
    original: str
    status: Literal["new", "linked", "matched"]
    changed: bool = False


def _has_japanese(text: str) -> bool:
    return _JAPANESE.search(text) is not None


def _name_keys(original: str) -> list[str]:
    """The words of a name, then the name with its whitespace removed (str.split also splits on U+3000)."""
    words = original.split()
    return list(dict.fromkeys([*words, "".join(words)]))


def _speaker_en(name: str, original: str | None) -> str:
    """The given name for the game's name box: the last word of `name`, when both names have exactly two parts
    (Kujou Souma / 玖星 創眞 gives Souma); "" otherwise, as VNDB's order and spelling cannot be trusted then."""
    parts = name.split()
    if len(parts) != 2 or len((original or "").split()) != 2:
        return ""
    return parts[1].translate(_NO_FORBIDDEN).strip()


def _set_fields(character: Character, vndb: VndbCharacter) -> bool:
    """Writes the VNDB fields the owner has not edited; True when one of them changed."""
    edited = character.user_edited_fields or []
    name_en = vndb.name.translate(_NO_FORBIDDEN).strip()
    wanted = {"name_en": name_en, "gender": vndb.gender, "notes": vndb.description}
    # An owner-typed name_en that is not VNDB's would otherwise sit under a speaker name from VNDB's spelling in the
    # game's name box; without a speaker name the export falls back to the owner's name_en (spec 2.4).
    if "name_en" not in edited or character.name_en == name_en:
        wanted["speaker_en"] = _speaker_en(vndb.name, vndb.original)
    changed = False
    for field, value in wanted.items():
        if field not in edited and getattr(character, field) != value:
            setattr(character, field, value)
            changed = True
    return changed


def _generated_keys(entry: _Entry) -> list[str]:
    """What VNDB lets a character add: its Japanese-script aliases, then its name parts and the joined name."""
    aliases = (alias.strip() for alias in entry.vndb.aliases)
    return list(dict.fromkeys([*(a for a in aliases if _has_japanese(a)), *_name_keys(entry.original)]))


def _shared_keys(entries: list[_Entry]) -> set[str]:
    """The generated keys that two or more kept characters would each add; they go to none of them, whatever the
    listing order. A key a character already holds is not one it adds (a name_jp is its identity, not generated)."""
    counts = Counter(key for e in entries for key in _generated_keys(e) if key not in character_keys(e.character))
    return {key for key, n in counts.items() if n > 1}


def _add_keys(entry: _Entry, owners: dict[str, Character], shared: set[str]) -> int:
    """Adds the aliases VNDB gives a character, in list order; returns how many keys another character holds."""
    character = entry.character
    current, added, refused = character_keys(character), [], 0
    for key in _generated_keys(entry):
        if key in current or key in shared:
            continue  # its own key, or counted once with the shared keys
        if key in owners:
            refused += 1
            continue
        owners[key] = character
        current.append(key)
        added.append(key)
    if added:
        character.aliases = [*(character.aliases or []), *added]
        entry.changed = True
    return refused


def _kept(db: Session, characters: Sequence[VndbCharacter]) -> tuple[list[_Entry], dict[str, Character], int]:
    """Matches each VNDB character to an existing one or adds it. Returns the kept ones, every key's holder and
    the number skipped. A new character's name_jp is registered here, so later originals are checked against it."""
    existing = db.query(Character).order_by(Character.id).all()
    owners: dict[str, Character] = {}
    for character in existing:
        for key in character_keys(character):
            owners.setdefault(key, character)
    by_vndb = {c.vndb_char_id: c for c in existing if c.vndb_char_id}
    unlinked = {c.name_jp: c for c in existing if not c.vndb_char_id}

    entries: list[_Entry] = []
    seen_ids: set[str] = set()
    skipped = 0
    for vndb in characters:
        original = (vndb.original or "").strip()
        match = by_vndb.get(vndb.id) or unlinked.get(original)
        holder = owners.get(original)
        if not original or vndb.id in seen_ids or (holder is not None and holder is not match):
            skipped += 1
            continue
        seen_ids.add(vndb.id)
        if match is None:
            match = Character(name_jp=original, aliases=[], user_edited_fields=[], vndb_char_id=vndb.id)
            db.add(match)
            owners[original] = match
            status = "new"
        elif not match.vndb_char_id:
            match.vndb_char_id = vndb.id
            del unlinked[original]
            status = "linked"
        else:
            status = "matched"
        entry = _Entry(vndb, match, original, status)
        entry.changed = _set_fields(match, vndb)
        entries.append(entry)
    return entries, owners, skipped


def import_characters(db: Session, characters: Sequence[VndbCharacter]) -> ImportCounts:
    """Adds, links and updates characters from a VNDB reply (spec 2.4), then resolves every line's speaker.
    Never changes a name_jp or a field in user_edited_fields, never removes an alias or a character."""
    entries, owners, skipped = _kept(db, characters)
    shared = _shared_keys(entries)
    refused = sum(_add_keys(entry, owners, shared) for entry in entries)
    db.flush()
    statuses = Counter(e.status for e in entries)
    return ImportCounts(
        added=statuses["new"],
        updated=sum(1 for e in entries if e.status == "matched" and e.changed),
        linked=statuses["linked"],
        skipped=skipped,
        ambiguous_keys=len(shared) + refused,
        lines_resolved=resolve_speakers(db),
    )
