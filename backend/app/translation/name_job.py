"""The name-speakers job: one runner call that gives the speaker tags no character holds an English name, run on its
own instead of at the start of a draft run (spec 2.9). The events are the ones `pipeline._name_speakers` writes."""

from datetime import UTC, datetime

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
from app.translation.speakers import ERROR_CUT, MAX_SPEAKERS, name_speakers, speaker_lines, unnamed_tags

NAMES_STAGE = "names"


def _name(ctx: ProjectContext, job_id: int, runner: Runner) -> None:
    with ctx.Session() as db:
        attach_and_record_name_parts(db, job_id, NAMES_STAGE)
        db.commit()
        job = db.get(Job, job_id)
        project = db.get(Project, ctx.slug)
        config = parser_config(project)
        lines = speaker_lines(db, config)
        tags = unnamed_tags(lines)
        job.started_at = job.started_at or datetime.now(UTC)
        if not tags:  # the tags were named since the job was queued
            _finish_job(db, _locked_job(db, job_id), "done")
            return
        asked = min(len(tags), MAX_SPEAKERS)
        record(db, job_id, NAMES_STAGE, "info", f"Naming {_speakers(asked)}")
        db.commit()  # visible while the runner works
        try:
            hook = _retry_hook(db, job_id, NAMES_STAGE, runner)
            with procs.owned_by((ctx.slug, job_id)):
                naming = name_speakers(db, runner, project, config, lines, hook)
        except RunnerError as e:
            error, naming = str(e)[:ERROR_CUT], None
        else:
            error = None
        job = _locked_job(db, job_id)  # holds the write lock: a Stop cannot land before the commit below
        if job.status == "cancelled":
            db.rollback()  # the characters name_speakers added
            _finish_job(db, _locked_job(db, job_id), "cancelled")
            return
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
        if (left := len(tags) - asked) > 0:
            if left > 1:
                note = f"{left} more speakers have no character; add them on Reference."
            else:
                note = "1 more speaker has no character; add it on Reference."
            record(db, job_id, NAMES_STAGE, "info", note)
        _finish_job(db, job, "done_with_errors" if error is not None else "done")


def run_name_speakers(ctx: ProjectContext, job_id: int, runner: Runner) -> None:
    """Claims the queued job (a Stop before the thread ends it cancelled) and names the speakers. A runner error is
    logged and ends the job done_with_errors; a Stop that lands before the commit rolls the new characters back."""
    with _fails_job_on_error(ctx, job_id):
        if _claim(ctx, job_id):
            _name(ctx, job_id, runner)
