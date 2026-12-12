"""First Review and Fluency by OpenRouter batch: the answers are the stage's own replies, parsed against the real
request and saved through the stage's own path; the re-review never batches."""

import json

import pytest

from app.db.models import AiResponse, Job, Line
from app.qc.rules import apply_qc
from app.translation.pipeline import run_job
from tests.fakes import FakeReviewRunner
from tests.fixtures import SAMPLE_CONFIG
from tests.translation.test_batch_stage import (  # noqa: F401 (two_files is a fixture)
    BatchRunner,
    FakeBatchClient,
    _done,
    _events,
    two_files,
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
