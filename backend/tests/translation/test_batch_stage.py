import json
from types import SimpleNamespace

import pytest
from sqlalchemy import update

from app.qc.punctuation import with_dialogue_quotes
from app.core.config import RunnerConfig
from app.db.models import AiResponse, Job, JobEvent, Line, Revision, ScriptFile
from app.qc.rules import apply_qc
from app.translation import batch_stage
from app.translation.batch_stage import is_batch_runner
from app.translation.openrouter_batch import BatchError, BatchState, Submitted
from app.translation.pipeline import run_job, run_pipeline
from tests.fakes import FakeReviewRunner, FakeRunner
from tests.fixtures import SAMPLE_CONFIG


def _state(status="in_progress", done=0, total=6, **kw):
    return BatchState(status, done, total, kw.get("results"), kw.get("cost"), kw.get("error"))


class FakeBatchClient:
    """submit() makes one batch; get() answers the scripted states in turn (the last repeats; an exception raises)."""

    def __init__(self, states=(), submit_error=None, split=False, delete_error=None, on_delete=None):
        """states: a list for the one batch, or {batch id: list}; split: submit makes batch-1 and batch-2 (halves)."""
        self.states = states if isinstance(states, dict) else {"batch-1": list(states)}
        self.submit_error, self.split = submit_error, split
        self.delete_error, self.on_delete = delete_error, on_delete
        self.submits, self.gets, self.deletes = [], [], []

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

    def delete(self, batch_id):
        self.deletes.append(batch_id)
        if self.on_delete:
            self.on_delete()
        if self.delete_error:
            raise self.delete_error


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

    def fake(ctx, run, built, state, client, *, batch_id, elapsed_s):
        calls.append({"chunks": built, "state": state, "batch_id": batch_id})

    monkeypatch.setattr(batch_stage, "save_batch", fake)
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


@pytest.mark.parametrize("entry", [run_job, run_pipeline])
def test_a_crash_in_the_batch_stage_fails_the_job(two_files, make_job_ctx, saved, entry):
    ctx = two_files
    client = FakeBatchClient([RuntimeError("boom")])
    job_id = _job(make_job_ctx, ctx)

    with pytest.raises(RuntimeError, match="boom"):
        entry(ctx, job_id, BatchRunner(FakeRunner(), client))

    assert saved == []
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed" and job.finished_at is not None
        assert job.log == [{"line_ids": [], "error": "Internal error: RuntimeError: boom"}]


def test_a_plain_submit_failure_fails_the_stage(two_files, make_job_ctx, saved):
    ctx = two_files
    client = FakeBatchClient(submit_error=BatchError("HTTP 402: no credits", fatal=True, status=402))
    job_id = _job(make_job_ctx, ctx)

    assert _run(ctx, job_id, BatchRunner(FakeRunner(), client)) == "failed"
    (failed,) = _events(ctx, job_id, "failed")
    assert failed.message == "Run stopped: Batch submit failed: HTTP 402: no credits"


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


# --- Task 5: saving a completed batch ---------------------------------------------------------------------------
# synthesized: replace with the recorded completed.json when the probe batch finishes


def _chunk_ids(ctx, size=2):
    """The line ids of each chunk the stage makes (custom id n is chunks[n - 1]): untranslated lines, file by file."""
    with ctx.Session() as db:
        rows = (
            db.query(Line.id)
            .join(ScriptFile, ScriptFile.id == Line.file_id)
            .filter(Line.status == "untranslated")
            .order_by(ScriptFile.id, Line.ordinal)
            .all()
        )
    ids = [row[0] for row in rows]
    return [ids[i : i + size] for i in range(0, len(ids), size)]


def _body(ids, text="EN", cost=None, skip=()):
    answer = {str(i): {"text": f"{text}{i}", "note": f"note {i}"} for i in ids if i not in skip}
    usage = {"prompt_tokens": 40, "completion_tokens": 10, **({} if cost is None else {"cost": cost})}
    return {"choices": [{"message": {"content": json.dumps(answer)}}], "usage": usage}


def _ok(n, ids, wrapped=False, **kw):
    body = _body(ids, **kw)
    return {"custom_id": str(n), "response": {"status_code": 200, "body": body} if wrapped else body, "error": None}


def _err(n, code="invalid_request_error", message="bad body"):
    return {"custom_id": str(n), "response": None, "error": {"code": code, "message": message}}


def _done(results, cost=None, status="completed"):
    return BatchState(status, len(results), 6, results, cost, None)


def _lines(ctx, ids):
    with ctx.Session() as db:
        return {l.id: l for l in db.query(Line).filter(Line.id.in_(ids)).all()}


def test_completed_batch_saves_like_a_normal_draft(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    client = FakeBatchClient([_done([_ok(n, ids) for n, ids in enumerate(chunks, 1)])])
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(FakeRunner(), client))

    assert outcome == "done"
    first = chunks[0][0]
    with ctx.Session() as db:
        line = db.get(Line, first)
        assert line.translation == f"EN{first}" and line.status == "drafted"
        revision = db.query(Revision).filter_by(line_id=first).one()
        assert revision.stage == "draft" and revision.author == "api:deepseek/x" and revision.job_id == job_id
        response = db.query(AiResponse).filter_by(line_id=first).one()
        assert response.action == "translated" and response.note == f"note {first}"
        assert db.query(Line).filter_by(status="drafted").count() == 12
        assert db.get(Job, job_id).chunks_done == 6
        qc = db.query(JobEvent).filter_by(job_id=job_id, kind="qc").all()
        assert len(qc) == 6  # QC ran on every saved chunk
    replies = _events(ctx, job_id, "reply")
    assert len(replies) == 6
    assert all(e.data["batch"] is True and "latency_ms" not in e.data for e in replies)
    assert replies[0].data["tokens_in"] == 40 and replies[0].data["tokens_out"] == 10
    assert replies[0].message == "Reply: 2 lines, 40 tokens in, 10 out"


def test_results_out_of_order_save_to_their_chunks(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    entries = [_ok(n, ids, wrapped=n % 2 == 0) for n, ids in enumerate(chunks, 1)]
    client = FakeBatchClient([_done(list(reversed(entries)))])  # also covers the {status_code, body} wrapper
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(FakeRunner(), client))

    lines = _lines(ctx, [i for ids in chunks for i in ids])
    assert all(line.translation == with_dialogue_quotes(line.source_raw, f"EN{line.id}") for line in lines.values())


def test_file_chunks_saved_in_order(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    client = FakeBatchClient([_done(list(reversed([_ok(n, ids) for n, ids in enumerate(chunks, 1)])))])
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(FakeRunner(), client))

    with ctx.Session() as db:
        order = [r.line_id for r in db.query(Revision).filter_by(job_id=job_id).order_by(Revision.id)]
    # files are saved in parallel, so only each file's own chunks are in order, whatever order the results came in
    for file_chunks in (chunks[:3], chunks[3:]):
        wanted = [i for ids in file_chunks for i in ids]
        assert [i for i in order if i in wanted] == wanted


def test_missing_ids_retried_as_a_normal_call(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    gap = chunks[2][1]
    results = [_ok(n, ids, skip=(gap,) if n == 3 else ()) for n, ids in enumerate(chunks, 1)]
    client = FakeBatchClient([_done(results)])
    inner = FakeRunner()
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(inner, client))

    assert outcome == "done"
    assert [req.line_ids for req in inner.requests] == [(gap,)]  # only the left-out line, through translate
    line = _lines(ctx, [gap])[gap]
    assert line.translation == with_dialogue_quotes(line.source_raw, f"EN{gap}")
    assert client.deletes == ["batch-1"]


def test_error_entry_falls_back(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    results = [_err(n) if n == 4 else _ok(n, ids) for n, ids in enumerate(chunks, 1)]
    client = FakeBatchClient([_done(results)])
    inner = FakeRunner()
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(inner, client))

    assert outcome == "done"
    assert [req.line_ids for req in inner.requests] == [tuple(chunks[3])]
    assert all(l.translation for l in _lines(ctx, chunks[3]).values())
    infos = [e.message for e in _events(ctx, job_id, "info")]
    assert "Batch failed chunk 4 (invalid_request_error: bad body). Sending it as a normal call" in infos
    with ctx.Session() as db:
        assert db.query(Revision).filter_by(job_id=job_id).count() == 12  # nothing saved twice
        assert db.get(Job, job_id).chunks_done == 6


def test_a_fallback_chunk_runs_owned_by_the_job_so_stop_can_kill_its_calls(two_files, make_job_ctx):
    from app.core import proc as procs

    ctx = two_files
    chunks = _chunk_ids(ctx)
    client = FakeBatchClient([_done([_err(n) if n == 4 else _ok(n, ids) for n, ids in enumerate(chunks, 1)])])
    owners = []

    class Recording(FakeRunner):
        def translate(self, req, on_retry=None):
            owners.append(procs.current_owner.get())
            return super().translate(req, on_retry)

    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(Recording(), client))

    assert owners == [(ctx.slug, job_id)]


def test_fallback_runs_after_all_batch_answers_are_saved(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    results = [_err(n) if n == 2 else _ok(n, ids) for n, ids in enumerate(chunks, 1)]
    client = FakeBatchClient([_done(results)])
    saved_when_called = []

    class Spy(FakeRunner):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db:
                saved_when_called.append(db.query(Revision).count())
            return super().translate(req, on_retry)

    _run(ctx, _job(make_job_ctx, ctx), BatchRunner(Spy(), client))

    assert saved_when_called == [5 * 2]  # the five answered chunks were saved first


def test_missing_entry_falls_back(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    results = [_ok(n, ids) for n, ids in enumerate(chunks, 1) if n != 5]
    client = FakeBatchClient([_done(results)])
    inner = FakeRunner()
    job_id = _job(make_job_ctx, ctx)

    assert _run(ctx, job_id, BatchRunner(inner, client)) == "done"

    assert [req.line_ids for req in inner.requests] == [tuple(chunks[4])]
    infos = [e.message for e in _events(ctx, job_id, "info")]
    assert "Batch returned no answer for chunk 5. Sending it as a normal call" in infos


def test_mostly_failed_batch_does_not_fall_back(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    results = [_ok(n, ids) if n in (1, 2) else _err(n) for n, ids in enumerate(chunks, 1)]
    client = FakeBatchClient([_done(results)])
    inner = FakeRunner()
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(inner, client))

    assert outcome == "failed" and inner.requests == []
    (failed,) = _events(ctx, job_id, "failed")
    assert failed.message == (
        "Run stopped: Batch batch-1: 4 of 6 chunks failed; they were not sent as normal calls"
    )
    with ctx.Session() as db:
        assert db.query(Line).filter_by(status="drafted").count() == 4  # the two answered chunks are kept


def _stop_details(ctx, job_id):
    (failed,) = _events(ctx, job_id, "failed")
    return failed.data["diagnostics"]


def test_a_mostly_failed_batch_names_each_failed_chunk(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    results = [_ok(n, ids) if n in (1, 2) else _err(n) for n, ids in enumerate(chunks, 1)]
    results[5] = _unreadable(6)
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(FakeRunner(), FakeBatchClient([_done(results[:5] + results[5:])])))

    details = _stop_details(ctx, job_id)
    assert details["runner"] == "batchy"
    assert [a["title"] for a in details["attempts"]] == ["Chunk 3", "Chunk 4", "Chunk 5", "Chunk 6"]
    assert details["attempts"][0] == {
        "title": "Chunk 3", "runner": "batchy", "line_ids": chunks[2], "response": None,
        "reason": "invalid_request_error: bad body",
    }
    assert details["attempts"][3]["response"] == "not json"
    assert details["attempts"][3]["reason"].startswith("unreadable answer")


def test_a_batch_that_ended_badly_names_the_chunks_it_left(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    state = BatchState("expired", 2, 6, [_ok(1, chunks[0]), _ok(2, chunks[1])], None, "ran out of time")
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(FakeRunner(), FakeBatchClient([state])))

    attempts = _stop_details(ctx, job_id)["attempts"]
    assert [a["title"] for a in attempts] == ["Chunk 3", "Chunk 4", "Chunk 5", "Chunk 6"]
    assert attempts[0]["reason"] == "No answer in the batch (expired: ran out of time)"


def test_two_failed_batches_keep_both_batches_chunks_in_the_details(two_files, make_job_ctx):
    ctx = two_files
    states = {
        "batch-1": [BatchState("completed", 3, 3, [_err(n) for n in (1, 2, 3)], None, None)],
        "batch-2": [BatchState("completed", 3, 3, [_err(n) for n in (4, 5, 6)], None, None)],
    }
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(FakeRunner(), FakeBatchClient(states, split=True)))

    (failed,) = _events(ctx, job_id, "failed")
    assert "batch-1" in failed.message and "batch-2" in failed.message
    assert [a["title"] for a in failed.data["diagnostics"]["attempts"]] == [f"Chunk {n}" for n in range(1, 7)]


def test_a_submit_failure_carries_the_error_as_details(two_files, make_job_ctx, saved):
    ctx = two_files
    client = FakeBatchClient(submit_error=BatchError("HTTP 402: no credits", fatal=True, status=402))
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(FakeRunner(), client))

    (attempt,) = _stop_details(ctx, job_id)["attempts"]
    assert attempt["title"] == "Submit" and attempt["reason"] == "HTTP 402: no credits"
    assert attempt["line_ids"] == [i for ids in _chunk_ids(ctx) for i in ids]


def test_poll_errors_carry_the_last_error_as_details(two_files, make_job_ctx, saved):
    ctx = two_files
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(FakeRunner(), FakeBatchClient([BatchError("network")])))

    (attempt,) = _stop_details(ctx, job_id)["attempts"]
    assert attempt["title"] == "Status check" and attempt["reason"] == "network"


def test_half_failed_batch_still_falls_back(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    results = [_ok(n, ids) if n <= 3 else _err(n) for n, ids in enumerate(chunks, 1)]
    inner = FakeRunner()
    outcome = _run(ctx, _job(make_job_ctx, ctx), BatchRunner(inner, FakeBatchClient([_done(results)])))

    assert outcome == "done" and len(inner.requests) == 3  # three of six is not more than half


def _unreadable(n):
    return {"custom_id": str(n), "response": {"choices": [{"message": {"content": "not json"}}], "usage": {}}, "error": None}


def test_mostly_unreadable_batch_does_not_fall_back(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    results = [_ok(n, ids) if n in (1, 2) else _unreadable(n) for n, ids in enumerate(chunks, 1)]
    inner = FakeRunner()
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(inner, FakeBatchClient([_done(results)])))

    assert outcome == "failed" and inner.requests == []
    (failed,) = _events(ctx, job_id, "failed")
    assert "4 of 6 chunks failed" in failed.message


def test_one_unreadable_answer_falls_back_as_a_normal_call(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    results = [_unreadable(n) if n == 3 else _ok(n, ids) for n, ids in enumerate(chunks, 1)]
    inner = FakeRunner()
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(inner, FakeBatchClient([_done(results)])))

    assert outcome == "done"
    assert [req.line_ids for req in inner.requests] == [tuple(chunks[2])]
    infos = [e.message for e in _events(ctx, job_id, "info")]
    assert any(m.startswith("Batch failed chunk 3 (unreadable answer") for m in infos)


def _empty(n):
    return {"custom_id": str(n), "response": {"choices": [{"message": {"content": "{}"}}], "usage": {}}, "error": None}


def test_mostly_empty_answers_do_not_fall_back(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    results = [_ok(n, ids) if n in (1, 2) else _empty(n) for n, ids in enumerate(chunks, 1)]
    inner = FakeRunner()
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(inner, FakeBatchClient([_done(results)])))

    assert outcome == "failed" and inner.requests == []
    (failed,) = _events(ctx, job_id, "failed")
    assert "4 of 6 chunks failed" in failed.message


def test_one_empty_answer_falls_back_as_a_normal_call(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    results = [_empty(n) if n == 3 else _ok(n, ids) for n, ids in enumerate(chunks, 1)]
    inner = FakeRunner()
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(inner, FakeBatchClient([_done(results)])))

    assert outcome == "done"
    assert [req.line_ids for req in inner.requests] == [tuple(chunks[2])]
    infos = [e.message for e in _events(ctx, job_id, "info")]
    assert any(m.startswith("Batch failed chunk 3 (no usable entry") for m in infos)


def test_an_unreadable_answers_cost_is_still_counted(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    bad = {"custom_id": "3", "response": {"choices": [{"message": {"content": "not json"}}],
                                          "usage": {"prompt_tokens": 40, "completion_tokens": 10, "cost": 0.01}}, "error": None}
    results = [bad if n == 3 else _ok(n, ids, cost=0.01) for n, ids in enumerate(chunks, 1)]
    inner = FakeRunner()
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(inner, FakeBatchClient([_done(results, cost=0.06)])))

    assert [req.line_ids for req in inner.requests] == [tuple(chunks[2])]  # still a normal call
    (done,) = _events(ctx, job_id, "batch_done")
    assert done.data["cost"] == 0.06 and done.data["counted"] is False
    assert [e.data["cost"] for e in _events(ctx, job_id, "reply") if e.data.get("batch")] == [0.01] * 6
    with ctx.Session() as db:
        from app.translation.events import event_figures

        assert event_figures(db, job_id)["cost"] == pytest.approx(0.06)


@pytest.mark.parametrize("status", ["expired", "failed", "cancelled"])
def test_ended_badly_batch_does_not_fall_back(two_files, make_job_ctx, status):
    ctx = two_files
    client = FakeBatchClient([BatchState(status, 0, 6, None, None, None)])
    inner = FakeRunner()
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(inner, client))

    assert outcome == "failed" and inner.requests == []
    (failed,) = _events(ctx, job_id, "failed")
    assert failed.message == f"Run stopped: Batch batch-1 {status}; 6 chunks were not sent as normal calls"
    assert client.deletes == []  # only a completed batch is deleted


def test_expired_batch_keeps_the_answers_it_has_and_names_its_error(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    state = BatchState("expired", 2, 6, [_ok(1, chunks[0]), _ok(2, chunks[1])], None, "ran out of time")
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(FakeRunner(), FakeBatchClient([state])))

    assert outcome == "failed"
    (failed,) = _events(ctx, job_id, "failed")
    assert failed.message == "Run stopped: Batch batch-1 expired (ran out of time); 4 chunks were not sent as normal calls"
    with ctx.Session() as db:
        assert db.query(Line).filter_by(status="drafted").count() == 4


def test_an_ended_badly_batch_with_every_answer_says_its_answers_were_saved(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    state = BatchState("expired", 3, 3, [_ok(n, ids) for n, ids in enumerate(chunks, 1)], None, None)
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(FakeRunner(), FakeBatchClient([state])))

    assert outcome == "failed"
    (failed,) = _events(ctx, job_id, "failed")
    assert failed.message == "Run stopped: Batch batch-1 expired; its answers were saved"
    with ctx.Session() as db:
        assert db.query(Line).filter_by(status="drafted").count() == len(chunks) * 2


def test_batch_answer_keeps_a_person_edit(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    target = chunks[0][0]
    with ctx.Session() as db:  # the owner approves a line while the batch is out
        db.query(Line).filter_by(id=target).update({"status": "approved", "translation": "Mine"})
        db.commit()
    client = FakeBatchClient([_done([_ok(n, ids) for n, ids in enumerate(chunks, 1)])])

    _run(ctx, _job(make_job_ctx, ctx), BatchRunner(FakeRunner(), client))

    line = _lines(ctx, [target])[target]
    assert line.translation == "Mine" and line.status == "approved"


def test_batch_errors_do_not_feed_streaks(two_files, make_job_ctx, monkeypatch):
    from app.translation.ladder import Streaks

    ctx = two_files
    chunks = _chunk_ids(ctx)
    calls = []
    monkeypatch.setattr(Streaks, "failed", lambda self, error: calls.append("failed"))
    monkeypatch.setattr(Streaks, "blocked", lambda self, text: calls.append("blocked"))
    results = [_err(n, code="server_error") if n in (1, 2, 3) else _ok(n, ids) for n, ids in enumerate(chunks, 1)]

    outcome = _run(ctx, _job(make_job_ctx, ctx), BatchRunner(FakeRunner(), FakeBatchClient([_done(results)])))

    assert outcome == "done" and calls == []


def test_a_non_2xx_response_counts_as_an_error(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    bad = {"custom_id": "2", "response": {"status_code": 400, "body": {"error": {"code": "400", "message": "nope"}}}}
    results = [bad if n == 2 else _ok(n, ids) for n, ids in enumerate(chunks, 1)]
    inner = FakeRunner()
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(inner, FakeBatchClient([_done(results)])))

    assert [req.line_ids for req in inner.requests] == [tuple(chunks[1])]
    infos = [e.message for e in _events(ctx, job_id, "info")]
    assert "Batch failed chunk 2 (400: 400: nope). Sending it as a normal call" in infos


def test_error_text_is_trimmed(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    results = [_err(n, message="x" * 500) if n == 1 else _ok(n, ids) for n, ids in enumerate(chunks, 1)]
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(FakeRunner(), FakeBatchClient([_done(results)])))

    (info,) = [e.message for e in _events(ctx, job_id, "info") if e.message.startswith("Batch failed chunk 1")]
    assert len(info) < 300 and "x" * 150 in info and "x" * 201 not in info


def test_batch_done_event(two_files, make_job_ctx, monkeypatch):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    clock = iter([0.0, 552.0])
    monkeypatch.setattr(batch_stage, "time", SimpleNamespace(monotonic=lambda: next(clock), sleep=lambda s: None))
    results = [_err(4) if n == 4 else _ok(n, ids) for n, ids in enumerate(chunks, 1)]
    client = FakeBatchClient([_done(results, cost=1.84)])
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(FakeRunner(), client))

    (done,) = _events(ctx, job_id, "batch_done")
    assert done.message == "Batch batch-1 completed in 9 min 12 s: 5 answered, 1 failed, cost $1.84"
    assert done.decision is True
    assert done.data["cost"] == 1.84 and done.data["counted"] is True and done.data["batch_id"] == "batch-1"
    with ctx.Session() as db:
        from app.translation.events import event_figures

        assert event_figures(db, job_id)["cost"] == pytest.approx(1.84)


def test_batch_done_is_not_counted_when_results_carry_their_own_cost(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    results = [_ok(n, ids, cost=0.01) for n, ids in enumerate(chunks, 1)]
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(FakeRunner(), FakeBatchClient([_done(results, cost=0.06)])))

    (done,) = _events(ctx, job_id, "batch_done")
    assert done.data["cost"] == 0.06 and done.data["counted"] is False
    assert [e.data["cost"] for e in _events(ctx, job_id, "reply")] == [0.01] * 6
    with ctx.Session() as db:
        from app.translation.events import event_figures

        figures = event_figures(db, job_id)
    assert figures["cost"] == pytest.approx(0.06) and figures["batch_cost"] == pytest.approx(0.06)


def test_batch_done_without_a_cost(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    job_id = _job(make_job_ctx, ctx)

    _run(ctx, job_id, BatchRunner(FakeRunner(), FakeBatchClient([_done([_ok(n, i) for n, i in enumerate(chunks, 1)])])))

    (done,) = _events(ctx, job_id, "batch_done")
    assert done.message.startswith("Batch batch-1 completed in ") and done.message.endswith(": 6 answered, 0 failed")


def test_delete_after_save(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    seen = []

    def count():
        with ctx.Session() as db:
            seen.append(db.query(Line).filter_by(status="drafted").count())

    client = FakeBatchClient([_done([_ok(n, ids) for n, ids in enumerate(chunks, 1)])], on_delete=count)

    _run(ctx, _job(make_job_ctx, ctx), BatchRunner(FakeRunner(), client))

    assert client.deletes == ["batch-1"] and seen == [12]


def test_delete_failure_is_info(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    error = BatchError("HTTP 409: not finished", status=409)
    client = FakeBatchClient([_done([_ok(n, ids) for n, ids in enumerate(chunks, 1)])], delete_error=error)
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(FakeRunner(), client))

    assert outcome == "done"
    infos = [e.message for e in _events(ctx, job_id, "info")]
    assert "Batch batch-1: could not delete it at OpenRouter (HTTP 409: not finished)" in infos
    assert _events(ctx, job_id, "failed") == []


def test_a_halted_run_saves_the_answers_and_makes_no_normal_call(two_files, make_job_ctx):
    ctx = two_files
    chunks = _chunk_ids(ctx)
    client = FakeBatchClient(
        {
            "batch-1": [_done([_ok(1, chunks[0]), _err(2), _ok(3, chunks[2], skip=(chunks[2][1],))])],
            "batch-2": [BatchError("network")],
        },
        split=True,
    )
    inner = FakeRunner()
    job_id = _job(make_job_ctx, ctx)

    outcome = _run(ctx, job_id, BatchRunner(inner, client))

    assert outcome == "failed" and inner.requests == []  # neither the errored chunk nor the missing line was sent
    assert _lines(ctx, chunks[0])[chunks[0][0]].translation == f"EN{chunks[0][0]}"
    assert _lines(ctx, chunks[2])[chunks[2][0]].translation == f"EN{chunks[2][0]}"


@pytest.mark.parametrize('enabled', [False, True])
def test_batch_request_uses_draft_context_and_effective_semantics(ctx_with_lines, make_job_ctx, saved, enabled):
    from app.db.models import Project
    from app.projects import parser_config
    from app.translation.pipeline import build_request

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.engine = 'hibiki'
        project.parser_config = {'semantic_macros': {'一人称': 'first_person'}} if enabled else {}
        line = db.get(Line, lines[1].id)
        line.line_type, line.source_raw = 'dialogue', '[一人称]の[名前]'
        db.commit()
        chunk = [db.get(Line, l.id) for l in lines[1:3]]
        expected = build_request(db, project, chunk, parser_config(project))
    client = FakeBatchClient([_state('completed', 3, 3)])
    _run(ctx, _job(make_job_ctx, ctx), BatchRunner(FakeRunner(), client))
    messages = client.submits[0][0][1]['messages']
    assert messages[0]['content'] == expected.system
    assert messages[1]['content'] == expected.user
    assert ('⟪SELF0:first-person⟫の[[T1]]' if enabled else '[[T0]]の[[T1]]') in expected.user


@pytest.mark.parametrize('change', ['mapping', 'remove_mapping', 'engine', 'line_type'])
def test_outstanding_batch_rejects_stale_policy_through_pause_resume(ctx_with_lines, make_job_ctx, change):
    from app.db.models import Project

    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.engine = 'hibiki'
        if change == 'remove_mapping':
            project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
        db.commit()
    chunks = _chunk_ids(ctx)
    target = chunks[0][0]
    replies = [_ok(n, ids, skip=(ids[-1],) if n == 1 else ()) for n, ids in enumerate(chunks, 1)]
    client = FakeBatchClient([_state('in_progress', 0), _done(replies)])
    inner = FakeRunner()
    job_id = _job(make_job_ctx, ctx)
    calls = []
    def pause_and_change(_seconds):
        calls.append(1)
        with ctx.Session() as db:
            if len(calls) == 1:
                db.get(Job, job_id).status = 'paused'
                if change == 'mapping':
                    db.query(Project).one().parser_config = {'semantic_macros': {'一人称': 'first_person'}}
                elif change == 'remove_mapping':
                    db.query(Project).one().parser_config = {}
                elif change == 'engine':
                    db.query(Project).one().engine = 'kirikiri'
                else:
                    db.get(Line, target).line_type = 'choice'
            elif len(calls) == 2:
                db.get(Job, job_id).status = 'running'
            db.commit()
    _run(ctx, job_id, BatchRunner(inner, client), pause_and_change)
    with ctx.Session() as db:
        assert db.get(Line, target).translation is None
        assert db.query(Revision).filter_by(line_id=target, job_id=job_id).count() == 0
        assert any('settings changed' in entry['error'].lower() for entry in db.get(Job, job_id).log)
    assert not any(target in request.line_ids for request in inner.requests)
    assert [event.message for event in _events(ctx, job_id, 'info') if event.message in ('Paused', 'Resumed')] == ['Paused', 'Resumed']


def test_batch_retry_cannot_save_after_policy_changes_during_retry(ctx_with_lines, make_job_ctx):
    from app.db.models import Project

    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        db.query(Project).one().engine = 'hibiki'
        db.commit()
    chunks = _chunk_ids(ctx)
    results = [_ok(n, ids, skip=(ids[-1],) if n == 1 else ()) for n, ids in enumerate(chunks, 1)]
    class ChangingRunner(FakeRunner):
        def translate(self, request, on_retry=None):
            with ctx.Session() as db:
                db.query(Project).one().parser_config = {'semantic_macros': {'一人称': 'first_person'}}
                db.commit()
            return super().translate(request, on_retry)
    runner = ChangingRunner()
    job_id = _job(make_job_ctx, ctx)
    _run(ctx, job_id, BatchRunner(runner, FakeBatchClient([_done(results)])))
    assert len(runner.requests) == 1
    with ctx.Session() as db:
        assert db.query(Revision).filter_by(job_id=job_id).count() == 0
        assert all(db.get(Line, lid).translation is None for lid in chunks[0])
        assert any('settings changed' in entry['error'].lower() for entry in db.get(Job, job_id).log)


def test_batch_body_carries_schema_without_provider():
    from app.translation.response_schemas import typed
    from app.translation.runners import ApiRunner, ChunkRequest

    runner = ApiRunner(_config(structured_output=True), "key")
    body = runner._payload(typed(ChunkRequest("s", "u", (4,)), {"type": "string"}))
    assert body["response_format"]["type"] == "json_schema" and "provider" not in body
