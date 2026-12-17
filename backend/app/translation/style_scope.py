"""Which speakers get a speaking style: one place for the rule `find_speaker_candidates` and the heal pass share."""

import re
from collections.abc import Sequence

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import Character, Line
from app.importer import ORPHANED
from app.person_names import is_group

MIN_SPEAKER_LINES = 20
WALK_ON_NOTE = "No speaking style for a walk-on, group or mask tag"
_MASK_TAG = re.compile(r"[？?！!・…\s\u3000]+")


def is_mask_tag(tag: str) -> bool:
    """`？？？`, `…`: a tag made only of marks, which names nobody."""
    return _MASK_TAG.fullmatch(tag) is not None


def wants_style(tag: str, line_count: int, characters: Sequence[Character]) -> bool:
    """`tag` is already trimmed. A walk-on (under MIN_SPEAKER_LINES), a mask tag or a group of known characters gets
    no style."""
    return line_count >= MIN_SPEAKER_LINES and not is_mask_tag(tag) and not is_group(Character(name_jp=tag), characters)


def speaker_line_counts(db: Session) -> dict[int, int]:
    """Per character id, the lines `find_speaker_candidates` counts for it."""
    rows = (
        db.query(Line.character_id, func.count(Line.id))
        .filter(
            Line.character_id.is_not(None),
            Line.status != ORPHANED,
            Line.line_type.notin_(("choice", "narration")),
            func.trim(Line.speaker_raw, " \t　") != "",
        )
        .group_by(Line.character_id)
    )
    return {character_id: count for character_id, count in rows}
