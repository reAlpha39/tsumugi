"""The two-phase Reference run: an empty guide is written from the base guide and accepted first (spec 2.2, 2.3)."""

import sys

from app import proposals as proposal_rules
from app.db.models import Job, JobEvent, Project, Proposal
from app.style_guide_text import with_context
from app.translation import prepare as prepare_module
from app.translation.prepare import run_prepare
from app.translation.prepare_style import BASE_STYLE_GUIDE, without_context_placeholder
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

FALLBACK = without_context_placeholder(BASE_STYLE_GUIDE)  # what the glossary and characters carry when nothing was written
FILLED = BASE_STYLE_GUIDE.replace(BASE_STYLE_GUIDE.split("> ", 1)[0] + ">", "Context: A school comedy.")
WRITTEN = with_context(FILLED.strip(), "A premise.")  # the run's Context line (the fake's) put back over the reply's
NO_CONTEXT = lambda req: {}  # noqa: E731 (a Context batch that answers nothing: the base goes to the style step as given)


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
    assert (job.status, job.chunks_total, job.chunks_done) == ("done", 4, 4)  # and the Context line
    assert guide_of(project_ctx) == WRITTEN
    row = proposals(project_ctx, "style_guide")["style_guide"]
    assert (row.status, row.payload["based_on"], row.payload["text"]) == ("accepted", "", WRITTEN)
    assert "Base style guide:" in runner.requests[0].user
    assert "Style guide written from the base guide." in events(project_ctx, job.id, "info")


def test_the_glossary_and_character_prompts_carry_the_accepted_guide(project_ctx):
    runner = PrepareRunner(by_kind(style=filled))
    run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True, setup=seed_speakers)
    later = [r for r in runner.requests if not r.system.startswith("You review the style guide")]
    assert later and all(f"Style guide:\n{WRITTEN}" in r.user for r in later)


def test_a_style_batch_that_answers_nothing_usable_writes_nothing_and_later_prompts_carry_the_base(project_ctx):
    for answer in (Reply("-", "n", {}), Reply(BASE_STYLE_GUIDE, "unfilled", {}), Reply("n/a", "n", {})):
        runner = PrepareRunner(by_kind(style=lambda req, a=answer: {1: a}))
        job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True)
        assert guide_of(project_ctx) == "" and proposals(project_ctx, "style_guide") == {}
        glossary = [r for r in runner.requests if r.system.startswith("You help set up a glossary")]
        assert glossary and f"Style guide:\n{FALLBACK}" in glossary[0].user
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
    assert f"Style guide:\n{FALLBACK}" in runner.requests[-1].user
    assert events(project_ctx, job.id, "warning")


def test_the_base_text_is_never_stored_as_the_guide(project_ctx):
    runner = PrepareRunner(by_kind(style=lambda req: {1: Reply("-", "n", {})}))
    run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True)
    assert guide_of(project_ctx) == ""


def test_a_guide_that_exists_is_reviewed_but_never_auto_replaced(project_ctx):
    set_style_guide(project_ctx, "Keep honorifics.")
    runner = PrepareRunner(by_kind(style=lambda req: {1: Reply("- Preserve source wordplay.", "Added wordplay.", {})}))
    job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True)
    assert request_kinds(runner) == ["style_guide", "glossary"] and job.chunks_total == 3  # and the Context line
    assert "Style guide:\nKeep honorifics." in runner.requests[1].user
    assert guide_of(project_ctx) == "Keep honorifics."
    prop = proposals(project_ctx, "style_guide")["style_guide"]
    assert prop.status == "pending"
    assert prop.payload["rules"] == ["- Preserve source wordplay."]
    assert "text" not in prop.payload
    assert not any("not asked" in m for m in events(project_ctx, job.id, "info"))


def test_a_pending_older_proposal_is_left_alone_and_later_prompts_carry_the_base(project_ctx):
    runner = PrepareRunner(by_kind())
    run_prepare_job(project_ctx, rows_for(1), runner)  # the helper seeds a pending proposal
    assert request_kinds(runner) == ["glossary"]
    assert f"Style guide:\n{FALLBACK}" in runner.requests[0].user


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
    assert guide_of(project_ctx) == WRITTEN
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
    assert guide_of(project_ctx) == WRITTEN and "glossary" in request_kinds(fb)


def test_the_owner_base_text_given_to_the_run_is_what_the_style_request_carries(project_ctx):
    with project_ctx.Session() as db:
        db.get(Project, project_ctx.slug).parser_config = SAMPLE_CONFIG.to_dict()
        add_lines(db, rows_for(1))
        job = Job(stage="prepare", options={"prepare": True}, status="queued")
        db.add(job)
        db.commit()
        job_id = job.id
    runner = PrepareRunner(by_kind(style=lambda req: {1: Reply("-", "n", {})}), context=NO_CONTEXT)
    run_prepare(project_ctx, job_id, runner, None, "Context: <x>\nOwner base.")
    assert "Base style guide:\nContext: <x>\nOwner base." in runner.requests[0].user


def test_a_pending_older_proposal_skips_the_style_batch_and_says_so(project_ctx):
    job = run_prepare_job(project_ctx, rows_for(1), PrepareRunner(by_kind()))  # the helper seeds a pending proposal
    infos = events(project_ctx, job.id, "info")
    assert any("not written" in m and "waiting on Reference" in m for m in infos)


def test_a_guide_that_exists_logs_no_skip_note(project_ctx):
    set_style_guide(project_ctx, "Keep honorifics.")
    job = run_prepare_job(project_ctx, rows_for(1), PrepareRunner(by_kind()), ask_style=True)
    assert not any("waiting on Reference" in m for m in events(project_ctx, job.id, "info"))


def test_the_base_fallback_sent_to_phase_two_drops_the_context_placeholder(project_ctx):
    runner = PrepareRunner(by_kind(style=lambda req: {1: Reply("-", "n", {})}), context=NO_CONTEXT)
    run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True, setup=seed_speakers)
    later = [r for r in runner.requests if not r.system.startswith("You review the style guide")]
    assert later
    for req in later:
        assert "<One or two sentences" not in req.user
        assert "Translation approach" in req.user  # the base rules are still there
    assert "<One or two sentences" in runner.requests[0].user  # the style request keeps the full base


def test_a_stop_between_the_style_batch_and_its_acceptance_writes_no_guide(project_ctx, monkeypatch):
    real = prepare_module._is_stopped
    checks = []

    def stopped_after_the_run_checked(env):
        result = real(env)
        if not result and sys._getframe(1).f_code.co_name == "run_prepare":
            checks.append(1)
            if len(checks) == 2:  # the first is after the Context batch, the second after the style batch
                stop_running(project_ctx)
        return result

    monkeypatch.setattr(prepare_module, "_is_stopped", stopped_after_the_run_checked)
    runner = PrepareRunner(by_kind(style=filled))
    job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True, setup=seed_speakers)
    assert job.status == "cancelled" and guide_of(project_ctx) == ""
    assert request_kinds(runner) == ["style_guide"]
    assert proposals(project_ctx, "style_guide")["style_guide"].status == "pending"


def test_the_failed_streak_carries_from_the_style_batch_into_the_glossary_batches(project_ctx):
    boom = lambda req: RunnerError("boom", reason="failed")  # noqa: E731
    runner = PrepareRunner(by_kind(style=boom, glossary=boom))
    job = run_prepare_job(project_ctx, rows_for(40), runner, ask_style=True)
    kinds = request_kinds(runner)
    assert job.status == "failed"
    assert kinds.count("style_guide") == 2 and kinds.count("glossary") == 6  # 1 style + 2 glossary batches halt at 3; a first try and two halves each (9 without the carry)
