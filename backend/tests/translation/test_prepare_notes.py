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


def test_lines_that_used_a_wording_the_note_no_longer_gives_are_stopped_again(project_ctx):
    def setup(db):
        _seed()(db)
        db.query(Line).update({"status": "drafted", "qc_status": "warning"})

    run_prepare_job(project_ctx, ROWS, _notes("evening classes"), setup=setup)
    with project_ctx.Session() as db:
        db.query(GlossaryEntry).one().notes = "Use 'the school' for the building."
        db.commit()
    run_prepare_job(project_ctx, ROWS, _notes("the school"))
    with project_ctx.Session() as db:
        assert {line.qc_status for line in db.query(Line)} == {"warning"}


@pytest.mark.parametrize("fields", [{"kind": "fixed"}, {"notes": " "}])
def test_a_fixed_entry_or_an_empty_note_is_not_asked_about(project_ctx, fields):
    calls = []
    run_prepare_job(project_ctx, ROWS, _notes("evening classes", calls=calls), setup=_seed(**fields))
    assert calls == [] and _forms(project_ctx) == []


def test_a_failed_call_is_logged_and_asked_again_in_the_next_run(project_ctx):
    runner = PrepareRunner(lambda req: RunnerError("busy") if req.system == NOTE_SYSTEM else by_kind()(req))
    job = run_prepare_job(project_ctx, ROWS, runner, setup=_seed())
    assert job.status == "done" and _forms(project_ctx) == []
    assert f'Could not read the note of "{TERM}" (busy). The next Reference run asks again.' in _events(project_ctx, "warning")
    run_prepare_job(project_ctx, ROWS, _notes("evening classes"))
    assert [f[0] for f in _forms(project_ctx)] == ["evening classes"]


def test_the_fallback_reads_the_notes_the_reference_runner_could_not(project_ctx):
    runner = PrepareRunner(lambda req: RunnerError("refused") if req.system == NOTE_SYSTEM else by_kind()(req))
    fallback = _notes("evening classes")
    fallback.author, fallback.name = "api:spare", "spare"
    job = run_prepare_job(project_ctx, ROWS, runner, setup=_seed(), fallback=fallback)
    assert job.status == "done" and [f[0] for f in _forms(project_ctx)] == ["evening classes"]
    assert f'fake could not read the note of "{TERM}" (refused). Sending it to spare' in _events(project_ctx, "fallback")


def test_the_fallback_is_asked_when_the_reply_holds_nothing(project_ctx):
    runner = PrepareRunner(lambda req: {} if req.system == NOTE_SYSTEM else by_kind()(req))
    fallback = _notes("evening classes")
    fallback.author, fallback.name = "api:spare", "spare"
    run_prepare_job(project_ctx, ROWS, runner, setup=_seed(), fallback=fallback)
    assert [f[0] for f in _forms(project_ctx)] == ["evening classes"]


def _many(count):
    def setup(db):
        for i in range(count):
            db.add(GlossaryEntry(source_term=f"{TERM}{i}号", target_term=f"Night {i}", kind="flexible", notes=NOTE))

    return setup


def _refusing(calls, *terms):
    """Refuses every request that holds one of the terms, and answers the others."""

    def answer(req):
        if req.system != NOTE_SYSTEM:
            return by_kind()(req)
        calls.append(len(req.line_ids))
        if any(f" {term} = " in req.user for term in terms):
            return RunnerError("refused")
        return {n: Reply("ok", None, {"forms": [{"form": "evening classes", "when": ""}]}) for n in req.line_ids}

    return PrepareRunner(answer)


def test_one_refused_note_leaves_the_others_read(project_ctx):
    calls, refused = [], f"{TERM}30号"
    run_prepare_job(project_ctx, ROWS, _refusing(calls, refused), setup=_many(45))
    with project_ctx.Session() as db:
        assert [e.source_term for e in db.query(GlossaryEntry) if not e.notes_read] == [refused]
    assert calls == [20, *[1] * 20, 20, 5]
    warnings = _events(project_ctx, "warning")
    assert "Could not read 20 glossary notes (refused). Asking about them one at a time." in warnings
    assert f'Could not read the note of "{refused}" (refused). The next Reference run asks again.' in warnings


def test_the_step_ends_after_three_failed_calls_in_a_row(project_ctx):
    calls = []
    job = run_prepare_job(project_ctx, ROWS, _refusing(calls, *(f"{TERM}{i}号" for i in range(45))), setup=_many(45))
    assert job.status == "done" and calls == [20, 1, 1, 1]
    assert "Stopped reading glossary notes after several failed replies. The next Reference run asks again." in _events(project_ctx, "warning")


def test_notes_refused_before_do_not_keep_a_new_one_from_being_read(project_ctx):
    old = [f"{TERM}{i}号" for i in range(3)]
    run_prepare_job(project_ctx, ROWS, _refusing([], *old), setup=_many(3))
    with project_ctx.Session() as db:
        db.add(GlossaryEntry(source_term="夜間部", target_term="Night", kind="flexible", notes=NOTE))
        db.commit()
    run_prepare_job(project_ctx, ROWS, _refusing([], *old))
    with project_ctx.Session() as db:
        assert [e.source_term for e in db.query(GlossaryEntry) if e.notes_read] == ["夜間部"]


def test_when_the_fallback_fails_too_both_reasons_are_logged(project_ctx):
    def failing(name, reason):
        runner = PrepareRunner(lambda req: RunnerError(reason) if req.system == NOTE_SYSTEM else by_kind()(req))
        runner.author, runner.name = f"api:{name}", name
        return runner

    job = run_prepare_job(project_ctx, ROWS, failing("fake", "refused"), setup=_seed(), fallback=failing("spare", "busy"))
    assert job.status == "done" and _forms(project_ctx) == []
    reason = "refused; fallback spare also failed: busy"
    assert f'Could not read the note of "{TERM}" ({reason}). The next Reference run asks again.' in _events(project_ctx, "warning")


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


@pytest.mark.parametrize("change", ["fixed", "deleted"])
def test_an_entry_made_fixed_or_deleted_during_the_call_gets_no_wordings(project_ctx, change):
    def answer(req):
        if req.system != NOTE_SYSTEM:
            return by_kind()(req)
        with project_ctx.Session() as db:
            entry = db.query(GlossaryEntry).one()
            if change == "fixed":
                entry.kind = "fixed"
            else:
                db.delete(entry)
            db.commit()
        return {1: Reply("ok", None, {"forms": [{"form": "evening classes", "when": ""}]})}

    job = run_prepare_job(project_ctx, ROWS, PrepareRunner(answer), setup=_seed())
    assert job.status == "done" and _forms(project_ctx) == []


def test_an_entry_the_judge_accepts_in_this_run_is_read_too(project_ctx):
    def setup(db):
        glossary_proposal(db, TERM, english="night school", kind="flexible", entry_note=NOTE)

    judge = PrepareRunner(lambda req: {1: Reply("fine", None, {"verdict": "accept"})})
    run_prepare_job(project_ctx, ROWS, _notes("evening classes"), setup=setup, judge=judge)
    assert [f[0] for f in _forms(project_ctx)] == ["evening classes"]


def test_notes_are_asked_about_twenty_at_a_time(project_ctx):
    calls = []
    run_prepare_job(project_ctx, ROWS, _notes(calls=calls), setup=_many(21))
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
