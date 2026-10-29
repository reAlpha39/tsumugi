from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import AssistantMessage, Project


def add_message(db: Session, role: str, **fields) -> AssistantMessage:
    message = AssistantMessage(role=role, **fields)
    db.add(message)
    db.flush()
    return message


def history(db: Session) -> list[AssistantMessage]:
    return list(db.scalars(select(AssistantMessage).order_by(AssistantMessage.id)))


def pending_card(db: Session) -> AssistantMessage | None:
    return db.scalars(
        select(AssistantMessage).where(
            AssistantMessage.role == "card", AssistantMessage.card["state"].as_string() == "pending"
        ).order_by(AssistantMessage.id)
    ).first()


def effective_mode(project: Project, settings: Settings) -> str:
    return project.assistant_mode if project.assistant_mode is not None else settings.assistant.default_mode


def settle_interrupted(db: Session) -> bool:
    if pending_card(db):
        return False
    rows = history(db)
    if not rows:
        return False
    interrupted = rows[-1].role == "user"
    for row in reversed(rows):
        if row.role == "assistant":
            break
        if row.role == "tool":
            interrupted = True
            break
    if not interrupted:
        return False
    add_message(db, "assistant", kind="error", text="The server restarted during this turn. Send your message again.")
    return True


def clear(db: Session) -> int:
    return db.execute(delete(AssistantMessage)).rowcount


def message_out(m: AssistantMessage) -> dict:
    return {
        "id": m.id, "role": m.role, "kind": m.kind, "text": m.text,
        "tool_calls": m.tool_calls, "card": m.card, "context": m.context,
        "summary": m.summary, "ok": m.ok, "tool": m.tool_name,
        "tokens_in": m.tokens_in, "tokens_out": m.tokens_out, "cost": m.cost,
        "model": m.model, "created_at": m.created_at,
    }
