import time

from app.characters import resolve_speakers
from app.db.models import JobEvent, Proposal
from app.style_guide_text import with_context
from app.translation.prepare_style import STYLE_GUIDE_CUT
from app.translation.runners import Reply, RunnerError
from tests.fakes import PrepareRunner
from tests.prepare_helpers import (
    add_character,
    add_speaker_lines,
    by_kind,
    proposals,
    propose_all,
    propose_characters,
    propose_style,
    request_kinds,
    rows_for,
    run_prepare_job,
    seed_speakers,
    set_status,
    set_style_guide,
    stop_running,
    term,
)

GUIDE_A = with_context("Guide A", "A premise.")  # the fake's Context line, put back into an empty guide's reply


def test_a_run_without_a_judge_ends_on_the_batches_step(project_ctx):
    runner = PrepareRunner(by_kind())
    job = run_prepare_job(project_ctx, rows_for(1), runner)
    assert job.summary["step"] == {"kind": "batches", "runner": runner.name, "count": None}


def test_a_run_asks_the_style_guide_first_then_glossary_then_characters(project_ctx):
    runner = PrepareRunner(by_kind())
    job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True, setup=seed_speakers)
    assert request_kinds(runner) == ["style_guide", "glossary", "character"]
    assert (job.status, job.chunks_total, job.chunks_done, job.summary["proposed"]) == ("done", 4, 4, 5)  # and the Context line
    chars = proposals(project_ctx, "character")
    assert chars["愛乃亜"].payload == {
        "name": "",
        "is_new": False,
        "style": "Style 1.",
        "line_count": 20,
        "held": {"name_en": "Menoa", "gender": "", "notes": ""},
        "sample_line_ids": chars["愛乃亜"].payload["sample_line_ids"],
    }
    assert len(chars["愛乃亜"].payload["sample_line_ids"]) == 10 and chars["愛乃亜"].note == "why 1"
    assert (
        chars["少女"].payload["name"],
        chars["少女"].payload["is_new"],
        chars["少女"].payload["held"]["name_en"],
    ) == ("Name2", True, "")
    guide = proposals(project_ctx, "style_guide")["style_guide"]
    assert (guide.status, guide.payload, guide.note) == (
        "accepted",  # an empty guide is accepted at once (base guide spec 2.2)
        {"text": with_context("Revised guide.", "A premise."), "based_on": "", "sample_line_ids": [1, 6, 2, 7, 3, 8, 4, 9, 5, 10]},
        "added a tense rule",
    )


def test_character_batches_hold_five(project_ctx):
    def seven(db):
        for i in range(7):
            add_character(db, f"人{i}")
            add_speaker_lines(db, f"人{i}", 20)
        resolve_speakers(db)

    runner = PrepareRunner(by_kind())
    job = run_prepare_job(project_ctx, [], runner, setup=seven)
    assert [len(r.line_ids) for r in runner.requests] == [5, 2] and job.chunks_total == 3  # and the Context line


def test_a_declined_speaker_is_remembered_until_declined_terms_are_asked_again(project_ctx):
    answer = by_kind(
        character=lambda req: {1: Reply("-", "no distinct voice"), 2: Reply("Calm.", "ok", {"name": "Girl"})}
    )
    run_prepare_job(project_ctx, [], PrepareRunner(answer), setup=seed_speakers)
    stored = proposals(project_ctx, "character")
    assert (stored["愛乃亜"].status, stored["愛乃亜"].payload, stored["少女"].status) == (
        "declined",
        {},
        "pending",
    )
    second = PrepareRunner(by_kind())
    run_prepare_job(project_ctx, [], second)
    assert request_kinds(second) == []
    third = PrepareRunner(by_kind())
    run_prepare_job(project_ctx, [], third, {"prepare": True, "include_declined": True})
    assert (
        request_kinds(third) == ["character"]
        and "愛乃亜" in third.requests[0].user
        and "少女" not in third.requests[0].user
    )


def test_a_dash_for_a_label_with_no_name_is_declined_and_not_asked_again(project_ctx):
    answer = by_kind(character=lambda req: {1: Reply("Calm.", "ok", {}), 2: Reply("-", "no voice", {})})
    job = run_prepare_job(project_ctx, [], PrepareRunner(answer), setup=seed_speakers)
    stored = proposals(project_ctx, "character")
    assert (job.status, stored["少女"].status, stored["少女"].payload, stored["少女"].note) == ("done", "declined", {}, "no voice")
    second = PrepareRunner(by_kind())
    run_prepare_job(project_ctx, [], second)
    assert request_kinds(second) == []


def test_a_label_reply_without_a_name_is_dropped_and_counts_as_a_failed_reply(project_ctx):
    answer = by_kind(character=lambda req: {2: Reply("Calm.", "x", {})})
    job = run_prepare_job(project_ctx, [], PrepareRunner(answer), setup=seed_speakers)
    assert proposals(project_ctx, "character") == {} and job.status == "done_with_errors"


def test_no_style_guide_is_asked_without_lines_or_while_one_is_pending(project_ctx):
    runner = PrepareRunner(by_kind())
    run_prepare_job(project_ctx, [], runner, ask_style=True)
    assert runner.requests == []  # no lines at all
    pending = PrepareRunner(by_kind())
    run_prepare_job(project_ctx, rows_for(1), pending)  # the helper seeded a pending style guide proposal
    assert request_kinds(pending) == ["glossary"]


def test_nothing_to_add_stores_no_row_and_is_asked_again(project_ctx):
    for reply in (Reply("-", "all covered"), Reply("", "empty")):
        runner = PrepareRunner(by_kind(style=lambda req, r=reply: {1: r}))
        run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True)
        assert request_kinds(runner)[0] == "style_guide" and proposals(project_ctx, "style_guide") == {}


def test_a_failed_style_guide_batch_is_retried_once_logged_and_the_rest_kept(project_ctx):
    calls = []

    def style(req):
        calls.append(1)
        return RunnerError("boom", reason="failed")

    job = run_prepare_job(project_ctx, rows_for(1), PrepareRunner(by_kind(style=style)), ask_style=True)
    assert len(calls) == 2 and job.status == "done_with_errors" and "boom" in job.log[0]["error"]
    assert term(0) in proposals(project_ctx)


def test_a_blocked_style_guide_batch_is_retried_with_three_samples_of_each_kind(project_ctx):
    seen = []

    def style(req):
        seen.append(req.user.split("Dialogue samples:", 1)[1].count("\n- "))
        return RunnerError("blocked", reason="blocked") if len(seen) == 1 else propose_style(req)

    setup = lambda db: (add_speaker_lines(db, "少女", 12), add_speaker_lines(db, None, 12), resolve_speakers(db))
    run_prepare_job(project_ctx, [], PrepareRunner(by_kind(style=style)), ask_style=True, setup=setup)
    assert seen == [20, 6]


def test_stop_during_a_character_batch_cancels_the_job_and_keeps_earlier_batches(project_ctx):
    def characters(req):
        stop_running(project_ctx)
        return propose_characters(req)

    runner = PrepareRunner(by_kind(character=characters))
    job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True, setup=seed_speakers)
    assert (
        job.status == "cancelled"
        and term(0) in proposals(project_ctx)
        and proposals(project_ctx, "character") == {}
    )


def info_messages(ctx, job_id):
    with ctx.Session() as db:
        return [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info").order_by(JobEvent.id)]


def test_a_guide_of_any_length_gets_no_style_review_and_nothing_says_so(project_ctx):
    set_style_guide(project_ctx, "あ" * (STYLE_GUIDE_CUT + 1))
    runner = PrepareRunner(by_kind())
    job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True)
    assert (request_kinds(runner), job.status, job.chunks_total) == (["glossary"], "done", 2)  # and the Context line
    assert not any("not asked" in m for m in info_messages(project_ctx, job.id))


def test_an_older_rejected_proposal_is_replaced_by_the_new_accepted_guide(project_ctx):
    def guide(text):
        return PrepareRunner(by_kind(style=lambda req: {1: Reply(text, "n", {})}))

    run_prepare_job(project_ctx, rows_for(1), guide("Guide A"), ask_style=True)
    set_status(project_ctx, "style_guide", "rejected")
    set_style_guide(project_ctx, "")  # the owner emptied the guide again
    run_prepare_job(project_ctx, rows_for(1), guide("Guide A"), ask_style=True)
    row = proposals(project_ctx, "style_guide")["style_guide"]
    assert (row.status, row.payload["text"]) == ("accepted", GUIDE_A)  # one row; the old rejected text is no veto


def test_a_rejected_addition_survives_a_new_one(project_ctx):
    set_style_guide(project_ctx, "Narration\n- A.")
    with project_ctx.Session() as db:
        db.add(Proposal(kind="style_guide", key="style_guide", status="rejected", payload={"rules": ["- Old rule."]}))
        db.commit()
    runner = PrepareRunner(by_kind(style=lambda req: {1: Reply("- Another rule.", "why", {})}))
    job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True)
    rows = proposals(project_ctx, "style_guide")
    assert rows["style_guide"].status == "rejected"
    assert rows[f"style_guide:{job.id}"].status == "pending"
    assert len(rows) == 2


def test_a_style_guide_the_owner_restored_during_the_run_is_kept_and_not_counted(project_ctx):
    run_prepare_job(
        project_ctx, rows_for(1), PrepareRunner(by_kind(style=lambda req: {1: Reply("Guide A", "n", {})})), ask_style=True
    )
    set_status(project_ctx, "style_guide", "rejected")
    set_style_guide(project_ctx, "")

    def restored_meanwhile(req):
        set_status(project_ctx, "style_guide", "pending")
        return {1: Reply("Guide B", "newer", {})}

    job = run_prepare_job(project_ctx, rows_for(1), PrepareRunner(by_kind(style=restored_meanwhile)), ask_style=True)
    row = proposals(project_ctx, "style_guide")["style_guide"]
    assert (job.status, job.chunks_done, job.summary["proposed"]) == ("done", 2, 1)  # the Context line only
    assert (row.status, row.payload["text"]) == ("pending", GUIDE_A)


def test_mixed_batches_run_at_once_and_a_second_run_only_reviews_the_guide(project_ctx):
    def slowly(answer):
        def wrapped(req):
            time.sleep(0.01)  # lets the workers overlap
            return answer(req)

        return wrapped

    def eight_speakers(db):
        for i in range(8):
            add_character(db, f"人{i}")
            add_speaker_lines(db, f"人{i}", 20)
        resolve_speakers(db)

    answer = by_kind(glossary=slowly(propose_all), character=slowly(propose_characters), style=slowly(propose_style))
    runner = PrepareRunner(answer, max_concurrency=4)
    job = run_prepare_job(project_ctx, rows_for(25), runner, ask_style=True, setup=eight_speakers)
    assert sorted(request_kinds(runner)) == ["character"] * 2 + ["glossary"] * 3 + ["style_guide"]
    assert (job.status, job.chunks_done, job.chunks_total) == ("done", 7, 7)  # and the Context line
    assert (len(proposals(project_ctx)), len(proposals(project_ctx, "character"))) == (25, 8)
    assert list(proposals(project_ctx, "style_guide")) == ["style_guide"] and job.summary["proposed"] == 35

    second = PrepareRunner(by_kind(style=lambda req: {1: Reply("-", "Already covered.", {})}), max_concurrency=4)
    again = run_prepare_job(project_ctx, rows_for(25), second, ask_style=True)
    assert (request_kinds(second), again.status, again.chunks_total) == (["style_guide"], "done", 1)


def test_a_style_reply_for_a_saved_guide_is_stored_as_rule_lines(project_ctx):
    set_style_guide(project_ctx, "Narration\n- A.")
    runner = PrepareRunner(by_kind(style=lambda req: {1: Reply("- A new rule.", "why", {})}))
    run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True)
    prop = proposals(project_ctx, "style_guide")["style_guide"]
    assert prop.status == "pending"
    assert prop.payload["rules"] == ["- A new rule."]
    assert "text" not in prop.payload
