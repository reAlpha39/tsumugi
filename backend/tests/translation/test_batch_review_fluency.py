"""First Review and Fluency by OpenRouter batch: the answers are the stage's own replies, parsed against the real
request and saved through the stage's own path; the re-review never batches."""

import json
import threading

import pytest

from app.db.models import AiResponse, Job, Line
from app.qc.rules import apply_qc
from app.translation import pipeline
from app.translation.pipeline import run_job
from tests.fakes import FakeReviewRunner
from tests.fixtures import SAMPLE_CONFIG
from tests.translation.test_batch_stage import (  # noqa: F401 (two_files is a fixture)
    BatchRunner,
    FakeBatchClient,
    _done,
    _events,
    _set_status,
    two_files,
)
from tests.translation.test_pipeline_rereview_check import FLUENCY, FakeCheckRunner, _fluent
from tests.translation.test_pipeline_judge import (
    OPTION_TEXT,
    PICK_ADD,
    FakeJudgeRunner,
    _ask,
    _forms,
    _judge_rows,
    _translation,
    _world,
)


def _draft(ctx, ids=None):
    """Every untranslated line, drafted as "Draft <id>" with QC applied; returns the ids in file order."""
    with ctx.Session() as db:
        lines = db.query(Line).filter(Line.status == "untranslated").order_by(Line.file_id, Line.ordinal).all()
        for line in lines:
            line.status, line.translation = "drafted", f"Draft {line.id}"
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()
        return [line.id for line in lines]


def _entry(n, answers):
    """A batch result entry holding a Review or Fluency reply for chunk n."""
    body = {"choices": [{"message": {"content": json.dumps(answers)}}], "usage": {"prompt_tokens": 40, "completion_tokens": 10}}
    return {"custom_id": str(n), "response": body, "error": None}


def _keep(ids):
    return {str(i): {"action": "keep"} for i in ids}


def _chunks(ids, size):
    return [ids[i : i + size] for i in range(0, len(ids), size)]


def _job(make_job_ctx, ctx):
    return make_job_ctx(ctx, stage="draft", options={"pipeline": True})


def test_batch_review_submits_every_chunk_and_saves_its_actions(two_files, make_job_ctx):
    ctx = two_files
    ids = _draft(ctx)
    chunks = _chunks(ids, 2)
    rewritten, flagged, kept = chunks[0][0], chunks[0][1], chunks[1][0]
    answers = [_keep(c) for c in chunks]
    answers[0] = {
        str(rewritten): {"action": "rewrite", "text": f"Better {rewritten}", "note": "why"},
        str(flagged): {"action": "flag", "note": "check"},
    }
    client = FakeBatchClient([_done([_entry(n, a) for n, a in enumerate(answers, 1)])])
    inner = FakeReviewRunner()
    job_id = _job(make_job_ctx, ctx)

    outcome = run_job(ctx, job_id, BatchRunner(inner, client), chunk_size=2, stage="review")

    assert outcome == "done"
    assert len(client.submits) == 1 and len(client.submits[0]) == 6
    assert inner.requests == []  # every answer came from the batch
    with ctx.Session() as db:
        assert db.get(Line, rewritten).translation == f"Better {rewritten}"
        assert db.query(AiResponse).filter_by(line_id=rewritten, stage="review").one().action == "rewrote"
        assert db.query(AiResponse).filter_by(line_id=flagged, stage="review").one().action == "flagged"
        assert db.get(Line, kept).translation == f"Draft {kept}"
    replies = _events(ctx, job_id, "reply")
    assert replies and all(e.data["batch"] is True for e in replies)


def _twelve_in_one_file(ctx):
    with ctx.Session() as db:
        file_id = db.query(Line.file_id).first()[0]
        db.add_all(
            Line(file_id=file_id, ordinal=100 + i, line_type="narration", source_raw=f"追加{i}", source_hash=f"x{i}")
            for i in range(6)
        )
        db.commit()
    return _draft(ctx)


def test_batch_fluency_chunks_are_at_most_ten_lines(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    ids = _twelve_in_one_file(ctx)
    assert len(ids) == 12
    chunks = _chunks(ids, 10)
    client = FakeBatchClient([_done([_entry(n, _keep(c)) for n, c in enumerate(chunks, 1)])])
    job_id = _job(make_job_ctx, ctx)

    outcome = run_job(ctx, job_id, BatchRunner(FakeReviewRunner(), client), chunk_size=30, stage="fluency")

    assert outcome == "done"
    assert len(client.submits[0]) == 2  # 10 + 2


def test_batch_fluency_saves_a_rewrite_through_the_guard(two_files, make_job_ctx):
    ctx = two_files
    ids = _draft(ctx)
    chunks = _chunks(ids, 2)
    target = chunks[0][0]
    answers = [_keep(c) for c in chunks]
    answers[0][str(target)] = {"action": "rewrite", "text": f"Smoother {target}", "note": "flow"}
    client = FakeBatchClient([_done([_entry(n, a) for n, a in enumerate(answers, 1)])])
    job_id = _job(make_job_ctx, ctx)

    outcome = run_job(ctx, job_id, BatchRunner(FakeReviewRunner(), client), chunk_size=2, stage="fluency")

    assert outcome == "done"
    with ctx.Session() as db:
        assert db.get(Line, target).translation == f"Smoother {target}"
        assert db.query(AiResponse).filter_by(line_id=target, stage="fluency").one().action == "rewrote"
        assert db.get(Job, job_id).summary["fluency"]["rewrote"] == 1


def test_review_answers_with_no_usable_entry_fail_the_stage(two_files, make_job_ctx):
    ctx = two_files
    ids = _draft(ctx)
    chunks = _chunks(ids, 2)
    answers = [_keep(c) if n <= 2 else {str(c[0]): {"action": "maybe"}} for n, c in enumerate(chunks, 1)]
    client = FakeBatchClient([_done([_entry(n, a) for n, a in enumerate(answers, 1)])])
    inner = FakeReviewRunner()
    job_id = _job(make_job_ctx, ctx)

    outcome = run_job(ctx, job_id, BatchRunner(inner, client), chunk_size=2, stage="review")

    assert outcome == "failed" and inner.requests == []
    (failed,) = _events(ctx, job_id, "failed")
    assert "4 of 6 chunks failed" in failed.message


def test_rereview_with_a_batch_review_runner_makes_normal_calls(two_files, make_job_ctx):
    ctx = two_files
    ids = _draft(ctx)
    client = FakeBatchClient()
    inner = FakeReviewRunner()
    job_id = _job(make_job_ctx, ctx)
    with ctx.Session() as db:  # Auto-fix repaired a line in this job, so the re-review has something to read
        db.add(AiResponse(job_id=job_id, line_id=ids[0], stage="autofix", author="test", action="fixed"))
        db.commit()

    run_job(ctx, job_id, BatchRunner(inner, client), chunk_size=2, stage="review", repairs_only=True)

    assert client.submits == [] and client.gets == []
    assert inner.requests != []


class EditingClient(FakeBatchClient):
    """Runs `edit` in the first get(), as an owner editing a line while the batch is out."""

    def __init__(self, states, edit):
        super().__init__(states)
        self.edit = edit

    def get(self, batch_id):
        edit, self.edit = self.edit, None
        if edit:
            edit()
        return super().get(batch_id)


@pytest.mark.parametrize("stage", ["review", "fluency"])
def test_english_changed_during_the_wait_is_not_overwritten(two_files, make_job_ctx, stage):
    ctx = two_files
    ids = _draft(ctx)
    chunks = _chunks(ids, 2)
    target = chunks[0][0]
    answers = [_keep(c) for c in chunks]
    answers[0][str(target)] = {"action": "rewrite", "text": f"Better {target}", "note": "why"}

    def edit():
        with ctx.Session() as db:
            db.get(Line, target).translation = "Edited"  # status stays drafted
            db.commit()

    client = EditingClient([_done([_entry(n, a) for n, a in enumerate(answers, 1)])], edit)
    job_id = _job(make_job_ctx, ctx)

    run_job(ctx, job_id, BatchRunner(FakeReviewRunner(), client), chunk_size=2, stage=stage)

    with ctx.Session() as db:
        assert db.get(Line, target).translation == "Edited"


def test_batch_fluency_asks_the_judge_before_saving(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    answer = {str(line_id): {"action": "rewrite", "text": "Atashi-chan-sama is here!", "note": "smoother",
                             "ask": _ask(entry_id)}}
    client = FakeBatchClient([_done([_entry(1, answer)])])
    inner, judge = FakeReviewRunner(), FakeJudgeRunner(PICK_ADD)
    job_id = _job(make_job_ctx, ctx)

    outcome = run_job(ctx, job_id, BatchRunner(inner, client), chunk_size=30, stage="fluency",
                      judge=judge, judge_gate=threading.Semaphore(2))

    assert outcome == "done"
    assert len(judge.requests) == 1  # asked once, as a normal call
    assert inner.requests == []
    assert _translation(ctx, line_id) == OPTION_TEXT  # the judge's pick is what was saved
    (row,) = _judge_rows(ctx)
    assert row.action == "picked" and row.line_id == line_id
    assert [f.text for f in _forms(ctx, entry_id, "listed")] == ["the great me"]


def _record_saves(monkeypatch, after=None):
    """Wraps pipeline._save: records (file id, chunk index) per call and runs `after(index)` once it has saved."""
    saves = []
    real = pipeline._save

    def save(db, run, job, chunk, *args, **kwargs):
        real(db, run, job, chunk, *args, **kwargs)
        saves.append((chunk[0].file_id, run.chunk_index))
        if after:
            after(run.chunk_index)

    monkeypatch.setattr(pipeline, "_save", save)
    return saves


def test_batch_review_saves_files_in_parallel_each_in_order(two_files, make_job_ctx, monkeypatch):
    ctx = two_files
    ids = _draft(ctx)
    chunks = _chunks(ids, 2)
    client = FakeBatchClient([_done([_entry(n, _keep(c)) for n, c in enumerate(chunks, 1)])])
    saves = _record_saves(monkeypatch)
    job_id = _job(make_job_ctx, ctx)

    outcome = run_job(ctx, job_id, BatchRunner(FakeReviewRunner(), client), chunk_size=2, stage="review")

    assert outcome == "done"
    by_file = {}
    for file_id, index in saves:
        by_file.setdefault(file_id, []).append(index)
    assert sorted(by_file.values()) == [[1, 2, 3], [4, 5, 6]]


def test_pause_during_the_save_holds_before_the_next_chunk(ctx_with_lines, make_job_ctx, monkeypatch):
    ctx, _ = ctx_with_lines  # one file, so no other worker is mid-save when the pause lands
    ids = _draft(ctx)
    chunks = _chunks(ids, 2)
    client = FakeBatchClient([_done([_entry(n, _keep(c)) for n, c in enumerate(chunks, 1)])])
    job_id = _job(make_job_ctx, ctx)
    status_at_save = {}

    def after(index):
        with ctx.Session() as db:
            status_at_save[index] = db.get(Job, job_id).status
        if index == 1:
            _set_status(ctx, job_id, "paused")

    _record_saves(monkeypatch, after)
    ticks = []

    def sleep(seconds):
        ticks.append(seconds)
        if len(ticks) == 2:
            _set_status(ctx, job_id, "running")

    outcome = run_job(ctx, job_id, BatchRunner(FakeReviewRunner(), client), chunk_size=2, stage="review", sleep=sleep)

    assert outcome == "done" and len(ticks) >= 2
    assert set(status_at_save) == {1, 2, 3}
    assert all(status == "running" for index, status in status_at_save.items() if index != 1)


def test_stop_during_the_save_saves_without_follow_up_calls(two_files, make_job_ctx, monkeypatch):
    ctx = two_files
    ids = _draft(ctx)
    chunks = _chunks(ids, 2)
    left_out = chunks[2][1]  # would be resent as a normal call if the save still made calls
    answers = [{str(i): {"action": "rewrite", "text": f"Better {i}", "note": "why"} for i in c if i != left_out}
               for c in chunks]
    client = FakeBatchClient([_done([_entry(n, a) for n, a in enumerate(answers, 1)])])
    inner = FakeReviewRunner()
    job_id = _job(make_job_ctx, ctx)
    _record_saves(monkeypatch, lambda index: _set_status(ctx, job_id, "cancelled") if index == 1 else None)

    outcome = run_job(ctx, job_id, BatchRunner(inner, client), chunk_size=2, stage="review")

    assert outcome == "cancelled"
    assert inner.requests == []  # no resend, no judge
    with ctx.Session() as db:
        assert db.get(Job, job_id).status == "cancelled"
        for i in ids:
            expected = f"Draft {i}" if i == left_out else f"Better {i}"
            assert db.get(Line, i).translation.strip('"') == expected  # a speech line gets quotes


def _fluent_batch(ctx, make_job_ctx, monkeypatch, *, stop=False, both=False):
    """A batch first Review that restores a line Fluency rewrote in an earlier run; returns its texts and the check."""
    ids = _draft(ctx)
    chunks = _chunks(ids, 2)
    lid = chunks[1][0]
    _fluent(ctx, lid, _job(make_job_ctx, ctx))
    answers = [_keep(c) for c in chunks]
    answers[1][str(lid)] = {"action": "restore", "note": "lost a nuance"}
    if both:
        _fluent(ctx, chunks[1][1], _job(make_job_ctx, ctx))
        answers[1][str(chunks[1][1])] = {"action": "restore", "note": "lost a nuance"}
    client = FakeBatchClient([_done([_entry(n, a) for n, a in enumerate(answers, 1)])])
    check = FakeCheckRunner({lid: {"action": "keep", "note": "only a hedge"}})
    job_id = _job(make_job_ctx, ctx)
    if stop:
        _record_saves(monkeypatch, lambda index: _set_status(ctx, job_id, "cancelled") if index == 1 else None)
    run_job(ctx, job_id, BatchRunner(FakeReviewRunner(), client), chunk_size=2, stage="review", check=check)
    with ctx.Session() as db:
        reviewed = {r.line_id for r in db.query(AiResponse).filter_by(job_id=job_id, stage="review")}
        return lid, chunks[1][1], db.get(Line, lid).translation, reviewed, check


def test_a_batch_review_checks_restores_of_fluency_lines(two_files, make_job_ctx, monkeypatch):
    lid, _, text, reviewed, check = _fluent_batch(two_files, make_job_ctx, monkeypatch)
    assert len(check.check_requests()) == 1 and text == FLUENCY and lid in reviewed


def test_a_batch_review_asks_two_restores_in_one_check_call(two_files, make_job_ctx, monkeypatch):
    *_, check = _fluent_batch(two_files, make_job_ctx, monkeypatch, both=True)
    assert [len(r.line_ids) for r in check.check_requests()] == [2]


def test_a_stop_during_the_batch_save_leaves_unchecked_restores_for_the_next_run(two_files, make_job_ctx, monkeypatch):
    lid, other, text, reviewed, check = _fluent_batch(two_files, make_job_ctx, monkeypatch, stop=True)
    assert check.requests == [] and text == FLUENCY
    assert lid not in reviewed and other in reviewed  # the paid answers that need no check are kept
