"""The two-phase Reference run: an empty guide is written from the base guide and accepted first (spec 2.2, 2.3)."""

from app import proposals as proposal_rules
from app.db.models import Job, JobEvent, Project, Proposal
from app.translation.prepare import run_prepare
from app.translation.prepare_style import BASE_STYLE_GUIDE
from app.translation.runners import Reply, RunnerError
from tests.fakes import PrepareRunner
from tests.fixtures import SAMPLE_CONFIG
from tests.prepare_helpers import (
    add_lines,
    by_kind,
    proposals,
    request_kinds,
    rows_for,
    run_prepare_job,
    seed_speakers,
    set_style_guide,
    stop_running,
)

FILLED = BASE_STYLE_GUIDE.replace(BASE_STYLE_GUIDE.split("> ", 1)[0] + ">", "Context: A school comedy.")


def guide_of(ctx) -> str:
    with ctx.Session() as db:
        return db.get(Project, ctx.slug).style_guide or ""


def events(ctx, job_id, kind):
    with ctx.Session() as db:
        return [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind=kind).order_by(JobEvent.id)]


def filled(req):
    return {1: Reply(FILLED, "filled the context", {})}


def test_an_empty_guide_is_written_from_the_base_and_accepted_before_any_other_batch(project_ctx):
    runner = PrepareRunner(by_kind(style=filled))
    job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True, setup=seed_speakers)
    assert request_kinds(runner) == ["style_guide", "glossary", "character"]
    assert (job.status, job.chunks_total, job.chunks_done) == ("done", 3, 3)
    assert guide_of(project_ctx) == FILLED.strip()
    row = proposals(project_ctx, "style_guide")["style_guide"]
    assert (row.status, row.payload["based_on"], row.payload["text"]) == ("accepted", "", FILLED.strip())
    assert "Base style guide:" in runner.requests[0].user
    assert any("base guide" in m and "Reference" in m for m in events(project_ctx, job.id, "info"))


def test_the_glossary_and_character_prompts_carry_the_accepted_guide(project_ctx):
    runner = PrepareRunner(by_kind(style=filled))
    run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True, setup=seed_speakers)
    later = [r for r in runner.requests if not r.system.startswith("You review the style guide")]
    assert later and all(f"Style guide:\n{FILLED.strip()}" in r.user for r in later)


def test_a_style_batch_that_answers_nothing_usable_writes_nothing_and_later_prompts_carry_the_base(project_ctx):
    for answer in (Reply("-", "n", {}), Reply(BASE_STYLE_GUIDE, "unfilled", {}), Reply("n/a", "n", {})):
        runner = PrepareRunner(by_kind(style=lambda req, a=answer: {1: a}))
        job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True)
        assert guide_of(project_ctx) == "" and proposals(project_ctx, "style_guide") == {}
        glossary = [r for r in runner.requests if r.system.startswith("You help set up a glossary")]
        assert glossary and f"Style guide:\n{BASE_STYLE_GUIDE}" in glossary[0].user
        assert any("not written" in m for m in events(project_ctx, job.id, "warning"))
        with project_ctx.Session() as db:  # reset for the next reply
            db.query(Proposal).delete()
            db.query(JobEvent).delete()
            db.commit()


def test_a_failed_style_batch_writes_nothing_logs_it_and_the_rest_still_runs_with_the_base(project_ctx):
    def style(req):
        return RunnerError("boom", reason="failed")

    runner = PrepareRunner(by_kind(style=style))
    job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True)
    assert request_kinds(runner) == ["style_guide", "style_guide", "glossary"]  # one retry
    assert guide_of(project_ctx) == "" and job.status == "done_with_errors" and "boom" in job.log[0]["error"]
    assert f"Style guide:\n{BASE_STYLE_GUIDE}" in runner.requests[-1].user
    assert events(project_ctx, job.id, "warning")


def test_the_base_text_is_never_stored_as_the_guide(project_ctx):
    runner = PrepareRunner(by_kind(style=lambda req: {1: Reply("-", "n", {})}))
    run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True)
    assert guide_of(project_ctx) == ""


def test_a_guide_that_exists_is_not_asked_about_at_all(project_ctx):
    set_style_guide(project_ctx, "Keep honorifics.")
    runner = PrepareRunner(by_kind())
    job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True)
    assert request_kinds(runner) == ["glossary"] and job.chunks_total == 1
    assert "Style guide:\nKeep honorifics." in runner.requests[0].user
    assert guide_of(project_ctx) == "Keep honorifics."
    assert not any("not asked" in m for m in events(project_ctx, job.id, "info"))


def test_a_pending_older_proposal_is_left_alone_and_later_prompts_carry_the_base(project_ctx):
    runner = PrepareRunner(by_kind())
    run_prepare_job(project_ctx, rows_for(1), runner)  # the helper seeds a pending proposal
    assert request_kinds(runner) == ["glossary"]
    assert f"Style guide:\n{BASE_STYLE_GUIDE}" in runner.requests[0].user


def test_stop_during_the_style_batch_cancels_the_job_and_starts_no_other_batch(project_ctx):
    def style(req):
        stop_running(project_ctx)
        return filled(req)

    runner = PrepareRunner(by_kind(style=style))
    job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True, setup=seed_speakers)
    assert job.status == "cancelled" and request_kinds(runner) == ["style_guide"]
    assert guide_of(project_ctx) == "" and proposals(project_ctx, "glossary") == {}


def test_rolling_back_the_accepted_guide_empties_it_again(project_ctx):
    run_prepare_job(project_ctx, rows_for(1), PrepareRunner(by_kind(style=filled)), ask_style=True)
    with project_ctx.Session() as db:
        proposal_rules.rollback(db, db.query(Proposal).filter_by(kind="style_guide").one())
        db.commit()
    assert guide_of(project_ctx) == ""


def test_the_fallback_runner_answers_a_failed_style_batch(project_ctx):
    fb = PrepareRunner(by_kind(style=filled))
    fb.name = "fb"
    primary = PrepareRunner(by_kind(style=lambda req: RunnerError("boom", reason="failed")))
    run_prepare_job(project_ctx, rows_for(1), primary, ask_style=True, fallback=fb)
    assert guide_of(project_ctx) == FILLED.strip()
    assert request_kinds(fb) == ["style_guide"]


def test_the_fallback_runner_still_serves_the_second_phase(project_ctx):
    fb = PrepareRunner(by_kind())
    fb.name = "fb"
    calls = []

    def glossary(req):
        calls.append(1)
        return RunnerError("boom", reason="failed")

    primary = PrepareRunner(by_kind(style=filled, glossary=glossary))
    run_prepare_job(project_ctx, rows_for(1), primary, ask_style=True, fallback=fb)
    assert guide_of(project_ctx) == FILLED.strip() and "glossary" in request_kinds(fb)


def test_the_owner_base_text_given_to_the_run_is_what_the_style_request_carries(project_ctx):
    with project_ctx.Session() as db:
        db.get(Project, project_ctx.slug).parser_config = SAMPLE_CONFIG.to_dict()
        add_lines(db, rows_for(1))
        job = Job(stage="prepare", options={"prepare": True}, status="queued")
        db.add(job)
        db.commit()
        job_id = job.id
    runner = PrepareRunner(by_kind(style=lambda req: {1: Reply("-", "n", {})}))
    run_prepare(project_ctx, job_id, runner, None, "Context: <x>\nOwner base.")
    assert "Base style guide:\nContext: <x>\nOwner base." in runner.requests[0].user
