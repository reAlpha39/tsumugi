"""The judge's pass over the Scan's glossary proposals: its prompt, its request, its verdicts and the code gate
every verdict passes. Pure: the run in `prepare.py` asks the judge and writes what this settles."""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TypeVar

from app.characters import character_keys, name_part_english
from app.db.models import Character, Project, Proposal
from app.glossary_forms import KIND_FIXED, KINDS, NOTE_CUT
from app.proposals import CATEGORIES
from app.translation.candidates import Sample, _word_pattern
from app.translation.escalate import over_budget
from app.translation.name_conflicts import Reading, conflict_reason, first_conflict
from app.translation.names import _flat
from app.translation.prompt import LANG_NAMES
from app.translation.runners import ChunkRequest, Reply
from app.translation.speakers import KNOWN_NAMES, usable_english

JUDGE_BATCH = 10
VERDICTS = ("accept", "edit", "flag")
NAME_MISMATCH = "name reading does not match the character's English name"
UNBACKED_EDIT = "edited English appears in no translated sample"

JUDGE_SCAN_SYSTEM = """You judge glossary proposals for a visual novel translation.
A cheaper agent proposed each entry below from sample lines that are often not translated yet. Rule like a judge: settle each proposal now, so the owner only sees the doubtful ones.
- "accept": the English and the kind fit the samples.
- "edit": one of them is wrong and you are sure of a better one; give only the fields you change. Never invent a rendering the samples do not support.
- "flag": you cannot settle it (the rendering is a guess, two renderings fit, it reads like a name nothing backs): the owner decides. A flag may also give the fields you would pick as a suggestion for the owner, only those you would change, or none.
Prefer accept when the proposal is reasonable. A known character's name keeps the English given under Known characters, and stays "fixed".
"kind": "fixed" for a term that names one thing (person, place, organisation, item, setting term), "flexible" for a way of speaking (a self-reference, a form of address, a title used as a nickname, a catchphrase).
Reply with only one JSON object from each proposal number to:
- "text": one short reason for your verdict.
- "verdict": "accept", "edit" or "flag".
- "english", "kind", "category" ("location", "item", "concept", "other" or "person"), "entry_note": with "edit" only the fields you change; with "flag" an optional suggestion.
"person" is a person's name, name part, name with an honorific, or nickname; never a role or title such as 師匠 or 当主様.
Write no other text.
Example reply: {"1": {"text": "A setting term, the samples agree.", "verdict": "accept"}, "2": {"text": "Reads stiff; the samples use the shorter name.", "verdict": "edit", "english": "Hyouji"}, "3": {"text": "Two renderings fit the samples.", "verdict": "flag"}, "4": {"text": "The style guide drops the honorific; no sample shows a rendering.", "verdict": "flag", "english": "Mr. Boyfriend", "kind": "flexible"}}"""

JUDGE_SUGGEST_SYSTEM = """You judge glossary proposals for a visual novel translation.
Each proposal below was flagged for the owner, and its Reason line says why. Do not settle it: give the fields you would pick, so the owner can apply them in one click.
- "english", "kind" ("fixed" for a term that names one thing, "flexible" for a way of speaking), "category" ("location", "item", "concept", "other" or "person"), "entry_note": only the ones you would change.
"person" is a person's name, name part, name with an honorific, or nickname; never a role or title such as 師匠 or 当主様.
- You may suggest an English no sample shows; it is advice, so follow the style guide.
- Answer "verdict": "flag" with those fields, or "verdict": "accept" with no fields only when the proposal is already right as it stands.
Reply with only one JSON object from each proposal number to "text" (one short reason), "verdict" and the fields. Write no other text.
Example reply: {"1": {"text": "The style guide drops the honorific.", "verdict": "flag", "english": "Mr. Boyfriend", "kind": "flexible"}}"""

_Item = TypeVar("_Item")


@dataclass(frozen=True)
class Settled:
    """What a usable verdict decides: `verdict` accept or edit (with `edits` for `accept()`), or flag."""

    verdict: str
    reason: str  # the judge's own
    edits: Mapping[str, str]
    gate: str = ""  # why the code gate turned the verdict into a flag, when it did
    proposed: str = ""  # the English the judge proposed in an edit the gate turned into a flag
    suggested: Mapping[str, str] = field(default_factory=dict)  # a flag's advice to the owner: the fields the judge would pick
    overrode: str = ""  # the judge's own reason for a flag the code turned into an accept (it named only known names)


def _known_line(c: Character, name_parts: bool) -> str:
    line = f"{c.name_jp} = {c.name_en.strip()}"
    parts = [f"{label} {text.strip()}" for label, text in (("given", c.given_en), ("family", c.family_en)) if (text or "").strip()]
    return f"{line} ({', '.join(parts)})" if name_parts and parts else line


def judge_header(project: Project, characters: Sequence[Character], guide: str, *, name_parts: bool = False) -> list[str]:
    """A judge request's opening parts: the languages, the style guide and the known characters; with `name_parts`
    each character also lists its given and family English."""
    parts = [
        f"Source language: {LANG_NAMES.get(project.source_lang, project.source_lang)}",
        f"Target language: {LANG_NAMES.get(project.target_lang, project.target_lang)}",
    ]
    if guide.strip():
        parts.append(f"Style guide:\n{guide.strip()}")
    known = [_known_line(c, name_parts) for c in characters if (c.name_en or "").strip()][:KNOWN_NAMES]
    if known:
        parts.append("Known characters (Japanese = English):\n" + "\n".join(known))
    return parts


def judge_scan_request(
    project: Project,
    characters: Sequence[Character],
    guide: str,
    proposals: Sequence[Proposal],
    samples: Mapping[int, Sequence[Sample]],
) -> ChunkRequest:
    """One numbered section per proposal: the term, what the Scan proposed and why, and its sample lines."""
    parts = judge_header(project, characters, guide)
    sections = []
    for number, prop in enumerate(proposals, start=1):
        payload = prop.payload
        evidence = payload.get("evidence") or {}
        lines = [
            f"{number}. {prop.key} (in {evidence.get('term_lines', '?')} lines)",
            f"   Proposed: {payload.get('english')} [{payload.get('category')}, {payload.get('kind', KIND_FIXED)}]",
            f"   English found in {evidence.get('form_lines', 0)} of those lines.",
        ]
        if prop.note:
            lines.append(f"   Reason: {prop.note}")
        if payload.get("marker"):
            lines.append(f"   Marker: {payload['marker']}")
        if payload.get("entry_note"):
            lines.append(f"   Entry note: {payload['entry_note']}")
        lines.extend(
            f"   - {s.source} | {s.translation}" if (s.translation or "").strip() else f"   - {s.source}"
            for s in samples.get(prop.id, ())
        )
        sections.append("\n".join(lines))
    parts.append("Proposals to judge, each with sample lines:\n" + "\n".join(sections))
    return ChunkRequest(JUDGE_SCAN_SYSTEM, "\n\n".join(parts), tuple(range(1, len(proposals) + 1)))


def split_to_fit(
    build: Callable[[Sequence[_Item]], ChunkRequest], items: Sequence[_Item]
) -> list[tuple[Sequence[_Item], ChunkRequest | None]]:
    """The items as requests that fit the prompt budget, halving until they do. A single item that still does
    not fit comes back with no request."""
    request = build(items)
    if not over_budget(request):
        return [(items, request)]
    if len(items) == 1:
        return [(items, None)]
    mid = len(items) // 2
    return split_to_fit(build, items[:mid]) + split_to_fit(build, items[mid:])


def _edits(payload: Mapping[str, object], extra: Mapping[str, object]) -> Mapping[str, str] | None:
    """The fields the judge changed, or None when its English cannot be used (the whole verdict is then unusable)."""
    edits: dict[str, str] = {}
    if (raw := extra.get("english")) is not None:
        english = usable_english(raw) if isinstance(raw, str) else None
        if english is None:
            return None
        if english != payload.get("english"):
            edits["english"] = english
    if (kind := extra.get("kind")) in KINDS and kind != payload.get("kind"):
        edits["kind"] = kind
    if (category := extra.get("category")) in CATEGORIES and category != payload.get("category"):
        if "character_id" not in payload:  # the script shows whose name it is (call_owner); the judge reads single lines
            edits["category"] = category
    if isinstance(note := extra.get("entry_note"), str) and (note := note.strip()[:NOTE_CUT]) != payload.get("entry_note"):
        edits["entry_note"] = note
    return edits


def suggestion(proposal: Proposal, reply: Reply | None) -> Mapping[str, str] | None:
    """The fields a flagged `proposal`'s reply would change, advice only (no gate): empty for an accept or an
    unusable English, None when the answer is missing or has no verdict."""
    extra = reply.extra if reply is not None and isinstance(reply.extra, dict) else {}
    raw = extra.get("verdict")
    verdict = raw.strip().lower() if isinstance(raw, str) else None
    if reply is None or verdict not in VERDICTS:
        return None
    if verdict == "accept":
        return {}
    return {k: v for k, v in (_edits(proposal.payload, extra) or {}).items() if v or k != "entry_note"}


def _words(text: str) -> list[str]:
    return text.casefold().split()


def settle(
    proposal: Proposal,
    reply: Reply | None,
    characters: Sequence[Character],
    translations: Sequence[str],
    readings: Sequence[Reading] = (),
) -> Settled | None:
    """The verdict on `proposal` after the code gate, or None when the answer is missing or unusable (the proposal
    then stays as it was). A known character's name stays fixed, its English must be the character's, an edited
    English must be found in a translated sample, and no other name reading in `readings` may contradict it:
    otherwise the verdict becomes a flag with the gate's reason."""
    if reply is None:
        return None
    extra = reply.extra if isinstance(reply.extra, dict) else {}
    raw = extra.get("verdict")
    verdict = raw.strip().lower() if isinstance(raw, str) else None
    if verdict not in VERDICTS:
        return None
    reason = _flat(reply.text)[:NOTE_CUT]
    if verdict == "flag":
        return Settled("flag", reason, {}, suggested=suggestion(proposal, reply) or {})  # advice only: no gate; an empty note advises nothing

    payload = proposal.payload
    edits = _edits(payload, extra) if verdict == "edit" else {}
    if edits is None:
        return None
    holder = next((c for c in characters if proposal.key in character_keys(c)), None)
    if holder is not None:  # a known character's name is always fixed
        edits = {k: v for k, v in edits.items() if k != "kind"}
        if payload.get("kind", KIND_FIXED) != KIND_FIXED:
            edits["kind"] = KIND_FIXED
    english = edits.get("english", payload.get("english", ""))
    expected = name_part_english(holder, proposal.key) if holder is not None else None
    if expected is not None:
        if _words(english) not in (_words(expected), _words(expected)[::-1]):  # either order of a full name
            return Settled("flag", reason, {}, NAME_MISMATCH, edits.get("english", ""), edits)
    elif "english" in edits and sorted(_words(english)) != sorted(_words(str(payload.get("english", "")))):
        pattern = re.compile(_word_pattern(english).pattern, re.IGNORECASE)  # a change of case alone is backed
        if not any(pattern.search(_flat(t)) for t in translations):
            return Settled("flag", reason, {}, UNBACKED_EDIT, english, edits)
    is_name = any(name_part_english(c, proposal.key) for c in characters) or any(
        r.is_name and r.key == proposal.key for r in readings
    )  # a pending new speaker with this key makes it a name too
    mine = Reading(proposal.key, english, proposal.id, is_name)
    if (other := first_conflict(mine, [r for r in readings if r.proposal_id != proposal.id])) is not None:
        return Settled("flag", reason, {}, conflict_reason(other), edits.get("english", ""), edits)
    return Settled("edit" if edits else "accept", reason, edits)
