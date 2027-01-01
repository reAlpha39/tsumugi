"""The Reference page: what each run and term audit added that is still in use, and what speakers still lack."""

import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.db.models import Character, GlossaryEntry, Job, Proposal
from app.proposals import AUDIT_KIND, CONTEXT_KIND, STYLE_GUIDE_KEY, frequency_order
from app.translation.family_detect import FAMILY_KIND
from app.translation.identity_detect import IDENTITY_KIND
from app.translation.style_scope import speaker_line_counts, wants_style

PAGES = ("glossary", "characters", "style-guide")
_JUDGE_OPENING = "(Accepted by the judge: "
# Where the app's own sentences start on a proposal's note; any other bracket is the agent's.
_APP_SENTENCE = re.compile(
    r"\((?:Accepted automatically:|Accepted by|Flagged by|Answered by|Answered with|Merged into|Now the speaking style for"
    r"|English from character )"
    r"|\((?:[^()]|\([^()]*\))* answers \d+ of \d+ calls\)"  # call_owner; the name may hold brackets
)


@dataclass(frozen=True)
class _Held:
    """The glossary and the characters as they are now, read once."""

    entries: dict[str, GlossaryEntry]
    names: dict[str, Character]  # by name and by alias
    ids: dict[int, Character]

    def character(self, character_id: int, name: str) -> Character | None:
        """The character, when it still holds the name: SQLite can give an id again after a delete."""
        c = self.ids.get(character_id)
        return c if c is not None and name in (c.name_jp, *(c.aliases or [])) else None


def _read_held(db: Session) -> _Held:
    characters = db.query(Character).all()
    aliases = {alias: c for c in characters for alias in c.aliases or []}
    return _Held(
        entries={e.source_term: e for e in db.query(GlossaryEntry)},
        names=aliases | {c.name_jp: c for c in characters},
        ids={c.id: c for c in characters},
    )


def _own_words(note: str | None) -> str:
    """The note up to the first sentence the app added."""
    return _APP_SENTENCE.split(note or "", maxsplit=1)[0].strip()


def agent_note(note: str | None) -> str:
    """The agent's own words; with none, what stands inside the brackets of the app's first sentence."""
    text = note or ""
    if (own := _own_words(text)) or (first := _APP_SENTENCE.search(text)) is None:
        return own
    inside = first.start() + 1
    after = _APP_SENTENCE.search(text, inside)
    return text[inside : after.start() if after else None].strip().removesuffix(")")


def _why(proposal: Proposal, otherwise: str = "") -> str:
    """The Judge's reason when it added the row (the note ends in its sentence), else the agent's own words,
    else `otherwise`, else the app's sentence."""
    _, judge, tail = (proposal.note or "").rpartition(_JUDGE_OPENING)
    if judge and tail.endswith(")"):
        return (proposal.payload.get("judged") or {}).get("reason") or tail.removesuffix(")")
    return _own_words(proposal.note) or otherwise or agent_note(proposal.note)


def _row(proposal: Proposal, page: str, item: str | None, japanese: str, english: str, why: str) -> dict:
    return {"id": proposal.id, "page": page, "item": item, "japanese": japanese, "english": english, "why": why}


def _term(proposal: Proposal, held: _Held) -> dict | None:
    if (entry := held.entries.get(proposal.key)) is None:
        return None
    page = "characters" if entry.category == "person" else "glossary"
    return _row(proposal, page, f"e{entry.id}", proposal.key, entry.target_term, _why(proposal))


def _character(proposal: Proposal, held: _Held) -> dict | None:
    if (c := held.names.get(proposal.key)) is None:
        return None
    style = (c.personality_prompt or "").strip()
    if not style and not proposal.payload.get("is_new"):  # only the style was added, and it is gone
        return None
    return _row(proposal, "characters", f"c{c.id}", proposal.key, c.name_en or "", style or _why(proposal))


def _family_name(proposal: Proposal, held: _Held) -> dict | None:
    if (c := held.character(proposal.payload["character_id"], proposal.payload["name_jp"])) is None:
        return None
    return _row(proposal, "characters", f"c{c.id}", proposal.key, c.family_en or "", _why(proposal))


def _same_person(proposal: Proposal, held: _Held) -> dict | None:
    names = proposal.payload["names"]
    both = [held.character(i, name) for i, name in zip(proposal.payload["character_ids"], names, strict=True)]
    if None in both:
        return None
    return _row(proposal, "characters", f"c{both[0].id}", " = ".join(names), "", _why(proposal))


def _guide(proposal: Proposal, held: _Held) -> dict:
    payload = proposal.payload
    rules = payload.get("rules")
    first = rules[0].removeprefix("- ") if rules else next(iter((payload.get("text") or "").strip().splitlines()), "")
    english = "Context" if proposal.kind == CONTEXT_KIND else "Style guide"
    return _row(proposal, "style-guide", None, "", english, _why(proposal, first))


_ROW_OF: dict[str, Callable[[Proposal, _Held], dict | None]] = {
    "glossary": _term,
    AUDIT_KIND: _term,
    "character": _character,
    FAMILY_KIND: _family_name,
    IDENTITY_KIND: _same_person,
    STYLE_GUIDE_KEY: _guide,
    CONTEXT_KIND: _guide,
}


def added(db: Session) -> list[dict]:
    """One group per run that added something still in use, the newest run first."""
    # Read before the entries: accept commits both together, so what is accepted here has its entry below.
    accepted = sorted(db.query(Proposal).filter(Proposal.status == "accepted"), key=frequency_order)
    held = _read_held(db)
    rows: defaultdict[int | None, list[dict]] = defaultdict(list)
    for proposal in accepted:
        if row := _ROW_OF[proposal.kind](proposal, held):
            rows[proposal.job_id].append(row)
    jobs = db.query(Job.id, Job.options, Job.started_at, Job.created_at).filter(Job.id.in_(rows)).order_by(Job.id.desc())
    return [
        {
            "job_id": job.id,
            "kind": "audit" if job.options.get("audit") else "prepare",
            "started_at": job.started_at or job.created_at,
            "rows": sorted(rows[job.id], key=lambda row: PAGES.index(row["page"])),  # stable: frequency stays
        }
        for job in jobs
    ]


def missing_details(db: Session) -> list[dict]:
    """The speakers who should have a gender and a speaking style and lack one, the one with the most lines first."""
    characters = db.query(Character).all()
    lines = speaker_line_counts(db)
    missing = []
    for c in sorted(characters, key=lambda c: (-lines.get(c.id, 0), c.id)):
        tag = c.name_jp.strip()
        # narration is left out here only: prompts use wants_style too
        if "ナレーション" in tag or not wants_style(tag, lines.get(c.id, 0), characters):
            continue
        held = {"gender": c.gender, "style": c.personality_prompt}
        if lacks := [field for field, value in held.items() if not (value or "").strip()]:
            missing.append({"id": c.id, "name": c.name_en or c.name_jp, "lacks": lacks})
    return missing
