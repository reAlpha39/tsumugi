import re

import pytest

from app.db.models import GlossaryForm, Job, Project, Proposal
from app.translation.prepare import JUDGE_SCAN_SYSTEM
from app.translation.prepare_judge import UNBACKED_EDIT
from app.translation.runners import Reply, RunnerError
from tests.fakes import PrepareRunner
from tests.prepare_helpers import proposals
from tests.translation.test_audit_job import (
    HANE,
    HANE_SPELLINGS,
    SUMMARY,
    audit_runner,
    entries,
    line_states,
    lines,
    run_audit_job,
    set_audit_status,
)
from tests.translation.test_prepare_judge import judge_of, run, scan, translated_rows
from tests.prepare_helpers import term

_TERM = re.compile(r"^(\d+)\. \S+ \(in \d+ lines?;", re.M)


def judge(fields=None, *, fail=False):
    """The audit judge: every term number answered with `fields` ("text" is the reason)."""
    fields = fields or {"text": "fine", "verdict": "accept"}

    def answer(req):
        if fail:
            return RunnerError("boom", reason="failed")
        extra = {k: v for k, v in fields.items() if k != "text"}
        return {int(n): Reply(fields["text"], None, extra) for n in _TERM.findall(req.user)}

    runner = PrepareRunner(answer)
    runner.name = "judge"
    return runner


def run_judged(ctx, rows=HANE, **fields):
    j = judge(fields or None)
    return run_audit_job(ctx, rows, audit_runner(HANE_SPELLINGS), judge=j), j


def hane(ctx):
    return proposals(ctx, kind="audit")["羽休山"]


def test_the_judge_accepts_the_majority(project_ctx):
    from app.translation.audit_judge import JUDGE_AUDIT_SYSTEM

    job, j = run_judged(project_ctx, text="One line misspells it.", verdict="accept")
    p = hane(project_ctx)
    assert p.status == "accepted" and p.payload["accepted_by"] == "judge"
    assert p.payload["judged"] == {"verdict": "accept", "reason": "One line misspells it.", "runner": "judge"}
    assert p.note.endswith("(Accepted by the judge: One line misspells it.)")
    assert entries(project_ctx) == {"羽休山": ("Haneyasumi", "fixed")}
    assert [s for _, s in line_states(project_ctx)] == ["accepted", "accepted", "accepted", "drafted"]
    assert job.summary["audit"] == {**SUMMARY, "checked": 1, "judged": 1, "sent_back": 1}
    assert job.summary["judge"] == {"asked": 1, "accepted": 1, "edited": 0, "flagged": 0, "failed": 0}
    assert len(j.requests) == 1 and j.requests[0].system == JUDGE_AUDIT_SYSTEM


def test_the_judge_may_pick_the_minority_spelling(project_ctx):
    job, _ = run_judged(project_ctx, text="The game spells it Hayasume.", verdict="edit", english="Hayasume")
    assert hane(project_ctx).status == "accepted"
    assert entries(project_ctx) == {"羽休山": ("Hayasume", "fixed")}
    assert [s for _, s in line_states(project_ctx)] == ["drafted", "drafted", "drafted", "accepted"]
    assert job.summary["judge"]["edited"] == 1 and job.summary["audit"]["sent_back"] == 3


def test_an_invented_spelling_is_flagged_by_the_gate(project_ctx):
    job, _ = run_judged(project_ctx, text="Better.", verdict="edit", english="Hanayasumi")
    p = hane(project_ctx)
    assert p.status == "flagged" and p.payload["judged"]["gate"] == UNBACKED_EDIT
    assert p.payload["judged"]["english"] == "Hanayasumi"
    assert entries(project_ctx) == {} and {s for _, s in line_states(project_ctx)} == {"accepted"}
    assert job.summary["judge"]["flagged"] == 1 and job.summary["audit"]["waiting"] == 1


def test_an_edit_to_one_word_of_a_spelling_is_flagged_by_the_gate(project_ctx):
    rows = [("a.ks", "羽休山へ行く", "Go to Mount Haneyasumi.")] * 3 + [("a.ks", "羽休山へ行く", "Go to Hayasume.")]
    spellings = {"羽休山": ["Mount Haneyasumi", "Hayasume"]}
    j = judge({"text": "Shorter.", "verdict": "edit", "english": "Mount"})
    job = run_audit_job(project_ctx, rows, audit_runner(spellings), judge=j)
    p = hane(project_ctx)
    assert p.status == "flagged" and p.payload["judged"]["gate"] == UNBACKED_EDIT
    assert p.payload["judged"]["english"] == "Mount"
    assert entries(project_ctx) == {} and job.summary["judge"]["flagged"] == 1


def test_an_edit_to_a_spelling_in_another_case_is_backed(project_ctx):
    job, _ = run_judged(project_ctx, text="The game spells it Hayasume.", verdict="edit", english="hayasume")
    assert hane(project_ctx).status == "accepted" and entries(project_ctx) == {"羽休山": ("hayasume", "fixed")}


def test_an_owner_accept_after_a_judge_flag_is_not_counted_as_the_judge(project_ctx):
    from app.proposals import accept
    from app.translation.audit_job import _audit_summary

    job, _ = run_judged(project_ctx, text="Unclear which spelling.", verdict="flag")
    with project_ctx.Session() as db:
        p = db.query(Proposal).filter_by(kind="audit").one()
        accept(db, p)
        assert "accepted_by" not in p.payload and "judged" in p.payload
        assert _audit_summary(db, job.id, 0)["judged"] == 0


def test_a_crash_in_the_judge_phase_still_rechecks_the_consistent_entry(project_ctx, monkeypatch):
    import app.translation.audit_job as audit_job

    def crash(*args, **kwargs):
        raise RuntimeError("judge phase crashed")

    rechecked, recheck = [], audit_job.recheck_terms
    monkeypatch.setattr(audit_job, "_judge_all", crash)
    monkeypatch.setattr(audit_job, "recheck_terms", lambda db, keys, why: rechecked.append(keys) or recheck(db, keys, why))
    rows = lines("羽休山", "Go to Haneyasumi.", 3)
    rows += lines("月見島", "Go to Tsukimi.", 3, path="b.ks") + lines("月見島", "Go to Moonview.", 1, path="b.ks")
    spellings = {"羽休山": ["Haneyasumi"], "月見島": ["Tsukimi", "Moonview"]}
    with pytest.raises(RuntimeError, match="judge phase crashed"):
        run_audit_job(project_ctx, rows, audit_runner(spellings), judge=judge())
    with project_ctx.Session() as db:
        assert db.query(Job).one().status == "failed"
    assert hane(project_ctx).status == "accepted" and proposals(project_ctx, kind="audit")["月見島"].status == "pending"
    assert rechecked == [["羽休山"]]


def test_flexible_lists_every_group_and_sends_nothing_back(project_ctx):
    job, _ = run_judged(project_ctx, text="Two senses.", verdict="edit", kind="flexible")
    assert entries(project_ctx) == {"羽休山": ("Haneyasumi", "flexible")}
    with project_ctx.Session() as db:
        assert [(f.text, f.status, f.origin) for f in db.query(GlossaryForm)] == [("Hayasume", "listed", "audit")]
    assert {s for _, s in line_states(project_ctx)} == {"accepted"}
    assert job.summary["audit"]["sent_back"] == 0


def test_a_majority_with_a_not_found_line_never_reaches_the_judge(project_ctx):
    rows = HANE + [("a.ks", "羽休山へ行く", "Go there.")]
    job, j = run_judged(project_ctx, rows)
    p = hane(project_ctx)
    assert p.status == "pending" and p.payload["decision"] == "majority" and "judged" not in p.payload
    assert j.requests == []
    assert entries(project_ctx) == {} and {s for _, s in line_states(project_ctx)} == {"accepted"}
    assert job.summary["audit"] == {**SUMMARY, "checked": 1, "waiting": 1}


def test_a_flag_waits_for_the_owner(project_ctx):
    job, _ = run_judged(project_ctx, text="Unclear which spelling.", verdict="flag")
    p = hane(project_ctx)
    assert p.status == "flagged" and p.note.endswith("(Flagged by the judge: Unclear which spelling.)")
    assert entries(project_ctx) == {} and {s for _, s in line_states(project_ctx)} == {"accepted"}
    assert job.summary["audit"] == {**SUMMARY, "checked": 1, "waiting": 1}


def test_a_failed_judge_call_leaves_the_proposal_pending(project_ctx):
    job = run_audit_job(project_ctx, HANE, audit_runner(HANE_SPELLINGS), judge=judge(fail=True))
    p = hane(project_ctx)
    assert p.status == "pending" and "judged" not in p.payload
    assert entries(project_ctx) == {}
    assert job.status == "done" and job.summary["judge"]["failed"] == 1
    assert job.summary["audit"] == {**SUMMARY, "checked": 1, "waiting": 1}


def test_a_failed_judge_call_goes_to_the_judge_fallback(project_ctx):
    fallback = judge({"text": "fine", "verdict": "accept"})
    fallback.name = "fb"
    job = run_audit_job(project_ctx, HANE, audit_runner(HANE_SPELLINGS), judge=judge(fail=True), fallback=fallback)
    p = hane(project_ctx)
    assert p.status == "accepted" and p.payload["judged"]["runner"] == "fb"
    assert job.summary["judge"]["accepted"] == 1


def test_consistent_terms_never_reach_the_judge(project_ctx):
    job, j = run_judged(project_ctx, HANE[:3])
    assert j.requests == [] and hane(project_ctx).payload["accepted_by"] == "audit"
    assert job.summary["judge"] == dict.fromkeys(("asked", "accepted", "edited", "flagged", "failed"), 0)
    assert job.summary["audit"] == {**SUMMARY, "checked": 1, "accepted": 1}


@pytest.mark.parametrize(
    "fields",
    [
        {"text": "ok", "verdict": "accept"},
        {"text": "ok", "verdict": "edit", "english": "Hayasume"},
        {"text": "ok", "verdict": "edit", "kind": "flexible"},
        {"text": "unclear", "verdict": "flag"},
    ],
)
def test_an_owner_rejection_before_the_judge_settles_stands(project_ctx, monkeypatch, fields):
    import app.translation.audit_job as audit_job

    real = audit_job.settle

    def owner_first(proposal, *args):  # the owner rejects on Reference after the pending rows were read
        set_audit_status(project_ctx, proposal.key, "rejected")
        return real(proposal, *args)

    monkeypatch.setattr(audit_job, "settle", owner_first)
    job = run_audit_job(project_ctx, HANE, audit_runner(HANE_SPELLINGS), judge=judge(fields))
    p = hane(project_ctx)
    assert p.status == "rejected" and "judged" not in p.payload and "judge" not in (p.note or "")
    assert entries(project_ctx) == {} and {s for _, s in line_states(project_ctx)} == {"accepted"}
    assert job.summary["audit"]["sent_back"] == 0 and job.summary["audit"]["judged"] == 0


def test_the_judge_request_shows_each_group_with_its_count_and_lines():
    from app.db.models import Proposal
    from app.translation.audit_judge import AUDIT_JUDGE_LINES, JUDGE_AUDIT_SYSTEM, judge_audit_request

    payload = {
        "english": "Haneyasumi",
        "category": "location",
        "groups": [
            {"spelling": "Haneyasumi", "spellings": ["Haneyasumi"], "count": 5, "line_ids": [810, 811, 812, 813, 814]},
            {"spelling": "Hayasume", "spellings": ["Hayasume"], "count": 1, "line_ids": [903]},
        ],
        "not_found": [950],
        "term_lines": 7,
    }
    prop = Proposal(id=1, kind="audit", key="羽休山", payload=payload, note="A mountain; one line spells it Hayasume.")
    texts = {i: ("羽休山へ行く", "Go to Haneyasumi.") for i in range(810, 815)} | {903: ("羽休山へ行く", "Go to Hayasume.")}
    project = Project(id="p", title="p", game_path="g", source_lang="ja", target_lang="en")
    req = judge_audit_request(project, [], "Keep honorifics.", [prop], texts)
    assert req.system == JUDGE_AUDIT_SYSTEM and req.line_ids == (1,)
    assert "Source language: Japanese" in req.user and "Style guide:\nKeep honorifics." in req.user
    assert (
        "1. 羽休山 (in 7 lines; 1 leave it out or render it another way)\n"
        "   Proposed: Haneyasumi [location]\n"
        "   Reason: A mountain; one line spells it Hayasume.\n"
        '   "Haneyasumi" in 5 lines:\n'
        "   - #810 羽休山へ行く | Go to Haneyasumi.\n"
        "   - #811 羽休山へ行く | Go to Haneyasumi.\n"
        "   - #812 羽休山へ行く | Go to Haneyasumi.\n"
        '   "Hayasume" in 1 line:\n'
        "   - #903 羽休山へ行く | Go to Hayasume."
    ) in req.user
    assert AUDIT_JUDGE_LINES == 3 and "#813" not in req.user


def test_the_scan_judge_request_is_unchanged(project_ctx):
    j = judge_of()
    run(project_ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}), j)
    assert j.requests[0].system == JUDGE_SCAN_SYSTEM
    assert "Proposals to judge, each with sample lines:\n1. " in j.requests[0].user


def test_an_audit_flag_log_line_never_names_a_suggestion(project_ctx):
    from tests.translation.test_prepare_judge import judge_events

    run_judged(project_ctx, text="Unclear.", verdict="flag", english="Mount Hane", kind="flexible")
    ((message, _),) = judge_events(project_ctx)
    assert message.startswith("Judge flagged") and "(suggests" not in message
    assert "suggest" not in hane(project_ctx).payload["judged"]
