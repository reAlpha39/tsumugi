from collections.abc import Callable
from datetime import datetime

from sqlalchemy.orm import Session

from app.answer_stages import answer_stages
from app.db.models import AiResponse, Line, Revision


def _format_text(raw_text: str | None, view: Callable[[str], str]) -> str | None:
    if raw_text is None:
        return None
    if raw_text == "":
        return ""
    return view(raw_text)


def build_history(db: Session, line: Line, view: Callable[[str], str]) -> list[dict]:
    """Merges Revision and AiResponse records into a unified chronological history, newest first.

    Every entry has a unique, stable string id: str(revision.id) for entries with an
    unclaimed revision, or f"a{response.id}" for response-only entries or responses
    referencing an already-claimed revision.
    """
    revisions = db.query(Revision).filter(Revision.line_id == line.id).all()
    responses = db.query(AiResponse).filter(AiResponse.line_id == line.id).order_by(AiResponse.id).all()

    revs_by_id = {rev.id: rev for rev in revisions}
    referenced_rev_ids = {resp.revision_id for resp in responses if resp.revision_id is not None}
    used_rev_ids: set[int] = set()
    ran = {answer.id: answer.stage for answer in answer_stages(db, [line.id])}

    items: list[tuple[datetime, int, int, dict]] = []

    for resp in responses:
        rev = revs_by_id.get(resp.revision_id) if resp.revision_id is not None else None
        if rev is not None and rev.id not in used_rev_ids:
            entry_id = str(rev.id)
            used_rev_ids.add(rev.id)
        else:
            entry_id = f"a{resp.id}"
        stage = ran.get(resp.id) or resp.stage or (rev.stage if rev else "") or ""
        author = resp.author or (rev.author if rev else "") or ""
        raw_text = rev.text if rev is not None else None
        entry = {
            "id": entry_id,
            "stage": stage,
            "author": author,
            "action": resp.action,
            "note": resp.note,
            "text": _format_text(raw_text, view),
            "created_at": resp.created_at,
        }
        items.append((resp.created_at, 1, resp.id, entry))

    for rev in revisions:
        if rev.id in referenced_rev_ids:
            continue
        if rev.stage == "human":
            action = "cleared" if not rev.text else "edited"
        else:
            action = "wrote"
        entry = {
            "id": str(rev.id),
            "stage": rev.stage,
            "author": rev.author,
            "action": action,
            "note": None,
            "text": _format_text(rev.text, view),
            "created_at": rev.created_at,
        }
        items.append((rev.created_at, 0, rev.id, entry))

    items.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    return [item[3] for item in items]
