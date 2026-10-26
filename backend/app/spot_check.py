import random
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import AiResponse, Line, ScriptFile, SpotCheckItem, SpotCheckSample
from app.needs_reasons import SENT_BACK_STAGE

SAMPLE_SIZE = 50
REASON_MAX = 300
SENT_BACK_NOTE = "Sent back from spot-check."

_VERDICT_TO_STATE: dict[str | None, str] = {
    None: "to_check",
    "good": "good",
    "back": "back",
}


class EmptyPool(Exception):
    pass


class LineNotInSample(Exception):
    pass


class LineChanged(Exception):
    pass


def clean_reason(text: str | None) -> str | None:
    if not text:
        return None
    joined = " ".join(text.split())
    return joined if joined else None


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


def judge(
    db: Session,
    line: Line,
    verdict: Literal["good", "back"],
    reason: str | None,
) -> SpotCheckItem:
    sample = current_sample(db)
    if not sample:
        raise LineNotInSample("no active sample")
    item = (
        db.query(SpotCheckItem)
        .filter(SpotCheckItem.sample_id == sample.id, SpotCheckItem.line_id == line.id)
        .first()
    )
    if not item:
        raise LineNotInSample(f"line {line.id} not in current sample")

    expected_state = _VERDICT_TO_STATE.get(item.verdict)
    if line_state(line) != expected_state:
        raise LineChanged(f"line {line.id} state changed since sample was drawn")

    if verdict == item.verdict:
        return item

    now = datetime.now(UTC)
    cleaned = clean_reason(reason)

    if verdict == "good":
        line.status = "approved"
        line.flags = []
        action = "approved"
        ai_note = cleaned
    else:
        line.status = "drafted"
        flag_note = cleaned if cleaned is not None else SENT_BACK_NOTE
        flag = {
            "stage": SENT_BACK_STAGE,
            "author": "human",
            "note": flag_note,
            "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        line.flags = [flag]
        action = "sent_back"
        ai_note = cleaned

    ai_resp = AiResponse(
        line_id=line.id,
        job_id=None,
        stage=SENT_BACK_STAGE,
        author="human",
        action=action,
        note=ai_note,
        revision_id=None,
        created_at=now,
    )
    db.add(ai_resp)

    item.verdict = verdict
    item.reason = cleaned
    item.judged_at = now
    db.flush()
    return item

