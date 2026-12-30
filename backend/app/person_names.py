"""Which character owns a person-name glossary row, what kind of name it is and the English it should have.

Pure functions over in-memory rows. Nothing here reads or writes the database."""

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
import re
from types import SimpleNamespace
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.characters import MIN_NAME_PART, NAME_PART_SPLIT, apply_english_name, character_keys
from app.db.models import Character, GlossaryEntry, Proposal
from app.translation.candidates import HONORIFICS, KINSHIP, name_keys

# Suffixes that make a row an address form of a name. KINSHIP is shared with the scan (candidates._KINSHIP_ADDRESS);
# the other extra suffixes (姉, 兄, 殿, 嬢) are matching only. The base guide renders them as -nee, -nii, -dono and -jou.
MATCH_HONORIFICS = (*HONORIFICS, *KINSHIP, "姉", "兄", "殿", "嬢")
_LONGEST_FIRST = tuple(sorted(MATCH_HONORIFICS, key=len, reverse=True))
_GROUP_SPLIT = re.compile(r"[・･]")
_ALL_KANJI = re.compile(r"[一-鿿々]+")

NameKind = Literal["name", "address", "nickname"]
NamePart = Literal["family", "given", "full"]


def _parts(name_jp: str) -> list[str]:
    return [p for p in NAME_PART_SPLIT.split(name_jp) if p]


def _name_keys(character: Character) -> set[str]:
    parts = _parts(character.name_jp)
    return {*parts, "".join(parts), *character_keys(character)}


def name_key_map(characters: Sequence[Character]) -> dict[int, set[str]]:
    """Each character's name keys by id, for a caller that asks about many terms (`owners_of(keys=...)`)."""
    return {c.id: _name_keys(c) for c in characters}


def is_group(character: Character, characters: Sequence[Character]) -> bool:
    """A speaker such as `一登・二乃・愛乃亜`: its name_jp splits on the middle dot into two or more parts and every
    part is a key or a name part of another character. `ニコラ・ケフェウス` alone is one person."""
    parts = [p for p in _GROUP_SPLIT.split(character.name_jp) if p]
    if len(parts) < 2:
        return False
    known = set().union(*(_name_keys(c) for c in characters if c.name_jp != character.name_jp))
    return all(p in known for p in parts)


def strip_honorifics(term: str) -> tuple[str, str]:
    """(stem, suffixes): repeated suffixes come off the end, longest first. A term that is only suffixes is its own
    stem, with no suffix."""
    stem = term
    while True:
        suffix = next((h for h in _LONGEST_FIRST if stem.endswith(h) and len(stem) > len(h)), None)
        if suffix is None:
            return stem, term[len(stem):]
        stem = stem[: -len(suffix)]


def owners(term: str, characters: Sequence[Character], keys: Mapping[int, set[str]] | None = None) -> list[Character]:
    """The characters (never a group speaker) whose name part, full name or alias is `term` with its honorifics
    stripped, by id. A bare term needs MIN_NAME_PART characters; a stem with a suffix (`元さん`) matches at any length.
    `keys` is `name_key_map(characters)` when the caller already has it."""
    stem, suffixes = strip_honorifics(term)
    if not suffixes and len(stem) < MIN_NAME_PART:
        return []
    wanted = {stem, term} if len(term) >= MIN_NAME_PART else {stem}  # an alias may itself end in a suffix (保健の先生)
    found = [c for c in characters if wanted & (keys[c.id] if keys else _name_keys(c)) and not is_group(c, characters)]
    return sorted(found, key=lambda c: c.id)


def nickname_owners(term: str, characters: Sequence[Character]) -> list[Character]:
    """The one character a shortened given name plus a suffix (`月ねえ` for 月子) belongs to: an all-kanji stem that
    starts a longer all-kanji given name. Several characters sharing the stem, or none, give []. A group speaker or
    a role description (`母親`) never qualifies."""
    from app.translation.name_conflicts import is_description  # here: name_conflicts -> proposals -> person_names cycles

    stem, suffixes = strip_honorifics(term)
    if not suffixes or not _ALL_KANJI.fullmatch(stem):
        return []
    found = [
        c for c in characters
        if not is_group(c, characters) and not is_description(c)
        and any(
            name_part(c, part) == "given" and _ALL_KANJI.fullmatch(part) and part.startswith(stem) and len(part) > len(stem)
            for part in _parts(c.name_jp)
        )
    ]
    return found if len(found) == 1 else []


def all_owners(term: str, characters: Sequence[Character], keys: Mapping[int, set[str]] | None = None) -> list[Character]:
    """`owners`, else the shortened-name owner."""
    return owners(term, characters, keys) or nickname_owners(term, characters)


def owners_of(entry: GlossaryEntry, characters: Sequence[Character], keys: Mapping[int, set[str]] | None = None) -> list[Character]:
    linked = next((c for c in characters if c.id == entry.character_id), None) if entry.character_id else None
    return [linked] if linked else all_owners(entry.source_term, characters, keys)


def group_holders(holder_ids: Collection[int], characters: Sequence[Character],
                  keys: Mapping[int, set[str]]) -> tuple[tuple[int, frozenset[int]], ...]:
    """Each group speaker (`一登・二乃`) with the ones of `holder_ids` that are one of its parts: (group id, holder ids)."""
    if not holder_ids:
        return ()
    groups = []
    for g in characters:
        if not is_group(g, characters):
            continue
        parts = {p for p in _GROUP_SPLIT.split(g.name_jp) if p}
        included = frozenset(i for i in holder_ids if parts & keys[i])
        if included:
            groups.append((g.id, included))
    return tuple(groups)


def name_kind(entry: GlossaryEntry, characters: Sequence[Character]) -> NameKind:
    """By the term alone, so a linked nickname stays a nickname."""
    if not owners(entry.source_term, characters):
        return "nickname"
    return "address" if strip_honorifics(entry.source_term)[1] else "name"


def _dot_parts(name_jp: str) -> list[str]:
    """The parts of a name written with middle dots and no space (`ニコラ・ケフェウス`), else []."""
    if len(name_jp.split()) != 1:  # split() also splits on U+3000
        return []
    parts = [p for p in _GROUP_SPLIT.split(name_jp) if p]
    return parts if len(parts) >= 2 else []


def name_part(character: Character, key: str) -> NamePart | None:
    """Which part of the name `key` is. A two-part name reads family then given; the joined form, with or without
    the separator, is `full`; a one-part name is `given`; an alias is None. A middle-dot name claims no family or
    given part: only its whole form is `full`."""
    parts = _parts(character.name_jp)
    joined = "".join(_parts(key))
    if len(parts) == 1:
        return "given" if key == character.name_jp else None
    if len(parts) == 2 and not _dot_parts(character.name_jp):
        family, given = parts
        if key == family:
            return "family"
        if key == given:
            return "given"
    return "full" if key == character.name_jp or joined == "".join(parts) else None


def expected_english(character: Character, key: str) -> str | None:
    dot_parts = _dot_parts(character.name_jp)
    if dot_parts and key in dot_parts:  # VNDB stores the whole name in given_en, so read name_en word by word
        words = (character.name_en or "").split()
        return words[dot_parts.index(key)] if len(words) == len(dot_parts) else None
    part = name_part(character, key)
    english = {"family": character.family_en, "given": character.given_en, "full": character.name_en}.get(part or "")
    return (english or "").strip() or None


@dataclass(frozen=True)
class RowUpdate:
    entry_id: int
    source_term: str
    old: str
    new: str
    owners: int
    ticked: bool  # a shared surname (more than one owner) is offered but not ticked


def _address_english(old: str, old_part: str, new_part: str) -> str | None:
    """`old` with the old English of the stem's part replaced as a whole word; None when the part is not in it."""
    pattern = re.compile(rf"\b{re.escape(old_part)}\b")
    return pattern.sub(lambda _: new_part, old) if pattern.search(old) else None


def rename_updates(db: Session, character: Character, family_en: str, given_en: str) -> list[RowUpdate]:
    """What the character's person rows would read after its English name becomes family_en and given_en. Name rows
    take the expected English; an address row keeps its honorific and swaps the stem's part; nicknames, rows whose
    part is not in them (a customised address) and rows of a middle-dot name's parts are left out."""
    characters = list(db.scalars(select(Character).order_by(Character.id)))
    renamed = SimpleNamespace(name_jp=character.name_jp, family_en=character.family_en, given_en=character.given_en,
                              name_en=character.name_en)  # never added to the session
    apply_english_name(renamed, family_en=family_en, given_en=given_en)
    updates = []
    for entry in db.scalars(select(GlossaryEntry).where(GlossaryEntry.category == "person").order_by(GlossaryEntry.id)):
        found = owners_of(entry, characters)
        if character.id not in {c.id for c in found}:
            continue
        kind = name_kind(entry, characters)
        if kind == "nickname":
            continue
        stem = strip_honorifics(entry.source_term)[0] if kind == "address" else entry.source_term
        if name_part(character, stem) is None:  # an alias, or a part of a middle-dot name: the position is not ours to move
            continue
        new = expected_english(renamed, stem)
        if kind == "address":
            old_part = expected_english(character, stem)
            new = _address_english(entry.target_term, old_part, new) if old_part and new else None
        if new and new != entry.target_term:
            updates.append(RowUpdate(entry.id, entry.source_term, entry.target_term, new, len(found), len(found) == 1))
    return updates


def apply_rename_updates(db: Session, character: Character, family_en: str, given_en: str,
                         entry_ids: Collection[int]) -> list[str]:
    """Writes the rows the owner ticked, recomputed here rather than trusted from the preview. Returns their terms."""
    wanted = set(entry_ids)
    chosen = [u for u in rename_updates(db, character, family_en, given_en) if u.entry_id in wanted]
    for update in chosen:
        db.get(GlossaryEntry, update.entry_id).target_term = update.new
    return [u.source_term for u in chosen]


def tag_person_rows(db: Session) -> tuple[int, int]:
    """Marks the `other` glossary entries and the open glossary proposals whose term has an owner as `person`.
    Returns (entries, proposals). Nothing else changes."""
    characters = list(db.scalars(select(Character).order_by(Character.id)))
    tagged_entries = 0
    for entry in db.scalars(select(GlossaryEntry).where(GlossaryEntry.category == "other")):
        if owners(entry.source_term, characters):
            entry.category = "person"
            tagged_entries += 1
    tagged_proposals = 0
    for proposal in db.scalars(select(Proposal).where(Proposal.kind == "glossary", Proposal.status.in_(("pending", "flagged")))):
        if proposal.payload.get("category") == "other" and owners(proposal.key, characters):
            proposal.payload = {**proposal.payload, "category": "person"}  # a new dict: JSON changes are tracked by assignment
            tagged_proposals += 1
    return tagged_entries, tagged_proposals


def name_term_filter(characters: Sequence[Character]) -> Callable[[str], bool]:
    """A function that says whether a scan term is covered as a name (True: drop it). A name with one owner, an
    address form and anything holding a name key are covered; a surname two characters share, and a family compound
    such as 常坂家 (a family part and no name after it), stay candidates. A role tag (`is_description`) covers its own
    word only: a fawn that speaks as 子鹿 must not hide the shop 子鹿商店."""
    from app.translation.name_conflicts import is_description  # here: name_conflicts -> proposals -> person_names cycles

    keys = name_keys(characters)
    person_keys = name_keys([c for c in characters if not is_description(c)])
    starts: set[str] = set()
    for character in characters:
        parts = _parts(character.name_jp)
        if len(parts) == 2 and not is_group(character, characters):
            starts.update((parts[0], "".join(parts)))

    def drop(term: str) -> bool:
        found = owners(term, characters)
        if found:
            return bool(strip_honorifics(term)[1]) or len(found) == 1
        if not any(key in term for key in person_keys):
            return False
        if not _ALL_KANJI.fullmatch(term):
            return True
        # a family compound (常坂家) has no name in what follows the family part; 常坂一登 is a name
        return not any(
            term.startswith(s) and len(term) > len(s) and not any(key in term[len(s):] for key in keys) for s in starts
        )

    return drop
