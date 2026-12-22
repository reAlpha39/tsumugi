"""Auto-fix calls hold lines of several files; lines the content guard would hold are packed apart."""

from app.db.models import Job, JobEvent, Line, ScriptFile
from app.qc.rules import apply_qc
from app.translation.autofix import make_autofix_chunks
from app.translation.pipeline import run_job
from tests.fakes import FakeRunner
from tests.fixtures import SAMPLE_CONFIG


def _files(db, *sources, name="pack"):
    """One file per list of Japanese lines; returns every line, in story order."""
    lines = []
    for n, texts in enumerate(sources):
        script = ScriptFile(relative_path=f"{name}{n}.ks", source_sha256="x")
        db.add(script)
        db.flush()
        lines += [Line(file_id=script.id, ordinal=i, line_type="narration", source_raw=text, source_hash=f"{n}-{i}",
                       status="drafted", translation="word " * 60) for i, text in enumerate(texts)]
    db.add_all(lines)
    db.flush()
    return lines


def test_lines_of_several_files_share_a_call(db):
    lines = _files(db, ["行一", "行二"], ["行三"], ["行四", "行五"])
    assert make_autofix_chunks(db, lines[::-1], 3) == [lines[:3], lines[3:]]


def test_explicit_lines_and_the_lines_that_show_them_are_packed_apart(db):
    a, hot, near, near2, far = _files(db, ["行一", "射精", "行二", "行三", "行四"])
    other = _files(db, ["行五"], name="other")[0]
    assert make_autofix_chunks(db, [a, hot, near, near2, far, other], 30) == [[a, far, other], [hot, near, near2]]


def test_a_packed_call_names_its_file_count(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        for line in (lines := _files(db, ["行一"], ["行二"])):
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()
        ids = [line.id for line in lines]
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    runner = FakeRunner()

    run_job(ctx, job_id, runner, stage="autofix")

    assert ids == list(runner.requests[0].line_ids)
    with ctx.Session() as db:
        sent = db.query(JobEvent).filter_by(job_id=job_id, kind="chunk_sent").first()
        assert "2 lines from 2 files" in sent.message
        assert sent.data["files"] == 2 and "file" not in sent.data
        assert sum(db.get(Job, job_id).summary["stage_files"].values()) == 2
