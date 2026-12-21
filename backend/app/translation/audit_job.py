"""The term audit job (spec 2026-11-14, Part 2): asks how translated lines render recurring terms that have no
glossary entry, stores one `audit` proposal per term, and accepts the clear ones. It runs on the Scan's batches."""

import threading
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime

from sqlalchemy import or_, update
from sqlalchemy.orm import Session

from app.db.models import Character, GlossaryEntry, Job, Line, Project, Proposal
from app.importer import ORPHANED
from app.projects import ProjectContext, parser_config
from app.proposals import AUDIT_KIND, OPEN_STATUSES, ProposalConflict, ProposalInvalid, accept, flag
from app.qc.recheck import recheck_terms
from app.translation.audit import audit_batches, audit_candidates, audit_request, audit_terms
from app.translation.audit_judge import AUDIT_JUDGE_LINES, judge_audit_request
from app.person_names import name_term_filter
from app.translation.candidates import plain_text
from app.translation.events import record
from app.translation.names import _flat
from app.translation.pipeline import _fails_job_on_error, _fallback_for
from app.translation.prepare import (
    PREPARE_STAGE,
    _Batch,
    _claim,
    _decided_keys,
    _Env,
    _finish,
    _is_stopped,
    _judge_all,
    _put_step,
    _run_batches,
    _scan_flag_line,
    _scan_verdict_line,
    _with_judge_fallback,
    settled_keys,
)
from app.translation.prepare_judge import UNBACKED_EDIT, Settled, settle, split_to_fit
from app.translation.prepare_style import BASE_STYLE_GUIDE, without_context_placeholder
from app.translation.runners import ChunkRequest, Runner, RunnerResult

AUDIT_SUMMARY_KEYS = ("checked", "accepted", "judged", "declined", "waiting", "sent_back")


def audit_skip_keys(db: Session) -> set[str]:
    """Terms the audit leaves alone: a glossary proposal pending, flagged, accepted or rejected (a declined one is
    asked again), an audit proposal the owner accepted, rejected or rolled back, and one the audit found not a term
    (that is about the word, not how its lines read, so asking again only spends calls)."""
    decided = db.query(Proposal.key).filter(
        Proposal.kind == AUDIT_KIND,
        or_(
            Proposal.status.in_(("accepted", "rejected")),
            Proposal.payload["rolled_back"].as_boolean().is_(True),
            Proposal.payload["decision"].as_string() == "not_term",
        ),
    )
    return _decided_keys(db, "glossary", include_declined=True) | {key for (key,) in decided}


def _plan_audit(ctx: ProjectContext, job_id: int, runner: Runner, base_style: str) -> tuple[_Env, list[_Batch]]:
    """Reads the project, finds the terms to ask about, batches them to the prompt budget and sets the job's counts."""
    with ctx.Session() as db:
        project = db.get(Project, ctx.slug)
        config = parser_config(project)
        lines = db.query(Line).filter(Line.status != ORPHANED).all()
        characters = db.query(Character).all()
        entries = db.query(GlossaryEntry).all()
        candidates, total = audit_candidates(
            lines, config, name_term_filter(characters), entries, audit_skip_keys(db), settled=settled_keys(db, entries)
        )
        guide = (project.style_guide or "").strip() or without_context_placeholder(base_style)
        fits, alone = audit_batches(
            lambda terms: audit_request(project, characters, entries, terms, guide), audit_terms(candidates, lines, config, engine=project.engine)
        )
        job = db.get(Job, job_id)
        job.started_at = job.started_at or datetime.now(UTC)
        job.chunks_total = len(fits)
        job.chunks_done = 0
        _put_step(job, "batches", runner.name)
        job.summary = {**job.summary, "candidates": total, "asked": sum(len(batch) for batch in fits)}
        record(db, job_id, PREPARE_STAGE, "info", "Term audit started")
        for term in alone:
            record(
                db, job_id, PREPARE_STAGE, "warning",
                f'Term audit skipped "{term.term}": its prompt is over the length limit even alone',
            )
        db.commit()

    by_id = {line.id: line for line in lines}
    env = _Env(ctx, job_id, runner, project, characters, entries, by_id, config, base_style=base_style, guide=guide)
    return env, [_Batch(AUDIT_KIND, batch) for batch in fits]


def _claim_pending(db: Session, proposal: Proposal) -> bool:
    """Takes the write lock on the row while it is still pending, so no owner decision can land before the accept;
    False when it is no longer pending. The rows were read without a snapshot (pysqlite's legacy mode)."""
    claim = update(Proposal).where(Proposal.id == proposal.id, Proposal.status == "pending").values(status="pending")
    if db.execute(claim).rowcount == 0:
        return False
    db.refresh(proposal)
    return True


def _accept_automatically(db: Session, job_id: int, proposal: Proposal) -> None:
    """Accepts a clear outcome as the owner's Accept would; one the glossary refuses stays pending with a warning."""
    english, count, term_lines = (
        proposal.payload["english"], proposal.payload["groups"][0]["count"], proposal.payload["term_lines"]
    )
    try:
        with db.begin_nested():
            if not _claim_pending(db, proposal):
                return  # the owner decided it after the pending rows were read: their decision stands
            accept(db, proposal)
    except (ProposalConflict, ProposalInvalid) as exc:
        record(db, job_id, PREPARE_STAGE, "warning", f'Could not accept "{proposal.key}": {exc}')
        return
    proposal.payload = {**proposal.payload, "accepted_by": "audit"}
    proposal.note = f'{proposal.note or ""} (Accepted automatically: {count} of {term_lines} lines say "{english}".)'.strip()
    record(db, job_id, PREPARE_STAGE, "info", f'Accepted "{proposal.key}" as "{english}": {count} of {term_lines} lines.')


def _audit_judge_parts(env: _Env, db: Session, props: Sequence[Proposal]) -> list[tuple[list[int], ChunkRequest | None]]:
    """The judge requests for these audit proposals, split to the prompt budget. Each group's lines as they are now."""
    ids = {lid for p in props for g in p.payload.get("groups") or [] for lid in g["line_ids"][:AUDIT_JUDGE_LINES]}
    lines = db.query(Line).filter(Line.id.in_(ids), Line.status != ORPHANED).all() if ids else []
    texts = {line.id: (plain_text(line, env.config), _flat(line.translation or "")) for line in lines}
    project, characters = db.get(Project, env.ctx.slug), db.query(Character).all()
    return [
        ([p.id for p in chunk], request)
        for chunk, request in split_to_fit(
            lambda chunk: judge_audit_request(project, characters, env.guide, chunk, texts), props
        )
    ]


def _spelling_backed(settled: Settled, spellings: Sequence[str]) -> Settled:
    """An edit's English must be one of the groups' spellings whole (any case): one word of "Mount Haneyasumi" is
    no rendering the lines use, so it becomes a flag with the unbacked-edit reason."""
    english = settled.edits.get("english")
    if settled.verdict == "flag" or english is None or english.casefold() in {s.casefold() for s in spellings}:
        return settled
    return Settled("flag", settled.reason, {}, UNBACKED_EDIT, english)


def _settle_audit_batch(db: Session, env: _Env, judge: Runner, ids: Sequence[int], res: RunnerResult) -> Counter[str]:
    """Writes the verdicts of one judge call as the Scan's do, but each write first claims the row, so an owner
    decision made since the read stands; an edit's English must be a group's spelling whole, and the lines are
    rechecked once, at the end of the job."""
    tally: Counter[str] = Counter(asked=len(ids))
    props = {p.id: p for p in db.query(Proposal).filter(Proposal.id.in_(ids), Proposal.status == "pending")}
    characters = db.query(Character).all()
    for number, pid in enumerate(ids, start=1):
        if (prop := props.get(pid)) is None:
            continue
        spellings = [s for g in prop.payload.get("groups") or [] for s in g["spellings"]]
        if (settled := settle(prop, res.replies.get(number), characters, spellings)) is None:
            tally["failed"] += 1
            continue
        settled = replace(_spelling_backed(settled, spellings), suggested={})  # the audit shows no suggestion
        judged = {"verdict": settled.verdict, "reason": settled.reason, "runner": judge.name,
                  **({"english": settled.proposed} if settled.proposed else {}),
                  **({"gate": settled.gate} if settled.gate else {})}
        try:
            with db.begin_nested():
                if not _claim_pending(db, prop):
                    continue  # the owner decided it after the pending rows were read: their decision stands
                before = prop.payload
                prop.payload = {**before, "judged": judged}
                if settled.verdict == "flag":
                    flag(db, prop, settled.gate or settled.reason)
                else:
                    accept(db, prop, settled.edits)
        except (ProposalConflict, ProposalInvalid) as exc:
            tally["failed"] += 1
            record(db, env.job_id, PREPARE_STAGE, "warning", f'Judge could not accept "{prop.key}": {exc}')
            continue
        if settled.verdict == "flag":
            tally["flagged"] += 1
            record(db, env.job_id, PREPARE_STAGE, "judged", _scan_flag_line(prop.key, before, settled))
            continue
        prop.payload = {**prop.payload, "accepted_by": "judge"}
        prop.note = f"{prop.note or ''} (Accepted by the judge: {settled.reason})".strip()
        tally["edited" if settled.verdict == "edit" else "accepted"] += 1
        record(db, env.job_id, PREPARE_STAGE, "judged", _scan_verdict_line(prop.key, before, settled))
    return tally


def _settle_audit(env: _Env, judge: Runner | None) -> int:
    """The decision phase over this job's pending audit proposals: a consistent term, and a clear majority while the
    Judge is Off, becomes an entry; with a Judge, the majorities go to it (`env` carries the judge's fallback). A
    term with a line that leaves it out waits for the owner either way (owner ruling 2026-11-14: such a line is often
    a name said as "she" or "you", which an entry would send back), and so does one whose other renderings only
    clip the main one (a fixed entry would send them back; a flexible one could bless a clip that drops meaning).
    The lines that disagree go back once, through recheck_terms. Returns how many."""
    mine = (Proposal.kind == AUDIT_KIND, Proposal.job_id == env.job_id)
    with env.ctx.Session() as db:
        majorities: list[int] = []
        for proposal in db.query(Proposal).filter(*mine, Proposal.status == "pending").order_by(Proposal.id).all():
            if proposal.payload.get("not_found") or proposal.payload.get("short_forms"):
                continue
            decision = proposal.payload.get("decision")
            if decision == "consistent" or (decision == "majority" and judge is None):
                _accept_automatically(db, env.job_id, proposal)
            elif decision == "majority":
                majorities.append(proposal.id)
        db.commit()
    try:
        if judge is not None:
            _judge_all(env, judge, majorities, parts_for=_audit_judge_parts, settle_with=_settle_audit_batch)
    finally:  # the entries accepted so far are committed: their lines go back even when the Judge phase crashes
        with env.ctx.Session() as db:
            accepted = [key for (key,) in db.query(Proposal.key).filter(*mine, Proposal.status == "accepted")]
            sent_back = recheck_terms(db, accepted, "term audit").sent_back
            db.commit()
    return sent_back


def _audit_summary(db: Session, job_id: int, sent_back: int) -> dict[str, int]:
    rows = db.query(Proposal.status, Proposal.payload).filter(Proposal.kind == AUDIT_KIND, Proposal.job_id == job_id).all()
    accepted: list[Mapping] = [payload or {} for status, payload in rows if status == "accepted"]
    return {
        "checked": len(rows),
        "accepted": sum(p.get("accepted_by") == "audit" for p in accepted),
        "judged": sum(p.get("accepted_by") == "judge" for p in accepted),
        "declined": sum(status == "declined" for status, _ in rows),
        "waiting": sum(status in OPEN_STATUSES for status, _ in rows),
        "sent_back": sent_back,
    }


def _record_summary(env: _Env, sent_back: int) -> None:
    with env.ctx.Session() as db:
        summary = _audit_summary(db, env.job_id, sent_back)
        job = db.get(Job, env.job_id)
        job.summary = {**job.summary, "audit": summary}
        text = (
            f"Term audit: {summary['checked']} terms checked, {summary['accepted']} accepted automatically, "
            f"{summary['judged']} settled by the Judge, {summary['declined']} declined, "
            f"{summary['waiting']} left for you, {summary['sent_back']} lines sent back"
        )
        record(db, env.job_id, PREPARE_STAGE, "info", text, data=summary)
        db.commit()


def run_audit(
    ctx: ProjectContext,
    job_id: int,
    runner: Runner,
    fallback: Runner | None = None,
    base_style: str = BASE_STYLE_GUIDE,
    judge: Runner | None = None,
) -> None:
    """Runs a term audit job: the batches on the Reference runner (the project's Fallback for a part that fails
    twice), then, unless it was stopped or failed, the decision phase and the summary."""
    with _fails_job_on_error(ctx, job_id):
        if not _claim(ctx, job_id):
            return
        env, batches = _plan_audit(ctx, job_id, runner, base_style)
        if chosen := _fallback_for(runner, fallback):
            env = replace(env, fallback=chosen, fallback_gate=threading.Semaphore(chosen.max_concurrency))
        hit_failed_limit = _run_batches(env, batches)
        if hit_failed_limit or _is_stopped(env):
            return _finish(ctx, job_id, hit_failed_limit)
        settle_env = _with_judge_fallback(env, judge, fallback) if judge is not None else env
        _record_summary(env, _settle_audit(settle_env, judge))
        _finish(ctx, job_id, False)
