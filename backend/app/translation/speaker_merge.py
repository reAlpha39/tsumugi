"""Closes or re-keys the "new speaker" character proposals a Scan left for a tag a character now holds as an alias."""

import re

from sqlalchemy.orm import Session

from app.characters import character_keys
from app.db.models import Character, Proposal
from app.proposals import OPEN_STATUSES
from app.translation.style_scope import WALK_ON_NOTE, speaker_line_counts, wants_style

# The sentence `proposals.flag` appends (always last); a re-keyed proposal is a clean pending one, so it goes.
_FLAG_REASON = re.compile(r"\s*\(Flagged by [^:]*: .*\Z", re.S)
MERGED = "merged"
REKEYED = "rekeyed"
WALK_ON = "walk_on"


def merge_message(old_key: str, action: str, holder: str) -> str:
    what = {
        MERGED: f"merged into {holder}",
        WALK_ON: f"{WALK_ON_NOTE.lower()} ({holder})",
    }.get(action, f"now the speaking style for {holder}")
    return f'"{old_key}": {what}'


def merge_held_speakers(db: Session) -> list[tuple[Proposal, str, str, str]]:
    """Each changed proposal with its action (`merged`: closed because the character has a style or another proposal;
    `rekeyed`: now the character's own speaking-style proposal; `walk_on`: closed because the holder gets no style),
    the holding character's Japanese name and the proposal's key before the change."""
    characters = db.query(Character).all()
    holders = {key: c for c in characters for key in character_keys(c)}
    counts = speaker_line_counts(db)
    proposed = {p.key for p in db.query(Proposal).filter_by(kind="character")}
    stale = [
        p
        for p in db.query(Proposal).filter(Proposal.kind == "character", Proposal.status.in_(OPEN_STATUSES))
        if (p.payload or {}).get("is_new") and p.key in holders
    ]
    changed: list[tuple[Proposal, str, str, str]] = []
    for prop in stale:
        holder = holders[prop.key]
        name = holder.name_jp
        if not wants_style(name, counts.get(holder.id, 0), characters):
            prop.status = "declined"
            prop.note = f"{_FLAG_REASON.sub('', prop.note)} ({WALK_ON_NOTE})".strip()
            changed.append((prop, WALK_ON, name, prop.key))
            continue
        if (holder.personality_prompt or "").strip() or (name in proposed and name != prop.key):
            prop.status = "declined"
            prop.note = f"{prop.note} (Merged into {name}: the speaker is that character now)".strip()
            changed.append((prop, MERGED, name, prop.key))
            continue
        payload = {k: v for k, v in prop.payload.items() if k not in ("name", "is_new", "judged")}
        payload["is_new"] = False
        payload["held"] = {"name_en": holder.name_en or "", "gender": holder.gender or "", "notes": holder.notes or ""}
        old_key = prop.key
        proposed.discard(old_key)
        proposed.add(name)
        prop.key = name
        prop.status = "pending"
        prop.payload = payload
        prop.note = f"{_FLAG_REASON.sub('', prop.note)} (Now the speaking style for {name})".strip()
        changed.append((prop, REKEYED, name, old_key))
    return changed
