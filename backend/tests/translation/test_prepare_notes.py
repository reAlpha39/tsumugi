"""The Reference run's last step: the wordings the glossary notes allow become listed wordings."""

import pytest

from app.db.models import GlossaryEntry, GlossaryForm, JobEvent, Line
from app.proposals import ProposalConflict, accept, rollback
from app.translation.note_forms import SYSTEM as NOTE_SYSTEM
from app.translation.runners import Reply, RunnerError
from tests.fakes import PrepareRunner
from tests.prepare_helpers import by_kind, glossary_proposal, run_prepare_job, stop_running

TERM = "夜学"
NOTE = "night school. Use 'evening classes' for the lessons, never 'cram school'."
ROWS = [("a.ks", f"{TERM}の話{i}", "She teaches evening classes.") for i in range(3)]


def _notes(*forms, calls=None):
    """Answers the note request with the same wordings for every entry."""

    def answer(req):
        if req.system != NOTE_SYSTEM:
            return by_kind()(req)
        if calls is not None:
            calls.append(req)
        return {n: Reply("ok", None, {"forms": [{"form": f, "when": "the lessons"} for f in forms]}) for n in req.line_ids}

    return PrepareRunner(answer)


def _seed(**fields):
    def setup(db):
        db.add(GlossaryEntry(**{"source_term": TERM, "target_term": "night school", "kind": "flexible", "notes": NOTE, **fields}))

    return setup


def _forms(ctx):
    with ctx.Session() as db:
        return [(f.text, f.when_note, f.status, f.origin) for f in db.query(GlossaryForm).order_by(GlossaryForm.id)]


def _events(ctx, kind):
    with ctx.Session() as db:
        return [e.message for e in db.query(JobEvent).filter_by(kind=kind)]


def test_the_wordings_a_note_allows_are_listed_and_the_lines_checked_again(project_ctx):
    def setup(db):
        _seed()(db)
        db.query(Line).update({"status": "drafted", "qc_status": "warning"})

    job = run_prepare_job(project_ctx, ROWS, _notes("evening classes", "cram school"), setup=setup)
    assert job.status == "done" and job.summary["step"] == {"kind": "notes", "runner": "fake", "count": 1}
    assert _forms(project_ctx) == [("evening classes", "the lessons", "listed", "note")]
    assert f'Listed for "{TERM}", from its note: evening classes' in _events(project_ctx, "info")
    with project_ctx.Session() as db:
        assert {(line.status, line.qc_status) for line in db.query(Line)} == {("drafted", "clean")}


def test_a_note_is_read_once_and_a_removed_wording_stays_removed(project_ctx):
    calls = []
    runner = _notes("evening classes", calls=calls)
    run_prepare_job(project_ctx, ROWS, runner, setup=_seed())
    with project_ctx.Session() as db:
        db.query(GlossaryForm).delete()
        db.commit()
    run_prepare_job(project_ctx, ROWS, runner)
    assert len(calls) == 1 and _forms(project_ctx) == []


def test_a_changed_note_is_read_again_and_its_wordings_replace_the_old_ones(project_ctx):
    run_prepare_job(project_ctx, ROWS, _notes("evening classes"), setup=_seed())
    with project_ctx.Session() as db:
        entry = db.query(GlossaryEntry).one()
        entry.notes = "Use 'the school' for the building."
        db.add(GlossaryForm(entry_id=entry.id, text="college", status="listed", origin="owner"))
        db.commit()
    run_prepare_job(project_ctx, ROWS, _notes("the school", "evening classes"))
    assert [(f[0], f[3]) for f in _forms(project_ctx)] == [("college", "owner"), ("the school", "note")]


@pytest.mark.parametrize("fields", [{"kind": "fixed"}, {"notes": " "}])
def test_a_fixed_entry_or_an_empty_note_is_not_asked_about(project_ctx, fields):
    calls = []
    run_prepare_job(project_ctx, ROWS, _notes("evening classes", calls=calls), setup=_seed(**fields))
    assert calls == [] and _forms(project_ctx) == []


def test_a_failed_call_is_logged_and_asked_again_in_the_next_run(project_ctx):
    runner = PrepareRunner(lambda req: RunnerError("busy") if req.system == NOTE_SYSTEM else by_kind()(req))
    job = run_prepare_job(project_ctx, ROWS, runner, setup=_seed())
    assert job.status == "done" and _forms(project_ctx) == []
    assert "Could not read 1 glossary note (busy). The next Reference run asks again." in _events(project_ctx, "warning")
    run_prepare_job(project_ctx, ROWS, _notes("evening classes"))
    assert [f[0] for f in _forms(project_ctx)] == ["evening classes"]


def test_the_fallback_reads_the_notes_the_reference_runner_could_not(project_ctx):
    runner = PrepareRunner(lambda req: RunnerError("refused") if req.system == NOTE_SYSTEM else by_kind()(req))
    fallback = _notes("evening classes")
    fallback.author, fallback.name = "api:spare", "spare"
    job = run_prepare_job(project_ctx, ROWS, runner, setup=_seed(), fallback=fallback)
    assert job.status == "done" and [f[0] for f in _forms(project_ctx)] == ["evening classes"]
    assert "fake could not read 1 glossary note (refused). Sending it to spare" in _events(project_ctx, "fallback")


def test_when_the_fallback_fails_too_both_reasons_are_logged(project_ctx):
    def failing(name, reason):
        runner = PrepareRunner(lambda req: RunnerError(reason) if req.system == NOTE_SYSTEM else by_kind()(req))
        runner.author, runner.name = f"api:{name}", name
        return runner

    job = run_prepare_job(project_ctx, ROWS, failing("fake", "refused"), setup=_seed(), fallback=failing("spare", "busy"))
    assert job.status == "done" and _forms(project_ctx) == []
    reason = "refused; fallback spare also failed: busy"
    assert f"Could not read 1 glossary note ({reason}). The next Reference run asks again." in _events(project_ctx, "warning")


def test_an_unusable_answer_is_asked_again_and_an_empty_one_is_not(project_ctx):
    def answers(extra):
        return PrepareRunner(lambda req: {1: Reply("ok", None, extra)} if req.system == NOTE_SYSTEM else by_kind()(req))

    run_prepare_job(project_ctx, ROWS, answers({}), setup=_seed())
    calls = []
    run_prepare_job(project_ctx, ROWS, answers({"forms": []}))
    run_prepare_job(project_ctx, ROWS, _notes("evening classes", calls=calls))
    assert calls == [] and _forms(project_ctx) == []


def test_a_stop_during_the_call_writes_nothing(project_ctx):
    def answer(req):
        if req.system != NOTE_SYSTEM:
            return by_kind()(req)
        stop_running(project_ctx)
        return {1: Reply("ok", None, {"forms": [{"form": "evening classes", "when": ""}]})}

    job = run_prepare_job(project_ctx, ROWS, PrepareRunner(answer), setup=_seed())
    assert job.status == "cancelled" and _forms(project_ctx) == []


def test_a_note_changed_during_the_call_is_left_for_the_next_run(project_ctx):
    def answer(req):
        if req.system != NOTE_SYSTEM:
            return by_kind()(req)
        with project_ctx.Session() as db:
            db.query(GlossaryEntry).one().notes = "Use 'evening classes' never."
            db.commit()
        return {1: Reply("ok", None, {"forms": [{"form": "evening classes", "when": ""}]})}

    run_prepare_job(project_ctx, ROWS, PrepareRunner(answer), setup=_seed())
    assert _forms(project_ctx) == []
    with project_ctx.Session() as db:
        assert db.query(GlossaryEntry).one().notes_read == ""


def test_an_entry_the_judge_accepts_in_this_run_is_read_too(project_ctx):
    def setup(db):
        glossary_proposal(db, TERM, english="night school", kind="flexible", entry_note=NOTE)

    judge = PrepareRunner(lambda req: {1: Reply("fine", None, {"verdict": "accept"})})
    run_prepare_job(project_ctx, ROWS, _notes("evening classes"), setup=setup, judge=judge)
    assert [f[0] for f in _forms(project_ctx)] == ["evening classes"]


def test_notes_are_asked_about_twenty_at_a_time(project_ctx):
    calls = []

    def setup(db):
        for i in range(21):
            db.add(GlossaryEntry(source_term=f"{TERM}{i}号", target_term=f"Night {i}", kind="flexible", notes=NOTE))

    run_prepare_job(project_ctx, ROWS, _notes(calls=calls), setup=setup)
    assert [len(c.line_ids) for c in calls] == [20, 1]


@pytest.mark.parametrize("kind", ["glossary", "audit"])
def test_a_wording_from_the_note_does_not_block_roll_back(project_ctx, kind):
    with project_ctx.Session() as db:
        prop = glossary_proposal(db, TERM, english="night school", kind="flexible", entry_note=NOTE)
        prop.kind = kind
        accept(db, prop)
        entry = db.query(GlossaryEntry).one()
        db.add(GlossaryForm(entry_id=entry.id, text="evening classes", status="listed", origin="note"))
        db.flush()
        rollback(db, prop)
        assert db.query(GlossaryEntry).count() == 0 and db.query(GlossaryForm).count() == 0


def test_an_owners_wording_still_blocks_roll_back(project_ctx):
    with project_ctx.Session() as db:
        prop = glossary_proposal(db, TERM, english="night school", kind="flexible", entry_note=NOTE)
        accept(db, prop)
        db.add(GlossaryForm(entry_id=db.query(GlossaryEntry).one().id, text="college", status="listed", origin="owner"))
        db.flush()
        with pytest.raises(ProposalConflict):
            rollback(db, prop)
