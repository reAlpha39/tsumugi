import random

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import Line, ScriptFile, SpotCheckItem, SpotCheckSample
from app.needs_reasons import SENT_BACK_STAGE

SAMPLE_SIZE = 50

_VERDICT_TO_STATE: dict[str | None, str] = {
    None: "to_check",
    "good": "good",
    "back": "back",
}


class EmptyPool(Exception):
    pass


def pool_size(db: Session) -> int:
    return db.query(func.count(Line.id)).filter(Line.status == "accepted").scalar() or 0


def draw_sample(db: Session) -> SpotCheckSample:
    line_ids = [row[0] for row in db.query(Line.id).filter(Line.status == "accepted").all()]
    if not line_ids:
        raise EmptyPool("no accepted lines to sample")
    k = min(len(line_ids), SAMPLE_SIZE)
    chosen_ids = random.sample(line_ids, k)
    sample = SpotCheckSample()
    db.add(sample)
    db.flush()
    for lid in chosen_ids:
        db.add(SpotCheckItem(sample_id=sample.id, line_id=lid))
    db.flush()
    return sample


def current_sample(db: Session) -> SpotCheckSample | None:
    return db.query(SpotCheckSample).order_by(SpotCheckSample.id.desc()).first()


def line_state(line: Line) -> str | None:
    if line.status == "accepted":
        return "to_check"
    if line.status == "approved":
        return "good"
    if line.status == "drafted":
        flags = line.flags or []
        if any(isinstance(f, dict) and f.get("stage") == SENT_BACK_STAGE for f in flags):
            return "back"
    return None


def live_items(db: Session, sample: SpotCheckSample) -> list[tuple[SpotCheckItem, Line]]:
    rows = (
        db.query(SpotCheckItem, Line)
        .join(Line, SpotCheckItem.line_id == Line.id)
        .join(ScriptFile, Line.file_id == ScriptFile.id)
        .filter(SpotCheckItem.sample_id == sample.id)
        .order_by(ScriptFile.relative_path, Line.ordinal)
        .all()
    )
    return [
        (item, line)
        for item, line in rows
        if _VERDICT_TO_STATE.get(item.verdict) is not None
        and line_state(line) == _VERDICT_TO_STATE.get(item.verdict)
    ]


def tally(items: list[tuple[SpotCheckItem, Line]]) -> dict[str, int]:
    counts = {"to_check": 0, "good": 0, "back": 0}
    for item, _ in items:
        state = _VERDICT_TO_STATE.get(item.verdict)
        if state in counts:
            counts[state] += 1
    return counts
