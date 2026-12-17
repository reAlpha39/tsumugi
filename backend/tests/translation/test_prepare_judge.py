import re

import pytest

import app.translation.prepare_judge as prepare_judge
from app.db.models import GlossaryEntry, Job, JobEvent, Proposal
from app.proposals import reject, restore, rollback
from app.translation.prepare import JUDGE_SCAN_SYSTEM
from app.translation.prepare_judge import JUDGE_SUGGEST_SYSTEM
from app.translation.runners import Reply, RunnerError
from tests.fakes import PrepareRunner
from tests.prepare_helpers import (
    add_character,
    add_lines,
    by_kind,
    glossary_proposal,
    proposals,
    run_prepare_job,
    stop_running,
    term,
)

JUDGE_OPENING = JUDGE_SCAN_SYSTEM.split(".")[0]
NUMBERED = re.compile(r"^(\d+)\. (\S+)", re.M)


def numbered(req):
    return {term_: int(n) for n, term_ in NUMBERED.findall(req.user)}


def scan(spec):
    """The Scan runner: each term answered as (english, kind) from `spec`."""

    def glossary(req):
        return {
            n: Reply(spec[t][0], "why", {"category": "concept", "kind": spec[t][1]}) for t, n in numbered(req).items()
        }

    return PrepareRunner(by_kind(glossary=glossary))


def judge_of(verdicts=None, *, default=None):
    """The judge: each term answered from `verdicts` (term -> verdict fields, "text" is the reason), else `default`."""
    default = default or {"text": "fine", "verdict": "accept"}

    def answer(req):
        assert req.system.startswith(JUDGE_OPENING)
        out = {}
        for t, n in numbered(req).items():
            fields = dict((verdicts or {}).get(t, default))
            out[n] = Reply(fields.pop("text"), None, fields)
        return out

    runner = PrepareRunner(answer)
    runner.name = "judge"
    return runner


def translated_rows(i, translation):
    return [("file1.ks", f"{term(i)}の話", translation) for _ in range(5)]


def run(ctx, rows, runner, judge, **kw):
    return run_prepare_job(ctx, rows, runner, judge=judge, **kw)


def test_the_judge_step_names_the_judge_and_its_count(project_ctx):
    judge = judge_of({term(0): {"text": "a setting term", "verdict": "accept"}})
    job = run(project_ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}), judge)
    assert job.summary["step"] == {"kind": "judge_terms", "runner": "judge", "count": 1}


def test_the_judge_accepts_a_proposal(project_ctx):
    judge = judge_of({term(0): {"text": "a setting term", "verdict": "accept"}})
    job = run(project_ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}), judge)
    p = proposals(project_ctx)[term(0)]
    assert p.status == "accepted" and p.note.endswith("(Accepted by the judge: a setting term)")
    assert p.payload["judged"] == {"verdict": "accept", "reason": "a setting term", "runner": "judge"}
    with project_ctx.Session() as db:
        entry = db.query(GlossaryEntry).one()
        assert (entry.source_term, entry.target_term, entry.kind) == (term(0), "Hyouji", "fixed")
    assert job.summary["judge"] == {"asked": 1, "accepted": 1, "edited": 0, "flagged": 0, "failed": 0}
    assert len(judge.requests) == 1 and judge.requests[0].system == JUDGE_SCAN_SYSTEM


def test_the_judge_edits_then_accepts(project_ctx):
    verdict = {"text": "better", "verdict": "edit", "english": "Hakarigoto", "kind": "flexible", "entry_note": "Use it."}
    job = run(
        project_ctx, translated_rows(0, "The Hakarigoto story"), scan({term(0): ("Hyouji", "fixed")}),
        judge_of({term(0): verdict}),
    )
    p = proposals(project_ctx)[term(0)]
    assert p.status == "accepted" and p.payload["judged"]["verdict"] == "edit"
    with project_ctx.Session() as db:
        entry = db.query(GlossaryEntry).one()
        assert (entry.target_term, entry.kind, entry.notes) == ("Hakarigoto", "flexible", "Use it.")
    assert job.summary["judge"]["edited"] == 1 and job.summary["judge"]["accepted"] == 0


def seed_name(db):
    add_character(db, "愛乃亜", name_en="Menoa")
    add_lines(db, [("file1.ks", "愛乃亜の話", "Menoa's story")])
    glossary_proposal(db, "愛乃亜", english="Menowa", sample_line_ids=[1])


def test_an_unbacked_name_reading_is_flagged(project_ctx):
    edit = {"text": "fine", "verdict": "edit", "english": "Menowa"}  # the Scan itself now corrects a pending reading
    job = run(project_ctx, [], PrepareRunner(by_kind()), judge_of({"愛乃亜": edit}), setup=seed_name)
    p = proposals(project_ctx)["愛乃亜"]
    reason = "name reading does not match the character's English name"
    assert p.status == "flagged" and p.payload["judged"] == {
        "verdict": "flag", "reason": "fine", "gate": reason, "english": "Menowa", "runner": "judge",
        "suggest": {"english": "Menowa"}, "suggest_asked": True,
    }
    assert p.note.endswith(f"(Flagged by the judge: {reason})")
    with project_ctx.Session() as db:
        assert db.query(GlossaryEntry).count() == 0
    assert job.summary["judge"]["flagged"] == 1 and job.summary["judge"]["accepted"] == 0


def test_a_name_reading_that_matches_the_character_is_accepted(project_ctx):
    def setup(db):
        seed_name(db)
        db.query(Proposal).one().payload = {**db.query(Proposal).one().payload, "english": "menoa"}

    run(project_ctx, [], PrepareRunner(by_kind()), judge_of(), setup=setup)
    assert proposals(project_ctx)["愛乃亜"].status == "accepted"


SAGISAWA = {"family_en": "Sagisawa", "given_en": "Arisa", "name_en": "Sagisawa Arisa", "aliases": ["有里咲", "鷺澤", "鷺澤有里咲", "ありさっち"]}


def seed_part(key, english, **character):
    def setup(db):
        add_character(db, "鷺澤 有里咲", **{**SAGISAWA, **character})
        glossary_proposal(db, key, english=english)

    return setup


def judged_part(ctx, key, english, verdict=None):
    verdicts = {key: verdict} if verdict else None
    run(ctx, [], PrepareRunner(by_kind()), judge_of(verdicts), setup=seed_part(key, english))
    return proposals(ctx)[key]


@pytest.mark.parametrize("key, english", [("有里咲", "Arisa"), ("鷺澤", "Sagisawa")])
def test_a_name_part_key_matching_its_part_is_accepted(project_ctx, key, english):
    assert judged_part(project_ctx, key, english).status == "accepted"


def test_a_full_name_in_either_order_is_accepted(project_ctx):
    verdict = {"text": "fine", "verdict": "edit", "english": "Arisa Sagisawa"}
    p = judged_part(project_ctx, "鷺澤有里咲", "Sagisawa Arisa", verdict)
    assert p.status == "accepted" and p.payload["english"] == "Arisa Sagisawa"


def test_a_given_name_key_with_another_reading_is_still_flagged(project_ctx):
    verdict = {"text": "fine", "verdict": "edit", "english": "Arisu"}
    p = judged_part(project_ctx, "有里咲", "Arisa", verdict)
    assert p.status == "flagged" and p.payload["judged"]["gate"] == prepare_judge.NAME_MISMATCH


def test_a_nickname_alias_edit_takes_the_sample_check(project_ctx):
    verdict = {"text": "fine", "verdict": "edit", "english": "Arisacchi"}
    p = judged_part(project_ctx, "ありさっち", "Arisa", verdict)
    assert p.status == "flagged" and p.payload["judged"]["gate"] == prepare_judge.UNBACKED_EDIT


def test_an_edit_that_only_reorders_the_words_is_backed(project_ctx):
    verdict = {"text": "fine", "verdict": "edit", "english": "Tokisaka Ichito"}
    run(project_ctx, [], PrepareRunner(by_kind()), judge_of({"常坂一登": verdict}),
        setup=lambda db: glossary_proposal(db, "常坂一登", english="Ichito Tokisaka"))
    p = proposals(project_ctx)["常坂一登"]
    assert p.status == "accepted" and p.payload["english"] == "Tokisaka Ichito"


def test_an_edited_english_found_in_no_sample_is_flagged(project_ctx):
    verdict = {"text": "better", "verdict": "edit", "english": "Hakarigoto"}
    job = run(
        project_ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}),
        judge_of({term(0): verdict}),
    )
    p = proposals(project_ctx)[term(0)]
    assert p.status == "flagged" and p.payload["judged"]["gate"] == "edited English appears in no translated sample"
    assert p.payload["judged"]["reason"] == "better" and p.note.endswith("(Flagged by the judge: edited English appears in no translated sample)")
    assert p.payload["english"] == "Hyouji"  # the proposal itself is left as the Scan wrote it
    assert job.summary["judge"]["flagged"] == 1 and job.summary["judge"]["edited"] == 0


def test_the_judge_flags_a_proposal(project_ctx):
    judge = judge_of({term(0): {"text": "two renderings fit", "verdict": "flag"}})
    job = run(project_ctx, translated_rows(0, "A tale"), scan({term(0): ("Hyouji", "fixed")}), judge)
    p = proposals(project_ctx)[term(0)]
    assert p.status == "flagged" and p.payload["judged"] == {
        "verdict": "flag", "reason": "two renderings fit", "runner": "judge", "suggest_asked": True,
    }
    assert p.note.endswith("(Flagged by the judge: two renderings fit)")
    assert job.summary["judge"] == {"asked": 1, "accepted": 0, "edited": 0, "flagged": 1, "failed": 0}


def test_a_failed_judge_call_leaves_proposals_pending(project_ctx):
    judge = PrepareRunner(lambda req: RunnerError("boom", reason="failed"))
    judge.name = "judge"
    job = run(project_ctx, translated_rows(0, "A tale"), scan({term(0): ("Hyouji", "fixed")}), judge)
    assert proposals(project_ctx)[term(0)].status == "pending" and job.status == "done"
    assert job.summary["judge"] == {"asked": 1, "accepted": 0, "edited": 0, "flagged": 0, "failed": 1}
    assert len(judge.requests) == 1  # one verdict, no second round
    with project_ctx.Session() as db:
        assert db.query(JobEvent).filter_by(kind="warning").count() == 1


@pytest.mark.parametrize(
    "answer",
    [{"text": "ok", "verdict": "maybe"}, {"text": "ok"}, {"text": "ok", "verdict": "edit", "english": "x" * 200}],
    ids=["unknown verdict", "no verdict", "unusable english"],
)
def test_an_unusable_verdict_leaves_the_proposal_pending(project_ctx, answer):
    job = run(
        project_ctx, translated_rows(0, "A tale"), scan({term(0): ("Hyouji", "fixed")}),
        judge_of({term(0): answer}),
    )
    assert proposals(project_ctx)[term(0)].status == "pending" and job.summary["judge"]["failed"] == 1


def test_a_missing_answer_for_one_number_leaves_only_that_proposal_pending(project_ctx):
    rows = translated_rows(0, "A tale") + translated_rows(1, "A tale")
    spec = {term(0): ("One", "fixed"), term(1): ("Two", "fixed")}
    judge = judge_of()
    answer = judge.answer
    judge.answer = lambda req: {n: r for n, r in answer(req).items() if n != 2}
    job = run(project_ctx, rows, scan(spec), judge)
    statuses = sorted(p.status for p in proposals(project_ctx).values())
    assert statuses == ["accepted", "pending"] and job.summary["judge"]["failed"] == 1


def test_old_pending_proposals_are_judged_and_accepted_ones_never_again(project_ctx):
    def setup(db):
        add_lines(db, [("file1.ks", "甲の話", "A Kou story")])
        glossary_proposal(db, "甲", english="Kou")
        glossary_proposal(db, "乙", english="Otsu").status = "accepted"
        glossary_proposal(db, "丙", english="Hei").status = "rejected"
        flagged = glossary_proposal(db, "丁", english="Tei")
        flagged.status = "flagged"
        flagged.payload = {**flagged.payload, "judged": {"verdict": "flag", "suggest_asked": True}}  # already asked

    judge = judge_of()
    job = run(project_ctx, [], PrepareRunner(by_kind()), judge, setup=setup)
    stored = proposals(project_ctx)
    assert {k: p.status for k, p in stored.items()} == {
        "甲": "accepted", "乙": "accepted", "丙": "rejected", "丁": "flagged",
    }
    assert len(judge.requests) == 1 and "甲" in judge.requests[0].user
    assert not any(k in judge.requests[0].user for k in "乙丙丁")
    assert "judged" not in stored["乙"].payload and job.summary["judge"]["asked"] == 1


def rescan(ctx, judge):
    return run_prepare_job(ctx, [], PrepareRunner(by_kind()), judge=judge)


def test_a_proposal_the_owner_rolled_back_is_not_judged_again(project_ctx):
    run(project_ctx, translated_rows(0, "A tale"), scan({term(0): ("Hyouji", "fixed")}), judge_of())
    with project_ctx.Session() as db:
        p = db.query(Proposal).filter_by(kind="glossary").one()
        rollback(db, p)
        db.commit()
    judge = judge_of()
    job = rescan(project_ctx, judge)
    assert judge.requests == [] and job.summary["judge"]["asked"] == 0
    assert proposals(project_ctx)[term(0)].status == "pending"
    with project_ctx.Session() as db:
        assert db.query(GlossaryEntry).count() == 0


def test_a_proposal_the_judge_flagged_and_the_owner_restored_is_not_judged_again(project_ctx):
    flagging = judge_of({term(0): {"text": "unsure", "verdict": "flag"}})
    run(project_ctx, translated_rows(0, "A tale"), scan({term(0): ("Hyouji", "fixed")}), flagging)
    with project_ctx.Session() as db:
        p = db.query(Proposal).filter_by(kind="glossary").one()
        reject(db, p)
        restore(db, p)
        db.commit()
    judge = judge_of()
    rescan(project_ctx, judge)
    assert judge.requests == [] and proposals(project_ctx)[term(0)].status == "pending"


def test_a_proposal_whose_judge_call_failed_is_asked_again_on_the_next_scan(project_ctx):
    failing = PrepareRunner(lambda req: RunnerError("boom", reason="failed"))
    failing.name = "judge"
    run(project_ctx, translated_rows(0, "A tale"), scan({term(0): ("Hyouji", "fixed")}), failing)
    judge = judge_of()
    rescan(project_ctx, judge)
    assert len(judge.requests) == 1 and proposals(project_ctx)[term(0)].status == "accepted"


def test_proposals_go_to_the_judge_ten_at_a_time(project_ctx):
    rows = [row for i in range(12) for row in translated_rows(i, "A tale")]
    spec = {term(i): (f"E{i}", "fixed") for i in range(12)}
    judge = judge_of()
    job = run(project_ctx, rows, scan(spec), judge)
    assert [len(r.line_ids) for r in judge.requests] == [10, 2]
    assert job.summary["judge"]["accepted"] == 12 and job.chunks_total == 2  # the scan's own batches, not the judge's


def test_a_request_over_the_budget_is_split_in_halves(project_ctx, monkeypatch):
    monkeypatch.setattr(prepare_judge, "over_budget", lambda req: len(req.line_ids) > 3)
    rows = [row for i in range(4) for row in translated_rows(i, "A tale")]
    judge = judge_of()
    job = run(project_ctx, rows, scan({term(i): (f"E{i}", "fixed") for i in range(4)}), judge)
    assert [len(r.line_ids) for r in judge.requests] == [2, 2] and job.summary["judge"]["accepted"] == 4


def test_a_single_proposal_over_the_budget_stays_pending(project_ctx, monkeypatch):
    monkeypatch.setattr(prepare_judge, "over_budget", lambda req: True)
    judge = judge_of()
    job = run(project_ctx, translated_rows(0, "A tale"), scan({term(0): ("Hyouji", "fixed")}), judge)
    assert judge.requests == [] and proposals(project_ctx)[term(0)].status == "pending"
    assert job.summary["judge"]["failed"] == 1


def test_a_character_name_stays_fixed_when_the_judge_edits_its_kind(project_ctx):
    def setup(db):
        seed_name(db)
        db.query(Proposal).one().payload = {**db.query(Proposal).one().payload, "english": "Menoa"}

    verdict = {"text": "a way of speaking", "verdict": "edit", "kind": "flexible"}
    run(project_ctx, [], PrepareRunner(by_kind()), judge_of({"愛乃亜": verdict}), setup=setup)
    with project_ctx.Session() as db:
        assert db.query(GlossaryEntry).one().kind == "fixed"


def test_a_stopped_job_is_not_judged(project_ctx):
    def glossary(req):
        stop_running(project_ctx)
        return {n: Reply("Hyouji", "why", {"category": "concept"}) for n in req.line_ids}

    judge = judge_of()
    job = run(project_ctx, translated_rows(0, "A tale"), PrepareRunner(by_kind(glossary=glossary)), judge)
    assert job.status == "cancelled" and judge.requests == []


def test_a_stop_during_the_judge_call_writes_nothing_of_that_batch(project_ctx):
    judge = judge_of()
    answer = judge.answer

    def stopping(req):
        stop_running(project_ctx)
        return answer(req)

    judge.answer = stopping
    run(project_ctx, translated_rows(0, "A tale"), scan({term(0): ("Hyouji", "fixed")}), judge)
    assert proposals(project_ctx)[term(0)].status == "pending"
    with project_ctx.Session() as db:
        assert db.query(GlossaryEntry).count() == 0


def test_without_a_judge_nothing_changes(project_ctx):
    job = run(project_ctx, translated_rows(0, "A tale"), scan({term(0): ("Hyouji", "fixed")}), None)
    p = proposals(project_ctx)[term(0)]
    assert p.status == "pending" and "judged" not in p.payload and "judge" not in job.summary
    with project_ctx.Session() as db:
        assert db.query(GlossaryEntry).count() == 0 and db.query(Job).count() == 1


def judge_events(ctx, kind="judged"):
    with ctx.Session() as db:
        return [(e.message, e.decision) for e in db.query(JobEvent).filter_by(kind=kind).order_by(JobEvent.id)]


def test_each_scan_verdict_is_a_decision_in_the_log(project_ctx):
    judge = judge_of({
        term(0): {"text": "a setting term", "verdict": "accept"},
        term(1): {"text": "the samples use it", "verdict": "edit", "english": "Hakarigoto"},
        term(2): {"text": "two renderings fit", "verdict": "flag"},
    })
    rows = translated_rows(0, "The Hyouji story") + translated_rows(1, "The Hakarigoto story") + translated_rows(2, "x")
    found = {term(0): ("Hyouji", "fixed"), term(1): ("Hyouji", "fixed"), term(2): ("Scheme", "fixed")}
    run(project_ctx, rows, scan(found), judge)

    assert judge_events(project_ctx) == [
        (f'Judge accepted "{term(0)}" as "Hyouji": a setting term', True),
        (f'Judge changed "{term(1)}" to "Hakarigoto" and accepted it: the samples use it', True),
        (f'Judge flagged "{term(2)}" ("Scheme") for you: two renderings fit', True),
    ]
    ((summary, decision),) = judge_events(project_ctx, "judge_summary")
    assert summary.startswith("Judge: 3 asked") and not decision


@pytest.mark.parametrize(("edits", "says"), [
    ({"kind": "flexible"}, 'Judge made "{t}" flexible and accepted it: why'),
    ({"english": "Hakarigoto", "kind": "flexible"}, 'Judge changed "{t}" to "Hakarigoto", made it flexible, and accepted it: why'),
    ({"entry_note": "Use it."}, 'Judge rewrote the note on "{t}" and accepted it: why'),
])
def test_the_log_says_what_the_judge_changed(project_ctx, edits, says):
    judge = judge_of({term(0): {"text": "why", "verdict": "edit", **edits}})
    run(project_ctx, translated_rows(0, "The Hakarigoto story"), scan({term(0): ("Hyouji", "fixed")}), judge)
    assert judge_events(project_ctx) == [(says.format(t=term(0)), True)]


def test_an_edit_that_only_changes_case_passes_the_gate(project_ctx):
    judge = judge_of({term(0): {"text": "match the samples", "verdict": "edit", "english": "the hyouji"}})
    run(project_ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}), judge)
    assert proposals(project_ctx)[term(0)].status == "accepted"


def test_a_gated_edit_keeps_the_english_the_judge_proposed(project_ctx):
    judge = judge_of({term(0): {"text": "better", "verdict": "edit", "english": "Scheme"}})
    run(project_ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}), judge)
    p = proposals(project_ctx)[term(0)]
    assert p.status == "flagged" and p.payload["judged"]["english"] == "Scheme"
    assert judge_events(project_ctx) == [(
        f'Judge flagged "{term(0)}" ("Hyouji") for you: it proposed "Scheme", but edited English appears in no '
        "translated sample (judge: better)", True)]


def test_the_judge_reply_is_counted_under_its_own_stage(project_ctx):
    job = run(project_ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}), judge_of())
    from app.translation.events import stage_figures
    with project_ctx.Session() as db:
        figures = stage_figures(db, job.id)
    assert figures["judge"]["calls"] == 1 and "prepare" in figures


def test_a_failed_judge_call_keeps_the_runner_detail(project_ctx):
    error = RunnerError("agy did not succeed: status 'ERROR'", reason="failed", detail="x" * 600)
    judge = PrepareRunner(lambda req: error)
    judge.name = "judge"
    run(project_ctx, translated_rows(0, "A tale"), scan({term(0): ("Hyouji", "fixed")}), judge)
    with project_ctx.Session() as db:
        (warning,) = db.query(JobEvent).filter_by(kind="warning").all()
        assert warning.data["detail"] == "x" * 600


def _failing_judge():
    judge = PrepareRunner(lambda req: RunnerError("boom", reason="failed"))
    judge.name = "judge"
    return judge


def test_the_fallback_settles_proposals_when_the_judge_call_fails(project_ctx):
    judge, fallback = _failing_judge(), judge_of({term(0): {"text": "a setting term", "verdict": "accept"}})
    fallback.name = "backup"
    job = run(project_ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}), judge,
              fallback=fallback)
    p = proposals(project_ctx)[term(0)]
    assert p.status == "accepted" and p.payload["judged"]["runner"] == "backup"
    assert len(judge.requests) == 1 and len(fallback.requests) == 1
    assert job.summary["judge"] == {"asked": 1, "accepted": 1, "edited": 0, "flagged": 0, "failed": 0}
    with project_ctx.Session() as db:
        (handoff,) = db.query(JobEvent).filter_by(kind="fallback").all()
        assert handoff.stage == "judge" and handoff.message == "judge failed (boom). Asking backup about 1 proposal"


def test_a_failing_judge_fallback_leaves_proposals_pending(project_ctx):
    fallback = _failing_judge()
    fallback.name = "backup"
    job = run(project_ctx, translated_rows(0, "A tale"), scan({term(0): ("Hyouji", "fixed")}), _failing_judge(),
              fallback=fallback)
    assert proposals(project_ctx)[term(0)].status == "pending" and job.summary["judge"]["failed"] == 1
    with project_ctx.Session() as db:
        (warning,) = db.query(JobEvent).filter_by(kind="warning").all()
        assert "fallback backup also failed" in warning.message


def test_the_scan_judge_is_not_asked_twice_when_it_is_the_fallback(project_ctx):
    judge = _failing_judge()
    run(project_ctx, translated_rows(0, "A tale"), scan({term(0): ("Hyouji", "fixed")}), judge, fallback=judge)
    assert len(judge.requests) == 1


def audit_row(term_, status):
    return Proposal(kind="audit", key=term_, status=status, payload={"english": f"E{term_}"}, note="")


def test_the_scan_never_proposes_an_audit_key(project_ctx):
    statuses = ("pending", "accepted", "rejected", "declined")

    def setup(db):
        db.add_all([audit_row(term(i), s) for i, s in enumerate(statuses)])

    runner = PrepareRunner(by_kind())
    rows = [("file1.ks", f"{term(i)}の話", "T") for i in range(4) for _ in range(5)]
    run_prepare_job(project_ctx, rows, runner, setup=setup)
    assert runner.requests == [] and proposals(project_ctx) == {}


def test_the_rescan_judge_does_not_judge_audit_proposals(project_ctx):
    run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), setup=lambda db: db.add(audit_row(term(0), "pending")))
    judge = judge_of()
    rescan(project_ctx, judge)
    assert judge.requests == []
    assert proposals(project_ctx, "audit")[term(0)].status == "pending"


def flagged_by(ctx, verdict, text="because"):
    run(ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}),
        judge_of({term(0): {"text": text, "verdict": "flag", **verdict}}))
    return proposals(ctx)[term(0)]


def test_a_flag_carries_the_judges_suggestion(project_ctx):
    p = flagged_by(project_ctx, {"english": "Mr. Boyfriend", "kind": "flexible", "category": "other"}, "drop the honorific")
    assert p.status == "flagged"
    assert p.payload["judged"]["suggest"] == {"english": "Mr. Boyfriend", "kind": "flexible", "category": "other"}
    assert p.payload["english"] == "Hyouji"
    with project_ctx.Session() as db:
        assert db.query(GlossaryEntry).count() == 0


def test_a_suggestion_with_unusable_english_is_dropped_but_the_flag_stays(project_ctx):
    p = flagged_by(project_ctx, {"english": "", "kind": "flexible"})
    assert p.status == "flagged" and "suggest" not in p.payload["judged"]


def test_a_suggestion_with_an_unknown_category_ignores_it(project_ctx):
    p = flagged_by(project_ctx, {"category": "weapon", "kind": "flexible"})
    assert p.payload["judged"]["suggest"] == {"kind": "flexible"}


def test_a_suggestion_equal_to_the_proposal_is_not_stored(project_ctx):
    p = flagged_by(project_ctx, {"english": "Hyouji", "kind": "fixed", "category": "concept"})
    assert p.status == "flagged" and "suggest" not in p.payload["judged"]


def test_a_gate_turned_edit_becomes_the_suggestion(project_ctx):
    verdict = {"text": "better", "verdict": "edit", "english": "Hakarigoto", "kind": "flexible"}
    run(project_ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}),
        judge_of({term(0): verdict}))
    judged = proposals(project_ctx)[term(0)].payload["judged"]
    assert judged["suggest"] == {"english": "Hakarigoto", "kind": "flexible"} and judged["english"] == "Hakarigoto"


def test_an_edit_may_change_the_category(project_ctx):
    judge = judge_of({term(0): {"text": "an item", "verdict": "edit", "category": "item"}})
    run(project_ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}), judge)
    assert proposals(project_ctx)[term(0)].status == "accepted"
    with project_ctx.Session() as db:
        assert db.query(GlossaryEntry).one().category == "item"


def test_the_flag_log_line_names_the_suggestion(project_ctx):
    flagged_by(project_ctx, {"english": "Mr. Boyfriend", "kind": "flexible"})
    assert judge_events(project_ctx) == [(
        f'Judge flagged "{term(0)}" ("Hyouji") for you: because (suggests "Mr. Boyfriend", flexible)', True)]


def test_the_edit_log_line_names_a_category_change(project_ctx):
    judge = judge_of({term(0): {"text": "why", "verdict": "edit", "category": "item"}})
    run(project_ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}), judge)
    ((message, _),) = judge_events(project_ctx)
    assert "category item" in message and "rewrote the note" not in message


def test_the_scan_prompt_lets_a_flag_suggest_fields():
    assert '"category"' in JUDGE_SCAN_SYSTEM and "A flag may also give the fields" in JUDGE_SCAN_SYSTEM


def test_an_empty_note_in_a_flag_suggestion_is_dropped(project_ctx):
    def glossary(req):  # the proposal carries a note, so "" would differ from it
        return {n: Reply("Hyouji", "why", {"category": "concept", "kind": "fixed", "entry_note": "Keep it."})
                for _, n in numbered(req).items()}

    judge = judge_of({term(0): {"text": "because", "verdict": "flag", "entry_note": "", "kind": "flexible"}})
    run(project_ctx, translated_rows(0, "The Hyouji story"), PrepareRunner(by_kind(glossary=glossary)), judge)
    p = proposals(project_ctx)[term(0)]
    assert p.payload["entry_note"] == "Keep it." and p.payload["judged"]["suggest"] == {"kind": "flexible"}


def test_the_scan_prompt_example_flags_only_what_the_judge_cannot_settle():
    assert '"text": "The style guide drops the honorific; no sample shows a rendering.", "verdict": "flag", "english": "Mr. Boyfriend"' in JUDGE_SCAN_SYSTEM
    assert "A way of speaking, not one thing." not in JUDGE_SCAN_SYSTEM


def old_flag(ctx):
    """A flag as written before the suggestion pass: the judge flagged it with no fields and never `suggest_asked`."""
    run(ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}),
        judge_of({term(0): {"text": "unsure", "verdict": "flag"}}))
    with ctx.Session() as db:
        p = db.query(Proposal).filter_by(kind="glossary").one()
        judged = {k: v for k, v in p.payload["judged"].items() if k != "suggest_asked"}
        p.payload = {**p.payload, "judged": judged}
        db.commit()
    return proposals(ctx)[term(0)]


def suggesting(**fields):
    return judge_of({term(0): {"text": "because", **fields}})


def test_an_old_flag_gets_a_suggestion_on_the_next_scan(project_ctx):
    before = old_flag(project_ctx)
    job = rescan(project_ctx, suggesting(verdict="flag", english="Mr. Boyfriend", kind="flexible"))
    p = proposals(project_ctx)[term(0)]
    assert p.status == "flagged" and p.payload["english"] == "Hyouji" and p.note == before.note
    assert p.payload["judged"] == {
        **before.payload["judged"], "suggest": {"english": "Mr. Boyfriend", "kind": "flexible"}, "suggest_asked": True,
    }
    assert p.payload["judged"]["reason"] == "unsure"
    assert job.summary["flag_suggest"] == {"asked": 1, "suggested": 1, "failed": 0}
    said = [m for m, _ in judge_events(project_ctx) if m.startswith("Judge suggests")]
    assert said == [f'Judge suggests for flagged "{term(0)}": "Mr. Boyfriend", flexible']
    summary = [m for m, _ in judge_events(project_ctx, "judge_summary") if m.startswith("Judge suggestions")]
    assert summary == ["Judge suggestions for flags: 1 asked, 1 suggested, 0 failed"]


def test_an_edit_reply_gives_a_suggestion_without_accepting(project_ctx):
    old_flag(project_ctx)
    rescan(project_ctx, suggesting(verdict="edit", english="Hakarigoto"))
    p = proposals(project_ctx)[term(0)]
    assert p.status == "flagged" and p.payload["judged"]["suggest"] == {"english": "Hakarigoto"}
    with project_ctx.Session() as db:
        assert db.query(GlossaryEntry).count() == 0


def test_an_accept_reply_marks_the_flag_asked_without_a_suggestion(project_ctx):
    old_flag(project_ctx)
    job = rescan(project_ctx, suggesting(verdict="accept"))
    p = proposals(project_ctx)[term(0)]
    assert p.status == "flagged" and p.payload["judged"]["suggest_asked"] is True and "suggest" not in p.payload["judged"]
    assert job.summary["flag_suggest"] == {"asked": 1, "suggested": 0, "failed": 0}


def test_a_failed_suggestion_call_leaves_the_flag_to_ask_again(project_ctx):
    before = old_flag(project_ctx)
    failing = PrepareRunner(lambda req: RunnerError("boom", reason="failed"))
    failing.name = "judge"
    job = rescan(project_ctx, failing)
    assert proposals(project_ctx)[term(0)].payload == before.payload
    assert job.summary["flag_suggest"] == {"asked": 1, "suggested": 0, "failed": 1}
    judge = suggesting(verdict="flag", kind="flexible")
    rescan(project_ctx, judge)
    assert len(judge.requests) == 1
    assert proposals(project_ctx)[term(0)].payload["judged"]["suggest"] == {"kind": "flexible"}


def test_an_unusable_suggestion_reply_is_not_marked_asked(project_ctx):
    before = old_flag(project_ctx)
    job = rescan(project_ctx, suggesting(verdict="maybe"))
    assert proposals(project_ctx)[term(0)].payload == before.payload and job.summary["flag_suggest"]["failed"] == 1


def test_a_flag_already_asked_is_not_asked_again(project_ctx):
    old_flag(project_ctx)
    rescan(project_ctx, suggesting(verdict="flag", kind="flexible"))
    judge = suggesting(verdict="flag", kind="fixed")
    rescan(project_ctx, judge)
    assert judge.requests == []
    assert proposals(project_ctx)[term(0)].payload["judged"]["suggest"] == {"kind": "flexible"}


def test_a_flag_the_judge_writes_is_not_asked_in_the_same_scan(project_ctx):
    judge = judge_of({term(0): {"text": "unsure", "verdict": "flag"}})
    job = run(project_ctx, translated_rows(0, "The Hyouji story"), scan({term(0): ("Hyouji", "fixed")}), judge)
    assert proposals(project_ctx)[term(0)].payload["judged"]["suggest_asked"] is True
    assert len(judge.requests) == 1 and "flag_suggest" not in job.summary


def test_no_judge_asks_nothing_about_flags(project_ctx):
    before = old_flag(project_ctx)
    job = rescan(project_ctx, None)
    assert proposals(project_ctx)[term(0)].payload == before.payload and "flag_suggest" not in job.summary


def test_a_flag_the_owner_settled_is_not_asked(project_ctx):
    old_flag(project_ctx)
    with project_ctx.Session() as db:
        reject(db, db.query(Proposal).filter_by(kind="glossary").one())
        db.commit()
    judge = suggesting(verdict="flag", kind="flexible")
    rescan(project_ctx, judge)
    assert judge.requests == []


def test_the_suggestion_pass_has_its_own_prompt(project_ctx):
    old_flag(project_ctx)
    judge = suggesting(verdict="flag", kind="flexible")
    rescan(project_ctx, judge)
    assert [r.system for r in judge.requests] == [JUDGE_SUGGEST_SYSTEM]
    assert JUDGE_SUGGEST_SYSTEM != JUDGE_SCAN_SYSTEM and "Reason:" in judge.requests[0].user


def test_the_suggestion_prompt_asks_for_fields_and_is_not_about_settling():
    assert "flagged for the owner" in JUDGE_SUGGEST_SYSTEM and '"entry_note"' in JUDGE_SUGGEST_SYSTEM
    assert "Prefer accept" not in JUDGE_SUGGEST_SYSTEM


@pytest.mark.parametrize("verdict", [{"verdict": "accept"}, {"verdict": "flag", "english": "Hyouji"}], ids=["accept", "same"])
def test_a_usable_answer_with_no_suggestion_is_logged(project_ctx, verdict):
    old_flag(project_ctx)
    rescan(project_ctx, suggesting(**verdict))
    said = [m for m, _ in judge_events(project_ctx) if m.startswith("Judge has no suggestion")]
    assert said == [f'Judge has no suggestion for flagged "{term(0)}": because']


def test_a_flag_with_no_judged_key_at_all_is_asked(project_ctx):
    old_flag(project_ctx)
    with project_ctx.Session() as db:
        p = db.query(Proposal).filter_by(kind="glossary").one()
        p.payload = {k: v for k, v in p.payload.items() if k != "judged"}
        db.commit()
    rescan(project_ctx, suggesting(verdict="flag", kind="flexible"))
    assert proposals(project_ctx)[term(0)].payload["judged"] == {"suggest": {"kind": "flexible"}, "suggest_asked": True}


def test_the_judge_prompts_list_person():
    line = '"person" is a person\'s name, name part, name with an honorific, or nickname; never a role or title such as 師匠 or 当主様.'
    for prompt in (JUDGE_SCAN_SYSTEM, JUDGE_SUGGEST_SYSTEM):
        assert prompt.count(line) == 1 and '"other" or "person"' in prompt


def test_judge_all_without_reset_adds_to_the_counts(project_ctx, monkeypatch):
    from collections import Counter
    from types import SimpleNamespace

    import app.translation.prepare as prepare

    with project_ctx.Session() as db:
        job = Job(stage="prepare", options={}, status="running")
        db.add(job)
        db.commit()
        job_id = job.id
    env = SimpleNamespace(ctx=project_ctx, job_id=job_id)

    def fake_batch(env_, judge_, ids, *, key, statuses, **_):
        assert statuses == ("flagged", "accepted")
        with project_ctx.Session() as db:
            prepare._add_judge_tally(db, env_, Counter(asked=len(ids)), key=key)
            db.commit()
        return True

    monkeypatch.setattr(prepare, "_judge_batch", fake_batch)
    judge = SimpleNamespace(name="judge")
    kw = dict(parts_for=None, settle_with=None, key="style_judge", statuses=("flagged", "accepted"))
    prepare._judge_all(env, judge, [1, 2, 3], **kw)
    prepare._judge_all(env, judge, [4, 5], reset=False, **kw)
    with project_ctx.Session() as db:
        summary = db.get(Job, job_id).summary
    assert summary["style_judge"]["asked"] == 5

    prepare._judge_all(env, judge, [6], **kw)  # the default still starts from zero
    with project_ctx.Session() as db:
        assert db.get(Job, job_id).summary["style_judge"]["asked"] == 1

    with project_ctx.Session() as db:  # reset=False on a job with no counts yet creates them
        job = db.get(Job, job_id)
        job.summary = {}
        db.commit()
    prepare._judge_all(env, judge, [], reset=False, **kw)
    with project_ctx.Session() as db:
        assert db.get(Job, job_id).summary["style_judge"]["asked"] == 0
