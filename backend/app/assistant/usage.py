"""The assistant's token and cost usage: the archive of cleared chats plus the live rows."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AssistantMessage, Project

_ASSISTANT_WITH_USAGE = (AssistantMessage.role == "assistant", AssistantMessage.tokens_in.is_not(None))


def live_usage(db: Session) -> dict:
    calls, tokens_in, tokens_out, cost = db.execute(
        select(
            func.count(), func.coalesce(func.sum(AssistantMessage.tokens_in), 0),
            func.coalesce(func.sum(AssistantMessage.tokens_out), 0), func.sum(AssistantMessage.cost),
        ).where(*_ASSISTANT_WITH_USAGE)
    ).one()
    models = db.scalars(select(AssistantMessage.model).where(*_ASSISTANT_WITH_USAGE, AssistantMessage.model.is_not(None)).distinct())
    return {"calls": calls, "tokens_in": tokens_in, "tokens_out": tokens_out, "cost": cost, "models": sorted(models)}


def add_usage(archive: dict | None, live: dict) -> dict:
    """Two usages added; a cost is None only when neither side reports one."""
    base = archive or {"calls": 0, "tokens_in": 0, "tokens_out": 0, "cost": None, "models": []}
    costs = [c for c in (base["cost"], live["cost"]) if c is not None]
    return {
        "calls": base["calls"] + live["calls"],
        "tokens_in": base["tokens_in"] + live["tokens_in"],
        "tokens_out": base["tokens_out"] + live["tokens_out"],
        "cost": sum(costs) if costs else None,
        "models": sorted({*base["models"], *live["models"]}),
    }


def assistant_usage(db: Session) -> dict:
    project = db.scalars(select(Project)).first()
    return add_usage(project.assistant_usage if project else None, live_usage(db))
