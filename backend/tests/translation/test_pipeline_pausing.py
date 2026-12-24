"""Pause: no call of any kind starts after it, and `procs.in_flight` says whether calls sent before it still run."""

import json
import threading

import httpx
import pytest

from app.core import proc as procs
from app.core.config import RunnerConfig
from app.db.models import Job, JobEvent, Line, ScriptFile
from app.translation import pipeline
from app.translation.pipeline import run_job, run_pipeline
from app.translation.runners import ApiRunner
from app.translation.speakers import SYSTEM_PREFIX
from tests.fakes import FakeReviewRunner, FakeRunner, FlakyRunner
from tests.translation.test_pipeline_fallback import FallbackRunner
from tests.translation.test_pipeline_judge import PICK_ADD, FakeJudgeRunner, _fluency, _world
from tests.translation.test_pipeline_rereview_check import FakeCheckRunner, _setup


class Pauser:
    """Pauses the job, and resumes it from the pipeline's own sleep; `order` holds what happened in between."""

    def __init__(self, ctx):
        self.ctx, self.job_id, self.order, self.in_flight = ctx, None, [], []

    def _set(self, status):
        with self.ctx.Session() as db:
            db.get(Job, self.job_id).status = status
            db.commit()

    def pause(self):
        self.order.append("pause")
        self._set("paused")

    def sleep(self, _seconds):
        self.order.append("resume")
        self.in_flight.append(procs.in_flight((self.ctx.slug, self.job_id)))
        self._set("running")

    def noting(self, runner, name, *, pauses=False):
        """`runner`, writing `name` into `order` at each call; with `pauses`, a Pause lands during its first one."""
        real = runner.translate

        def translate(req, on_retry=None):
            self.order.append(name)
            result = real(req, on_retry)
            if pauses and "pause" not in self.order:
                self.pause()
            return result

        runner.translate = translate
        return runner


@pytest.fixture
def pauser(ctx_with_lines):
    return Pauser(ctx_with_lines[0])


def test_a_call_is_in_flight_until_it_returns(ctx_with_lines, make_job_ctx, pauser):
    ctx, _ = ctx_with_lines
    seen = []

    class Peek(FakeRunner):
        def translate(self, req, on_retry=None):
            seen.append(procs.in_flight((ctx.slug, pauser.job_id)))
            return super().translate(req, on_retry)

    pauser.job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, pauser.job_id, pauser.noting(Peek(), "draft", pauses=True), chunk_size=3, sleep=pauser.sleep)

    assert pauser.order == ["draft", "pause", "resume", "draft"]
    assert seen == [True, True] and pauser.in_flight == [False]
    assert not procs.in_flight((ctx.slug, pauser.job_id))


def test_a_failed_call_is_no_longer_in_flight(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, FlakyRunner(fail=lambda req, n: "failed"), sleep=lambda _: None)
    assert not procs.in_flight((ctx.slug, job_id))


def test_a_pause_during_review_holds_verify(ctx_with_lines, make_job_ctx, pauser):
    ctx, lines = ctx_with_lines
    pauser.job_id, lid = _setup(ctx, lines, make_job_ctx)
    review = pauser.noting(FakeReviewRunner({lid: {"action": "restore", "note": "n"}}), "review", pauses=True)
    check = pauser.noting(FakeCheckRunner(), "check")
    run_job(ctx, pauser.job_id, review, stage="review", repairs_only=True, check=check, sleep=pauser.sleep)
    assert pauser.order == ["review", "pause", "resume", "check"] and pauser.in_flight == [False]


def test_a_pause_during_fluency_holds_the_judge(ctx_with_lines, make_job_ctx, pauser):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    pauser.job_id = make_job_ctx(ctx, stage="fluency", options={"fluency_again": True})
    runner = pauser.noting(_fluency([line_id], entry_id), "fluency", pauses=True)
    judge = pauser.noting(FakeJudgeRunner(PICK_ADD), "judge")
    run_job(ctx, pauser.job_id, runner, stage="fluency", judge=judge, judge_gate=threading.Semaphore(1), sleep=pauser.sleep)
    assert pauser.order[:4] == ["fluency", "pause", "resume", "judge"]


def test_a_pause_while_waiting_for_the_fallback_gate_holds_the_fallback(ctx_with_lines, make_job_ctx, pauser):
    ctx, _ = ctx_with_lines

    class Gate:  # the wait for another file's fallback call, during which the owner presses Pause
        def __enter__(self):
            if "pause" not in pauser.order:
                pauser.pause()

        def __exit__(self, *_):
            return None

    pauser.job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, pauser.job_id, FlakyRunner(fail=lambda req, n: "blocked"), sleep=pauser.sleep,
            fallback=pauser.noting(FallbackRunner(), "fallback"), fallback_gate=Gate())
    assert pauser.order[:3] == ["pause", "resume", "fallback"]


@pytest.mark.parametrize("when", ["during the call", "during the wait"])
def test_a_retry_waits_out_a_pause_and_is_not_in_flight_meanwhile(ctx_with_lines, make_job_ctx, pauser, when):
    ctx, lines = ctx_with_lines

    def answer(_request):
        pauser.order.append("request")
        if len(pauser.order) == 1:
            if when == "during the call":
                pauser.pause()
            return httpx.Response(429)
        content = json.dumps({str(i): {"text": f"EN{i}"} for i in lines})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    def backoff(_wait):
        if when == "during the wait":
            pauser.pause()
        pauser.in_flight.append(procs.in_flight((ctx.slug, pauser.job_id)))

    config = RunnerConfig(name="api", base_url="http://h", model="m")
    pauser.job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, pauser.job_id, ApiRunner(config, None, httpx.MockTransport(answer), sleep=backoff), sleep=pauser.sleep)
    assert pauser.order[:4] == ["request", "pause", "resume", "request"] and pauser.in_flight == [False, False]


def test_a_pause_while_verify_waits_for_its_quota_holds_it(ctx_with_lines, make_job_ctx, pauser, monkeypatch):
    ctx, lines = ctx_with_lines
    pauser.job_id, lid = _setup(ctx, lines, make_job_ctx)
    check = pauser.noting(FakeCheckRunner(), "check")
    real = pipeline._with_quota

    def reset_reached(db, run, job, runner, fallback, request, call):
        if runner is check:
            pauser.pause()  # pressed in the last moment of the wait
        return real(db, run, job, runner, fallback, request, call)

    monkeypatch.setattr(pipeline, "_with_quota", reset_reached)
    review = FakeReviewRunner({lid: {"action": "restore", "note": "n"}})
    run_job(ctx, pauser.job_id, review, stage="review", repairs_only=True, check=check, sleep=pauser.sleep)
    assert pauser.order == ["pause", "resume", "check"]


def test_a_pause_during_naming_holds_the_next_batch(ctx_with_lines, make_job_ctx, pauser, monkeypatch):
    ctx, _ = ctx_with_lines
    monkeypatch.setattr(pipeline, "MAX_SPEAKERS", 1)
    monkeypatch.setattr("app.translation.speakers.MAX_SPEAKERS", 1)
    with ctx.Session() as db:
        script = ScriptFile(relative_path="names.ks", source_sha256="x")
        db.add(script)
        db.flush()
        for i, tag in enumerate(("人一", "人二")):
            db.add(Line(file_id=script.id, ordinal=i, line_type="dialogue", source_raw=f"「行{i}」", source_hash=f"n{i}", speaker_raw=tag))
        db.commit()

    class Names(FakeRunner):
        def translate(self, req, on_retry=None):
            if req.system.startswith(SYSTEM_PREFIX):
                assert procs.in_flight((ctx.slug, pauser.job_id))
                pauser.order.append("name")
                if "pause" not in pauser.order:
                    pauser.pause()
            return super().translate(req, on_retry)

    pauser.job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, pauser.job_id, Names(names={1: "Rin"}), sleep=pauser.sleep)
    assert pauser.order[:4] == ["name", "pause", "resume", "name"] and pauser.in_flight[0] is False


def test_paused_is_logged_when_the_last_call_has_ended(ctx_with_lines, make_job_ctx, pauser):
    """Two files: one worker waits out the Pause while the other's call still runs, so the run is not paused yet."""
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        script = ScriptFile(relative_path="second.ks", source_sha256="x")
        db.add(script)
        db.flush()
        db.add(Line(file_id=script.id, ordinal=0, line_type="narration", source_raw="行", source_hash="s0"))
        db.commit()
        second = script.id
    slow_out, waiting, release, logged = threading.Event(), threading.Event(), threading.Event(), []

    def paused_events():
        with ctx.Session() as db:
            return db.query(JobEvent).filter_by(job_id=pauser.job_id, message="Paused").count()

    class TwoFiles(FakeRunner):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db:
                slow = db.get(Line, req.line_ids[0]).file_id == second
            if slow:
                slow_out.set()
                assert waiting.wait(5)
                logged.append(paused_events())
                release.set()
            elif "pause" not in pauser.order:
                assert slow_out.wait(5)  # out before the Pause, or it would wait it out too
                pauser.pause()
            return super().translate(req, on_retry)

    def sleep(_):
        waiting.set()
        assert release.wait(5)
        if paused_events():
            pauser.sleep(0)
        else:
            threading.Event().wait(0.01)

    pauser.job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, pauser.job_id, TwoFiles(), chunk_size=3, sleep=sleep)
    assert logged == [0] and paused_events() == 1


def test_a_run_that_halts_while_paused_sends_no_held_call(ctx_with_lines, make_job_ctx, pauser, monkeypatch):
    """Another file's last call halts the run while this file's Verify waits out the Pause."""
    ctx, lines = ctx_with_lines
    pauser.job_id, lid = _setup(ctx, lines, make_job_ctx)
    runs, real = [], pipeline._hold

    def hold(db, job, run):
        runs.append(run)
        return real(db, job, run)

    monkeypatch.setattr(pipeline, "_hold", hold)
    review = pauser.noting(FakeReviewRunner({lid: {"action": "restore", "note": "n"}}), "review", pauses=True)
    check = pauser.noting(FakeCheckRunner(), "check")
    run_job(ctx, pauser.job_id, review, stage="review", repairs_only=True, check=check,
            sleep=lambda _: runs[-1].streaks.halted.set())
    assert pauser.order == ["review", "pause"]
