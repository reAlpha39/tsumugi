"""Escalate stage: saving one reply to its line (M3c)."""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from functools import partial
from typing import Literal

from sqlalchemy.orm import Session

from app.qc.punctuation import with_dialogue_quotes
from app.db.models import AiResponse, GlossaryEntry, Line, Project, Revision
from app.glossary_forms import parse_new_form, check_new_form, add_pending_form
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask_for_line, mask_translation, unmask
from app.qc.rules import apply_qc, qc_env, qc_label, run_qc, with_form
from app.translation.autofix import _minus, is_progress, issue_ids
from app.translation.escalate import AGENT_FLAG_STAGES, BLOCKED_KIND
from app.translation.runners import Reply, with_answered

BLOCKED_NOTE = (
    "agy's prompt filter refused every prompt for this line, down to no context. Shorten or reword it by hand, "
    "add a glossary entry for the term that trips the filter, or approve it."
)

NO_REASON_KEEP = "The agent kept the line but gave no reason."
NO_REASON_FLAG = "The agent flagged the line but gave no reason."
NO_REASON_REWRITE = "The agent proposed a rewrite but gave no reason."  # followed by " Proposed: <masked text>"


@dataclass(frozen=True)
class EscalateOutcome:
    action: Literal["kept", "rewrote", "flagged", "blocked"]
    note: str | None
    before: str
    after: str


def _without_agent_flags(line: Line) -> list:
    """The line's flags minus the stages an Escalate answer settles; a spot-check flag is the owner's and stays."""
    return [flag for flag in line.flags or [] if flag.get("stage") not in AGENT_FLAG_STAGES]


def _record(
    db: Session,
    line: Line,
    action: str,
    note: str | None,
    *,
    author: str,
    job_id: int | None,
    now: datetime,
    revision: Revision | None = None,
) -> None:
    db.add(
        AiResponse(
            line_id=line.id,
            job_id=job_id,
            stage="escalate",
            author=author,
            action=action,
            note=note,
            revision_id=revision.id if revision else None,
            created_at=now,
        )
    )


def _flag(
    db: Session, line: Line, note: str, *, selected: str, author: str, job_id: int | None, now: datetime
) -> EscalateOutcome:
    """One escalate flag replaces the older agent flags: the later look has the wider context."""
    entry = {"stage": "escalate", "author": author, "note": note, "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ")}
    line.flags = [*_without_agent_flags(line), entry]
    line.updated_at = now
    _record(db, line, "flagged", note, author=author, job_id=job_id, now=now)
    return EscalateOutcome("flagged", note, selected, selected)


def apply_blocked(
    db: Session, line: Line, *, selected: str, author: str, job_id: int | None
) -> EscalateOutcome | None:
    """Record a filter-blocked line if it has not changed since selection."""
    if line.status != "drafted" or line.translation != selected:
        return None
    now = datetime.now(UTC)
    entry = {
        "stage": "escalate", "kind": BLOCKED_KIND, "author": author, "note": BLOCKED_NOTE,
        "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    line.flags = [flag for flag in line.flags or [] if flag.get("kind") != BLOCKED_KIND] + [entry]
    line.updated_at = now
    _record(db, line, "blocked", BLOCKED_NOTE, author=author, job_id=job_id, now=now)
    return EscalateOutcome("blocked", BLOCKED_NOTE, selected, selected)


def apply_escalate(
    db: Session,
    line: Line,
    reply: Reply,
    *,
    selected: str,
    author: str,
    job_id: int | None,
    config: ParserConfig,
) -> EscalateOutcome | None:
    """Applies an escalate reply to a line, or returns None when nothing was written: the line is no longer
    drafted or its translation is no longer the text sent (a person got there first), or the reply has no usable
    action. A keep, rewrite or flag with no note is saved as a flag. No cultural guard: Escalate is allowed to
    change meaning, so the only test of a rewrite is QC. The caller commits."""
    if line.status != "drafted" or line.translation != selected:
        return None
    action = reply.extra.get("action")
    if action not in ("keep", "rewrite", "flag"):
        return None

    text = ""
    if action == "rewrite":
        if not reply.text.strip():
            return None
        masked = mask_for_line(line, config, engine=db.query(Project.engine).scalar())
        text = with_dialogue_quotes(line.source_raw, unmask(reply.text, masked), line.speaker_raw)
        if text == selected or reply.text in (selected, mask_translation(selected, masked)):
            action = "keep"  # nothing to rewrite

    proposed_form = parse_new_form(reply.extra) if action == "rewrite" else None
    refusal = check_new_form(db, line, proposed_form, text) if proposed_form else None
    now = datetime.now(UTC)  # one tick for the revision, the response and the line: the selection compares them
    ids = {"author": author, "job_id": job_id, "now": now}

    def with_window(note: str) -> str:
        return with_answered(note, reply)

    flag = partial(_flag, db, line, selected=selected, **ids)

    if action == "flag":
        return flag(with_window(reply.note or NO_REASON_FLAG))
    if not reply.note:
        return flag(with_window(NO_REASON_KEEP if action == "keep" else f"{NO_REASON_REWRITE} Proposed: {reply.text}"))

    if action == "keep":
        line.flags = _without_agent_flags(line)
        line.updated_at = now
        _record(db, line, "kept", with_window(reply.note), **ids)
        return EscalateOutcome("kept", with_window(reply.note), selected, selected)

    if refusal:
        return flag(with_window(f"Not applied: new form refused: {refusal}. Proposed: {reply.text}"))
    env = qc_env(db)
    if proposed_form:
        entry = db.get(GlossaryEntry, proposed_form.entry_id)
        env = with_form(env, entry.source_term, proposed_form.form)
    old = line.qc_issues or []
    new = [asdict(i) for i in run_qc(line.source_raw, text, config, line.qc_ignored, env=env, line_type=line.line_type, font_size=line.font_size)]
    # A line holding a flag needs only no new issue (the flag is what the rewrite fixes); a line that is only
    # failing QC must also clear one, since "Too long for box" has the same id whatever the length.
    only_no_new = bool(line.flags) or not old
    added = _minus(new, old)
    if not (issue_ids(new) <= issue_ids(old) if only_no_new else is_progress(old, new)):
        if added:
            reason = f"it would add {', '.join(qc_label(i) for i in added)}"
        else:
            reason = f"it does not clear {', '.join(qc_label(i) for i in old)}"
        return flag(with_window(f"{reply.note} Not applied: {reason}. Proposed: {reply.text}"))

    if proposed_form:
        add_pending_form(db, line, proposed_form, "escalate")
    revision = Revision(line_id=line.id, stage="escalate", author=author, job_id=job_id, text=text, created_at=now)
    db.add(revision)
    db.flush()
    line.translation = text
    line.status = "drafted"
    line.flags = _without_agent_flags(line)
    line.updated_at = now
    apply_qc(line, config, env=env)
    _record(db, line, "rewrote", with_window(reply.note), **ids, revision=revision)
    return EscalateOutcome("rewrote", with_window(reply.note), selected, text)
