"""The judge's pass over the Scan's speaking-style proposals: its prompt, its request, its verdicts and the code gate
every style passes. Pure: the run in `prepare.py` asks the judge and writes what this settles."""

import re
from collections.abc import Mapping, Sequence

from app.db.models import Character, GlossaryEntry, Project, Proposal
from app.translation.candidates import Sample
from app.translation.names import _flat
from app.translation.prepare_characters import STYLE_CUT
from app.translation.prepare_judge import VERDICTS, Settled, judge_header
from app.translation.runners import ChunkRequest, Reply

UNKNOWN_NAME = "style names someone the project does not know"

JUDGE_STYLE_SYSTEM = """You judge speaking-style proposals for the characters of a visual novel translation.
A cheaper agent proposed each style below from sample lines that are often not translated yet. Every style goes into every translation prompt for that character, so a wrong detail spreads. Rule like a judge: settle each proposal now, so the owner only sees the doubtful ones.
- "accept": the style fits the samples and the style guide.
- "edit": the style is wrong in one detail and you are sure of a better one; give the whole replacement in "style", one or two plain English sentences, at most 300 characters. Never invent a habit the samples do not show.
- "flag": you cannot settle it (the samples show no clear voice, two voices fit, it contradicts the guide): the owner decides.
A style may name other people only by the English names under Known characters. Never write a name or an address form of your own invention: if a style names someone else, flag it.
Prefer accept when the style is reasonable.
Reply with only one JSON object from each proposal number to:
- "text": one short reason for your verdict.
- "verdict": "accept", "edit" or "flag".
- "style": only with "edit", the replacement style.
Write no other text.
Example reply: {"1": {"text": "Matches the teasing in the samples.", "verdict": "accept"}, "2": {"text": "Reads formal; the samples are casual.", "verdict": "edit", "style": "Casual and curt, drops pronouns."}, "3": {"text": "The samples show no distinct voice.", "verdict": "flag"}}"""

_HONORIFIC = re.compile(r"[A-Za-z][\w']*(?:-[A-Za-z][\w']*)*-(?:kun|san|chan|sama|senpai|sensei|dono|tan)\b", re.IGNORECASE)
_SUFFIX = re.compile(r"-[A-Za-z]+$")


def style_judge_request(
    project: Project,
    characters: Sequence[Character],
    guide: str,
    props: Sequence[Proposal],
    samples: Mapping[int, Sequence[Sample]],
) -> ChunkRequest:
    """One numbered section per proposal: the character, the proposed style and why, and its sample lines."""
    by_key = {c.name_jp: c for c in characters}
    sections = []
    for number, prop in enumerate(props, start=1):
        lines = [f"{number}. {prop.key}"]
        holder = by_key.get(prop.key)
        if holder is not None and (holder.name_en or "").strip():
            lines.append(f"   English name: {holder.name_en.strip()}")
        lines.append(f"   Proposed style: {prop.payload.get('style', '')}")
        if prop.note:
            lines.append(f"   Reason: {prop.note}")
        lines.extend(
            f"   - {s.source} | {s.translation}" if (s.translation or "").strip() else f"   - {s.source}"
            for s in samples.get(prop.id, ())
        )
        sections.append("\n".join(lines))
    parts = [*judge_header(project, characters, guide), "Proposals to judge, each with sample lines:\n" + "\n".join(sections)]
    return ChunkRequest(JUDGE_STYLE_SYSTEM, "\n\n".join(parts), tuple(range(1, len(props) + 1)))


def _known_english(characters: Sequence[Character], glossary: Sequence[GlossaryEntry]) -> tuple[set[str], set[str]]:
    """The words of every known English name, and every glossary English whole, casefolded."""
    names = [n for c in characters for n in (c.name_en, c.family_en, c.given_en, c.speaker_en)]
    terms = [e.target_term for e in glossary]
    return {w.casefold() for text in [*names, *terms] for w in (text or "").split()}, {t.strip().casefold() for t in terms}


def unknown_name(style: str, characters: Sequence[Character], glossary: Sequence[GlossaryEntry]) -> str | None:
    """The first honorific name in `style` that no character or glossary English backs, or None."""
    words, terms = _known_english(characters, glossary)
    return next(
        (
            token
            for token in _HONORIFIC.findall(style)
            if token.casefold() not in terms and _SUFFIX.sub("", token).casefold() not in words
        ),
        None,
    )


def settle_style(
    prop: Proposal,
    reply: Reply | None,
    characters: Sequence[Character],
    glossary: Sequence[GlossaryEntry],
) -> Settled | None:
    """The verdict on a style proposal after the code gate, or None when the proposal is no longer open to the judge
    (settled, new, its character gone or already styled) or the answer is missing or unusable: it then stays as it
    was. An accepted or edited style that names someone the project does not know becomes a flag."""
    payload = prop.payload
    holder = next((c for c in characters if c.name_jp == prop.key), None)
    if prop.status != "pending" or payload.get("is_new") or holder is None or (holder.personality_prompt or "").strip():
        return None
    if reply is None:
        return None
    extra = reply.extra if isinstance(reply.extra, dict) else {}
    raw = extra.get("verdict")
    verdict = raw.strip().lower() if isinstance(raw, str) else None
    if verdict not in VERDICTS:
        return None
    reason = _flat(reply.text)[:STYLE_CUT]
    if verdict == "flag":
        return Settled("flag", reason, {})

    style = str(payload.get("style") or "")
    if verdict == "edit":
        edited = extra.get("style")
        if not isinstance(edited, str) or not (style := _flat(edited)[:STYLE_CUT]):
            return None
    if (name := unknown_name(style, characters, glossary)) is not None:
        return Settled("flag", reason, {}, f"{UNKNOWN_NAME}: {name}")
    edits = {"style": style} if style != payload.get("style") else {}
    return Settled("edit" if edits else "accept", reason, edits)
