"""The Judge's pass over the term audit's clear majorities (spec 2026-11-14, Part 2): its prompt and its request.
Pure: the audit job asks the judge and writes what `settle` decides."""

from collections.abc import Mapping, Sequence

from app.db.models import Character, Project, Proposal
from app.translation.prepare_judge import judge_header
from app.translation.runners import ChunkRequest

AUDIT_JUDGE_LINES = 3  # lines shown per rendering group

JUDGE_AUDIT_SYSTEM = """You judge term audit proposals for a visual novel translation.
Each term below is rendered more than one way in the English. Its lines are grouped by rendering, with how many of the term's lines use each and a few of them. The proposal makes the most common rendering the glossary entry; lines that use another one will be repaired to it.
- "accept": the proposed rendering is right for the term.
- "edit": another group's rendering is the right one (give it as "english", spelled as in that group), or the groups are different senses that each fit their lines (give "kind": "flexible": every group's rendering becomes a listed form). Never invent a rendering no group uses.
- "flag": you cannot settle it: the owner decides.
Reply with only one JSON object from each term number to:
- "text": one short reason for your verdict.
- "verdict": "accept", "edit" or "flag".
- "english", "kind": only with "edit", only the fields you change.
Write no other text.
Example reply: {"1": {"text": "One line misspells the mountain.", "verdict": "accept"}, "2": {"text": "Two senses: the subject and the festival.", "verdict": "edit", "kind": "flexible"}, "3": {"text": "Unclear which spelling the game means.", "verdict": "flag"}}"""


def _lines(count: int) -> str:
    return f"{count} line{'' if count == 1 else 's'}"


def _term_section(number: int, prop: Proposal, texts: Mapping[int, tuple[str, str]]) -> str:
    payload = prop.payload
    rows = [
        f"{number}. {prop.key} (in {_lines(payload.get('term_lines', 0))}; "
        f"{len(payload.get('not_found') or [])} leave it out or render it another way)",
        f"   Proposed: {payload.get('english')} [{payload.get('category')}]",
    ]
    if prop.note:
        rows.append(f"   Reason: {prop.note}")
    for group in payload.get("groups") or []:
        rows.append(f'   "{group["spelling"]}" in {_lines(group["count"])}:')
        shown = [lid for lid in group["line_ids"] if lid in texts][:AUDIT_JUDGE_LINES]
        rows.extend(f"   - #{lid} {texts[lid][0]} | {texts[lid][1]}" for lid in shown)
    return "\n".join(rows)


def judge_audit_request(
    project: Project,
    characters: Sequence[Character],
    guide: str,
    proposals: Sequence[Proposal],
    texts: Mapping[int, tuple[str, str]],
) -> ChunkRequest:
    """One numbered section per audit proposal: the term, the proposed entry and why, then each rendering group with
    its count and up to AUDIT_JUDGE_LINES of its lines (`texts`: line id to plain Japanese and flattened English)."""
    sections = "\n".join(_term_section(n, prop, texts) for n, prop in enumerate(proposals, start=1))
    parts = [*judge_header(project, characters, guide), f"Terms to judge, each with its lines by rendering:\n{sections}"]
    return ChunkRequest(JUDGE_AUDIT_SYSTEM, "\n\n".join(parts), tuple(range(1, len(proposals) + 1)))
