"""Glossary preparation requests, reply parsing, and job runner (spec 2.1-2.3)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.db.models import Character, GlossaryEntry, Project
from app.translation.candidates import Candidate, Sample
from app.translation.prompt import LANG_NAMES
from app.translation.runners import ChunkRequest, Reply
from app.translation.speakers import KNOWN_NAMES, clean_speaker_name

SYSTEM_PREFIX = "You help set up a glossary"
BATCH = 10
CATEGORIES = ("location", "item", "concept", "other")
ENTRY_NOTE_CUT = 300
KNOWN_ENTRIES = 40

SYSTEM = f"""{SYSTEM_PREFIX} for a visual novel translation.
Propose an entry only when a fixed rendering matters: an invented or setting-specific term, place, organisation, title or form of address, item, recurring phrase, or a term the samples render two or more ways.
Never propose ordinary words, ordinary loanwords, or sound effects.
Keep Japanese honorifics as romaji suffixes.
Reply with only one JSON object from each candidate number to:
- "text": the proposed English translation, or "-" if no entry is needed.
- "note": a short reason why you proposed this rendering or declined it.
- "category": one of "location", "item", "concept", "other".
- "marker": "drift" if translations in the samples are inconsistent, "stiff" if the current rendering is overly literal, or "" otherwise.
- "entry_note": guidance to put in the glossary notes, or "".
Write no other text.
Example reply: {{"1": {{"text": "Hyouji", "note": "Setting term, samples drift between Hyouji and Hakarigoto.", "category": "concept", "marker": "drift", "entry_note": "Keep Hyouji."}}, "2": {{"text": "-", "note": "Ordinary word.", "category": "other", "marker": "", "entry_note": ""}}}}"""


@dataclass(frozen=True)
class GlossaryReply:
    english: str | None
    note: str
    category: str
    marker: str
    entry_note: str


def glossary_request(
    project: Project,
    characters: Sequence[Character],
    entries: Sequence[GlossaryEntry],
    batch: Sequence[Candidate],
    samples: Mapping[str, Sequence[Sample]],
) -> ChunkRequest:
    parts: list[str] = [
        f"Source language: {LANG_NAMES.get(project.source_lang, project.source_lang)}",
        f"Target language: {LANG_NAMES.get(project.target_lang, project.target_lang)}",
    ]
    if (project.style_guide or "").strip():
        parts.append(f"Style guide:\n{project.style_guide.strip()}")

    char_lines = [
        f"{c.name_jp} = {c.name_en.strip()}"
        for c in characters
        if (c.name_en or "").strip()
    ][:KNOWN_NAMES]
    if char_lines:
        parts.append("Known characters (Japanese = English):\n" + "\n".join(char_lines))

    entry_lines = [
        f"{e.source_term} → {e.target_term}"
        for e in entries
        if e.source_term and e.target_term
    ][:KNOWN_ENTRIES]
    if entry_lines:
        parts.append("Existing glossary entries:\n" + "\n".join(entry_lines))

    cand_sections: list[str] = []
    for number, cand in enumerate(batch, start=1):
        lines_label = f" (in {cand.count} lines)" if cand.count != 1 else " (in 1 line)"
        section_lines = [f"{number}. {cand.term}{lines_label}"]
        for s in samples.get(cand.term, ()):
            if s.translation and s.translation.strip():
                section_lines.append(f"   - {s.source} | {s.translation}")
            else:
                section_lines.append(f"   - {s.source}")
        cand_sections.append("\n".join(section_lines))

    parts.append("Candidates to consider for glossary, each with sample lines:\n" + "\n".join(cand_sections))

    return ChunkRequest(
        system=SYSTEM,
        user="\n\n".join(parts),
        line_ids=tuple(range(1, len(batch) + 1)),
    )


def parse_glossary_reply(reply: Reply | None) -> GlossaryReply | None:
    if reply is None:
        return None

    raw_text = (reply.text or "").strip()
    is_declined = raw_text == "-"

    if is_declined:
        english: str | None = None
    else:
        cleaned = clean_speaker_name(raw_text)
        if not cleaned:
            return None
        english = cleaned

    note = reply.note.strip() if isinstance(reply.note, str) else ""

    extra = reply.extra if isinstance(reply.extra, dict) else {}

    raw_category = extra.get("category")
    category = raw_category if raw_category in CATEGORIES else "other"

    raw_marker = extra.get("marker")
    marker = raw_marker if raw_marker in ("drift", "stiff") else ""

    raw_entry_note = extra.get("entry_note")
    entry_note = (
        raw_entry_note.strip()[:ENTRY_NOTE_CUT]
        if isinstance(raw_entry_note, str)
        else ""
    )

    return GlossaryReply(
        english=english,
        note=note,
        category=category,
        marker=marker,
        entry_note=entry_note,
    )
