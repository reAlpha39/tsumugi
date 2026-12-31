"""A stage hands its longest files out first and saves that order for the Pipeline page's Files list.

The pool is replaced by one that runs the files one by one in the order they are handed out, so no test here depends
on thread timing."""

import pytest

from app.db.models import AiResponse, Job, Line, ScriptFile
from app.translation import pipeline
from app.translation.autofix import make_autofix_chunks
from app.translation.pipeline import run_job
from tests.fakes import FakeEscalateRunner, FakeFluencyRunner, FakeReviewRunner, FakeRunner

FLAG = {"stage": "review", "author": "agy", "note": "check this", "created_at": "2026-10-28T10:00:00Z"}
ISSUE = {"rule": "BOX_OVERFLOW", "severity": "warning", "message": "too long"}
DRAFTED = {"status": "drafted", "translation": "Text."}
BROKEN = {**DRAFTED, "qc_status": "warning", "qc_issues": [ISSUE]}
# stage -> its runner, and what its lines need to be selected
STAGES = {
    "draft": (FakeRunner, {}),
    "review": (FakeReviewRunner, DRAFTED),
    "fluency": (FakeFluencyRunner, DRAFTED),
    "rereview": (FakeReviewRunner, DRAFTED),
    "escalate": (FakeEscalateRunner, {**DRAFTED, "flags": [FLAG]}),
}


class OneByOne:
    def __init__(self, workers):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def map(self, work, items):
        return [work(item) for item in items]


@pytest.fixture(autouse=True)
def one_by_one(monkeypatch):
    monkeypatch.setattr(pipeline, "ThreadPoolExecutor", OneByOne)


@pytest.fixture
def ctx(ctx_with_lines):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        db.query(Line).update({"status": "approved", "translation": "X"})  # only the lines a test adds are selected
        db.commit()
    return ctx


def add_files(ctx, sizes, **fields) -> list[list[int]]:
    """One file per size, `f0.ks` first; the line ids of each. Every text differs, so no line is a repeated scene."""
    with ctx.Session() as db:
        files = []
        for n, size in enumerate(sizes):
            script = ScriptFile(relative_path=f"f{n}.ks", source_sha256="x")
            db.add(script)
            db.flush()
            lines = [Line(file_id=script.id, ordinal=i, line_type="narration", source_raw=f"行{n}の{i}",
                          source_hash=f"{n}-{i}", **fields) for i in range(size)]
            db.add_all(lines)
            db.flush()
            files.append([line.id for line in lines])
        db.commit()
        return files


def run_stage(ctx, job_id, stage, runner, **kwargs):
    if stage == "rereview":
        run_job(ctx, job_id, runner, stage="review", repairs_only=True, **kwargs)
    else:
        run_job(ctx, job_id, runner, stage=stage, **kwargs)


def started(runner, files) -> list[int]:
    """The numbers of the files in the order the runner first saw them."""
    file_of = {line_id: n for n, ids in enumerate(files) for line_id in ids}
    return list(dict.fromkeys(file_of[request.line_ids[0]] for request in runner.requests))


def saved_order(ctx, job_id) -> list[str]:
    with ctx.Session() as db:
        return db.get(Job, job_id).summary["stage_order"]


def one_worker(runner):
    runner.max_concurrency = 1
    return runner


# --- the order files are handed out in ---------------------------------------------------------------------------


@pytest.mark.parametrize("stage", STAGES)
def test_the_longest_file_starts_first_and_equal_ones_keep_story_order(ctx, make_job_ctx, stage):
    make_runner, fields = STAGES[stage]
    files, runner = add_files(ctx, [3, 5, 5, 9], **fields), make_runner()
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    if stage == "rereview":  # it reads the lines a repair stage of this run changed
        with ctx.Session() as db:
            db.add_all(AiResponse(job_id=job_id, line_id=line_id, stage="autofix", author="t", action="fixed")
                       for ids in files for line_id in ids)
            db.commit()

    run_stage(ctx, job_id, stage, runner)

    assert started(runner, files) == [3, 1, 2, 0]


def test_the_size_of_a_file_is_its_lines_not_its_chunks(ctx, make_job_ctx):
    files, runner = add_files(ctx, [20, 25]), FakeRunner()  # one chunk each
    run_stage(ctx, make_job_ctx(ctx, stage="draft", options={}), "draft", runner)
    assert len(runner.requests) == 2 and started(runner, files) == [1, 0]


def continued_fluency(ctx, make_job_ctx, files, answered) -> int:
    """A job stopped in Fluency after it answered the lines in `answered`, about to continue."""
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    with ctx.Session() as db:
        db.add_all(AiResponse(job_id=job_id, line_id=line_id, stage="fluency", author="t", action="kept")
                   for line_id in answered)
        db.get(Job, job_id).summary = {
            "files": {f"f{n}.ks": len(ids) for n, ids in enumerate(files)},
            "continue_from": "fluency", "stage_starts": {"fluency": 0},
        }
        db.commit()
    return job_id


def test_a_continued_stage_goes_by_the_whole_file_not_by_what_is_left(ctx, make_job_ctx):
    """A long file that was nearly done at the Stop goes on first, so the Files list stays in order of length."""
    files, runner = add_files(ctx, [5, 7, 12], **DRAFTED), FakeFluencyRunner()
    job_id = continued_fluency(ctx, make_job_ctx, files, files[2][:10])

    run_stage(ctx, job_id, "fluency", runner)

    assert started(runner, files) == [2, 1, 0]
    assert sorted(i for request in runner.requests for i in request.line_ids) == files[0] + files[1] + files[2][10:]


def test_the_chunks_of_a_file_stay_in_order(ctx, make_job_ctx):
    files, runner = add_files(ctx, [2, 7]), FakeRunner()
    run_stage(ctx, make_job_ctx(ctx, stage="draft", options={}), "draft", runner, chunk_size=3)
    assert [list(request.line_ids) for request in runner.requests] == [
        files[1][:3], files[1][3:6], files[1][6:], files[0]]


def test_autofix_calls_hold_the_same_lines(ctx, make_job_ctx):
    files, runner = add_files(ctx, [2, 3, 8], **BROKEN), FakeRunner()
    with ctx.Session() as db:
        lines = db.query(Line).filter(Line.id.in_([i for ids in files for i in ids])).all()
        packed = [tuple(line.id for line in chunk) for chunk in make_autofix_chunks(db, lines, 4)]

    run_stage(ctx, make_job_ctx(ctx, stage="draft", options={"pipeline": True}), "autofix", runner, chunk_size=4)

    sent = [request.line_ids for request in runner.requests]
    assert set(packed) <= set(sent)  # a rejected answer may be asked again, for some of a call's lines
    assert sent[0] == packed[2]  # the calls that start in the longest file go first


def test_one_worker_keeps_story_order(ctx, make_job_ctx):
    files, runner = add_files(ctx, [3, 5, 9]), one_worker(FakeRunner())
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_stage(ctx, job_id, "draft", runner)
    assert started(runner, files) == [0, 1, 2] and saved_order(ctx, job_id) == []


# --- the order saved for the Files list --------------------------------------------------------------------------


def test_the_run_saves_the_order_it_hands_files_out_in(ctx, make_job_ctx):
    add_files(ctx, [3, 5, 5, 9])
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_stage(ctx, job_id, "draft", FakeRunner())
    assert saved_order(ctx, job_id) == ["f3.ks", "f1.ks", "f2.ks", "f0.ks"]


def test_a_continued_stage_saves_every_file_by_its_length(ctx, make_job_ctx):
    """f1 was done at the Stop and f3 nearly: neither leaves its place."""
    files = add_files(ctx, [5, 7, 3, 12], **DRAFTED)
    job_id = continued_fluency(ctx, make_job_ctx, files, files[1] + files[3][:10])
    run_stage(ctx, job_id, "fluency", FakeFluencyRunner())
    assert saved_order(ctx, job_id) == ["f3.ks", "f1.ks", "f0.ks", "f2.ks"]


def test_a_later_stage_in_story_order_clears_the_saved_order(ctx, make_job_ctx):
    add_files(ctx, [3, 5])
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job_id, FakeRunner(), finish=False)
    assert saved_order(ctx, job_id) == ["f1.ks", "f0.ks"]

    run_stage(ctx, job_id, "fluency", one_worker(FakeFluencyRunner()))

    assert saved_order(ctx, job_id) == []


def test_a_stage_with_nothing_to_do_leaves_the_saved_order(ctx, make_job_ctx):
    add_files(ctx, [3, 5])
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_job(ctx, job_id, FakeRunner(), finish=False)

    run_stage(ctx, job_id, "escalate", FakeEscalateRunner())  # nothing is flagged: the list still shows Draft

    assert saved_order(ctx, job_id) == ["f1.ks", "f0.ks"]


def test_a_file_that_only_shares_an_autofix_call_is_in_the_saved_order(ctx, make_job_ctx):
    add_files(ctx, [2, 3], **BROKEN)
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_stage(ctx, job_id, "autofix", FakeRunner())
    assert saved_order(ctx, job_id) == ["f1.ks", "f0.ks"]  # one call: f0's lines, then f1's
