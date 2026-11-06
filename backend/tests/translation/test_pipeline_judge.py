import threading

import pytest

from app.db.models import AiResponse, GlossaryEntry, GlossaryForm, Job, JobEvent, Line, ScriptFile, TermNote
from app.glossary_forms import FORM_CAP
from app.translation import pipeline
from app.translation.events import stage_figures
from app.translation.pipeline import run_job, run_pipeline
from app.translation.runners import Reply, RunnerError, RunnerResult
from tests.fakes import FakeEscalateRunner, FakeFluencyRunner, FakeReviewRunner, FakeRunner

SOURCE = "あたしは来た"
MAIN = "Atashi-chan-sama"
BASELINE = f"{MAIN} is here!"
OPTION_TEXT = "The great me is here"
FORM = "the great me"
PICK_ADD = {"pick": 1, "action": "add", "when_note": "boasting", "reason": "she is boasting"}
FLAG = {"stage": "fluency", "author": "x", "note": "odd", "created_at": "2026-01-01T00:00:00Z"}


class FakeJudgeRunner:
    """Answers each asked line id with its verdict (a dict by line id, or one dict for every line); records requests."""

    author, name, model, max_concurrency, chunk_size = "api:fake-judge", "fake-judge", "fake-judge-model", 2, 30

    def __init__(self, verdict=None, *, by_line=None, fail=False, drop=(), on_call=None):
        self.verdict, self.by_line, self.fail, self.drop, self.on_call = verdict, by_line or {}, fail, set(drop), on_call
        self.requests = []

    def translate(self, req, on_retry=None):
        self.requests.append(req)
        if self.on_call:
            self.on_call()
        if self.fail:
            raise RunnerError("judge down", reason="failed")
        replies = {}
        for line_id in req.line_ids:
            verdict = dict(self.by_line.get(line_id, self.verdict))
            if line_id not in self.drop:
                replies[line_id] = Reply(verdict.pop("reason", ""), None, extra={"verdict": verdict})
        return RunnerResult(replies, 50, 10, 3, self.model)


def _ask(entry_id, text=OPTION_TEXT, form=FORM):
    return {"entry": entry_id, "options": [{"text": text, "form": form, "reason": "it boasts"}]}


def _world(ctx, *, files=1, kind="flexible", listed=(), status="drafted", flags=None):
    """One flexible entry (main form only unless `listed`) and `files` one-line files holding a drafted line."""
    with ctx.Session() as db:
        entry = GlossaryEntry(source_term="あたし", target_term=MAIN, kind=kind)
        db.add(entry)
        db.flush()
        for text in listed:
            db.add(GlossaryForm(entry_id=entry.id, text=text, status="listed", origin="owner"))
        ids = []
        for i in range(files):
            script = ScriptFile(relative_path=f"judge/f{i}.ks", source_sha256="x")
            db.add(script)
            db.flush()
            line = Line(file_id=script.id, ordinal=0, line_type="narration", source_raw=SOURCE, source_hash=f"j{i}",
                        status=status, translation=f"{MAIN} is here", flags=flags or [])
            db.add(line)
            db.flush()
            ids.append(line.id)
        db.commit()
        return entry.id, ids


def _go(ctx, make_job_ctx, runner, judge, stage, **options):
    job_id = make_job_ctx(ctx, stage=stage, options={f"{stage}_again": True, **options})
    outcome = run_job(ctx, job_id, runner, stage=stage, judge=judge,
                      judge_gate=threading.Semaphore(2) if judge else None)
    return job_id, outcome


def _fluency(ids, entry_id, **extra):
    return FakeFluencyRunner({i: {"action": "rewrite", "text": BASELINE, "note": "smoother",
                                  "ask": _ask(entry_id), **extra} for i in ids})


def _forms(ctx, entry_id, *statuses):
    with ctx.Session() as db:
        return db.query(GlossaryForm).filter(GlossaryForm.entry_id == entry_id,
                                             GlossaryForm.status.in_(statuses or ("listed", "pending", "suggested", "flagged"))).all()


def _judge_rows(ctx):
    with ctx.Session() as db:
        return db.query(AiResponse).filter_by(stage="judge").order_by(AiResponse.id).all()


def _translation(ctx, line_id):
    with ctx.Session() as db:
        return db.get(Line, line_id).translation


def _summary(ctx, job_id):
    with ctx.Session() as db:
        return db.get(Job, job_id).summary


def test_a_picked_option_is_saved_and_its_form_listed(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    judge = FakeJudgeRunner(PICK_ADD)

    job_id, outcome = _go(ctx, make_job_ctx, _fluency([line_id], entry_id), judge, "fluency")

    assert outcome == "done" and len(judge.requests) == 1
    assert _translation(ctx, line_id) == OPTION_TEXT
    (form,) = _forms(ctx, entry_id, "listed")
    assert (form.text, form.origin, form.when_note) == (FORM, "judge", "boasting")
    with ctx.Session() as db:
        line = db.get(Line, line_id)
        assert not line.qc_issues and not line.flags
        assert stage_figures(db, job_id)["judge"]["calls"] == 1  # the judge's reply is booked under its own stage
        (tally,) = db.query(JobEvent).filter_by(job_id=job_id, kind="judge_summary").all()
        assert not tally.decision and tally.message.startswith("Judge: 1 asked")
    summary = _summary(ctx, job_id)["judge"]
    assert (summary["asked"], summary["picked"], summary["added"], summary["baseline"], summary["failed"]) == (1, 1, 1, 0, 0)
    (row,) = _judge_rows(ctx)
    assert row.action == "picked" and row.line_id == line_id
    assert "she is boasting" in row.note and BASELINE in row.note and OPTION_TEXT in row.note


def test_baseline_when_the_judge_keeps_it(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    verdict = {"pick": 0, "action": "suggest", "suggestion": "the great me", "reason": "once is not a pattern"}

    job_id, _ = _go(ctx, make_job_ctx, _fluency([line_id], entry_id), FakeJudgeRunner(verdict), "fluency")

    assert _translation(ctx, line_id) == BASELINE
    (hint,) = _forms(ctx, entry_id, "suggested")
    assert hint.text == FORM and not _forms(ctx, entry_id, "listed")
    assert _judge_rows(ctx)[0].action == "baseline"
    summary = _summary(ctx, job_id)["judge"]
    assert (summary["baseline"], summary["picked"], summary["suggested"]) == (1, 0, 1)
    ((message, _, _),) = _verdict_events(ctx, job_id)
    assert message == f'Judge kept the baseline for #{line_id} (あたし): once is not a pattern; hint for you: "{FORM}"'


@pytest.mark.parametrize("how", ["raises", "no entry for the line", "unusable"])
def test_a_failing_judge_saves_the_baseline_and_changes_nothing(ctx_with_lines, make_job_ctx, how):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    judge = {
        "raises": FakeJudgeRunner(PICK_ADD, fail=True),
        "no entry for the line": FakeJudgeRunner(PICK_ADD, drop=[line_id]),
        "unusable": FakeJudgeRunner({"pick": 7, "action": "add", "when_note": "x", "reason": "r"}),
    }[how]

    job_id, outcome = _go(ctx, make_job_ctx, _fluency([line_id], entry_id), judge, "fluency")

    assert outcome == "done"
    assert _translation(ctx, line_id) == BASELINE
    assert not _forms(ctx, entry_id)
    (row,) = _judge_rows(ctx)
    assert row.action == "failed" and BASELINE in row.note
    assert _summary(ctx, job_id)["judge"]["failed"] == 1


def test_a_refused_write_saves_the_baseline_and_flags_the_entry(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx, listed=[f"form {n}" for n in range(FORM_CAP - 1)])

    job_id, _ = _go(ctx, make_job_ctx, _fluency([line_id], entry_id), FakeJudgeRunner(PICK_ADD), "fluency")

    assert _translation(ctx, line_id) == BASELINE
    assert len(_forms(ctx, entry_id, "listed")) == FORM_CAP - 1
    (flagged,) = _forms(ctx, entry_id, "flagged")
    assert flagged.text == FORM
    (row,) = _judge_rows(ctx)
    assert row.action == "baseline" and "4 forms" in row.note
    summary = _summary(ctx, job_id)["judge"]
    assert (summary["flagged"], summary["baseline"], summary["picked"]) == (1, 1, 0)


def test_two_files_rule_on_the_same_entry(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, ids = _world(ctx, files=2)

    job_id, _ = _go(ctx, make_job_ctx, _fluency(ids, entry_id), FakeJudgeRunner(PICK_ADD), "fluency")

    assert [_translation(ctx, i) for i in ids] == [OPTION_TEXT, OPTION_TEXT]
    assert len(_forms(ctx, entry_id, "listed")) == 1
    assert _summary(ctx, job_id)["judge"]["picked"] == 2


def test_judge_off_ignores_asks(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)

    job_id, _ = _go(ctx, make_job_ctx, _fluency([line_id], entry_id), None, "fluency")

    assert _translation(ctx, line_id) == BASELINE
    assert not _forms(ctx, entry_id) and not _judge_rows(ctx)
    assert "judge" not in _summary(ctx, job_id)


def test_with_the_judge_on_new_form_is_ignored(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    with ctx.Session() as db:
        db.add(TermNote(entry_id=entry_id, line_id=line_id, note="boasting"))  # the Draft note that backed part 1's form
        db.commit()
    new_form = {"entry": entry_id, "form": FORM, "reason": "a boast"}
    runner = FakeFluencyRunner({line_id: {"action": "rewrite", "text": OPTION_TEXT, "note": "n", "new_form": new_form}})
    judge = FakeJudgeRunner(PICK_ADD)

    _go(ctx, make_job_ctx, runner, judge, "fluency")

    assert not judge.requests and not _forms(ctx, entry_id)  # no pending form either: only the judge lists a form
    with ctx.Session() as db:
        assert db.get(Line, line_id).flags  # the rewrite dropped the main form, so the guard flagged it as before


def test_without_the_judge_new_form_is_pending_as_before(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    with ctx.Session() as db:
        db.add(TermNote(entry_id=entry_id, line_id=line_id, note="boasting"))
        db.commit()
    new_form = {"entry": entry_id, "form": FORM, "reason": "a boast"}
    runner = FakeFluencyRunner({line_id: {"action": "rewrite", "text": OPTION_TEXT, "note": "n", "new_form": new_form}})

    _go(ctx, make_job_ctx, runner, None, "fluency")

    assert [f.status for f in _forms(ctx, entry_id)] == ["pending"]


def test_review_asks_within_listed_forms(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx, listed=[FORM])
    runner = FakeReviewRunner({line_id: {"action": "keep", "note": "fine", "ask": _ask(entry_id)}})

    job_id, _ = _go(ctx, make_job_ctx, runner, FakeJudgeRunner(PICK_ADD), "review")

    assert _translation(ctx, line_id) == OPTION_TEXT
    assert len(_forms(ctx, entry_id)) == 1  # `add` of an already listed form writes nothing
    (row,) = _judge_rows(ctx)
    assert row.action == "picked"
    summary = _summary(ctx, job_id)["judge"]
    assert (summary["picked"], summary["added"], summary["made_flexible"]) == (1, 0, 0)  # nothing was added


def test_review_ask_with_an_unlisted_form_is_never_asked(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx, listed=["something else"])
    runner = FakeReviewRunner({line_id: {"action": "keep", "note": "fine", "ask": _ask(entry_id)}})
    judge = FakeJudgeRunner(PICK_ADD)

    _go(ctx, make_job_ctx, runner, judge, "review")

    assert not judge.requests and _translation(ctx, line_id) == f"{MAIN} is here"


def test_escalate_asks_for_its_line(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx, flags=[FLAG])
    runner = FakeEscalateRunner({line_id: {"action": "keep", "ask": _ask(entry_id)}})

    job_id, _ = _go(ctx, make_job_ctx, runner, FakeJudgeRunner(PICK_ADD), "escalate")

    assert _translation(ctx, line_id) == OPTION_TEXT
    assert [f.origin for f in _forms(ctx, entry_id, "listed")] == ["judge"]
    with ctx.Session() as db:
        assert not db.get(Line, line_id).flags  # a rewrite with a note clears the agent's flag, as before
    assert _summary(ctx, job_id)["judge"]["picked"] == 1


def test_a_human_approved_line_is_never_written_by_a_verdict(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)

    def approve():
        with ctx.Session() as db:
            line = db.get(Line, line_id)
            line.status, line.translation = "approved", "Hand written"
            db.commit()

    job_id, _ = _go(ctx, make_job_ctx, _fluency([line_id], entry_id), FakeJudgeRunner(PICK_ADD, on_call=approve), "fluency")

    with ctx.Session() as db:
        line = db.get(Line, line_id)
        assert (line.status, line.translation) == ("approved", "Hand written")
    assert not _forms(ctx, entry_id)  # nothing was written for a line a person took over
    (row,) = _judge_rows(ctx)
    assert row.action == "baseline" and "changed" in row.note


def test_a_stopped_run_does_not_call_the_judge(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    judge = FakeJudgeRunner(PICK_ADD)
    runner = _fluency([line_id], entry_id)
    real = runner.translate
    job = {}

    def stop_then_answer(req, on_retry=None):
        result = real(req, on_retry)
        with ctx.Session() as db:
            db.get(Job, job["id"]).status = "cancelled"
            db.commit()
        return result

    runner.translate = stop_then_answer
    job["id"] = make_job_ctx(ctx, stage="fluency", options={"fluency_again": True})
    run_job(ctx, job["id"], runner, stage="fluency", judge=judge, judge_gate=threading.Semaphore(1))

    assert not judge.requests and not _forms(ctx, entry_id)
    assert _judge_rows(ctx)[0].action == "failed"


def test_a_too_long_judge_request_counts_as_a_failed_call(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    judge = FakeJudgeRunner(PICK_ADD)
    monkeypatch.setattr(pipeline, "over_budget", lambda request: True)

    _go(ctx, make_job_ctx, _fluency([line_id], entry_id), judge, "fluency")

    assert not judge.requests and _translation(ctx, line_id) == BASELINE
    (row,) = _judge_rows(ctx)
    assert row.action == "failed" and "too long" in row.note


def test_the_judge_reaches_only_the_asking_stages(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    seen = []
    real = pipeline._start

    def start(*args, **kwargs):
        result = real(*args, **kwargs)
        seen.append(result[0])
        return result

    monkeypatch.setattr(pipeline, "_start", start)
    judge = FakeJudgeRunner(PICK_ADD)

    run_pipeline(
        ctx,
        make_job_ctx(ctx, stage="draft", options={"pipeline": True}),
        FakeRunner(),
        review_runner=FakeReviewRunner(),
        fluency_runner=FakeFluencyRunner(),
        escalate_runner=FakeEscalateRunner(),
        judge_runner=judge,
    )

    by_stage = {run.stage: run.judge for run in seen}
    assert {"draft", "review", "fluency", "escalate"} <= by_stage.keys()
    assert by_stage["draft"] is None
    assert by_stage["review"] is by_stage["fluency"] is by_stage["escalate"] is judge
    assert all(run.judge is None for run in seen if run.stage in ("draft", "autofix"))
    assert len({id(run.judge_gate) for run in seen if run.judge}) == 1


def test_a_re_review_never_asks_the_judge(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx, listed=[FORM])
    job_id = make_job_ctx(ctx, stage="review", options={"review_again": True})
    with ctx.Session() as db:  # the line was repaired in this job, which is what a re-review selects
        db.add(AiResponse(line_id=line_id, job_id=job_id, stage="fluency", author="a", action="rewrote"))
        db.commit()
    runner = FakeReviewRunner({line_id: {"action": "keep", "note": "fine", "ask": _ask(entry_id)}})
    judge = FakeJudgeRunner(PICK_ADD)

    run_job(ctx, job_id, runner, stage="review", repairs_only=True, judge=judge, judge_gate=threading.Semaphore(1))

    assert len(runner.requests) == 1  # the re-review did run
    assert not judge.requests and not _judge_rows(ctx)
    assert _translation(ctx, line_id) == f"{MAIN} is here" and len(_forms(ctx, entry_id)) == 1
    assert "judge" not in _summary(ctx, job_id)


def test_a_refusal_that_wrote_no_flag_row_is_not_counted_as_flagged(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx, kind="fixed")  # `add` on a fixed entry is refused without a flag row

    job_id, _ = _go(ctx, make_job_ctx, _fluency([line_id], entry_id), FakeJudgeRunner(PICK_ADD), "fluency")

    assert _translation(ctx, line_id) == BASELINE and not _forms(ctx, entry_id)
    summary = _summary(ctx, job_id)["judge"]
    assert (summary["flagged"], summary["baseline"], summary["picked"]) == (0, 1, 0)
    assert "fixed" in _judge_rows(ctx)[0].note


def test_a_suggestion_of_a_known_hint_is_not_counted_as_suggested(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    with ctx.Session() as db:
        db.add(GlossaryForm(entry_id=entry_id, text=FORM, status="suggested", origin="judge"))
        db.commit()
    verdict = {"pick": 0, "action": "suggest", "suggestion": "THE GREAT ME", "reason": "again"}

    job_id, _ = _go(ctx, make_job_ctx, _fluency([line_id], entry_id), FakeJudgeRunner(verdict), "fluency")

    assert len(_forms(ctx, entry_id, "suggested")) == 1
    assert _summary(ctx, job_id)["judge"]["suggested"] == 0


def test_a_translation_changed_while_the_line_stays_drafted_gets_the_baseline(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)

    def edit_text():
        with ctx.Session() as db:
            db.get(Line, line_id).translation = "Edited meanwhile"  # still drafted
            db.commit()

    _go(ctx, make_job_ctx, _fluency([line_id], entry_id), FakeJudgeRunner(PICK_ADD, on_call=edit_text), "fluency")

    assert _translation(ctx, line_id) == "Edited meanwhile"
    assert not _forms(ctx, entry_id)
    (row,) = _judge_rows(ctx)
    assert row.action == "baseline" and "changed" in row.note


def test_the_stage_prompt_invites_an_ask_only_while_the_judge_is_on(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    on, off = _fluency([line_id], entry_id), _fluency([line_id], entry_id)

    _go(ctx, make_job_ctx, on, FakeJudgeRunner(PICK_ADD), "fluency")
    _go(ctx, make_job_ctx, off, None, "fluency")

    assert '"ask": {"entry": <id>' in on.requests[0].user and 'Include optional "new_form"' not in on.requests[0].user
    assert 'Include optional "new_form"' in off.requests[0].user and '"ask"' not in off.requests[0].user


def test_a_re_review_prompt_never_invites_an_ask(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx, listed=[FORM])
    job_id = make_job_ctx(ctx, stage="review", options={"review_again": True})
    with ctx.Session() as db:
        db.add(AiResponse(line_id=line_id, job_id=job_id, stage="fluency", author="a", action="rewrote"))
        db.commit()
    repair, first = FakeReviewRunner({line_id: {"action": "keep", "note": "fine"}}), FakeReviewRunner({line_id: {"action": "keep", "note": "fine"}})

    run_job(ctx, job_id, repair, stage="review", repairs_only=True, judge=FakeJudgeRunner(PICK_ADD), judge_gate=threading.Semaphore(1))
    _go(ctx, make_job_ctx, first, FakeJudgeRunner(PICK_ADD), "review")

    assert repair.requests and '"ask"' not in repair.requests[0].user
    assert '"ask"' in first.requests[0].user


def _verdict_events(ctx, job_id):
    with ctx.Session() as db:
        return [(e.message, e.line_ids, e.decision)
                for e in db.query(JobEvent).filter_by(job_id=job_id, kind="judged").order_by(JobEvent.id)]


def test_each_verdict_is_a_decision_in_the_log(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (picked, kept) = _world(ctx, files=2)
    judge = FakeJudgeRunner(by_line={
        picked: PICK_ADD,
        kept: {"pick": 0, "action": "none", "reason": "the boast fits the main form"},
    })

    job_id, _ = _go(ctx, make_job_ctx, _fluency([picked, kept], entry_id), judge, "fluency")

    events = {line_ids[0]: (message, decision) for message, line_ids, decision in _verdict_events(ctx, job_id)}
    assert events[picked] == (
        f'Judge picked "{FORM}" for #{picked} (あたし, form added): she is boasting', True)
    assert events[kept] == (f"Judge kept the baseline for #{kept} (あたし): the boast fits the main form", True)


def test_a_refused_pick_and_a_failed_call_say_so_in_the_log(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx, listed=[f"form {n}" for n in range(FORM_CAP - 1)])

    job_id, _ = _go(ctx, make_job_ctx, _fluency([line_id], entry_id), FakeJudgeRunner(PICK_ADD), "fluency")

    ((message, _, _),) = _verdict_events(ctx, job_id)
    assert message == (f"Judge picked a form for #{line_id} (あたし), refused: entry already has 4 forms, "
                       "flagged for you; the baseline is kept")

    ctx2_entry, (other,) = entry_id, [line_id]
    job_id, _ = _go(ctx, make_job_ctx, _fluency([other], ctx2_entry), FakeJudgeRunner(PICK_ADD, fail=True), "fluency")
    ((message, _, _),) = _verdict_events(ctx, job_id)
    assert message.startswith(f"Judge could not rule on #{other} (あたし): Judge failed")


class FallbackJudgeRunner(FakeJudgeRunner):
    author, name, model = "api:fallback-judge", "fallback-judge", "fallback-judge-model"


def _go_with_fallback(ctx, make_job_ctx, runner, judge, fallback, stage="fluency"):
    job_id = make_job_ctx(ctx, stage=stage, options={f"{stage}_again": True})
    outcome = run_job(ctx, job_id, runner, stage=stage, judge=judge, judge_gate=threading.Semaphore(2),
                      fallback=fallback, fallback_gate=threading.Semaphore(1))
    return job_id, outcome


@pytest.mark.parametrize("how", ["raises", "answers nothing"])
def test_the_fallback_rules_when_the_judge_call_fails(ctx_with_lines, make_job_ctx, how):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    judge = FakeJudgeRunner(PICK_ADD, fail=how == "raises", drop=[line_id] if how == "answers nothing" else ())
    fallback = FallbackJudgeRunner(PICK_ADD)

    job_id, outcome = _go_with_fallback(ctx, make_job_ctx, _fluency([line_id], entry_id), judge, fallback)

    assert outcome == "done" and len(judge.requests) == 1 and len(fallback.requests) == 1
    assert _translation(ctx, line_id) == OPTION_TEXT
    (form,) = _forms(ctx, entry_id, "listed")
    assert form.origin == "judge"
    (row,) = _judge_rows(ctx)
    assert (row.action, row.author) == ("picked", fallback.author)
    summary = _summary(ctx, job_id)["judge"]
    assert (summary["picked"], summary["failed"]) == (1, 0)
    with ctx.Session() as db:
        (handoff,) = db.query(JobEvent).filter_by(job_id=job_id, kind="fallback").all()
        assert handoff.stage == "judge" and handoff.line_ids == [line_id]
        assert handoff.message.startswith("fake-judge") and handoff.message.endswith("Asking fallback-judge")
        figures = stage_figures(db, job_id)  # the fallback's reply counts under fallback, as a stage's does
        assert figures["fallback"]["calls"] == 1
        assert figures.get("judge", {}).get("calls", 0) == (0 if how == "raises" else 1)  # an empty answer still cost


def test_a_failing_fallback_still_saves_the_baseline(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    fallback = FallbackJudgeRunner(PICK_ADD, fail=True)

    job_id, _ = _go_with_fallback(ctx, make_job_ctx, _fluency([line_id], entry_id),
                                  FakeJudgeRunner(PICK_ADD, fail=True), fallback)

    assert _translation(ctx, line_id) == BASELINE and not _forms(ctx, entry_id)
    assert len(fallback.requests) == 1
    (row,) = _judge_rows(ctx)
    assert row.action == "failed" and "fallback fallback-judge also failed" in row.note
    assert _summary(ctx, job_id)["judge"]["failed"] == 1


def test_the_judge_is_not_asked_twice_when_it_is_the_fallback(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    judge = FakeJudgeRunner(PICK_ADD, fail=True)

    _go_with_fallback(ctx, make_job_ctx, _fluency([line_id], entry_id), judge, judge)

    assert len(judge.requests) == 1 and _translation(ctx, line_id) == BASELINE
