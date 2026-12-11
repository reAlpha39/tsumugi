"""The name-speakers job: runner calls, one per MAX_SPEAKERS tags, that give the speaker tags no character holds an English name, run on its
own instead of at the start of a draft run (spec 2.9). The events are the ones `pipeline._name_speakers` writes."""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core import proc as procs
from app.db.models import Job, Project
from app.projects import ProjectContext, parser_config
from app.translation.events import (
    attach_and_record_name_parts,
    record,
    record_naming_conflicts,
    record_naming_reply,
)
from app.translation.pipeline import (
    _fails_job_on_error,
    _finish_job,
    _locked_job,
    _retry_hook,
    _speakers,
)
from app.translation.prepare import _claim
from app.translation.runners import Runner, RunnerError
from app.translation.speakers import ERROR_CUT, MAX_SPEAKERS, Naming, ask_order, name_speakers, speaker_lines, unnamed_tags

NAMES_STAGE = "names"


def _name(ctx: ProjectContext, job_id: int, runner: Runner) -> None:
    """One call per MAX_SPEAKERS unnamed tags, the most lines first, each batch committed; a runner error ends the
    loop, and a Stop rolls back only the batch it landed in."""
    with ctx.Session() as db:
        attach_and_record_name_parts(db, job_id, NAMES_STAGE)
        db.commit()
        job = db.get(Job, job_id)
        project = db.get(Project, ctx.slug)
        config = parser_config(project)
        lines = speaker_lines(db, config)
        tags = unnamed_tags(lines)
        job.started_at = job.started_at or datetime.now(UTC)
        done: set[str] = set()
        error = None
        while left := len(ask_order(tags, done)):
            if _locked_job(db, job_id).status == "cancelled":
                _finish(db, job_id, config, "cancelled")
                return
            asked = min(left, MAX_SPEAKERS)
            record(db, job_id, NAMES_STAGE, "info", f"Naming {_speakers(asked)}")
            db.commit()  # visible while the runner works
            try:
                hook = _retry_hook(db, job_id, NAMES_STAGE, runner)
                with procs.owned_by((ctx.slug, job_id)):
                    naming = name_speakers(db, runner, project, config, lines, hook, skip=done)
            except RunnerError as e:
                error, naming = str(e)[:ERROR_CUT], None
            job = _locked_job(db, job_id)  # holds the write lock: a Stop cannot land before the commit below
            if job.status == "cancelled":
                db.rollback()  # the characters this batch added
                _finish(db, job_id, config, "cancelled")
                return
            _record_batch(db, job_id, job, naming, error, asked)
            if error is not None:
                if (unasked := left - asked) > 0:
                    if unasked > 1:
                        note = f"{unasked} more speakers have no character; add them on Reference."
                    else:
                        note = "1 more speaker has no character; add it on Reference."
                    record(db, job_id, NAMES_STAGE, "info", note)
                break
            db.commit()
            if naming is None:  # every tag left became a character's alias
                break
            done.update(naming.asked)
        _finish(db, job_id, config, "done_with_errors" if error is not None else "done")


def _finish(db: Session, job_id: int, config, outcome: str) -> None:
    """Ends the job with its result: the speakers named so far and the tags still unnamed now."""
    job = _locked_job(db, job_id)
    names = (job.summary or {}).get("names") or {}
    unnamed = len(unnamed_tags(speaker_lines(db, config)))
    job.summary = {**(job.summary or {}), "names": {"named": names.get("named", 0), "unnamed": unnamed}}
    _finish_job(db, job, outcome)


def _record_batch(db: Session, job_id: int, job: Job, naming: Naming | None, error: str | None, asked: int) -> None:
    named = len(naming.named) if naming is not None else 0
    so_far = (job.summary or {}).get("names") or {}
    job.summary = {**(job.summary or {}), "names": {"named": so_far.get("named", 0) + named}}
    if error is not None:
        job.log = [*job.log, {"line_ids": [], "error": error}]
        record(db, job_id, NAMES_STAGE, "info", f"Could not name {_speakers(asked)} ({error})")
    elif naming is not None and naming.named:
        pairs = ", ".join(f"{tag} → {name}" for tag, name in naming.named.items())
        data = {"names": naming.named, "tokens_in": naming.tokens_in, "tokens_out": naming.tokens_out}
        record(db, job_id, NAMES_STAGE, "info", f"Named {_speakers(len(naming.named))}: {pairs}", data=data)
    elif naming is None or not naming.conflicts:
        record(db, job_id, NAMES_STAGE, "info", f"Could not name {_speakers(asked)} (no usable reply)")
    if naming is not None:
        record_naming_conflicts(db, job_id, NAMES_STAGE, naming)
        record_naming_reply(db, job_id, NAMES_STAGE, naming)


def run_name_speakers(ctx: ProjectContext, job_id: int, runner: Runner) -> None:
    """Claims the queued job (a Stop before the thread ends it cancelled) and names the speakers. A runner error is
    logged and ends the job done_with_errors; a Stop that lands before the commit rolls the new characters back."""
    with _fails_job_on_error(ctx, job_id):
        if _claim(ctx, job_id):
            _name(ctx, job_id, runner)
