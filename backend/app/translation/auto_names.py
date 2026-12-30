"""Puts right the names the app gave speaker tags by itself: one person kept as two characters, a tag that names both
the person and what the name box shows, and a dropped honorific.

A character the owner edited is never touched, so a Reference run may correct what an earlier one made. Only
`ask_boxes` calls a model. Nothing here commits: the caller owns the transaction."""

import re
from collections import Counter
from collections.abc import Mapping, Sequence

from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.characters import FORBIDDEN_IN_NAME, apply_english_name, export_speaker, name_part_english, resolve_speakers
from app.db.models import Character, GlossaryEntry, Line, Project, Proposal
from app.engines.kirikiri.ks_parser import ParserConfig
from app.importer import ORPHANED
from app.proposals import OPEN_STATUSES
from app.translation.chunker import _parses
from app.translation.name_conflicts import is_description
from app.translation.runners import RetryHook, Runner
from app.translation.speakers import EXAMPLES, Naming, _ascii_marks, clean_speaker_name, naming_request

# 【real name／shown name】: the text map's own name row holds only the last part, and Build writes the box there.
SPLIT_TAG_ENGINES = frozenset({"siglus"})
_SPLIT = re.compile("[／/]")
_ROMAJI = {"様": "sama", "ちゃん": "chan", "さん": "san", "くん": "kun", "君": "kun", "先輩": "senpai", "先生": "sensei"}


def _is_the_apps(c: Character) -> bool:
    return bool(c.auto_named) and not c.user_edited_fields


def _part_english(key: str, characters: Sequence[Character]) -> str | None:
    """The English of a name part, when every character that has the part agrees on it."""
    found = {english for c in characters if (english := name_part_english(c, key))}
    return found.pop() if len(found) == 1 else None


def _honorific_english(tag: str, characters: Sequence[Character]) -> tuple[str, str] | None:
    """(Juri, Juri-san) for 珠莉さん when 珠莉 is a person's name. A role the app named (店員さん) is not one."""
    suffix = next((h for h in _ROMAJI if tag.endswith(h) and len(tag) > len(h)), None)
    if suffix is None:
        return None
    bare = _part_english(tag.removesuffix(suffix), [c for c in characters if not is_description(c)])
    return (bare, f"{bare}-{_ROMAJI[suffix]}") if bare else None


def keep_honorifics(db: Session) -> list[tuple[str, str]]:
    """Gives a tag such as 珠莉さん its honorific back when the app named it with the bare name: beside 珠莉 it is
    another speaker. Returns each changed tag with its new name."""
    characters = db.query(Character).order_by(Character.id).all()
    changed = []
    for c in filter(_is_the_apps, characters):
        if (names := _honorific_english(c.name_jp, characters)) and c.name_en == names[0]:
            apply_english_name(c, family_en="", given_en=names[1])
            changed.append((c.name_jp, names[1]))
    return changed


def _split(tag: str) -> tuple[str, str] | None:
    parts = [part.strip() for part in _SPLIT.split(tag)]
    return (parts[0], parts[-1]) if len(parts) > 1 and all(parts) else None


def _unset_boxes(characters: Sequence[Character], engine: str) -> list[tuple[Character, str, str]]:
    if engine not in SPLIT_TAG_ENGINES:
        return []
    return [(c, *halves) for c in characters if _is_the_apps(c) and not c.speaker_en and (halves := _split(c.name_jp))]


def _known_english(db: Session, characters: Sequence[Character]):
    glossary = {
        e.source_term: e.target_term.strip() for e in db.query(GlossaryEntry)
        if e.target_term.strip() and not any(ch in FORBIDDEN_IN_NAME for ch in e.target_term)
    }

    def known(shown: str) -> str | None:
        if (marks := _ascii_marks(shown)) != shown or not shown.strip("?"):
            return marks
        with_honorific = _honorific_english(shown, characters)
        return glossary.get(shown) or _part_english(shown, characters) or (with_honorific[1] if with_honorific else None)

    return known


def open_boxes(db: Session, engine: str) -> dict[str, int]:
    """The shown halves whose English neither the glossary nor a character's name gives, each with the first
    character that shows it."""
    characters = db.query(Character).order_by(Character.id).all()
    known = _known_english(db, characters)
    boxes: dict[str, int] = {}
    for c, _, shown in _unset_boxes(characters, engine):
        if known(shown) is None:
            boxes.setdefault(shown, c.id)
    return boxes


def ask_boxes(
    db: Session, runner: Runner, project: Project, config: ParserConfig, boxes: Mapping[str, int], on_retry: RetryHook | None = None
) -> Naming:
    """One naming call about the shown halves alone, so the answer cannot hold the person's name. A RunnerError
    propagates."""
    examples = {
        shown: [
            line for line in db.query(Line).filter(Line.character_id == c_id, Line.status != ORPHANED)
            .order_by(Line.file_id, Line.ordinal).limit(EXAMPLES) if _parses(line, config)
        ]
        for shown, c_id in boxes.items()
    }
    known = db.query(Character).order_by(Character.id).all()
    result = runner.translate(naming_request(project, config, known, examples, db.query(GlossaryEntry).all()), on_retry)
    named = {
        shown: name for number, shown in enumerate(boxes, start=1)
        if (reply := result.replies.get(number)) and (name := _ascii_marks(clean_speaker_name(reply.text))) and name != shown
    }
    return Naming(named, len(boxes) - len(named), result.tokens_in, result.tokens_out, result.latency_ms, result.cost, asked=tuple(boxes))


def name_boxes(db: Session, engine: str, answers: Mapping[str, str]) -> list[tuple[str, str]]:
    """Gives each 【person／shown】 speaker the English of its shown half as the name box, so the box does not tell who
    speaks before the game does, and the person's own name as its name. Returns each changed tag with its box."""
    characters = db.query(Character).order_by(Character.id).all()
    known = _known_english(db, characters)
    changed = []
    for c, person, shown in _unset_boxes(characters, engine):
        if (english := known(shown) or answers.get(shown)) is None:
            continue
        if who := _part_english(person, characters) or c.name_en.partition("/")[0].strip():
            apply_english_name(c, family_en="", given_en=who)
        if export_speaker(c.speaker_en, c.given_en, c.name_en) != english:
            c.speaker_en = english
            changed.append((c.name_jp, english))
    return changed


def _twins(db: Session) -> list[tuple[Character, Character]]:
    """(the VNDB character without lines, the app's speaker with lines) of one full English name, one of each."""
    counts = dict(
        db.query(Line.character_id, func.count()).filter(Line.status != ORPHANED, Line.character_id.is_not(None))
        .group_by(Line.character_id).all()
    )
    characters = [c for c in db.query(Character).order_by(Character.id) if not c.user_edited_fields]
    silent = [c for c in characters if c.vndb_char_id and c.family_en and c.given_en and not counts.get(c.id)]
    speakers = [c for c in characters if c.auto_named and not c.vndb_char_id and counts.get(c.id)]
    silent_names = Counter(c.name_en.casefold() for c in silent)
    speaker_names = Counter(c.name_en.casefold() for c in speakers)
    return [
        (a, b) for a in silent for b in speakers
        if (name := a.name_en.casefold()) == b.name_en.casefold() and silent_names[name] == speaker_names[name] == 1
    ]


def merge_twins(db: Session) -> list[tuple[str, str]]:
    """Joins a VNDB character nobody speaks as with the speaker of the same full English name: the script spells the
    name another way (kana for kanji). The speaker's row stays, because its lines, style and proposals point at it.
    Returns (VNDB name, speaker tag) pairs."""
    merged = []
    for vndb, speaker in _twins(db):
        old_id, old_name, link = vndb.id, vndb.name_jp, vndb.vndb_char_id
        vndb.vndb_char_id = None  # unique: given up before the speaker takes it
        db.flush()
        speaker.vndb_char_id, speaker.auto_named = link, False
        speaker.gender = vndb.gender or speaker.gender
        speaker.notes = " ".join(filter(None, (speaker.notes, vndb.notes)))
        speaker.personality_prompt = speaker.personality_prompt or vndb.personality_prompt
        speaker.aliases = [k for k in dict.fromkeys([*(speaker.aliases or []), old_name, *(vndb.aliases or [])]) if k != speaker.name_jp]
        apply_english_name(speaker, family_en=vndb.family_en, given_en=vndb.given_en)
        db.execute(update(GlossaryEntry).where(GlossaryEntry.character_id == old_id).values(character_id=speaker.id))
        for prop in db.query(Proposal):
            payload = prop.payload or {}
            if payload.get("character_id") == old_id:
                prop.payload = {**payload, "character_id": speaker.id}
            if old_id in payload.get("character_ids", ()) and prop.status in OPEN_STATUSES:
                prop.status = "declined"
                prop.note = f"{prop.note or ''} ({old_name} is {speaker.name_jp} now)".strip()
        db.delete(vndb)
        db.flush()
        merged.append((old_name, speaker.name_jp))
    if merged:
        resolve_speakers(db)
    return merged
