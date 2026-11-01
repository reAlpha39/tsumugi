from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.assistant.usage import add_usage, live_usage
from app.core.config import Settings
from app.db.models import AssistantMessage, Project


def add_message(db: Session, role: str, **fields) -> AssistantMessage:
    message = AssistantMessage(role=role, **fields)
    db.add(message)
    db.flush()
    return message


def history(db: Session) -> list[AssistantMessage]:
    return list(db.scalars(select(AssistantMessage).order_by(AssistantMessage.id)))


def _card_in_state(db: Session, state: str) -> AssistantMessage | None:
    return db.scalars(
        select(AssistantMessage).where(
            AssistantMessage.role == "card", AssistantMessage.card["state"].as_string() == state
        ).order_by(AssistantMessage.id)
    ).first()


def pending_card(db: Session) -> AssistantMessage | None:
    return _card_in_state(db, "pending")


def has_call(db: Session, call_id: str) -> bool:
    return any(r.role == "assistant" and r.tool_calls and any(c["id"] == call_id for c in r.tool_calls)
               for r in history(db))


def effective_mode(project: Project, settings: Settings) -> str:
    return project.assistant_mode if project.assistant_mode is not None else settings.assistant.default_mode


def settle_interrupted(db: Session) -> bool:
    changed = False
    stuck = _card_in_state(db, "running")
    if stuck:
        # A card whose action was executing when the server died: it may or may not have run, and it must never run twice.
        message = "The server restarted while this action was running. Check the result before asking again."
        stuck.card = {**stuck.card, "state": "failed", "outcome": message}
        add_message(db, "tool", tool_call_id=stuck.card["tool_call_id"], tool_name=stuck.card["tool"],
                    result={"error": message}, summary=message, ok=False)
        changed = True
    if pending_card(db):
        return changed
    # A late result (kind "late", written by a stopped worker) is not part of the turn that is current.
    rows = [r for r in history(db) if not (r.role == "tool" and r.kind == "late")]
    if not rows:
        return changed
    step_at = next((i for i in range(len(rows) - 1, -1, -1) if rows[i].role == "assistant"), None)
    step = rows[step_at] if step_at is not None else None
    tail = rows if step is None else rows[step_at + 1:]
    # A step whose calls have no result: the server died while a tool ran, so the action may or may not have happened.
    answered = {r.tool_call_id for r in history(db) if r.role == "tool" and step is not None and r.id > step.id}
    unanswered = bool(step and step.tool_calls and any(c["id"] not in answered for c in step.tool_calls))
    if not (unanswered or rows[-1].role == "user" or any(r.role == "tool" for r in tail)):
        return changed
    text = ("The server restarted while an action was running. It may or may not have run: check before asking again."
            if unanswered else "The server restarted during this turn. Send your message again.")
    add_message(db, "assistant", kind="error", text=text)
    return True


def clear(db: Session) -> int:
    project = db.scalars(select(Project)).first()  # the one project row of this database
    if project is not None:  # fold the live usage in before the rows go, in the same transaction
        project.assistant_usage = add_usage(project.assistant_usage, live_usage(db))
    return db.execute(delete(AssistantMessage)).rowcount


def message_out(m: AssistantMessage, label: str | None = None) -> dict:
    return {
        "id": m.id, "label": label, "role": m.role, "kind": m.kind, "text": m.text,
        "tool_calls": m.tool_calls, "card": m.card, "context": m.context,
        "summary": m.summary, "ok": m.ok, "tool": m.tool_name, "tool_call_id": m.tool_call_id,
        "tokens_in": m.tokens_in, "tokens_out": m.tokens_out, "cost": m.cost,
        "model": m.model, "created_at": m.created_at,
    }
