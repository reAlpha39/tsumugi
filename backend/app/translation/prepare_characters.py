"""Speaker candidates, character prompt and reply parsing for prepare (spec 2.2)."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.db.models import Character, Line, Project
from app.importer import ORPHANED
from app.translation.candidates import Candidate, Sample
from app.translation.names import NOTES_CUT, _flat
from app.translation.prompt import LANG_NAMES
from app.translation.runners import ChunkRequest, Reply
from app.translation.speakers import MAX_SPEAKERS, NAME_CUT, _ascii_marks, clean_speaker_name, is_placeholder, unnamed_tags
from app.translation.style_scope import MIN_SPEAKER_LINES, wants_style  # noqa: F401  (re-exported)

CHARACTER_BATCH = 5
SPEAKER_SAMPLES = 10
STYLE_CUT = NOTES_CUT
CHARACTERS_PREFIX = "You help set up the characters"

SYSTEM = f"""{CHARACTERS_PREFIX} of a visual novel translation.
Write how the speaker talks in one or two plain English sentences (register, rhythm, verbal habits, how they address others), at most 300 characters.
Describe the voice, never translate lines. Do not contradict the style guide.
Prefer concrete habits over generic personality adjectives: self-naming, forms of address, register and rhythm. Give a brief English rendering of a distinctive family address, suited to this speaker's age and formality. Generic family words in the guide are defaults; do not infer age or an actual family relationship from an address alone.
Preserve self-naming where the source uses it and it sounds natural in English; never prescribe it for every line. Nearby speakers are context, not evidence of this speaker's habits. Do not infer a consistent habit from a single ambiguous example.
For a label with no character, also give a short English name in "name" (one to three words, romanise a name, translate a description, ??? for question marks).
Reply with "text": "-" when the samples show no distinct voice.
Reply with only one JSON object from each number to:
- "text": the speaking style, or "-" if no distinct voice.
- "note": a short reason why you proposed this style or declined it.
- "name": English name for a label with no character, or "" for an existing character.
Write no other text.
Example reply: {{"1": {{"text": "Brisk, teasing.", "note": "Plays pranks.", "name": ""}}, "2": {{"text": "Polite and formal.", "note": "Uses keigo consistently.", "name": "Girl"}}}}"""


@dataclass(frozen=True)
class SpeakerCandidate(Candidate):
    character_id: int | None = None
    name_en: str = ""
    gender: str = ""
    notes: str = ""

    @property
    def is_new(self) -> bool:
        return self.character_id is None


def find_speaker_candidates(
    lines: Sequence[Line],
    characters: Sequence[Character],
    skip: set[str],
    *,
    cap: int = MAX_SPEAKERS,
) -> list[SpeakerCandidate]:
    """Finds existing characters and unnamed speaker tags needing a style (each >= 20 lines; group and mask tags are
    left out), ordered by line count."""
    clean_lines = [
        line
        for line in lines
        if line.status != ORPHANED
        and line.line_type != "choice"
        and line.line_type != "narration"
        and bool((line.speaker_raw or "").strip(" \t　"))
    ]

    lines_by_char_id: dict[int, list[Line]] = defaultdict(list)
    for line in clean_lines:
        if line.character_id is not None:
            lines_by_char_id[line.character_id].append(line)

    candidates: list[SpeakerCandidate] = []
    for character in characters:
        if (character.personality_prompt or "").strip():
            continue
        if character.name_jp in skip:
            continue
        char_lines = lines_by_char_id.get(character.id, [])
        if not wants_style(character.name_jp, len(char_lines), characters):
            continue
        candidates.append(
            SpeakerCandidate(
                term=character.name_jp,
                kinds=("speaker",),
                line_ids=tuple(line.id for line in char_lines),
                character_id=character.id,
                name_en=character.name_en or "",
                gender=character.gender or "",
                notes=character.notes or "",
            )
        )

    for tag, tag_lines in unnamed_tags(clean_lines).items():
        if tag in skip or not wants_style(tag, len(tag_lines), characters):
            continue
        candidates.append(
            SpeakerCandidate(
                term=tag,
                kinds=("speaker",),
                line_ids=tuple(line.id for line in tag_lines),
                character_id=None,
                name_en="",
                gender="",
                notes="",
            )
        )

    candidates.sort(key=lambda c: (-c.count, c.term))
    return candidates[:cap]


def character_request(
    project: Project,
    batch: Sequence[SpeakerCandidate],
    samples: Mapping[str, Sequence[Sample]],
    *,
    style_guide: str | None = None,
) -> ChunkRequest:
    """Builds the character prompt for a batch of speaker candidates (candidate k is id k).
    `style_guide` stands in for the project's own when given."""
    parts: list[str] = [
        f"Source language: {LANG_NAMES.get(project.source_lang, project.source_lang)}",
        f"Target language: {LANG_NAMES.get(project.target_lang, project.target_lang)}",
    ]
    guide = (project.style_guide if style_guide is None else style_guide) or ""
    if guide.strip():
        parts.append(f"Style guide:\n{guide.strip()}")

    cand_sections: list[str] = []
    for number, cand in enumerate(batch, start=1):
        lines_label = f" (in {cand.count} lines)" if cand.count != 1 else " (in 1 line)"
        section_lines = [f"{number}. {cand.term}{lines_label}"]
        if not cand.is_new:
            facts: list[str] = []
            facts.append(f"English name {cand.name_en.strip() or 'none yet'}")
            if cand.gender.strip():
                facts.append(f"gender {cand.gender.strip()}")
            if cand.notes.strip():
                facts.append(f"notes {_flat(cand.notes)[:NOTES_CUT]}")
            section_lines.append(f"   Holds: {'; '.join(facts)}")
        else:
            section_lines.append('   No character yet: also give its English name in "name".')

        for s in samples.get(cand.term, ()):
            if s.translation and s.translation.strip():
                section_lines.append(f"   - {s.source} | {s.translation}")
            else:
                section_lines.append(f"   - {s.source}")
        cand_sections.append("\n".join(section_lines))

    parts.append("Speakers to describe, each with sample lines:\n" + "\n".join(cand_sections))

    return ChunkRequest(
        system=SYSTEM,
        user="\n\n".join(parts),
        line_ids=tuple(range(1, len(batch) + 1)),
    )


@dataclass(frozen=True)
class CharacterReply:
    style: str | None
    note: str
    name: str


def _label_name(raw_name: object, key: str) -> str | None:
    """The English name for a label with no character, or None when it is unusable: not text, longer than
    NAME_CUT (never cut), the tag itself, or a placeholder. Question marks alone are a name: `？？？` gives `???`."""
    if not isinstance(raw_name, str) or len(_flat(raw_name)) > NAME_CUT:
        return None
    name = _ascii_marks(clean_speaker_name(raw_name))
    if not name or name == key or (name.strip("?") and is_placeholder(name)):
        return None
    return name


def parse_character_reply(
    reply: Reply | None,
    *,
    key: str,
    is_new: bool,
) -> CharacterReply | None:
    """Parses a runner reply for a character candidate. None means unusable.

    A "-" is declined whatever the name; any other style needs a real sentence, and a label also a usable name."""
    if reply is None:
        return None

    note = _flat(reply.note)[:STYLE_CUT] if isinstance(reply.note, str) else ""

    raw_text = (reply.text or "").strip()
    if raw_text == "-":
        return CharacterReply(style=None, note=note, name="")

    style = _flat(raw_text)
    if len(style) > STYLE_CUT or is_placeholder(style):
        return None

    name = ""
    if is_new:
        extra = reply.extra if isinstance(reply.extra, dict) else {}
        label_name = _label_name(extra.get("name"), key)
        if label_name is None:
            return None
        name = label_name

    return CharacterReply(style=style, note=note, name=name)
