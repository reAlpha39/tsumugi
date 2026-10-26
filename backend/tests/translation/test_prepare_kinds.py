from app.characters import resolve_speakers
from app.translation.runners import Reply, RunnerError
from tests.fakes import PrepareRunner
from tests.prepare_helpers import (
    add_character,
    add_speaker_lines,
    by_kind,
    proposals,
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


def test_a_run_asks_glossary_then_characters_then_style_guide(project_ctx):
    runner = PrepareRunner(by_kind())
    job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True, setup=seed_speakers)
    assert request_kinds(runner) == ["glossary", "character", "style_guide"]
    assert (job.status, job.chunks_total, job.chunks_done, job.summary["proposed"]) == ("done", 3, 3, 4)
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
        "pending",
        {"text": "Revised guide.", "based_on": "", "sample_line_ids": []},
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
    assert [len(r.line_ids) for r in runner.requests] == [5, 2] and job.chunks_total == 2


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


def test_a_label_reply_without_a_name_is_dropped_and_the_run_goes_on(project_ctx):
    answer = by_kind(character=lambda req: {2: Reply("Calm.", "x", {})})
    job = run_prepare_job(project_ctx, [], PrepareRunner(answer), setup=seed_speakers)
    assert proposals(project_ctx, "character") == {} and job.status == "done"


def test_no_style_guide_is_asked_without_lines_or_while_one_is_pending(project_ctx):
    runner = PrepareRunner(by_kind())
    run_prepare_job(project_ctx, [], runner, ask_style=True)
    assert runner.requests == []  # no lines at all
    pending = PrepareRunner(by_kind())
    run_prepare_job(project_ctx, rows_for(1), pending)  # the helper seeded a pending style guide proposal
    assert request_kinds(pending) == ["glossary"]


def test_nothing_to_add_stores_no_row_and_is_asked_again(project_ctx):
    set_style_guide(project_ctx, "Keep honorifics.")
    for reply in (Reply("-", "all covered"), Reply("Keep honorifics.\n", "same")):
        runner = PrepareRunner(by_kind(style=lambda req, r=reply: {1: r}))
        run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True)
        assert request_kinds(runner)[-1] == "style_guide" and proposals(project_ctx, "style_guide") == {}


def test_a_rejected_text_is_dropped_and_a_new_text_replaces_an_old_accepted_or_rejected_row(project_ctx):
    def guide(text):
        return PrepareRunner(by_kind(style=lambda req: {1: Reply(text, "n", {})}))

    run_prepare_job(project_ctx, rows_for(1), guide("Guide A"), ask_style=True)
    set_status(project_ctx, "style_guide", "rejected")
    run_prepare_job(project_ctx, rows_for(1), guide("Guide A"), ask_style=True)
    assert proposals(project_ctx, "style_guide")["style_guide"].status == "rejected"  # identical text dropped
    run_prepare_job(project_ctx, rows_for(1), guide("Guide B"), ask_style=True)
    row = proposals(project_ctx, "style_guide")["style_guide"]
    assert (row.status, row.payload["text"]) == ("pending", "Guide B")  # replaced, one row
    set_status(project_ctx, "style_guide", "accepted")
    set_style_guide(project_ctx, "Guide B")
    run_prepare_job(project_ctx, rows_for(1), guide("Guide C"), ask_style=True)
    row = proposals(project_ctx, "style_guide")["style_guide"]
    assert (row.status, row.payload["text"], row.payload["based_on"]) == ("pending", "Guide C", "Guide B")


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
        seen.append(req.user.count("\n- "))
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
