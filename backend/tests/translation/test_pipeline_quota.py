"""The run-wide quota gate in the pipeline: what a quota hit waits for, who it sends to the fallback, what it
never counts as. Fake runners, a fake clock that only the recording `sleep` moves."""

import math
import threading
from datetime import UTC, datetime, timedelta

import pytest

from app.db.models import Job, JobEvent, Line, ScriptFile
from app.translation import pipeline
from app.translation.ladder import Streaks
from app.translation.pipeline import run_job
from app.translation.quota import QuotaGate
from app.translation.runners import ChunkRequest, Reply, RunnerError, RunnerResult, parse_reply
from tests.fakes import FakeFluencyRunner, FakeRunner
from tests.translation.test_pipeline_judge import PICK_ADD, FakeJudgeRunner, _ask, _forms, _world
from tests.translation.test_pipeline_judge import _fluency as judged_fluency

START = datetime(2026, 11, 7, 14, 11, tzinfo=UTC)


class Clock:
    def __init__(self):
        self.now, self._lock = START, threading.Lock()

    def __call__(self):
        return self.now

    def advance(self, seconds):
        with self._lock:
            self.now += timedelta(seconds=seconds)


def hhmm(seconds_after_start):
    return (START + timedelta(seconds=seconds_after_start)).astimezone().strftime("%H:%M")


class QuotaRunner(FakeRunner):
    """Out of quota until the clock reaches `reset_s` after START (or, with `reports=False`, until then without
    saying when). The first `together` calls meet at a barrier, so two workers hit the quota at once."""

    author, name, model, chunk_size = "agy:test", "agy", "agy-model", 30

    def __init__(self, clock, reset_s, *, reports=True, together=0):
        super().__init__()
        self.clock, self.out_until, self.reports = clock, START + timedelta(seconds=reset_s), reports
        self.calls, self.failed, self.answered_at = [], [], []
        self._barrier = threading.Barrier(together, timeout=5) if together else None
        self._lock, self._n = threading.Lock(), 0

    def translate(self, req, on_retry=None):
        with self._lock:
            self._n += 1
            first = self._n <= (self._barrier.parties if self._barrier else 0)
            self.calls.append(req)
        if first:
            self._barrier.wait()
        remaining = (self.out_until - self.clock()).total_seconds()
        if remaining > 0:
            self.failed.append(req)
            raise RunnerError("RESOURCE_EXHAUSTED", reason="quota", reset_s=math.ceil(remaining) if self.reports else None)
        self.answered_at.append(self.clock())
        return super().translate(req, on_retry)


class Fallback(FakeRunner):
    author, name, model, max_concurrency = "api:fb", "fb", "fb-model", 1

    def __init__(self, on_call=None):
        super().__init__()
        self.on_call = on_call

    def translate(self, req, on_retry=None):
        if self.on_call:
            self.on_call()
        return super().translate(req, on_retry)


class World:
    """One run: a gate on a fake clock, a recording sleep with an optional hook, and the results of every chunk."""

    def __init__(self, ctx, make_job_ctx, monkeypatch, *, action="ask", max_wait_min=60):
        self.ctx, self.clock, self.sleeps, self.hook = ctx, Clock(), [], None
        self.gate = QuotaGate(action, max_wait_min * 60, self.clock)
        self.captured, self.failed_calls = [], []
        self.job_id = make_job_ctx(ctx, stage="draft", options={})
        real = pipeline._translate

        def spy(*args, **kwargs):
            out = real(*args, **kwargs)
            self.captured.append(out)
            return out

        monkeypatch.setattr(pipeline, "_translate", spy)
        for name in ("failed", "blocked"):
            monkeypatch.setattr(Streaks, name, lambda self_, *a, _n=name: self.failed_calls.append(_n))

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.clock.advance(seconds)
        if self.hook:
            self.hook(len(self.sleeps))
        assert len(self.sleeps) < 2000, "a wait that never ends"

    def set_job(self, **values):
        with self.ctx.Session() as db:
            job = db.get(Job, self.job_id)
            for key, value in values.items():
                setattr(job, key, value)
            db.commit()

    def job(self):
        with self.ctx.Session() as db:
            job = db.get(Job, self.job_id)
            return job.status, job.quota, job.quota_choice

    def events(self, kind):
        with self.ctx.Session() as db:
            return [e for e in db.query(JobEvent).filter_by(job_id=self.job_id, kind=kind).order_by(JobEvent.id)]

    def run(self, runner, *, fallback=None, **kwargs):
        gate = threading.Semaphore(fallback.max_concurrency) if fallback else None
        return run_job(self.ctx, self.job_id, runner, sleep=self.sleep, fallback=fallback, fallback_gate=gate,
                       quota=self.gate, **kwargs)

    def results(self):
        return [r for results, _ in self.captured for r in results], [f for _, failures in self.captured for f in failures]


@pytest.fixture
def world(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    return World(ctx, make_job_ctx, monkeypatch), lines


def add_second_file(ctx) -> Line:
    with ctx.Session() as db:
        second = ScriptFile(relative_path="scenario/second.ks", source_sha256="x")
        db.add(second)
        db.flush()
        line = Line(file_id=second.id, ordinal=0, line_type="narration", source_raw="二つ目", source_hash="h")
        db.add(line)
        db.commit()
    return line


def test_two_files_meeting_the_quota_open_one_hit_wait_and_resend_unchanged(world):
    w, lines = world
    other = add_second_file(w.ctx)
    runner, fb = QuotaRunner(w.clock, 60, together=2), Fallback()
    seen = []
    w.hook = lambda n: seen.append(w.job()[1])  # the joiner may sleep before the opener has written the question

    outcome = w.run(runner, fallback=fb)

    assert outcome == "done"
    (event,) = w.events("quota")  # one hit, one log line
    opened = (f"agy quota reached. Waiting until {hhmm(60)} (1 min), then sending "
              f"{{}} again")
    first_ids = [line.id for line in lines[1:]]
    assert event.message in (opened.format(f"#{first_ids[0]} to #{first_ids[-1]}"), opened.format(f"#{other.id}"))
    assert event.data["decision"] == "wait" and event.data["runner"] == "agy"
    question = {"runner": "agy", "resets_at": (START + timedelta(seconds=60)).isoformat(), "fallback": "fb"}
    assert question in seen
    assert len(runner.failed) == 2 and fb.requests == []  # no fallback call
    answered = sorted(r.line_ids for r in runner.requests)
    assert answered == sorted(r.line_ids for r in runner.failed)  # both chunks resent unchanged
    assert min(runner.answered_at) >= START + timedelta(seconds=60)
    assert w.failed_calls == []  # a quota error is no streak
    assert w.events("retry") == [] and w.events("fallback") == []  # no split, no hand-off
    assert w.job()[1:] == (None, None)  # the question closed with the hit


def test_ask_me_with_no_answer_keeps_waiting_and_resends(world):
    w, lines = world
    runner = QuotaRunner(w.clock, 90)

    assert w.run(runner, fallback=Fallback()) == "done"

    assert len(runner.calls) == 2 and len(w.sleeps) >= 90  # one call out, one after the reset
    assert [r.line_ids for r in runner.requests] == [r.line_ids for r in runner.failed]


def test_the_owner_answering_fallback_sends_waiting_chunks_there_until_the_reset(world):
    w, lines = world
    runner = QuotaRunner(w.clock, 600)
    fb = Fallback(on_call=lambda: w.clock.advance(601))  # the quota resets while the fallback works
    w.hook = lambda n: w.set_job(quota_choice="fallback") if n == 3 else None

    assert w.run(runner, fallback=fb, chunk_size=3) == "done"

    assert len(fb.requests) == 1 and len(runner.requests) == 1  # chunk 1 to the fallback, chunk 2 after the reset
    assert len(w.sleeps) == 3
    results, _ = w.results()
    by_fb = [r for r in results if r.fallback == "quota"]  # its own count, not a failure
    (tagged,) = by_fb
    assert all(r.answered_by == "api:fb" and r.answered_with == "(Answered by fb: agy reached its quota.)"
               for r in tagged.replies.values())
    assert set(tagged.replies) == set(fb.requests[0].line_ids)
    assert [e.message for e in w.events("quota")][1:] == [f"agy quota: sending lines to fb until {hhmm(600)}"]


def test_use_the_fallback_never_waits_and_never_asks(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    w = World(ctx, make_job_ctx, monkeypatch, action="fallback")
    runner, fb = QuotaRunner(w.clock, 600), Fallback()
    asked = []
    fb.on_call = lambda: asked.append(w.job()[1])

    assert w.run(runner, fallback=fb, chunk_size=3) == "done"

    assert w.sleeps == [] and asked == [None, None]  # no wait, no question
    assert len(runner.calls) == 1  # the second chunk did not spend a call on a runner known to be out
    assert len(fb.requests) == 2
    (event,) = w.events("quota")
    assert event.message == f"agy quota reached. Sending lines to fb until {hhmm(600)}"
    results, _ = w.results()
    assert {lid for r in results for lid in r.replies} == {line.id for line in lines[1:]}
    assert all(reply.answered_by == "api:fb" for r in results for reply in r.replies.values())


@pytest.mark.parametrize(
    ("reset_s", "reports", "when"),
    [(None, False, "no reset time given"), (3 * 3600, True, "resets in 3 h")],
)
def test_a_reset_that_is_unknown_or_too_far_goes_to_the_fallback_under_ask_me(world, reset_s, reports, when):
    w, lines = world
    runner = QuotaRunner(w.clock, reset_s or 3600, reports=reports)
    fb = Fallback()

    assert w.run(runner, fallback=fb) == "done"

    (event,) = w.events("quota")
    assert event.message == (f"agy quota reached and {when}, past the 60 min limit; sending the lines to fb")
    assert w.sleeps == [] and len(fb.requests) == 1 and len(runner.calls) == 1
    assert w.job()[1:] == (None, None)  # no dialog


@pytest.mark.parametrize("reset_s", [None, 3 * 3600])
def test_with_no_fallback_a_reset_too_far_fails_the_lines_with_the_quota_error(world, reset_s):
    w, lines = world
    runner = QuotaRunner(w.clock, reset_s or 3600, reports=reset_s is not None)

    assert w.run(runner) == "done_with_errors"

    assert len(runner.calls) == 1 and w.sleeps == [] and w.failed_calls == []
    _, failures = w.results()
    (failure,) = failures
    assert failure.error.startswith("Runner error:") and "RESOURCE_EXHAUSTED" in failure.error
    assert w.events("retry") == [] and w.events("quota") == []


def test_use_the_fallback_with_no_fallback_runner_waits(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    w = World(ctx, make_job_ctx, monkeypatch, action="fallback")
    runner = QuotaRunner(w.clock, 30)

    assert w.run(runner) == "done"

    assert len(w.sleeps) >= 30 and len(runner.requests) == 1


def test_stop_during_a_wait_ends_the_run_and_clears_the_question(world):
    w, _ = world
    runner = QuotaRunner(w.clock, 600)
    w.hook = lambda n: w.set_job(status="cancelled") if n == 1 else None

    assert w.run(runner, fallback=Fallback()) == "cancelled"

    assert len(w.sleeps) <= 2 and len(runner.calls) == 1
    assert w.job() == ("cancelled", None, None)


def test_pause_holds_a_wait_and_resume_carries_on_until_the_reset(world):
    w, _ = world
    runner = QuotaRunner(w.clock, 60)
    held = []

    def hook(n):
        if n == 3:
            w.set_job(status="paused")
        elif 3 < n < 9:
            held.append(len(runner.calls))
        elif n == 9:
            w.set_job(status="running")

    w.hook = hook

    assert w.run(runner, fallback=Fallback()) == "done"

    assert held == [1] * 5  # nothing was sent while paused
    assert min(runner.answered_at) >= START + timedelta(seconds=60)
    assert len(w.sleeps) >= 60


def test_a_quota_hit_by_the_judge_waits_on_its_own_hit_and_the_stage_carries_on(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    w = World(ctx, make_job_ctx, monkeypatch)
    entry_id, (line_id,) = _world(ctx)
    runner = judged_fluency([line_id], entry_id)
    out_until, tries = START + timedelta(seconds=60), []

    class QuotaJudge(FakeJudgeRunner):
        def translate(self, req, on_retry=None):
            tries.append(w.clock())
            if w.clock() < out_until:
                raise RunnerError("quota", reason="quota", reset_s=int((out_until - w.clock()).total_seconds()))
            return super().translate(req, on_retry)

    judge = QuotaJudge(PICK_ADD)
    w.set_job(stage="fluency", options={"fluency_again": True})

    outcome = w.run(runner, stage="fluency", judge=judge, judge_gate=threading.Semaphore(2))

    assert outcome == "done" and len(runner.requests) == 1  # the stage runner was never held
    assert len(tries) == 2 and tries[1] >= out_until
    (event,) = w.events("quota")
    assert event.stage == "judge" and event.message.startswith("fake-judge quota reached. Waiting until")
    assert [f.text for f in _forms(ctx, entry_id, "listed")] == ["the great me"]  # the verdict landed


def test_a_new_question_is_not_born_answered(world):
    w, _ = world
    runner = QuotaRunner(w.clock, 60)
    run, _, _ = pipeline._start(w.ctx, w.job_id, runner, 30, lambda _: None, quota=w.gate)
    w.set_job(quota={"runner": "agy", "resets_at": START.isoformat(), "fallback": "fb"}, quota_choice="fallback")
    request = ChunkRequest("s", "u", (1,))

    with w.ctx.Session() as db:
        job = db.get(Job, w.job_id)
        assert pipeline._on_quota(db, run, job, runner, Fallback(), request, RunnerError("q", reason="quota", reset_s=60))
        db.refresh(job)
        assert job.quota["resets_at"] == (START + timedelta(seconds=60)).isoformat()
        assert job.quota_choice is None


def test_the_gate_is_built_from_the_project_setting(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    from app.db.models import Project

    with ctx.Session() as db:
        project = db.query(Project).one()
        project.quota_action, project.quota_max_wait_min = "wait", 5
        db.commit()
    job_id = make_job_ctx(ctx, stage="draft", options={})

    run, _, _ = pipeline._start(ctx, job_id, FakeRunner(), 30, lambda _: None)

    assert (run.quota.action, run.quota.max_wait_s) == ("wait", 300)


def test_one_gate_serves_every_stage_of_a_pipeline_run(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines
    seen, real = [], pipeline._start

    def start(*args, **kwargs):
        result = real(*args, **kwargs)
        seen.append(result[0])
        return result

    monkeypatch.setattr(pipeline, "_start", start)
    pipeline.run_pipeline(ctx, make_job_ctx(ctx, stage="draft", options={"pipeline": True}), FakeRunner(),
                          fluency_runner=FakeFluencyRunner())

    assert len(seen) >= 2 and len({id(run.quota) for run in seen}) == 1 and seen[0].quota is not None


class BrokenFallback(Fallback):
    def __init__(self, reason):
        super().__init__()
        self.reason, self.calls = reason, []

    def translate(self, req, on_retry=None):
        self.calls.append(req)
        raise RunnerError(f"fb says {self.reason}", reason=self.reason, detail="raw text")


@pytest.mark.parametrize("reason", ["blocked", "failed"])
def test_a_fallback_that_fails_a_quota_reroute_ends_that_piece_once_and_is_named(
    ctx_with_lines, make_job_ctx, monkeypatch, reason
):
    ctx, lines = ctx_with_lines
    w = World(ctx, make_job_ctx, monkeypatch, action="fallback")
    runner, fb = QuotaRunner(w.clock, 600), BrokenFallback(reason)

    assert w.run(runner, fallback=fb) == "done_with_errors"

    assert len(fb.calls) == 1  # no blocked steps, no retry unchanged, no split, no second hand-off
    assert len(runner.calls) == 1 and w.sleeps == []  # the stage runner was not called again before the reset
    _, failures = w.results()
    (failure,) = failures
    assert failure.error == f"Runner error: Fallback fb failed: fb says {reason}"
    assert not failure.blocked and "agy" not in failure.error
    assert {a["runner"] for a in failure.diagnostics["attempts"]} == {"fb"}  # not mislabelled as agy
    assert [e.message for e in w.events("warning")] == [f"Fallback fb failed: fb says {reason}"]
    assert w.events("retry") == [] and w.events("fallback") == []


class QuotaAfterOneFailure(FakeRunner):
    """Fails once, then reports its quota with no reset time."""

    author, name, model = "agy:test", "agy", "agy-model"

    def __init__(self):
        super().__init__()
        self.calls = []

    def translate(self, req, on_retry=None):
        self.calls.append(req)
        if len(self.calls) == 1:
            raise RunnerError("boom", reason="failed")
        raise RunnerError("RESOURCE_EXHAUSTED", reason="quota")


def test_a_quota_error_on_the_unchanged_retry_fails_the_lines_without_a_split(world):
    w, lines = world
    runner = QuotaAfterOneFailure()

    assert w.run(runner) == "done_with_errors"  # no fallback runner: the gate says fail

    assert [len(r.line_ids) for r in runner.calls] == [6, 6]
    _, failures = w.results()
    (failure,) = failures
    assert failure.error == "Runner error: RESOURCE_EXHAUSTED" and len(failure.line_ids) == 6


class CuttingFallback(Fallback):
    """Its first answer leaves the last `cut` ids out; `then` is what a later call does (None: answers)."""

    def __init__(self, cut=2, then=None):
        super().__init__()
        self.cut, self.then, self.calls = cut, then, []

    def translate(self, req, on_retry=None):
        self.calls.append(req)
        if len(self.calls) == 1:
            ids = req.line_ids[: -self.cut]
            return RunnerResult({i: Reply(f"EN{i}", None) for i in ids}, 1, 1, 1, self.model)
        if self.then is not None:
            raise RunnerError("fb gave up", reason=self.then)
        return super().translate(req, on_retry)


def test_a_cut_fallback_reply_during_a_reroute_is_resent_to_the_fallback_and_named(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    w = World(ctx, make_job_ctx, monkeypatch, action="fallback")
    runner, fb = QuotaRunner(w.clock, 600), CuttingFallback()

    assert w.run(runner, fallback=fb) == "done"

    ids = [line.id for line in lines[1:]]
    assert len(runner.calls) == 1  # agy was not called again
    assert [list(r.line_ids) for r in fb.calls] == [ids, [ids[-2]], [ids[-1]]]  # only the missing ids went round again
    results, failures = w.results()
    assert failures == []
    assert {lid for r in results for lid in r.replies} == set(ids)
    assert all(reply.answered_by == "api:fb" for r in results for reply in r.replies.values())
    notes = [e.message for e in w.events("retry")]
    assert notes and all(n.startswith("fb left") for n in notes) and not any("agy left" in n for n in notes)


def test_a_fallback_that_fails_the_resend_during_a_reroute_ends_those_lines_naming_it(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, lines = ctx_with_lines
    w = World(ctx, make_job_ctx, monkeypatch, action="fallback")
    runner, fb = QuotaRunner(w.clock, 600), CuttingFallback(cut=2, then="failed")

    assert w.run(runner, fallback=fb) == "done_with_errors"

    ids = [line.id for line in lines[1:]]
    assert len(runner.calls) == 1 and len(fb.calls) == 3  # the first answer, then each missing line once: no ladder, no hand-off
    results, failures = w.results()
    assert {lid for r in results for lid in r.replies} == set(ids[:-2])  # the complete lines were kept
    failed = [f for f in failures if set(f.line_ids) & set(ids[-2:])]
    assert sorted(lid for f in failed for lid in f.line_ids) == ids[-2:] and all(f.error == "Runner error: Fallback fb failed: fb gave up" for f in failed)
    assert all({a["runner"] for a in f.diagnostics["attempts"]} <= {"fb"} for f in failed)


def test_a_reply_cut_off_with_a_normal_exit_keeps_its_lines_and_resends_only_the_rest(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    ids = [line.id for line in lines[1:]]

    class Cut(FakeRunner):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            body = ", ".join(f'"{i}": {{"text": "EN{i}", "note": "n"}}' for i in req.line_ids)
            content = "{" + body if len(self.requests) > 1 else "{" + body[: body.index(f'"{ids[4]}"') + 12]  # cut inside the 5th
            return RunnerResult(parse_reply(content, req.line_ids), 1, 1, 1, self.model)

    runner = Cut()
    job_id = make_job_ctx(ctx, stage="draft", options={})

    assert run_job(ctx, job_id, runner, sleep=lambda s: None) == "done"

    assert [list(r.line_ids) for r in runner.requests] == [ids, [ids[4]], [ids[5]]]  # the first four were not asked again
    with ctx.Session() as db:
        saved = {line.id: line.translation for line in db.query(Line).filter(Line.id.in_(ids))}
    assert all(f"EN{i}" in saved[i] for i in ids)  # dialogue lines get their quote marks on save
