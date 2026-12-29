import re
import threading
import time

import pytest
from sqlalchemy import delete, event, update

import app.core.proc as procs
from app.core.config import RunnerConfig, Settings
from app.db.models import Character, GlossaryEntry, Job, JobEvent, Project, Proposal
from app.queries import latest_prepare_job
from app.translation.events import stage_figures
from app.translation.prepare import SYSTEM, _glossary_proposal, prepare_runner_for, parse_glossary_reply
from app.translation.candidates import Candidate
from app.translation.runners import Reply, RunnerError
from tests.fakes import PrepareRunner
from tests.prepare_helpers import (
    add_entry,
    proposals,
    propose_all,
    rows_for,
    run_prepare_job,
    set_status,
    stop_running,
    term,
)

_current_ctx = None


@pytest.fixture(autouse=True)
def _set_ctx(project_ctx):
    global _current_ctx
    _current_ctx = project_ctx
    yield
    _current_ctx = None


def run(rows, runner, options=None):
    return run_prepare_job(_current_ctx, rows, runner, options)


@pytest.mark.parametrize("term_attr", ["name_jp", "alias"])
def test_a_term_that_is_a_character_name_is_fixed(project_ctx, term_attr):
    term_text = "愛乃亜" if term_attr == "name_jp" else "あゆちゃん"
    character = Character(name_jp="愛乃亜", aliases=["あゆちゃん"])
    cand = Candidate(term_text, ("kanji",), (1,))
    parsed = parse_glossary_reply(Reply("Flexible", "why", {"kind": "flexible"}))
    proposal = _glossary_proposal(1, cand, parsed, [], {}, [character])
    assert proposal.payload["kind"] == "fixed"


def test_proposals_declines_and_unusable_replies_are_stored_apart(project_ctx):
    def answer(req):  # number 1 proposed, 2 declined, 3 cleans to nothing, the rest not answered
        return {1: Reply("Hakarigoto", "why", {"category": "concept"}), 2: Reply("-", "ordinary"), 3: Reply("[]", "x")}

    job = run(rows_for(12), PrepareRunner(answer))
    assert job.status == "done" and job.summary["candidates"] == 12 and job.summary["asked"] == 12
    stored = proposals(project_ctx)
    assert stored[term(0)].status == "pending" and stored[term(1)].status == "declined" and term(2) not in stored
    p = stored[term(0)]
    assert p.payload["english"] == "Hakarigoto" and p.payload["evidence"]["term_lines"] == 5 and p.note == "why"
    assert len(p.payload["sample_line_ids"]) == 5 and stored[term(1)].payload == {}


def test_a_reply_where_no_candidate_parses_is_retried_as_halves(project_ctx):
    calls = []

    def answer(req):
        calls.append(len(req.line_ids))
        return {1: Reply("[]", "x")} if len(calls) == 1 else propose_all(req)  # cleans to nothing

    job = run(rows_for(10), PrepareRunner(answer))
    assert calls == [10, 5, 5] and job.status == "done" and len(proposals(project_ctx)) == 10


def test_replies_where_nothing_parses_count_toward_the_failed_limit(project_ctx):
    runner = PrepareRunner(lambda req: {1: Reply("[]", "x")})
    job = run(rows_for(40), runner)
    assert job.status == "failed" and len(runner.requests) == 9


def test_a_reply_with_one_declined_candidate_is_not_retried(project_ctx):
    runner = PrepareRunner(lambda req: {1: Reply("-", "ordinary")})
    job = run(rows_for(10), runner)
    assert len(runner.requests) == 1 and job.status == "done"


def test_a_prepare_reply_carries_the_cost_when_reported(project_ctx):
    job = run(rows_for(12), PrepareRunner(propose_all, cost=0.01))
    with project_ctx.Session() as db:
        (reply, *_) = db.query(JobEvent).filter_by(job_id=job.id, kind="reply").all()
        assert reply.data["cost"] == 0.01 and reply.data["tokens_in"] == 100
        assert stage_figures(db, job.id)["prepare"]["cost"] == pytest.approx(0.01 * 2)  # two batches of ten and two


def test_a_prepare_reply_has_no_cost_key_when_none_is_reported(project_ctx):
    job = run(rows_for(12), PrepareRunner(propose_all))
    with project_ctx.Session() as db:
        assert all("cost" not in e.data for e in db.query(JobEvent).filter_by(job_id=job.id, kind="reply"))


def test_batches_hold_ten_and_run_in_order(project_ctx):
    runner = PrepareRunner(propose_all)
    job = run(rows_for(25), runner)
    assert [len(r.line_ids) for r in runner.requests] == [10, 10, 5] and job.chunks_total == 3 and job.chunks_done == 3


def test_a_run_with_no_candidates_makes_no_call(project_ctx):
    runner = PrepareRunner(propose_all)
    job = run([("a.ks", "短い話", None)] * 4, runner)  # four lines: below the floor
    assert runner.requests == [] and job.status == "done" and job.summary["candidates"] == 0


def first_four(req):  # answers only the first four candidates: the others stay never asked-and-answered
    return {k: r for k, r in propose_all(req).items() if k <= 4}


def ids_by_key(ctx):
    return {k: p.id for k, p in proposals(ctx).items()}


def test_running_again_keeps_pending_rows_and_skips_every_decided_key(project_ctx):
    run(rows_for(6), PrepareRunner(first_four))
    set_status(project_ctx, term(0), "accepted")
    set_status(project_ctx, term(1), "rejected")
    before = ids_by_key(project_ctx)
    assert set(before) == {term(i) for i in range(4)}
    runner = PrepareRunner(propose_all)
    run(rows_for(6), runner)
    assert [term(4), term(5)] == [t for t in (term(i) for i in range(6)) if t in runner.requests[0].user]
    after = proposals(project_ctx)
    assert {k: p.status for k, p in after.items()} == {
        term(0): "accepted",
        term(1): "rejected",
        term(2): "pending",
        term(3): "pending",
        term(4): "pending",
        term(5): "pending",
    }
    assert {k: after[k].id for k in before} == before  # the pending rows were not recreated


def test_a_run_with_only_decided_or_pending_candidates_makes_no_call(project_ctx):
    run(rows_for(4), PrepareRunner(propose_all))
    set_status(project_ctx, term(0), "accepted")
    set_status(project_ctx, term(1), "rejected")
    runner = PrepareRunner(propose_all)
    job = run(rows_for(4), runner)
    assert runner.requests == [] and job.status == "done" and job.summary["candidates"] == 0


# "Ask declined terms again": include_declined in the job's options.

ASK_AGAIN = {"prepare": True, "include_declined": True}


def asked(runner):
    """The candidate terms the runner's requests listed, in order."""
    return [t for req in runner.requests for t in re.findall(r"^\d+\. (\S+) \(in \d+ lines?\)$", req.user, re.M)]


def decline_some(ctx):
    """Seven terms, term(6) in the glossary. First run: term 0, 3, 5 declined; 1, 2, 4 proposed, then 1 is
    accepted and 2 rejected. Returns the declined rows' ids."""
    add_entry(ctx, term(6))
    declined = {1, 4, 6}  # reply numbers
    run(rows_for(7), PrepareRunner(lambda req: {k: Reply("-" if k in declined else f"E{k}", "w") for k in req.line_ids}))
    set_status(ctx, term(1), "accepted")
    set_status(ctx, term(2), "rejected")
    stored = proposals(ctx)
    assert {k: p.status for k, p in stored.items()} == {
        term(0): "declined", term(1): "accepted", term(2): "rejected",
        term(3): "declined", term(4): "pending", term(5): "declined",
    }
    return {k: p.id for k, p in stored.items() if p.status == "declined"}


def test_asking_declined_terms_again_asks_only_those(project_ctx):
    decline_some(project_ctx)
    runner = PrepareRunner(propose_all)
    job = run(rows_for(7), runner, ASK_AGAIN)
    assert asked(runner) == [term(0), term(3), term(5)] and job.summary["candidates"] == 3


def test_asked_again_terms_replace_their_declined_rows_with_the_new_answers(project_ctx):
    decline_some(project_ctx)
    answers = {1: Reply("New0", "now needed"), 2: Reply("-", "still ordinary"), 3: Reply("New5", "now needed")}
    job = run(rows_for(7), PrepareRunner(lambda req: answers), ASK_AGAIN)
    after = proposals(project_ctx)
    assert job.status == "done" and {k: p.status for k, p in after.items()} == {
        term(0): "pending", term(1): "accepted", term(2): "rejected",
        term(3): "declined", term(4): "pending", term(5): "pending",
    }
    assert after[term(0)].payload["english"] == "New0" and after[term(0)].note == "now needed"
    assert after[term(3)].note == "still ordinary" and after[term(3)].payload == {}


def test_a_run_without_the_flag_still_skips_declined_terms(project_ctx):
    before = decline_some(project_ctx)
    for options in (None, {"prepare": True, "include_declined": False}):
        runner = PrepareRunner(propose_all)
        job = run(rows_for(7), runner, options)
        assert runner.requests == [] and job.summary["candidates"] == 0
        stored = proposals(project_ctx)
        assert {k: stored[k].id for k in before} == before
        assert {stored[k].status for k in before} == {"declined"}


def test_a_term_already_in_the_glossary_is_not_asked(project_ctx):
    add_entry(project_ctx, term(0))
    runner = PrepareRunner(propose_all)
    run(rows_for(2), runner)
    assert term(0) not in runner.requests[0].user and term(1) in runner.requests[0].user


def test_a_failed_batch_is_retried_once_as_two_halves(project_ctx):
    calls = []

    def answer(req):
        calls.append(len(req.line_ids))
        return RunnerError("empty", reason="failed") if len(calls) == 1 else propose_all(req)

    job = run(rows_for(10), PrepareRunner(answer))
    assert calls == [10, 5, 5] and job.status == "done" and len(proposals(project_ctx)) == 10


def test_an_empty_result_is_retried_as_halves_too(project_ctx):
    calls = []
    answer = lambda req: (calls.append(len(req.line_ids)) or ({} if len(calls) == 1 else propose_all(req)))
    run(rows_for(10), PrepareRunner(answer))
    assert calls == [10, 5, 5]


def test_a_blocked_batch_is_retried_once_with_three_samples(project_ctx):
    seen = []

    def answer(req):
        seen.append(req.user.count("\n   - "))
        return RunnerError("blocked", reason="blocked") if len(seen) == 1 else propose_all(req)

    run(rows_for(2), PrepareRunner(answer))
    assert len(seen) == 2 and seen[0] == 10 and seen[1] == 6  # 2 candidates x 5 samples, then x 3


def test_a_batch_that_still_fails_is_logged_and_the_other_batches_are_kept(project_ctx):
    def answer(req):  # the second batch (its first term is term(10)) always fails
        return RunnerError("boom", reason="failed") if term(10) in req.user else propose_all(req)

    job = run(rows_for(30), PrepareRunner(answer))
    assert job.status == "done_with_errors" and job.log and "boom" in job.log[0]["error"]
    kept = set(proposals(project_ctx))
    assert term(0) in kept and term(25) in kept and term(12) not in kept


def test_three_failed_batches_in_a_row_stop_the_job_failed(project_ctx):
    runner = PrepareRunner(lambda req: RunnerError("boom", reason="failed"))
    job = run(rows_for(40), runner)
    assert job.status == "failed" and len(runner.requests) == 9  # three batches x (first try + two halves)


def test_stop_during_a_batch_cancels_and_writes_nothing_from_it(project_ctx):
    def answer(req):
        stop_running(project_ctx)
        return propose_all(req)

    runner = PrepareRunner(answer)
    job = run(rows_for(20), runner)
    assert job.status == "cancelled" and proposals(project_ctx) == {} and len(runner.requests) == 1


def test_translated_lines_show_their_translation_in_the_samples(project_ctx):
    runner = PrepareRunner(propose_all)
    run(rows_for(1, translated=True), runner)
    assert " | T0" in runner.requests[0].user


def test_a_usable_batch_resets_the_count_of_failed_ones(project_ctx):
    def answer(req):  # five batches of ten: only the third (terms 20 to 29) is answered, so no three fail in a row
        in_third = any(term(i) in req.user for i in range(20, 30))
        return propose_all(req) if in_third else RunnerError("boom", reason="failed")

    runner = PrepareRunner(answer)
    job = run(rows_for(50), runner)
    assert job.status == "done_with_errors" and job.chunks_done == 5
    assert len(runner.requests) == 13  # four failed batches x (first try + two halves) + the good one


def test_running_again_does_not_ask_a_declined_term_again(project_ctx):
    run(rows_for(4), PrepareRunner(lambda req: {1: Reply("-", "ordinary"), 2: Reply("E", "w"), 3: Reply("F", "w")}))
    assert proposals(project_ctx)[term(0)].status == "declined"
    runner = PrepareRunner(propose_all)
    run(rows_for(4), runner)
    assert term(0) not in runner.requests[0].user and term(3) in runner.requests[0].user
    assert proposals(project_ctx)[term(0)].status == "declined"


def test_the_runner_call_runs_owned_by_the_job(project_ctx):
    seen = []

    def answer(req):
        seen.append(procs.current_owner.get())
        return propose_all(req)

    job = run(rows_for(1), PrepareRunner(answer))
    assert seen == [(project_ctx.slug, job.id)]


def test_sample_rows_cut_both_the_source_and_the_translation_to_70_characters(project_ctx):
    runner = PrepareRunner(propose_all)
    run([("a.ks", "秤事" + "あ" * 98, "T" * 100)] * 5, runner)
    rows = [row[len("   - ") :] for row in runner.requests[0].user.split("\n") if row.startswith("   - ")]
    assert len(rows) == 5 and {tuple(len(part) for part in row.split(" | ")) for row in rows} == {(70, 70)}


def test_a_stop_between_two_batches_keeps_the_first_and_asks_nothing_more(project_ctx):
    def stop_with_batch_one(mapper, connection, job):  # the Stop lands in the very write that finishes batch 1
        if job.chunks_done == 1:
            connection.execute(update(Job.__table__).where(Job.__table__.c.id == job.id).values(status="cancelled"))

    event.listen(Job, "before_update", stop_with_batch_one)
    try:
        runner = PrepareRunner(propose_all)
        job = run(rows_for(20), runner)
    finally:
        event.remove(Job, "before_update", stop_with_batch_one)
    assert job.status == "cancelled" and job.chunks_done == 1 and len(runner.requests) == 1
    assert set(proposals(project_ctx)) == {term(i) for i in range(10)}


def test_prepare_runner_for_picks_prepare_or_falls_back_to_draft():
    settings = Settings(
        runners=[
            RunnerConfig(name="draft_r", type="api", base_url="http://localhost", model="m"),
            RunnerConfig(name="prepare_r", type="api", base_url="http://localhost", model="m"),
        ]
    )
    proj_with_prepare = Project(id="p1", stage_runners={"prepare": "prepare_r", "draft": "draft_r"})
    proj_without_prepare = Project(id="p2", stage_runners={"draft": "draft_r"})

    r1 = prepare_runner_for(settings, proj_with_prepare)
    assert r1.name == "prepare_r"

    r2 = prepare_runner_for(settings, proj_without_prepare)
    assert r2.name == "draft_r"

    same_as_draft = Project(id="p3", stage_runners={"prepare": "", "draft": "draft_r"})  # picked again after another one
    assert prepare_runner_for(settings, same_as_draft).name == "draft_r"


def test_latest_prepare_job(project_ctx):
    with project_ctx.Session() as db:
        assert latest_prepare_job(db) is None
        j1 = Job(stage="draft", options={"pipeline": True})
        j2 = Job(stage="prepare", options={"prepare": True})
        db.add_all([j1, j2])
        db.commit()
        latest = latest_prepare_job(db)
        assert latest is not None and latest.id == j2.id


# Concurrent batches: the runner declares max_concurrency, so prepare runs that many batches at once.


def concurrent(answer, workers=3):
    return PrepareRunner(answer, max_concurrency=workers)


def test_batches_run_at_once_up_to_the_runners_concurrency(project_ctx):
    barrier = threading.Barrier(3, timeout=5)  # a sequential run never gets three calls waiting together

    def answer(req):
        barrier.wait()
        return propose_all(req)

    job = run(rows_for(30), concurrent(answer))
    assert job.status == "done" and len(proposals(project_ctx)) == 30


def test_concurrent_batches_lose_no_update(project_ctx):
    def answer(req):
        time.sleep(0.005)
        return propose_all(req)

    for _ in range(3):
        with project_ctx.Session() as db:  # a run keeps pending rows and does not ask them again
            db.execute(delete(Proposal))
            db.commit()
        runner = concurrent(answer)
        job = run(rows_for(60), runner)
        assert len(proposals(project_ctx)) == 60 and len(runner.requests) == 6
        assert job.chunks_done == job.chunks_total == 6 and job.summary["proposed"] == 60


def test_every_concurrent_call_runs_owned_by_the_job(project_ctx):
    seen = []

    def answer(req):
        seen.append(procs.current_owner.get())
        return propose_all(req)

    job = run(rows_for(40), concurrent(answer))
    assert len(seen) == 4 and set(seen) == {(project_ctx.slug, job.id)}


def test_three_failed_batches_in_a_row_stop_concurrent_batches_too(project_ctx):
    runner = concurrent(lambda req: RunnerError("boom", reason="failed"))
    job = run(rows_for(100), runner)
    # three failed batches of three requests each, plus the batches in flight when the third one failed
    assert job.status == "failed" and len(runner.requests) <= 18


def test_a_stop_inside_one_concurrent_answer_cancels_the_run(project_ctx):
    barrier = threading.Barrier(3, timeout=5)
    stopped = threading.Event()

    def answer(req):
        barrier.wait()  # all three batches are in flight
        if term(0) in req.user:
            stop_running(project_ctx)
            stopped.set()
        else:
            assert stopped.wait(5)
        return propose_all(req)

    runner = concurrent(answer)
    job = run(rows_for(60), runner)
    assert job.status == "cancelled" and len(runner.requests) <= 3 and proposals(project_ctx) == {}


def test_an_error_in_one_concurrent_batch_fails_the_job_and_stops_the_others(project_ctx):
    def answer(req):
        if term(0) in req.user:
            raise ValueError("boom")
        time.sleep(0.3)  # still running when the first batch raises
        return propose_all(req)

    runner = concurrent(answer)
    with pytest.raises(ValueError, match="boom"):
        run(rows_for(60), runner)
    with project_ctx.Session() as db:
        job = db.query(Job).one()
    assert job.status == "failed" and "boom" in job.log[-1]["error"] and len(runner.requests) <= 3


def test_asking_declined_terms_again_keeps_declined_audit_proposals(project_ctx):
    declined = Proposal(kind="audit", key=term(0), status="declined", payload={}, note="ordinary")
    run(rows_for(1), PrepareRunner(propose_all), ASK_AGAIN)  # builds the lines
    with project_ctx.Session() as db:
        db.add(declined)
        db.commit()
    run([], PrepareRunner(propose_all), ASK_AGAIN)
    assert proposals(project_ctx, "audit")[term(0)].status == "declined"


def test_rescan_proposes_family_name(project_ctx):
    def setup(db):
        db.add(Character(name_jp="常坂 二乃", family_en="Tokisaka"))
        db.add(Character(name_jp="一登"))

    rows = [("file1.ks", "常坂一登が笑う", None)] * 5
    job = run_prepare_job(project_ctx, rows, PrepareRunner(propose_all), setup=setup)
    stored = proposals(project_ctx, "family_name")
    assert job.status == "done" and stored["常坂一登"].payload["family_en"] == "Tokisaka"
    assert job.summary["proposed"] == 1
    with project_ctx.Session() as db:
        messages = [e.message for e in db.query(JobEvent).filter_by(job_id=job.id)]
    assert "Proposed family name 常坂 (Tokisaka) for 一登: 5 lines." in messages



def test_the_scan_prompt_keeps_recurring_phrase_and_names_the_cut_verb():
    assert "item, recurring phrase, or a term" in SYSTEM
    assert "everyday phrase needs no entry" not in SYSTEM  # field check 2026-12-17: it declined accepted terms
    assert (
        "Never propose ordinary words, ordinary loanwords, or sound effects. "
        "A fragment cut off an everyday verb or adjective phrase (責任取 from 責任取る) needs no entry; "
        "a coined or setting-specific word cut before its okurigana is still a term (魔法使 from 魔法使い)."
    ) in SYSTEM


def _held(kind, key, status):
    return lambda db: db.add(Proposal(kind=kind, key=key, status=status, payload={}))


@pytest.mark.parametrize(
    "kind,status",
    [("glossary", "pending"), ("glossary", "flagged"), ("glossary", "accepted"), ("glossary", "declined"), ("audit", "pending"), ("audit", "declined")],
)
def test_a_prefixed_form_is_not_asked_when_the_bare_form_is_settled(project_ctx, kind, status):
    rows = [("file1.ks", "「お姉ちゃん」", None)] * 5
    run_prepare_job(project_ctx, rows, PrepareRunner(propose_all), setup=_held(kind, "姉ちゃん", status))
    assert "お姉ちゃん" not in proposals(project_ctx)


def test_a_prefixed_form_is_not_asked_when_the_bare_form_is_a_glossary_entry(project_ctx):
    rows = [("file1.ks", "「お姉ちゃん」", None)] * 5
    run_prepare_job(project_ctx, rows, PrepareRunner(propose_all), setup=lambda db: db.add(GlossaryEntry(source_term="姉ちゃん", target_term="Nee-chan")))
    assert "お姉ちゃん" not in proposals(project_ctx)


def test_a_prefixed_form_is_asked_when_the_bare_form_was_rejected(project_ctx):
    rows = [("file1.ks", "「お姉ちゃん」", None)] * 5
    run_prepare_job(project_ctx, rows, PrepareRunner(propose_all), setup=_held("glossary", "姉ちゃん", "rejected"))
    assert "お姉ちゃん" in proposals(project_ctx)


def test_asking_declined_terms_again_asks_for_the_prefixed_form_too(project_ctx):
    rows = [("file1.ks", "「お姉ちゃん」", None)] * 5
    run_prepare_job(project_ctx, rows, PrepareRunner(propose_all), ASK_AGAIN, setup=_held("glossary", "姉ちゃん", "declined"))
    assert "お姉ちゃん" in proposals(project_ctx)


@pytest.mark.parametrize("kind", ["glossary", "audit"])
def test_a_declined_bare_form_keeps_its_polite_prefixed_form_out(project_ctx, kind):
    rows = [("file1.ks", "「ご苦労様」", None)] * 5
    run_prepare_job(project_ctx, rows, PrepareRunner(propose_all), setup=_held(kind, "苦労様", "declined"))
    assert "ご苦労様" not in proposals(project_ctx)


PERSON_LINE = '"person" is a person\'s name, name part, name with an honorific, or nickname; never a role or title such as 師匠 or 当主様.'


def _answer_other(req):
    return {k: Reply(f"E{k}", f"why {k}", {"category": "other"}) for k in req.line_ids}


def _tokisaka_setup(db):
    db.add(Character(name_jp="常坂 二乃", family_en="Tokisaka"))
    db.add(Character(name_jp="常坂 一登", family_en="Tokisaka"))


def test_a_shared_surname_is_proposed_as_person(project_ctx):
    rows = [("file1.ks", "常坂が笑う", None)] * 5 + [("file1.ks", "魔法陣が光る", None)] * 5
    run_prepare_job(project_ctx, rows, PrepareRunner(_answer_other), setup=_tokisaka_setup)
    stored = proposals(project_ctx, "glossary")
    assert stored["常坂"].payload["category"] == "person"
    assert stored["魔法陣"].payload["category"] == "other"


def _tsukiko_setup(db):
    db.add(Character(name_jp="久保寺 月子", family_en="Kubodera", given_en="Tsukiko", name_en="Kubodera Tsukiko"))


def test_a_shortened_given_name_is_proposed_as_person(project_ctx):
    rows = [("file1.ks", "「月ねえ、待って」", None)] * 5
    run_prepare_job(project_ctx, rows, PrepareRunner(_answer_other), setup=_tsukiko_setup)
    assert proposals(project_ctx, "glossary")["月ねえ"].payload["category"] == "person"


def test_a_person_row_from_part_one_is_not_proposed_again(project_ctx):
    def setup(db):
        _tokisaka_setup(db)
        db.add(GlossaryEntry(source_term="常坂", target_term="Tokisaka", category="person"))

    rows = [("file1.ks", "常坂が笑う", None)] * 5
    run_prepare_job(project_ctx, rows, PrepareRunner(_answer_other), setup=setup)
    assert "常坂" not in proposals(project_ctx, "glossary")


def test_the_scan_prompt_lists_person():
    assert PERSON_LINE in SYSTEM and '"other", "person".' in SYSTEM


def _same_person(req):
    if "one person under two names" in req.system:
        return {k: Reply("same", "says so", {"note_a": "Real name is 由岐子.", "note_b": "Same person as 瑞花."}) for k in req.line_ids}
    return propose_all(req)


def test_reference_run_proposes_one_person_under_two_names(project_ctx):
    def setup(db):
        db.add(Character(name_jp="桜来 瑞花", aliases=["瑞花"], name_en="Sakuragi Mizuha"))
        db.add(Character(name_jp="由岐子", name_en="Yukiko"))

    rows = [("file1.ks", "由岐子って瑞花の本名なんですか？", None)]
    job = run_prepare_job(project_ctx, rows, PrepareRunner(_same_person), setup=setup)
    stored = proposals(project_ctx, "identity")
    (prop,) = stored.values()
    assert job.status == "done" and prop.status == "pending" and prop.payload["note_a"] == "Real name is 由岐子."
    assert job.summary["identity"] == {"pairs": 1}


def test_failed_identity_replies_do_not_fail_the_run(project_ctx):
    def bad_identity(req):
        if "one person under two names" in req.system:
            return {k: Reply("maybe", "", {}) for k in req.line_ids}
        return propose_all(req)

    def setup(db):
        for i in range(8):
            db.add(Character(name_jp=f"名前{i}甲"))

    rows = [("file1.ks", "名前0甲と名前1甲と名前2甲と名前3甲と名前4甲と名前5甲と名前6甲と名前7甲の本名", None)]
    job = run_prepare_job(project_ctx, rows, PrepareRunner(bad_identity), setup=setup)
    assert job.status == "done_with_errors"  # logged, never "failed": the judge still runs
