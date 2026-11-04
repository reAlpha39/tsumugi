import threading

from app.db.models import Job, JobEvent, Line
from app.translation.pipeline import MISSING_ERROR, run_job
from app.translation.runners import Reply, RunnerError, RunnerResult
from app.translation.speakers import SYSTEM_PREFIX
from tests.fakes import FakeRunner


class AnswerRunner(FakeRunner):
    def __init__(self, answer):
        super().__init__()
        self.answer = answer

    def translate(self, req, on_retry=None):
        if req.system.startswith(SYSTEM_PREFIX):
            return super().translate(req, on_retry)
        self.requests.append(req)
        ids = self.answer(req.line_ids, len(self.requests))
        if isinstance(ids, RunnerError):
            raise ids
        return RunnerResult({i: Reply(f"EN{i}", None) for i in ids}, 1, 1, 1, self.model)


def setup(ctx, lines, count):
    ids = [line.id for line in lines[1:count + 1]]
    with ctx.Session() as db:
        for line in lines[count + 1:]:
            db.get(Line, line.id).status = "approved"
        db.commit()
    return ids


def requests(runner):
    return [list(req.line_ids) for req in runner.requests]


def notes(ctx, job_id):
    with ctx.Session() as db:
        return [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="retry").order_by(JobEvent.id)]


def test_one_left_out_line_is_retried_once(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    ids = setup(ctx, lines, 3)
    runner = AnswerRunner(lambda part, n: part[:2] if n == 1 else part)
    job = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job, runner)
    assert requests(runner) == [ids, ids[2:]]
    assert "Retrying them alone" in notes(ctx, job)[0]


def test_several_left_out_lines_are_split_in_halves(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    ids = setup(ctx, lines, 6)
    runner = AnswerRunner(lambda part, n: part[:1] if n == 1 else part)
    job = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job, runner)
    assert requests(runner) == [ids, ids[1:3], ids[3:]]
    assert notes(ctx, job) == [
        f"{runner.name} left 5 lines, #{ids[1]} to #{ids[-1]} out of its reply. Splitting: sending lines #{ids[1]}, #{ids[2]}, prompt {runner.requests[1].prompt_chars:,} characters",
        f"{runner.name} left 5 lines, #{ids[1]} to #{ids[-1]} out of its reply. Splitting: sending lines #{ids[3]}, #{ids[4]}, #{ids[5]}, prompt {runner.requests[2].prompt_chars:,} characters",
    ]


def test_a_line_never_answered_fails_once_and_is_not_sent_alone_twice(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    ids = setup(ctx, lines, 4)
    runner = AnswerRunner(lambda part, n: [])
    job = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job, runner)
    with ctx.Session() as db:
        assert sorted(db.get(Job, job).log, key=lambda row: row['line_ids']) == [
            {"line_ids": [i], "error": MISSING_ERROR} for i in ids
        ]
    assert all(requests(runner).count([i]) == 1 for i in ids)


def test_a_runner_error_fails_only_its_half(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    ids = setup(ctx, lines, 4)
    runner = AnswerRunner(lambda part, n: [] if n == 1 else RunnerError("broken") if list(part) == ids[:2] else part)
    job = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job, runner)
    with ctx.Session() as db:
        assert db.get(Job, job).log == [{"line_ids": ids[:2], "error": "Runner error: broken"}]
        assert all(db.get(Line, i).status == "drafted" for i in ids[2:])
        failed = db.query(JobEvent).filter_by(job_id=job, kind="failed").one()
    attempts = failed.data["diagnostics"]["attempts"]
    assert [attempt["line_ids"] for attempt in attempts] == [ids[:2], ids[:2]]
    assert [attempt["response"] for attempt in attempts] == [None, None]


def test_failed_lines_keep_only_their_own_initial_and_recursive_retry_traces(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    ids = setup(ctx, lines, 4)

    class TraceRunner(AnswerRunner):
        def translate(self, req, on_retry=None):
            if req.system.startswith(SYSTEM_PREFIX):
                return super().translate(req, on_retry)
            self.requests.append(req)
            n = len(self.requests)
            return RunnerResult({}, 1, 1, 1, self.model, diagnostic_response=f"response-{n}")

    runner = TraceRunner(lambda part, n: [])
    job = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job, runner)
    with ctx.Session() as db:
        failures = db.query(JobEvent).filter_by(job_id=job, kind="failed").all()
    actual_by_id = {line_id: [] for line_id in ids}
    for event in failures:
        for attempt in event.data["diagnostics"]["attempts"]:
            assert len(attempt["line_ids"]) == 1
            actual_by_id[attempt["line_ids"][0]].append(attempt["response"])
    expected_by_id = {
        line_id: [f"response-{n}" for n, req in enumerate(runner.requests, 1) if line_id in req.line_ids]
        for line_id in ids
    }
    assert actual_by_id == expected_by_id


def test_a_stop_between_split_resends_sends_nothing_more(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    ids = setup(ctx, lines, 4)
    job = make_job_ctx(ctx, stage="draft", options={})
    def answer(part, n):
        if n == 2:
            with ctx.Session() as db:
                db.get(Job, job).status = "cancelled"
                db.commit()
        return []
    runner = AnswerRunner(answer)
    assert run_job(ctx, job, runner) == "cancelled"
    assert requests(runner) == [ids, ids[:2]]


def test_left_out_lines_are_not_sent_to_the_fallback(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    ids = setup(ctx, lines, 4)
    runner = AnswerRunner(lambda part, n: [] if n == 1 else part)
    fallback = FakeRunner()
    job = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job, runner, fallback=fallback, fallback_gate=threading.Semaphore(1))
    assert requests(runner) == [ids, ids[:2], ids[2:]]
    assert fallback.requests == []
