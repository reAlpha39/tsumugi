"""Names the speaker tags no character holds, with one extra runner call at the start of a draft run (spec 2.9).
The request reuses the runners' numbered-id form: tag k is id k and the reply is one JSON object from number to name.
Nothing here commits: the caller owns the transaction."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import islice

from sqlalchemy.orm import Session

from app.characters import FORBIDDEN_IN_NAME, KeyConflict, check_keys, resolve_speakers
from app.db.models import Character, Line, Project
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask
from app.translation.names import _flat, plain_source
from app.translation.prompt import LANG_NAMES
from app.translation.runners import ChunkRequest, Runner

MAX_SPEAKERS = 40  # tags per call; the rest wait for the next run
EXAMPLES = 2  # example lines per tag
EXAMPLE_CUT = 60
KNOWN_NAMES = 40  # existing characters listed so `放送の杉並` can follow `杉並`
NAME_CUT = 40

SYSTEM_PREFIX = "You name the speakers of a visual novel for its translation."
SYSTEM = f"""{SYSTEM_PREFIX}
Each numbered label is the speaker name a game shows in its name box.
Reply with only one JSON object from each number to a short English name of one to three words.
- Romanize a person's name. Translate a description: 少女 becomes Girl.
- Keep a label made only of question marks as it is.
- When a label holds a name from the known names, use that name's English form.
- Write no other text.
Example reply: {{"1": "Girl", "2": "???", "3": "Suginami"}}"""

_FORBIDDEN = str.maketrans("", "", FORBIDDEN_IN_NAME)


@dataclass(frozen=True)
class Naming:
    named: dict[str, str]  # tag -> the English name of the character just created for it
    skipped: int  # tags beyond the cap, left out of the reply, unusable or taken meanwhile
    tokens_in: int | None
    tokens_out: int | None
    latency_ms: int


def unnamed_tags(lines: Sequence[Line]) -> dict[str, list[Line]]:
    """Each trimmed speaker tag of the lines no character holds, in order of first appearance, with its lines."""
    tags: dict[str, list[Line]] = {}
    for line in lines:
        tag = (line.speaker_raw or "").strip(" \t　")  # as resolve_speakers sees a tag (spec 2.2)
        if tag and line.character_id is None:
            tags.setdefault(tag, []).append(line)
    return tags


def _example(line: Line, config: ParserConfig) -> str:
    return _flat(plain_source(mask(line.source_raw, config).view))[:EXAMPLE_CUT]


def naming_request(
    project: Project, config: ParserConfig, known: Sequence[Character], tags: dict[str, list[Line]]
) -> ChunkRequest:
    parts = [
        f"Source language: {LANG_NAMES.get(project.source_lang, project.source_lang)}",
        f"Target language: {LANG_NAMES.get(project.target_lang, project.target_lang)}",
    ]
    if project.style_guide.strip():
        parts.append(f"Style guide:\n{project.style_guide}")
    names = [f"{_flat(c.name_jp)} = {_flat(c.name_en)}" for c in known if c.name_en.strip()][:KNOWN_NAMES]
    if names:
        parts.append("Known names (Japanese = English):\n" + "\n".join(names))
    labels = [
        "\n".join([f"{number}. {_flat(tag)}", *(f"   - {_example(line, config)}" for line in lines[:EXAMPLES])])
        for number, (tag, lines) in enumerate(tags.items(), start=1)
    ]
    parts.append("Labels to name, each with example lines:\n" + "\n".join(labels))
    return ChunkRequest(system=SYSTEM, user="\n\n".join(parts), line_ids=tuple(range(1, len(tags) + 1)))


def clean_speaker_name(text: str) -> str:
    """The reply without the characters a name may not hold (2.1), whitespace collapsed, at most NAME_CUT long."""
    return " ".join(text.translate(_FORBIDDEN).split())[:NAME_CUT].rstrip()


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
    db: Session, runner: Runner, project: Project, config: ParserConfig, lines: Sequence[Line]
) -> Naming | None:
    """One runner call for the first MAX_SPEAKERS unnamed tags; a character for each usable reply, then the resolve
    pass. None, with no call, when no tag needs a name. A RunnerError propagates, before anything is written."""
    tags = unnamed_tags(lines)
    if not tags:
        return None
    asked = dict(islice(tags.items(), MAX_SPEAKERS))
    known = db.query(Character).order_by(Character.id).all()
    result = runner.translate(naming_request(project, config, known, asked))
    named: dict[str, str] = {}
    for number, tag in enumerate(asked, start=1):
        reply = result.replies.get(number)
        name = clean_speaker_name(reply.text) if reply else ""
        if name and name != tag and _create(db, tag, name):
            named[tag] = name
    if named:
        resolve_speakers(db)
    return Naming(named, len(tags) - len(named), result.tokens_in, result.tokens_out, result.latency_ms)
