import pytest
from sqlalchemy import update

from app.core.config import RunnerConfig
from app.db.models import Job, JobEvent, Line, ScriptFile
from app.qc.rules import apply_qc
from app.translation import batch_draft
from app.translation.batch_draft import is_batch_runner
from app.translation.openrouter_batch import BatchError, BatchState, Submitted
from app.translation.pipeline import run_job, run_pipeline
from tests.fakes import FakeReviewRunner, FakeRunner
from tests.fixtures import SAMPLE_CONFIG


def _state(status="in_progress", done=0, total=6, **kw):
    return BatchState(status, done, total, kw.get("results"), kw.get("cost"), kw.get("error"))


class FakeBatchClient:
    """submit() makes one batch; get() answers the scripted states in turn (the last repeats; an exception raises)."""

    def __init__(self, states=(), submit_error=None, split=False):
        """states: a list for the one batch, or {batch id: list}; split: submit makes batch-1 and batch-2 (halves)."""
        self.states = states if isinstance(states, dict) else {"batch-1": list(states)}
        self.submit_error, self.split = submit_error, split
        self.submits, self.gets = [], []

    def submit(self, bodies):
        self.submits.append(bodies)
        if self.submit_error:
            raise self.submit_error
        ids = tuple(cid for cid, _ in bodies)
        if self.split:
            mid = len(ids) // 2
            return [Submitted("batch-1", ids[:mid]), Submitted("batch-2", ids[mid:])]
        return [Submitted("batch-1", ids)]

    def get(self, batch_id):
        self.gets.append(batch_id)
        states = self.states[batch_id]
        state = states.pop(0) if len(states) > 1 else states[0]
        if isinstance(state, Exception):
            raise state
        return state


def _config(**kw):
    return RunnerConfig(name="batchy", base_url="https://openrouter.ai/api/v1", model="deepseek/x", batch=True, **kw)


class BatchRunner:
    """A batch ApiRunner whose normal calls go to `inner` and whose batch client is `client`."""

    def __new__(cls, inner, client):
        from app.translation.runners import ApiRunner

        class _Runner(ApiRunner):
            def translate(self, req, on_retry=None):
                return inner.translate(req, on_retry)

            def batch_client(self):
                return client

        return _Runner(_config(), "key")


@pytest.fixture
def saved(monkeypatch):
    """Replaces save_batch (Task 5) with a recorder."""
    calls = []

    def fake(ctx, run, chunks_by_id, state, client, *, batch_id, elapsed_s):
        calls.append({"chunks": chunks_by_id, "state": state, "batch_id": batch_id})

    monkeypatch.setattr(batch_draft, "save_batch", fake)
    return calls


@pytest.fixture
def two_files(ctx_with_lines):
    """The sample file's 6 untranslated lines and a second file's 6: chunks of 2 make 3 chunks in each file."""
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        script = ScriptFile(relative_path="second.ks", source_sha256="x")
        db.add(script)
        db.flush()
        db.add_all(
            Line(file_id=script.id, ordinal=i, line_type="narration", source_raw=f"行{i}", source_hash=f"h{i}")
            for i in range(6)
        )
        db.commit()
    return ctx


def _job(make_job_ctx, ctx):
    return make_job_ctx(ctx, stage="draft", options={"pipeline": True})


def _events(ctx, job_id, kind):
    with ctx.Session() as db:
        return db.query(JobEvent).filter_by(job_id=job_id, kind=kind).order_by(JobEvent.id).all()


def _set_status(ctx, job_id, status):
    with ctx.Session() as db:
        db.execute(update(Job).where(Job.id == job_id).values(status=status))
        db.commit()


def _run(ctx, job_id, runner, sleep=lambda s: None):
    return run_job(ctx, job_id, runner, chunk_size=2, sleep=sleep)


def test_is_batch_runner_needs_an_api_runner_with_the_switch():
    assert is_batch_runner(BatchRunner(FakeRunner(), FakeBatchClient()))
    assert not is_batch_runner(FakeRunner())
    from app.translation.runners import ApiRunner

    assert not is_batch_runner(ApiRunner(_config().model_copy(update={"batch": False}), "key"))


def test_batch_draft_submits_every_chunk_once(two_files, make_job_ctx, saved):
    ctx = two_files
    client = FakeBatchClient([_state("completed", 6, 6)])
    runner = BatchRunner(FakeRunner(), client)
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, runner)

    assert len(client.submits) == 1
    assert [cid for cid, _ in client.submits[0]] == ["1", "2", "3", "4", "5", "6"]
    assert all(body["messages"][1]["role"] == "user" for _, body in client.submits[0])
    assert len(_events(ctx, job_id, "chunk_sent")) == 6
    assert len(_events(ctx, job_id, "context")) == 6
    (sent,) = _events(ctx, job_id, "batch_sent")
    assert sent.message == "Batch sent: 6 chunks, 12 lines, batchy (deepseek/x), batch batch-1"
    assert sent.decision is True
    # the ended batch goes to the save step with its chunks by custom id
    (call,) = saved
    assert call["batch_id"] == "batch-1" and call["state"].status == "completed"
    assert sorted(call["chunks"]) == ["1", "2", "3", "4", "5", "6"]
    assert call["chunks"]["4"][0] == 4 and len(call["chunks"]["4"][1]) == 2


def test_status_event_only_on_change(two_files, make_job_ctx, saved):
    ctx = two_files
    client = FakeBatchClient(
        [_state("in_progress", 0), _state("in_progress", 0), _state("in_progress", 3), _state("completed", 6)]
    )
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(FakeRunner(), client))

    messages = [e.message for e in _events(ctx, job_id, "batch_status")]
    assert messages == ["Batch batch-1: in progress, 0 of 6 done", "Batch batch-1: in progress, 3 of 6 done"]
    assert len(client.gets) == 4


def test_pause_holds_polling(two_files, make_job_ctx, saved):
    ctx = two_files
    client = FakeBatchClient([_state("in_progress", 0), _state("completed", 6)])
    job_id = _job(make_job_ctx, ctx)
    calls, gets_at = [], []

    def sleep(seconds):
        calls.append(seconds)
        gets_at.append(len(client.gets))
        if len(calls) == 1:
            _set_status(ctx, job_id, "paused")
        elif len(calls) == 4:
            _set_status(ctx, job_id, "running")

    _run(ctx, job_id, BatchRunner(FakeRunner(), client), sleep)

    assert gets_at[0:4] == [1, 1, 1, 1]  # no poll while paused
    assert len(client.gets) == 2 and len(saved) == 1
    with ctx.Session() as db:
        infos = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info")]
    assert "Paused" in infos and "Resumed" in infos


def test_stop_while_waiting_saves_nothing(two_files, make_job_ctx, saved):
    ctx = two_files
    client = FakeBatchClient([_state("in_progress", 0)])
    job_id = _job(make_job_ctx, ctx)
    calls = []

    def sleep(seconds):
        calls.append(seconds)
        if len(calls) == 1:
            _set_status(ctx, job_id, "cancelled")

    outcome = _run(ctx, job_id, BatchRunner(FakeRunner(), client), sleep)

    assert outcome == "cancelled" and saved == [] and len(client.gets) == 1
    (stopped,) = _events(ctx, job_id, "batch_stopped")
    assert stopped.message == (
        "Stopped. Batch batch-1 keeps running at OpenRouter and is billed; its answers are not saved."
    )
    with ctx.Session() as db:
        assert db.query(Line).filter(Line.translation.isnot(None), Line.status == "drafted").count() == 0


def test_ten_poll_errors_fail_the_stage(two_files, make_job_ctx, saved):
    ctx = two_files
    client = FakeBatchClient([BatchError("network")])
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(FakeRunner(), client))

    assert outcome == "failed" and saved == [] and len(client.gets) == 10
    (failed,) = _events(ctx, job_id, "failed")
    assert failed.message == (
        "Run stopped: Batch batch-1: OpenRouter could not be reached 10 times in a row; "
        "batch batch-1 keeps running at OpenRouter and is billed"
    )


def test_a_halt_still_saves_the_batches_that_ended(two_files, make_job_ctx, saved):
    ctx = two_files
    client = FakeBatchClient(
        {"batch-1": [_state("completed", 3, 3)], "batch-2": [BatchError("network")]}, split=True
    )
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(FakeRunner(), client))

    assert outcome == "failed"
    assert [c["batch_id"] for c in saved] == ["batch-1"]  # billed and finished: kept
    assert sorted(saved[0]["chunks"]) == ["1", "2", "3"]
    assert client.gets.count("batch-2") == 10
    (failed,) = _events(ctx, job_id, "failed")
    assert failed.message == (
        "Run stopped: Batch batch-2: OpenRouter could not be reached 10 times in a row; "
        "batch batch-2 keeps running at OpenRouter and is billed"
    )


def test_stop_with_one_batch_ended_still_saves_nothing(two_files, make_job_ctx, saved):
    ctx = two_files
    client = FakeBatchClient(
        {"batch-1": [_state("completed", 3, 3)], "batch-2": [_state("in_progress", 0, 3)]}, split=True
    )
    job_id = _job(make_job_ctx, ctx)
    calls = []

    def sleep(seconds):
        calls.append(seconds)
        if len(calls) == 1:
            _set_status(ctx, job_id, "cancelled")

    outcome = _run(ctx, job_id, BatchRunner(FakeRunner(), client), sleep)

    assert outcome == "cancelled" and saved == []
    messages = [e.message for e in _events(ctx, job_id, "batch_stopped")]
    assert messages == [
        "Stopped. Batch batch-1 has finished at OpenRouter and is billed; its answers are not saved.",
        "Stopped. Batch batch-2 keeps running at OpenRouter and is billed; its answers are not saved.",
    ]


def test_nine_poll_errors_then_success_continue(two_files, make_job_ctx, saved):
    ctx = two_files
    client = FakeBatchClient([*[BatchError("network")] * 9, _state("completed", 6)])
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(FakeRunner(), client))

    assert outcome == "done" and len(saved) == 1 and len(client.gets) == 10


def test_a_fatal_poll_error_ends_the_wait_like_a_failed_batch(two_files, make_job_ctx, saved):
    ctx = two_files
    client = FakeBatchClient([BatchError("HTTP 404: not found", fatal=True, status=404)])
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(FakeRunner(), client))

    assert len(client.gets) == 1
    (call,) = saved
    assert call["state"].status == "failed" and "404" in call["state"].error


def test_summary_holds_batch_ids(two_files, make_job_ctx, saved):
    ctx = two_files
    client = FakeBatchClient([_state("in_progress", 2), _state("completed", 6)])
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(FakeRunner(), client))

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.summary["batch"] == [{"id": "batch-1", "chunks": [1, 6], "status": "completed", "done": 6, "total": 6}]
        assert job.summary["stage"] == "draft"


def test_the_waiting_state_is_in_the_summary_while_polling(two_files, make_job_ctx, saved):
    ctx = two_files
    client = FakeBatchClient([_state("in_progress", 2), _state("completed", 6)])
    job_id = _job(make_job_ctx, ctx)
    seen = []

    def sleep(seconds):
        with ctx.Session() as db:
            seen.append(db.get(Job, job_id).summary["batch"])

    _run(ctx, job_id, BatchRunner(FakeRunner(), client), sleep)

    assert seen[0] == [{"id": "batch-1", "chunks": [1, 6], "status": "in_progress", "done": 2, "total": 6}]


def test_a_failed_late_submit_names_the_batches_already_created(two_files, make_job_ctx, saved):
    ctx = two_files
    error = BatchError("HTTP 402: no credits", fatal=True, status=402, submitted=(Submitted("batch-a", ("1", "2")),))
    client = FakeBatchClient(submit_error=error)
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(FakeRunner(), client))

    assert outcome == "failed" and saved == [] and client.gets == []
    (failed,) = _events(ctx, job_id, "failed")
    assert "402: no credits" in failed.message and "billed: batch-a" in failed.message
    assert _events(ctx, job_id, "chunk_sent") == []  # nothing is reported sent that was not
    with ctx.Session() as db:
        assert db.get(Job, job_id).summary["batch"][0]["id"] == "batch-a"


def test_a_plain_submit_failure_fails_the_stage(two_files, make_job_ctx, saved):
    ctx = two_files
    client = FakeBatchClient(submit_error=BatchError("HTTP 402: no credits", fatal=True, status=402))
    job_id = _job(make_job_ctx, ctx)

    assert _run(ctx, job_id, BatchRunner(FakeRunner(), client)) == "failed"
    (failed,) = _events(ctx, job_id, "failed")
    assert failed.message == "Run stopped: Batch submit failed: HTTP 402: no credits"


def test_review_slot_batch_runner_makes_normal_calls(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in lines[1:3]:
            db.get(Line, line.id).status = "drafted"
            db.get(Line, line.id).translation = "Draft text"
            apply_qc(db.get(Line, line.id), SAMPLE_CONFIG)
        for line in lines[3:]:
            db.get(Line, line.id).status = "accepted"
            db.get(Line, line.id).translation = "Accepted"
        db.commit()
    client = FakeBatchClient()
    inner = FakeReviewRunner()
    job_id = _job(make_job_ctx, ctx)

    outcome = run_job(ctx, job_id, BatchRunner(inner, client), stage="review")

    assert outcome == "done" and client.submits == [] and client.gets == []
    assert inner.requests  # translate was called


def test_autofix_fallback_to_a_batch_draft_runner_makes_normal_calls(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for line in db.query(Line).filter(Line.id.in_([l.id for l in lines[1:]])):
            line.status, line.translation = "drafted", "Clean short text"
            apply_qc(line, SAMPLE_CONFIG)
        flagged = db.get(Line, lines[1].id)
        flagged.translation = "word " * 60
        apply_qc(flagged, SAMPLE_CONFIG)
        assert flagged.qc_status != "clean"
        db.commit()
    client = FakeBatchClient()
    inner = FakeRunner()
    job_id = _job(make_job_ctx, ctx)

    run_pipeline(ctx, job_id, BatchRunner(inner, client))  # Draft selects nothing; Auto-fix falls back to it

    assert client.submits == [] and client.gets == []
    assert [req.line_ids for req in inner.requests] == [(lines[1].id,)]
    with ctx.Session() as db:
        assert db.get(Job, job_id).status == "done"
