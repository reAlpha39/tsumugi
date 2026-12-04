"""Context for the re-review check: the scene around a line and a recall of earlier story lines.

Pure builders; the request that uses them is built elsewhere."""

import math
import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Line, ScriptFile

SCENE_BEFORE = 15
SCENE_AFTER = 14
RECALL_TOP = 4
RECALL_POOL = 1500

_TAG = re.compile(r"\[[^\]]*\]|《[^》]*》")
_WORD = re.compile(r"[぀-ヿ㐀-䶿一-鿿々ー]")
_STRONG = re.compile(r"[゠-ヿ㐀-䶿一-鿿々]")
_NOT_SHOWN = "(English not shown)"


def bigrams(text: str) -> set[str]:
    """Character pairs of kana, kanji or katakana with at least one kanji or katakana; tags and readings dropped."""
    t = _TAG.sub("", text or "")
    return {
        t[i : i + 2]
        for i in range(len(t) - 1)
        if _WORD.match(t[i]) and _WORD.match(t[i + 1]) and (_STRONG.match(t[i]) or _STRONG.match(t[i + 1]))
    }


def _entry(line: Line, english: str, *, marker: str = "") -> str:
    speaker = f"{line.speaker_raw}: " if line.speaker_raw else ""
    return f"{marker}{speaker}{line.source_raw}\n      EN: {english}"


def _live(file_id: int):
    return select(Line).where(Line.file_id == file_id, Line.status != "orphaned")


def _scene_lines(db: Session, line: Line) -> list[Line]:
    base = _live(line.file_id)
    before = db.scalars(base.where(Line.ordinal < line.ordinal).order_by(Line.ordinal.desc()).limit(SCENE_BEFORE)).all()
    after = db.scalars(base.where(Line.ordinal > line.ordinal).order_by(Line.ordinal).limit(SCENE_AFTER)).all()
    return [*reversed(before), line, *after]


def scene_block(db: Session, line: Line, hidden: frozenset[int]) -> str:
    """The lines around `line` in its file, the target marked and its English withheld, `hidden` English withheld."""
    out = []
    for item in _scene_lines(db, line):
        if item.id == line.id:
            out.append(_entry(item, "(line under review)", marker=">> "))
        else:
            out.append(_entry(item, _NOT_SHOWN if item.id in hidden else item.translation or "", marker="   "))
    return "\n".join(out)


def recall_block(db: Session, line: Line, hidden: frozenset[int]) -> str:
    """Up to RECALL_TOP earlier lines (before the scene window, this file and the previous one) ranked by the
    idf-weighted bigrams they share with `line`, in story order."""
    first = _scene_lines(db, line)[0].ordinal
    previous = db.scalar(select(func.max(ScriptFile.id)).where(ScriptFile.id < line.file_id))
    rows = db.scalars(
        select(Line)
        .where(Line.status != "orphaned")
        .where(((Line.file_id == line.file_id) & (Line.ordinal < first)) | (Line.file_id == previous))
        .order_by(Line.file_id, Line.ordinal)
    ).all()
    pool = rows[-RECALL_POOL:]
    target = bigrams(line.source_raw)
    shared = [(r, bigrams(r.source_raw) & target) for r in pool]
    df: dict[str, int] = {}
    for _, grams in shared:
        for g in grams:
            df[g] = df.get(g, 0) + 1
    n = len(pool) + 1
    scored = [(sum(math.log(n / (1 + df[g])) for g in grams), r) for r, grams in shared]
    top = sorted((s for s in scored if s[0] > 0), key=lambda s: -s[0])[:RECALL_TOP]
    if not top:
        return "(none)"
    chosen = sorted((r for _, r in top), key=lambda r: (r.file_id, r.ordinal))
    return "\n".join(_entry(r, _NOT_SHOWN if r.id in hidden else r.translation or "") for r in chosen)
