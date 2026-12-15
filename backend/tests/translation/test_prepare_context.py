"""The Reference run's Context batch: the style guide's Context line from spread samples (spec 1, 5, 6)."""

import pytest

from app.db.models import JobEvent, Project, Proposal
from app.proposals import ProposalConflict, accept
from app.style_guide_text import CONTEXT_OPENING, context_span, with_context
from app.translation.prepare_style import BASE_STYLE_GUIDE
from app.translation.runners import Reply, RunnerError
from tests.fakes import PrepareRunner
from tests.prepare_helpers import by_kind, proposals, request_kinds, run_prepare_job, set_style_guide, stop_running

ROWS = [("story.ks", f"今日は{i}回目の話だ。", None) for i in range(30)]  # one file of 30 lines: sampled windows
GIVEN = f"{CONTEXT_OPENING} A premise."


def guide_of(ctx) -> str:
    with ctx.Session() as db:
        return db.get(Project, ctx.slug).style_guide or ""


def span_of(guide: str) -> str:
    start, end = context_span(guide)
    return guide[start:end]


def events(ctx, job_id, kind):
    with ctx.Session() as db:
        return [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind=kind).order_by(JobEvent.id)]


def context_rows(ctx) -> list[Proposal]:
    with ctx.Session() as db:
        rows = db.query(Proposal).filter_by(kind="context").order_by(Proposal.id).all()
        db.expunge_all()
        return rows


def premise(req):
    return {1: Reply("A premise.", "from the samples", {})}


def full_guide(req):
    """A style reply that keeps the Context line it was given."""
    return {1: Reply(with_context(BASE_STYLE_GUIDE, "A premise."), "kept the base", {})}


def changed_guide(req):
    return {1: Reply(BASE_STYLE_GUIDE.replace(BASE_STYLE_GUIDE.split("> ", 1)[0] + ">", "Context: Something else."), "n", {})}


def test_empty_guide_writes_context_into_guide(project_ctx):
    runner = PrepareRunner(by_kind(style=full_guide))
    job = run_prepare_job(project_ctx, ROWS, runner, ask_style=True)
    assert len(runner.context_requests) == 1 and request_kinds(runner)[0] == "style_guide"
    assert span_of(guide_of(project_ctx)) == GIVEN
    [row] = context_rows(project_ctx)
    assert (row.status, row.key, row.payload["text"]) == ("accepted", "context", "A premise.")
    assert row.decided_at is not None
    assert job.chunks_total == job.chunks_done == 3  # context, style, glossary


def test_empty_guide_restores_context_when_model_changes_it(project_ctx):
    runner = PrepareRunner(by_kind(style=changed_guide))
    run_prepare_job(project_ctx, ROWS, runner, ask_style=True)
    guide = guide_of(project_ctx)
    assert span_of(guide) == GIVEN and "Something else." not in guide
    assert proposals(project_ctx, "style_guide")["style_guide"].payload["text"] == guide


def test_empty_guide_context_failure_falls_back_with_warning(project_ctx):
    runner = PrepareRunner(by_kind(style=changed_guide), context=lambda req: RunnerError("boom", reason="failed"))
    job = run_prepare_job(project_ctx, ROWS, runner, ask_style=True)
    assert span_of(guide_of(project_ctx)) == "Something else."
    assert any(m.startswith("Context line not written (boom") and m.endswith("the style step wrote it from its samples.")
               for m in events(project_ctx, job.id, "warning"))
    assert context_rows(project_ctx) == []
    style = [r for r in runner.requests if r.system.startswith("You review the style guide")]
    assert "replace its Context placeholder" in style[0].system and "<One or two sentences" in style[0].user


def test_saved_guide_gets_pending_proposal_with_replaces(project_ctx):
    set_style_guide(project_ctx, "Context: Old. Translate every line X")
    runner = PrepareRunner(by_kind())
    run_prepare_job(project_ctx, ROWS, runner)
    [row] = context_rows(project_ctx)
    assert (row.status, row.key, row.note) == ("pending", "context", "from the samples")
    assert row.payload["text"] == "A premise." and row.payload["replaces"] == "Old."
    assert row.payload["sample_line_ids"]
    assert guide_of(project_ctx) == "Context: Old. Translate every line X"


@pytest.mark.parametrize("status", ["pending", "accepted", "rejected"])
def test_saved_guide_asks_once(project_ctx, status):
    set_style_guide(project_ctx, "Context: Old. Translate every line X")
    with project_ctx.Session() as db:
        db.add(Proposal(kind="context", key="context", status=status, payload={"text": "Earlier."}))
        db.commit()
    runner = PrepareRunner(by_kind())
    run_prepare_job(project_ctx, ROWS, runner)
    assert runner.context_requests == []


@pytest.mark.parametrize("options", [None, {"prepare": True, "include_declined": True}])
def test_saved_guide_with_only_a_declined_context_asks_again(project_ctx, options):
    """Only the run declines a Context row (the owner never saw it), so it does not count as asked."""
    set_style_guide(project_ctx, "Context: Old. Translate every line X")
    with project_ctx.Session() as db:
        db.add(Proposal(kind="context", key="context", status="declined", payload={"text": "Earlier."}))
        db.commit()
    runner = PrepareRunner(by_kind())
    job = run_prepare_job(project_ctx, ROWS, runner, options)
    assert len(runner.context_requests) == 1
    declined, fresh = context_rows(project_ctx)
    assert (declined.status, fresh.status, fresh.key) == ("declined", "pending", f"context:{job.id}")


def test_context_uses_context_slot_runner_else_reference(project_ctx):
    set_style_guide(project_ctx, "Context: Old. Translate every line X")
    reference, slot = PrepareRunner(by_kind()), PrepareRunner(by_kind())
    slot.name = "ctx"
    run_prepare_job(project_ctx, ROWS, reference, context=slot)
    assert slot.context_requests and not reference.context_requests
    assert slot.requests == []  # only the Context batch goes to the slot


def test_context_without_slot_goes_to_the_reference_runner(project_ctx):
    set_style_guide(project_ctx, "Context: Old. Translate every line X")
    reference = PrepareRunner(by_kind())
    run_prepare_job(project_ctx, ROWS, reference)
    assert len(reference.context_requests) == 1


def test_a_failing_context_slot_falls_back_when_the_fallback_is_the_reference_runner(project_ctx):
    reference = PrepareRunner(by_kind(style=full_guide))
    slot = PrepareRunner(by_kind(), context=lambda req: RunnerError("boom", reason="failed"))
    slot.name = "ctx"
    job = run_prepare_job(project_ctx, ROWS, reference, ask_style=True, fallback=reference, context=slot)
    assert job.status != "failed"
    assert len(slot.context_requests) == 2 and len(reference.context_requests) == 1
    assert span_of(guide_of(project_ctx)) == GIVEN


def test_blocked_context_retries_with_facts_only(project_ctx):
    set_style_guide(project_ctx, "Context: Old. Translate every line X")
    answers = iter([RunnerError("blocked", reason="blocked"), premise(None)])
    runner = PrepareRunner(by_kind(), context=lambda req: next(answers))
    run_prepare_job(project_ctx, ROWS, runner)
    first, second = runner.context_requests
    assert "今日は" in first.user and "Samples" in first.user
    assert "今日は" not in second.user and "Samples" not in second.user
    [row] = context_rows(project_ctx)
    assert row.payload["sample_line_ids"] == []


def test_stop_after_context_batch_writes_nothing(project_ctx):
    def context(req):
        stop_running(project_ctx)
        return premise(req)

    runner = PrepareRunner(by_kind(style=full_guide), context=context)
    job = run_prepare_job(project_ctx, ROWS, runner, ask_style=True)
    assert job.status == "cancelled" and runner.requests == [] and len(runner.context_requests) == 1
    assert guide_of(project_ctx) == "" and context_rows(project_ctx) == []


def test_style_prompt_keeps_given_context(project_ctx):
    runner = PrepareRunner(by_kind(style=full_guide))
    run_prepare_job(project_ctx, ROWS, runner, ask_style=True)
    [style] = [r for r in runner.requests if r.system.startswith("You review the style guide")]
    assert "keep its Context line exactly as given" in style.system
    assert "replace its Context placeholder" not in style.system
    assert "<One or two sentences" not in style.user and GIVEN in style.user


def test_guide_not_written_declines_the_context_and_the_next_run_asks_again(project_ctx):
    runner = PrepareRunner(by_kind(style=lambda req: {1: Reply("-", "n", {})}))
    run_prepare_job(project_ctx, ROWS, runner, ask_style=True)
    [row] = context_rows(project_ctx)
    assert (row.status, row.note) == ("declined", "Guide not written; asked again next run.")
    assert row.decided_at is not None and guide_of(project_ctx) == ""

    job = run_prepare_job(project_ctx, ROWS, PrepareRunner(by_kind(style=full_guide)), ask_style=True)
    first, second = context_rows(project_ctx)
    assert (second.key, second.status) == (f"context:{job.id}", "accepted")
    assert span_of(guide_of(project_ctx)) == GIVEN


def test_empty_guide_with_a_waiting_style_proposal_makes_no_context_call(project_ctx):
    runner = PrepareRunner(by_kind())
    job = run_prepare_job(project_ctx, ROWS, runner)  # the helper seeds a pending style proposal: no style batch
    assert runner.context_requests == [] and context_rows(project_ctx) == []
    assert guide_of(project_ctx) == "" and job.chunks_total == job.chunks_done == 1  # glossary only


def test_hand_accept_of_the_empty_guide_context_during_the_run_is_refused(project_ctx):
    """The row is pending while the style batch runs; Accept then would write a guide holding only the Context."""
    refused = []

    def style(req):
        with project_ctx.Session() as db:
            row = db.query(Proposal).filter_by(kind="context", status="pending").one()
            try:
                accept(db, row)
            except ProposalConflict as error:
                refused.append(str(error))
            db.commit()
        return full_guide(req)

    run_prepare_job(project_ctx, ROWS, PrepareRunner(by_kind(style=style)), ask_style=True)
    assert refused == ["the Reference run writes the guide"]
    assert span_of(guide_of(project_ctx)) == GIVEN and guide_of(project_ctx).endswith(BASE_STYLE_GUIDE.split("\n", 1)[1])
    [row] = context_rows(project_ctx)
    assert row.status == "accepted"


def test_a_failed_context_batch_does_not_count_toward_the_halt(project_ctx):
    """Context, style and glossary each fail: two failures after the Context batch, under the limit of three."""
    fail = lambda req: RunnerError("boom", reason="failed")  # noqa: E731
    runner = PrepareRunner(by_kind(style=fail, glossary=fail), context=fail)
    job = run_prepare_job(project_ctx, ROWS, runner, ask_style=True)
    assert runner.context_requests and set(request_kinds(runner)) == {"style_guide", "glossary"}
    assert job.status == "done_with_errors"
