import re

import pytest

from app.db.models import GlossaryEntry, Job, JobEvent, Line, Project, Proposal
from app.translation.runners import Reply, RunnerError
from tests.fakes import PrepareRunner
from tests.fixtures import SAMPLE_CONFIG
from tests.prepare_helpers import add_lines, proposals, stop_running

_SECTION = re.compile(r"^(\d+)\. (\S+) \(in \d+ lines?\)$")
_ROW = re.compile(r"^   #(\d+): (.*)$")


def audit_answer(spellings, is_term=None):
    """Answers an audit request by reading it: each line's rendering is the first of its term's spellings found in
    the line's English, else ""."""
    is_term = is_term or {}

    def answer(req):
        replies, number, term, renderings = {}, None, None, {}

        def close():
            if number is None:
                return
            yes = is_term.get(term, True)
            text = spellings.get(term, ["-"])[0] if yes else "-"
            replies[number] = Reply(text, f"note {term}", {"is_term": yes, "renderings": dict(renderings), "category": "location"})

        for row in req.user.split("\n"):
            if m := _SECTION.match(row):
                close()
                number, term, renderings = int(m[1]), m[2], {}
            elif number is not None and (m := _ROW.match(row)):
                english = m[2].split(" | ", 1)[1] if " | " in m[2] else ""
                found = [s for s in spellings.get(term, []) if s.casefold() in english.casefold()]
                renderings[int(m[1])] = found[0] if found else ""
        close()
        return replies

    return answer


def audit_runner(spellings, is_term=None):
    return PrepareRunner(audit_answer(spellings, is_term))


def run_audit_job(ctx, rows, runner, *, judge=None, fallback=None, setup=None):
    with ctx.Session() as db:
        db.get(Project, ctx.slug).parser_config = SAMPLE_CONFIG.to_dict()
        if db.query(Line).count() == 0:
            add_lines(db, rows)
            if setup is not None:
                setup(db)
        job = Job(stage="prepare", options={"audit": True}, status="queued")
        db.add(job)
        db.commit()
        job_id = job.id

    from app.translation.audit_job import run_audit

    run_audit(ctx, job_id, runner, fallback, judge=judge)
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        db.expunge_all()
        return job


def events(ctx, job_id, kind):
    with ctx.Session() as db:
        return [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind=kind).order_by(JobEvent.id)]


def last_info(ctx, job_id):
    return events(ctx, job_id, "info")[-1]


def entries(ctx):
    with ctx.Session() as db:
        return {e.source_term: (e.target_term, e.kind) for e in db.query(GlossaryEntry)}


def line_states(ctx):
    with ctx.Session() as db:
        return [(l.translation, l.status) for l in db.query(Line).order_by(Line.id)]


def set_audit_status(ctx, key, status):
    with ctx.Session() as db:
        db.query(Proposal).filter_by(kind="audit", key=key).one().status = status
        db.commit()


def lines(term, english, n, path="a.ks"):
    return [(path, f"{term}へ行く", english)] * n


def asked_terms(runner):
    """The terms the runner was asked about (context lines may show others)."""
    return [m[2] for req in runner.requests for row in req.user.split("\n") if (m := _SECTION.match(row))]


HANE = [("a.ks", "羽休山へ行く", "Go to Haneyasumi.")] * 3 + [("a.ks", "羽休山へ行く", "Go to Hayasume.")]
HANE_SPELLINGS = {"羽休山": ["Haneyasumi", "Hayasume"]}
SUMMARY = dict.fromkeys(("checked", "accepted", "judged", "declined", "waiting", "sent_back"), 0)


def peak(i):
    """A place name: two kanji and 山, which the audit asks about from two lines."""
    return chr(0x4E00 + 2 * i) + chr(0x4E00 + 2 * i + 1) + "山"


def peaks(n, lines_each=3):
    rows = [row for i in range(n) for row in lines(peak(i), f"Go to Peak{chr(65 + i)}.", lines_each)]
    return rows, {peak(i): [f"Peak{chr(65 + i)}"] for i in range(n)}


def test_a_clear_majority_without_a_judge_becomes_an_entry_and_the_minority_line_goes_back(project_ctx):
    job = run_audit_job(project_ctx, HANE, audit_runner(HANE_SPELLINGS))
    p = proposals(project_ctx, kind="audit")["羽休山"]
    assert p.status == "accepted" and p.payload["accepted_by"] == "audit" and p.payload["decision"] == "majority"
    assert p.note == 'note 羽休山 (Accepted automatically: 3 of 4 lines say "Haneyasumi".)'
    assert entries(project_ctx) == {"羽休山": ("Haneyasumi", "fixed")}
    assert [s for _, s in line_states(project_ctx)] == ["accepted", "accepted", "accepted", "drafted"]
    assert job.status == "done"
    assert job.summary["audit"] == {**SUMMARY, "checked": 1, "accepted": 1, "sent_back": 1}
    assert 'Accepted "羽休山" as "Haneyasumi": 3 of 4 lines.' in events(project_ctx, job.id, "info")
    assert last_info(project_ctx, job.id) == (
        "Term audit: 1 terms checked, 1 accepted automatically, 0 settled by "
        "the Judge, 0 declined, 0 left for you, 1 lines sent back"
    )


def test_an_audit_run_records_its_batches_step(project_ctx):
    runner = audit_runner(HANE_SPELLINGS)
    job = run_audit_job(project_ctx, HANE, runner)
    assert job.summary["step"] == {"kind": "batches", "runner": runner.name, "count": None}


def test_a_consistent_term_is_accepted_and_sends_nothing_back(project_ctx):
    job = run_audit_job(project_ctx, HANE[:3], audit_runner(HANE_SPELLINGS))
    p = proposals(project_ctx, kind="audit")["羽休山"]
    assert p.status == "accepted" and p.payload["decision"] == "consistent"
    assert {s for _, s in line_states(project_ctx)} == {"accepted"}
    assert job.summary["audit"] == {**SUMMARY, "checked": 1, "accepted": 1}


def test_not_a_term_is_declined_with_the_model_note(project_ctx):
    job = run_audit_job(project_ctx, HANE, audit_runner(HANE_SPELLINGS, {"羽休山": False}))
    p = proposals(project_ctx, kind="audit")["羽休山"]
    assert p.status == "declined" and p.note == "note 羽休山" and p.payload["decision"] == "not_term"
    assert entries(project_ctx) == {}
    assert job.summary["audit"] == {**SUMMARY, "checked": 1, "declined": 1}


def test_no_majority_waits_for_the_owner(project_ctx):
    rows = HANE[:2] + HANE[3:] * 2
    job = run_audit_job(project_ctx, rows, audit_runner(HANE_SPELLINGS))
    p = proposals(project_ctx, kind="audit")["羽休山"]
    assert p.status == "pending" and p.payload["decision"] == "no_majority"
    assert entries(project_ctx) == {} and {s for _, s in line_states(project_ctx)} == {"accepted"}
    assert job.summary["audit"] == {**SUMMARY, "checked": 1, "waiting": 1}


def test_too_many_not_found_lines_wait_for_the_owner(project_ctx):
    rows = HANE[:3] + [("a.ks", "羽休山へ行く", "Go there.")] * 2
    job = run_audit_job(project_ctx, rows, audit_runner(HANE_SPELLINGS))
    p = proposals(project_ctx, kind="audit")["羽休山"]
    assert p.status == "pending" and p.payload["decision"] == "not_found"
    assert entries(project_ctx) == {} and job.summary["audit"]["waiting"] == 1


def test_a_consistent_term_with_one_not_found_line_waits_and_sends_nothing_back(project_ctx):
    """A line leaving the term out is often a name said as "she" or "you", which is right (owner ruling 2026-11-14)."""
    rows = HANE[:3] + [("a.ks", "羽休山へ行く", "Go there.")]
    job = run_audit_job(project_ctx, rows, audit_runner(HANE_SPELLINGS))
    p = proposals(project_ctx, kind="audit")["羽休山"]
    assert p.status == "pending" and p.payload["decision"] == "consistent" and len(p.payload["not_found"]) == 1
    assert entries(project_ctx) == {} and {s for _, s in line_states(project_ctx)} == {"accepted"}
    assert job.summary["audit"] == {**SUMMARY, "checked": 1, "waiting": 1}


def test_a_majority_with_a_not_found_line_waits_without_a_judge(project_ctx):
    rows = HANE + [("a.ks", "羽休山へ行く", "Go there.")]
    job = run_audit_job(project_ctx, rows, audit_runner(HANE_SPELLINGS))
    p = proposals(project_ctx, kind="audit")["羽休山"]
    assert p.status == "pending" and p.payload["decision"] == "majority"
    assert entries(project_ctx) == {} and {s for _, s in line_states(project_ctx)} == {"accepted"}
    assert job.summary["audit"] == {**SUMMARY, "checked": 1, "waiting": 1}


def test_a_term_with_a_short_form_waits_for_the_owner_and_sends_nothing_back(project_ctx):
    """dc5fl #2514: "Dashimaki" clipped "dashimaki tamago", the Judge took the majority and the line went back. A clip
    can also drop meaning ("Mount" here), so neither the job nor the Judge decides it."""
    rows = [("a.ks", "羽休山へ行く", "Go to Mount Haneyasumi.")] * 3 + [("a.ks", "羽休山へ行く", "Go to the Mount.")]
    judge = PrepareRunner(lambda req: {})
    job = run_audit_job(project_ctx, rows, audit_runner({"羽休山": ["Mount Haneyasumi", "Mount"]}), judge=judge)
    p = proposals(project_ctx, kind="audit")["羽休山"]
    assert p.status == "pending" and p.payload["short_forms"] == ["Mount"] and not judge.requests
    assert entries(project_ctx) == {} and {s for _, s in line_states(project_ctx)} == {"accepted"}
    assert job.summary["audit"] == {**SUMMARY, "checked": 1, "waiting": 1}


def test_each_call_is_logged_as_a_reply(project_ctx):
    rows, spellings = peaks(5)
    runner = audit_runner(spellings)
    job = run_audit_job(project_ctx, rows, runner)
    assert len(runner.requests) == 2 and job.chunks_total == job.chunks_done == 2
    with project_ctx.Session() as db:
        replies = db.query(JobEvent).filter_by(job_id=job.id, kind="reply").all()
        assert len(replies) == 2 and {e.stage for e in replies} == {"prepare"}
    assert job.summary["audit"] == {**SUMMARY, "checked": 5, "accepted": 5}
    assert job.summary["asked"] == 5 and job.summary["candidates"] == 5
    assert events(project_ctx, job.id, "info")[0] == "Term audit started"


def glossary_rows(statuses):
    def setup(db):
        db.add_all(Proposal(kind="glossary", key=peak(i), status=s, payload={}) for i, s in enumerate(statuses))

    return setup


def test_a_term_with_a_pending_flagged_accepted_or_rejected_glossary_proposal_is_skipped(project_ctx):
    rows, spellings = peaks(5)
    runner = audit_runner(spellings)
    job = run_audit_job(project_ctx, rows, runner, setup=glossary_rows(["pending", "flagged", "accepted", "rejected"]))
    assert asked_terms(runner) == [peak(4)]
    assert set(proposals(project_ctx, kind="audit")) == {peak(4)} and job.summary["audit"]["checked"] == 1


def test_an_o_prefixed_form_is_not_audited_when_the_bare_form_is_a_flagged_glossary_proposal(project_ctx):
    rows = [("a.ks", "「お姉ちゃん」", "Onee-chan")] * 5
    runner = audit_runner({"お姉ちゃん": ["Onee-chan"]})
    run_audit_job(project_ctx, rows, runner, setup=lambda db: db.add(Proposal(kind="glossary", key="姉ちゃん", status="flagged", payload={})))
    assert asked_terms(runner) == [] and proposals(project_ctx, kind="audit") == {}


def test_an_o_prefixed_form_is_audited_without_a_settled_bare_form(project_ctx):
    rows = [("a.ks", "「お姉ちゃん」", "Onee-chan")] * 5
    runner = audit_runner({"お姉ちゃん": ["Onee-chan"]})
    run_audit_job(project_ctx, rows, runner)
    assert asked_terms(runner) == ["お姉ちゃん"]


def test_a_term_with_a_declined_glossary_proposal_is_asked(project_ctx):
    rows, spellings = peaks(1)
    runner = audit_runner(spellings)
    run_audit_job(project_ctx, rows, runner, setup=glossary_rows(["declined"]))
    assert asked_terms(runner) == [peak(0)]
    assert proposals(project_ctx, kind="audit")[peak(0)].status == "accepted"
    assert proposals(project_ctx)[peak(0)].status == "declined"


# A consistent, B no majority, C not a term, D no majority
A, B, C, D = "羽休山", "月見島", "星降町", "花咲村"
FOUR = (
    lines(A, "Go to Haneyasumi.", 3)
    + lines(B, "Go to Tsukimi.", 2) + lines(B, "Go to Moonview.", 2)
    + lines(C, "Go to Hoshifuri.", 3)
    + lines(D, "Go to Hanasaki.", 2) + lines(D, "Go to Flowerbloom.", 2)
)  # fmt: skip
FOUR_SPELLINGS = {A: ["Haneyasumi"], B: ["Tsukimi", "Moonview"], C: ["Hoshifuri"], D: ["Hanasaki", "Flowerbloom"]}


def audit_rows(ctx):
    with ctx.Session() as db:
        rows = db.query(Proposal).filter_by(kind="audit").all()
        db.expunge_all()
        return rows


def test_a_second_run_keeps_accepted_rejected_and_not_a_term_and_replaces_the_rest(project_ctx):
    first = run_audit_job(project_ctx, FOUR, audit_runner(FOUR_SPELLINGS, {C: False}))
    assert {k: p.status for k, p in proposals(project_ctx, kind="audit").items()} == {
        A: "accepted", B: "pending", C: "declined", D: "pending"
    }
    set_audit_status(project_ctx, D, "rejected")
    runner = audit_runner(FOUR_SPELLINGS, {C: False})
    second = run_audit_job(project_ctx, FOUR, runner)
    assert asked_terms(runner) == [B]  # "not a term" is about the word, so C is not asked again
    rows = audit_rows(project_ctx)
    assert sorted(p.key for p in rows) == sorted([A, B, C, D])
    assert {p.key: (p.status, p.job_id) for p in rows} == {
        A: ("accepted", first.id), B: ("pending", second.id), C: ("declined", first.id), D: ("rejected", first.id)
    }
    assert second.summary["audit"] == {**SUMMARY, "checked": 1, "waiting": 1}


@pytest.mark.parametrize("decided", ["accepted", "rejected"])
def test_an_owner_decision_during_the_run_is_not_replaced(project_ctx, decided):
    first = run_audit_job(project_ctx, FOUR, audit_runner(FOUR_SPELLINGS, {C: False}))
    answer = audit_answer(FOUR_SPELLINGS, {C: False})

    def decide_then_answer(req):
        set_audit_status(project_ctx, B, decided)  # the owner on Reference, while the model answers
        return answer(req)

    second = run_audit_job(project_ctx, FOUR, PrepareRunner(decide_then_answer))
    [b] = [p for p in audit_rows(project_ctx) if p.key == B]
    assert (b.status, b.job_id) == (decided, first.id)
    assert second.summary["audit"]["checked"] == 1  # D's answer was stored, B's dropped (C, not a term, not asked)


def test_an_entry_added_meanwhile_with_the_same_english_settles_and_a_different_one_waits(project_ctx):
    rows = lines(A, "Go to Haneyasumi.", 3) + lines(B, "Go to Tsukimi.", 3)
    answer = audit_answer({A: ["Haneyasumi"], B: ["Tsukimi"]})

    def add_entries_then_answer(req):  # the owner adds both in Settings while the model answers
        with project_ctx.Session() as db:
            db.add_all([GlossaryEntry(source_term=A, target_term="haneyasumi"), GlossaryEntry(source_term=B, target_term="Moonview")])
            db.commit()
        return answer(req)

    job = run_audit_job(project_ctx, rows, PrepareRunner(add_entries_then_answer))
    stored = proposals(project_ctx, kind="audit")
    assert stored[A].status == "accepted" and stored[A].payload["settled"] is True
    assert stored[B].status == "pending"
    assert f'Could not accept "{B}": "{B}" is already in the glossary as "Moonview"' in events(project_ctx, job.id, "warning")
    assert entries(project_ctx) == {A: ("haneyasumi", "fixed"), B: ("Moonview", "fixed")}
    assert job.summary["audit"] == {**SUMMARY, "checked": 2, "accepted": 1, "waiting": 1}


def test_a_stop_during_a_batch_stores_nothing_of_it_and_skips_the_decision(project_ctx):
    rows, spellings = peaks(5)
    answer = audit_answer(spellings)
    calls = []

    def stop_on_the_second(req):
        calls.append(req)
        if len(calls) == 2:
            stop_running(project_ctx)
        return answer(req)

    job = run_audit_job(project_ctx, rows, PrepareRunner(stop_on_the_second))
    stored = proposals(project_ctx, kind="audit")
    assert job.status == "cancelled" and len(stored) == 4 and {p.status for p in stored.values()} == {"pending"}
    assert entries(project_ctx) == {} and "audit" not in job.summary


def test_three_failed_batches_fail_the_job_without_a_decision(project_ctx):
    rows, spellings = peaks(13)
    answer = audit_answer(spellings)
    calls = []

    def only_the_first(req):
        calls.append(req)
        return answer(req) if len(calls) == 1 else RunnerError("boom", reason="failed")

    job = run_audit_job(project_ctx, rows, PrepareRunner(only_the_first))
    stored = proposals(project_ctx, kind="audit")
    assert job.status == "failed" and len(stored) == 4 and {p.status for p in stored.values()} == {"pending"}
    assert entries(project_ctx) == {} and "audit" not in job.summary


def test_a_failed_batch_goes_to_the_fallback_runner(project_ctx):
    fallback = audit_runner(HANE_SPELLINGS)
    fallback.name = "fb"
    job = run_audit_job(project_ctx, HANE[:3], PrepareRunner(lambda req: RunnerError("boom", reason="failed")), fallback=fallback)
    p = proposals(project_ctx, kind="audit")["羽休山"]
    assert job.status == "done" and p.status == "accepted" and "(Answered by fb: fake failed.)" in p.note
    assert len(fallback.requests) == 1


def test_a_term_over_budget_alone_is_logged_and_skipped(project_ctx, monkeypatch):
    monkeypatch.setattr("app.translation.prepare_judge.over_budget", lambda req: "大岩山" in req.user)
    rows = HANE[:3] + lines("大岩山", "Go to Oiwa.", 3, path="b.ks")
    runner = audit_runner({**HANE_SPELLINGS, "大岩山": ["Oiwa"]})
    job = run_audit_job(project_ctx, rows, runner)
    assert asked_terms(runner) == ["羽休山"]
    assert events(project_ctx, job.id, "warning") == [
        'Term audit skipped "大岩山": its prompt is over the length limit even alone'
    ]
    assert set(proposals(project_ctx, kind="audit")) == {"羽休山"} and job.summary["asked"] == 1


def test_the_audit_never_writes_qc_ignored_or_a_translation(project_ctx):
    job = run_audit_job(project_ctx, HANE, audit_runner(HANE_SPELLINGS))
    assert job.summary["audit"]["accepted"] == 1
    with project_ctx.Session() as db:
        assert [(l.translation, l.qc_ignored) for l in db.query(Line).order_by(Line.id)] == [
            (english, []) for _, _, english in HANE
        ]


@pytest.mark.parametrize("decided", ["accepted", "rejected"])
def test_an_owner_decision_after_the_store_and_before_the_accept_stands(project_ctx, monkeypatch, decided):
    import app.translation.audit_job as audit_job

    real = audit_job._accept_automatically

    def owner_first(db, job_id, proposal):  # the owner decides on Reference after the pending rows were read
        set_audit_status(project_ctx, proposal.key, decided)
        return real(db, job_id, proposal)

    monkeypatch.setattr(audit_job, "_accept_automatically", owner_first)
    job = run_audit_job(project_ctx, HANE, audit_runner(HANE_SPELLINGS))
    p = proposals(project_ctx, kind="audit")["羽休山"]
    assert p.status == decided and "accepted_by" not in p.payload and "Accepted automatically" not in p.note
    assert entries(project_ctx) == {} and {s for _, s in line_states(project_ctx)} == {"accepted"}
    assert job.summary["audit"]["accepted"] == 0 and job.summary["audit"]["sent_back"] == 0


def roll_back(ctx, key):
    from app.proposals import rollback

    with ctx.Session() as db:
        rollback(db, db.query(Proposal).filter_by(kind="audit", key=key).one())
        db.commit()


def test_a_rolled_back_proposal_is_never_asked_again(project_ctx):
    run_audit_job(project_ctx, HANE, audit_runner(HANE_SPELLINGS))
    roll_back(project_ctx, "羽休山")
    after_rollback = line_states(project_ctx)
    runner = audit_runner(HANE_SPELLINGS)
    second = run_audit_job(project_ctx, HANE, runner)
    p = proposals(project_ctx, kind="audit")["羽休山"]
    assert asked_terms(runner) == [] and p.status == "pending" and p.payload["rolled_back"] is True
    assert entries(project_ctx) == {} and line_states(project_ctx) == after_rollback
    assert second.summary["audit"] == SUMMARY


def test_a_proposal_rolled_back_during_the_run_is_not_replaced(project_ctx):
    from app.proposals import accept

    first = run_audit_job(project_ctx, FOUR, audit_runner(FOUR_SPELLINGS, {C: False}))
    answer = audit_answer(FOUR_SPELLINGS, {C: False})

    def accept_and_roll_back_then_answer(req):  # the owner on Reference, while the model answers
        with project_ctx.Session() as db:
            accept(db, db.query(Proposal).filter_by(kind="audit", key=B).one())
            db.commit()
        roll_back(project_ctx, B)
        return answer(req)

    run_audit_job(project_ctx, FOUR, PrepareRunner(accept_and_roll_back_then_answer))
    [b] = [p for p in audit_rows(project_ctx) if p.key == B]
    assert (b.status, b.job_id, b.payload["rolled_back"]) == ("pending", first.id, True)
    assert entries(project_ctx) == {A: ("Haneyasumi", "fixed")}
