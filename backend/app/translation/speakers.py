"""Names the speaker tags no character holds, with one extra runner call at the start of a draft run (spec 2.9).
The request reuses the runners' numbered-id form: tag k is id k and the reply is one JSON object from number to name.
Nothing here commits: the caller owns the transaction."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.characters import (
    FORBIDDEN_IN_NAME,
    KeyConflict,
    attach_name_parts,
    character_keys,
    check_keys,
    resolve_speakers,
)
from app.db.models import Character, GlossaryEntry, Line, Project
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask
from app.importer import ORPHANED
from app.translation.chunker import _parses
from app.translation.name_conflicts import Reading, conflict_reason, first_conflict, project_readings
from app.translation.names import MIN_MENTION_KEY, _flat, plain_source
from app.translation.prompt import LANG_NAMES
from app.translation.response_schemas import speaker_item, typed
from app.translation.runners import ChunkRequest, RetryHook, Runner
from app.translation.speaker_merge import merge_held_speakers

MAX_SPEAKERS = 40  # tags per call; the callers call again until every tag was asked
EXAMPLES = 2  # example lines per tag
EXAMPLE_CUT = 60
TAG_CUT = 80  # a tag in the request; the character keeps the whole tag
EMPTY_TAG = "【】「」『』（）()[] \t　"  # a tag of only these, such as `【】`, names nobody
ERROR_CUT = 200  # characters of a runner error a log line keeps
KNOWN_NAMES = 40  # characters listed so `放送の杉並` can follow `杉並`; the ones a label mentions come first
NAME_CUT = 40
PLACEHOLDERS = frozenset({"n/a", "none", "null", "tbd"})

SYSTEM_PREFIX = "You name the speakers of a visual novel for its translation."
SYSTEM = f"""{SYSTEM_PREFIX}
Each numbered label is the speaker name a game shows in its name box.
Reply with only one JSON object from each number to a short English name of one to three words.
- Romanize a person's name. Translate a description: 少女 becomes Girl.
- Answer a label made only of question marks with plain ASCII question marks: ？？？ becomes ???.
- When a label holds a name from the known names, use that name's English form.
- Write no other text.
Example reply: {{"1": "Girl", "2": "???", "3": "Suginami"}}"""

_FORBIDDEN = str.maketrans("", "", FORBIDDEN_IN_NAME)


@dataclass(frozen=True)
class Naming:
    named: dict[str, str]  # tag -> the English name of the character just created for it
    skipped: int  # tags not named: beyond this call's cap, left out of the reply, unusable or taken meanwhile
    tokens_in: int | None
    tokens_out: int | None
    latency_ms: int
    cost: float | None = None
    conflicts: dict[str, str] = field(default_factory=dict)  # tag -> why a guess was refused and the tag left unnamed
    # (old key, merged or rekeyed, holder) for each open new-speaker proposal a new character settled
    merged: list[tuple[str, str, str]] = field(default_factory=list)
    asked: tuple[str, ...] = ()  # every tag this call settled or asked about: the next call skips them


def ask_order(tags: dict[str, list[Line]], skip: Collection[str] = ()) -> list[str]:
    """The tags a naming call asks about, the most lines first (ties in order of first appearance)."""
    return sorted((tag for tag in tags if tag not in skip), key=lambda tag: -len(tags[tag]))


def unnamed_tags(lines: Sequence[Line]) -> dict[str, list[Line]]:
    """Each trimmed speaker tag of the lines no character holds, in order of first appearance, with its lines. A tag
    of only empty brackets is left out: there is no name to ask about."""
    tags: dict[str, list[Line]] = {}
    for line in lines:
        tag = (line.speaker_raw or "").strip(" \t　")  # as resolve_speakers sees a tag (spec 2.2)
        if tag.strip(EMPTY_TAG) and line.character_id is None:
            tags.setdefault(tag, []).append(line)
    return tags


def speaker_lines(db: Session, config: ParserConfig) -> list[Line]:
    """The live lines with a speaker tag and no character, in file and ordinal order. A line whose source no longer
    parses is left out, as a draft run leaves it out."""
    query = db.query(Line).filter(Line.status != ORPHANED, Line.speaker_raw.is_not(None), Line.character_id.is_(None))
    return [line for line in query.order_by(Line.file_id, Line.ordinal) if _parses(line, config)]


def _example(line: Line, config: ParserConfig) -> str:
    return _flat(plain_source(mask(line.source_raw, config).view))[:EXAMPLE_CUT]


def _mentioned(character: Character, text: str) -> bool:
    return any(len(key := _flat(k)) >= MIN_MENTION_KEY and key in text for k in character_keys(character))


def _known_names(known: Sequence[Character], text: str) -> list[str]:
    """`name_jp = name_en` for the characters with an English name, those a label or its examples mention first
    (a long cast must not push `杉並` out of the request for `放送の杉並`), each group in the order given."""
    named = [c for c in known if c.name_en.strip()]
    ranked = sorted(named, key=lambda c: not _mentioned(c, text))  # stable: each group keeps the order given
    return [f"{_flat(c.name_jp)} = {_flat(c.name_en)}" for c in ranked[:KNOWN_NAMES]]


def _related_glossary(glossary: Sequence[GlossaryEntry], tags: Sequence[str]) -> list[str]:
    """`source = English` for the entries whose key holds an asked tag or sits inside one (`創眞さん` for `創眞`);
    a one-character key is too common to count."""
    related = [
        e for e in glossary
        if e.target_term.strip() and len(e.source_term) >= MIN_MENTION_KEY
        and any(e.source_term in tag or tag in e.source_term for tag in tags)
    ]
    return [f"{_flat(e.source_term)} = {_flat(e.target_term)}" for e in related[:KNOWN_NAMES]]


def naming_request(
    project: Project,
    config: ParserConfig,
    known: Sequence[Character],
    tags: dict[str, list[Line]],
    glossary: Sequence[GlossaryEntry] = (),
) -> ChunkRequest:
    labels = [
        (_flat(tag)[:TAG_CUT], [_example(line, config) for line in lines[:EXAMPLES]]) for tag, lines in tags.items()
    ]
    parts = [
        f"Source language: {LANG_NAMES.get(project.source_lang, project.source_lang)}",
        f"Target language: {LANG_NAMES.get(project.target_lang, project.target_lang)}",
    ]
    if project.style_guide.strip():
        parts.append(f"Style guide:\n{project.style_guide}")
    if names := _known_names(known, "\n".join(f"{tag}\n" + "\n".join(examples) for tag, examples in labels)):
        parts.append("Known names (Japanese = English):\n" + "\n".join(names))
    if related := _related_glossary(glossary, [_flat(tag) for tag in tags]):
        parts.append("Glossary (Japanese = English):\n" + "\n".join(related))
    numbered = [
        "\n".join([f"{number}. {tag}", *(f"   - {example}" for example in examples)])
        for number, (tag, examples) in enumerate(labels, start=1)
    ]
    parts.append("Labels to name, each with example lines:\n" + "\n".join(numbered))
    return typed(ChunkRequest(system=SYSTEM, user="\n\n".join(parts), line_ids=tuple(range(1, len(tags) + 1))), speaker_item())


def clean_speaker_name(text: str) -> str:
    """The reply without the characters a name may not hold (2.1), whitespace collapsed, at most NAME_CUT long."""
    return " ".join(text.translate(_FORBIDDEN).split())[:NAME_CUT].rstrip()


def is_placeholder(text: str) -> bool:
    """True for a reply that says nothing: no letter or digit at all, or n/a, none, null or tbd."""
    return not any(ch.isalnum() for ch in text) or text.strip().lower() in PLACEHOLDERS


def usable_english(raw_text: str) -> str | None:
    """The cleaned reply, or None when it is too long to be a term, has no letter or digit, or is a placeholder.

    A reply is never truncated: a cut sentence would be stored as a term the owner might accept.
    """
    if len(_flat(raw_text)) > NAME_CUT:
        return None
    cleaned = clean_speaker_name(raw_text)
    return None if is_placeholder(cleaned) else cleaned


def _ascii_marks(name: str) -> str:
    """A name of only question marks, full-width or not, as the same number of ASCII ones: the reply for `？？？`."""
    return "?" * len(name) if name and not name.strip("?？") else name


def _create(db: Session, tag: str, name: str) -> bool:
    """False when a character took the tag since the lines were read."""
    try:
        check_keys(db, [tag])
    except KeyConflict:
        return False
    db.add(
        Character(
            name_jp=tag,
            name_en=name,
            given_en=name,
            family_en="",
            speaker_en="",
            aliases=[],
            auto_named=True,
            user_edited_fields=[],
        )
    )
    db.flush()
    return True


def name_speakers(
    db: Session,
    runner: Runner,
    project: Project,
    config: ParserConfig,
    lines: Sequence[Line],
    on_retry: RetryHook | None = None,
    skip: Collection[str] = (),
) -> Naming | None:
    """One runner call for the MAX_SPEAKERS unnamed tags not in `skip` with the most lines; a character for each
    usable reply, then the resolve pass. None, with no call, when no such tag needs a name. A RunnerError propagates, before anything is written.
    A tag that is a part of one character's name becomes that character's alias first and is not asked (the jobs
    attach and log these before reading the lines, so here it is a guard for a direct call)."""
    attached = {tag for tag, _ in attach_name_parts(db)[0]}
    all_tags = unnamed_tags(lines)
    order = ask_order(all_tags, {*skip, *attached})
    if not order:
        return None
    tags = {tag: all_tags[tag] for tag in order}
    asked = {tag: tags[tag] for tag in order[:MAX_SPEAKERS]}
    glossary = db.query(GlossaryEntry).order_by(GlossaryEntry.id).all()
    owned = {  # a forbidden character would break the name box, as in the other character paths: ask the model instead
        e.source_term: e.target_term.strip()
        for e in glossary
        if e.target_term.strip() and not any(ch in FORBIDDEN_IN_NAME for ch in e.target_term)
    }
    named: dict[str, str] = {}
    for tag in asked:  # a glossary key is the owner's decision: no guess, no check
        if tag in owned and _create(db, tag, owned[tag]):
            named[tag] = owned[tag]
    guessed = {tag: lines for tag, lines in asked.items() if tag not in owned}
    conflicts: dict[str, str] = {}
    result = None
    if guessed:
        known = db.query(Character).order_by(Character.id).all()
        result = runner.translate(naming_request(project, config, known, guessed, glossary), on_retry)
        for number, tag in enumerate(guessed, start=1):
            reply = result.replies.get(number)
            name = _ascii_marks(clean_speaker_name(reply.text)) if reply else ""
            if not name or name == tag:
                continue
            if other := first_conflict(Reading(tag, name, None, True), project_readings(db)):
                conflicts[tag] = conflict_reason(other)
            elif _create(db, tag, name):
                named[tag] = name
    merged: list[tuple[str, str, str]] = []
    if named or attached:
        resolve_speakers(db)
        # A Scan may have proposed one of these tags as a new speaker: it is the new character's style proposal now
        merged = [(old_key, action, holder) for _, action, holder, old_key in merge_held_speakers(db)]
    if result is None:
        return Naming(named, len(tags) - len(named), None, None, 0, conflicts=conflicts, merged=merged, asked=tuple(asked))
    return Naming(
        named, len(tags) - len(named), result.tokens_in, result.tokens_out, result.latency_ms, result.cost, conflicts,
        merged, tuple(asked),
    )
