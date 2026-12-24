"""A pipeline run translates a repeated scene once: the copies are held back and written when the run ends."""

import pytest

from app.api.jobs import job_out
from app.db.models import Job, JobEvent, Line, Project, Revision
from app.qc.rules import apply_qc
from app.queries import needs_you_filter
from app.translation import ladder
from app.translation.pipeline import _finish_pipeline, run_job, run_pipeline
from app.translation.runners import RunnerError
from tests.fakes import FakeEscalateRunner, FakeFluencyRunner, FakeReviewRunner, FakeRunner
from tests.fixtures import SAMPLE_CONFIG
from tests.repeat_helpers import SCENE, add_script


@pytest.fixture
def ctx(project_ctx):
    with project_ctx.Session() as db:
        db.query(Project).one().parser_config = SAMPLE_CONFIG.to_dict()
        db.commit()
    return project_ctx


def scripts(ctx, **paths):
    with ctx.Session() as db:
        return [add_script(db, f"{name}.ks", sources) for name, sources in paths.items()]


def sent(runner):
    return [i for req in runner.requests for i in req.line_ids]


def run(ctx, make_job_ctx, draft, *, scope=None, **runners):
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    if scope:
        with ctx.Session() as db:
            db.get(Job, job_id).scope = scope
            db.commit()
    run_pipeline(ctx, job_id, draft, sleep=lambda s: None, **runners)
    with ctx.Session() as db:
        assert all(f["processed"] <= f["total"] for f in job_out(db, db.get(Job, job_id), ctx.slug)["files"])
    return job_id


def messages(db, job_id):
    return [m for (m,) in db.query(JobEvent.message).filter(JobEvent.job_id == job_id)]


def rows(db, ids):
    return [db.get(Line, i) for i in ids]


def needs_you(db):
    return {i for (i,) in db.query(Line.id).filter(needs_you_filter(db))}


def polishing(line_id):
    return FakeFluencyRunner(actions={line_id: {"action": "rewrite", "text": "Polished.", "note": "n"}})


def test_a_copy_is_never_sent_and_gets_the_final_text(ctx, make_job_ctx):
    a, b = scripts(ctx, a=SCENE, b=SCENE)
    draft, review, fluency = FakeRunner(), FakeReviewRunner(), polishing(a[0])

    job_id = run(ctx, make_job_ctx, draft, review_runner=review, fluency_runner=fluency)

    assert all(set(sent(r)) == set(a) for r in (draft, review, fluency))
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert [x.translation for x in rows(db, b)] == [x.translation for x in rows(db, a)]
        assert db.get(Line, b[0]).translation == "Polished."
        assert {x.status for x in rows(db, a + b)} == {"accepted"}
        assert job.status == "done"
        assert job.summary["files"] == {"a.ks": 10, "b.ks": 10}
        assert job.summary["accepted"] == 20
        logged = messages(db, job_id)
        assert "Held 10 lines of repeated scenes; they get the first copy's English when the run ends" in logged
        assert "Copied 10 lines of repeated scenes, 10 accepted" in logged


def test_a_run_on_one_file_does_not_copy_an_unreviewed_draft(ctx, make_job_ctx):
    with ctx.Session() as db:
        a = add_script(db, "a.ks", SCENE, status="drafted", translation="Raw.", qc_status="clean")
        b = add_script(db, "b.ks", SCENE)
        file_id = db.get(Line, b[0]).file_id
    draft, review, fluency = FakeRunner(), FakeReviewRunner(), FakeFluencyRunner()

    run(ctx, make_job_ctx, draft, scope={"file_ids": [file_id]}, review_runner=review, fluency_runner=fluency)

    assert [sorted(sent(r)) for r in (draft, review, fluency)] == [b, b, b]
    with ctx.Session() as db:
        assert {x.status for x in rows(db, b)} == {"accepted"}
        assert all(x.translation != "Raw." for x in rows(db, b))
        assert {x.status for x in rows(db, a)} == {"drafted"}


def test_a_first_copy_accepted_by_the_finishing_call_accepts_its_copy(ctx, make_job_ctx):
    with ctx.Session() as db:
        a = add_script(db, "a.ks", SCENE, status="drafted", translation="Done.")
        b = add_script(db, "b.ks", SCENE)
        job = db.get(Job, make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="running"))
        loaded = rows(db, a)  # held by the session, so the bulk accept leaves these objects saying "drafted"

        _finish_pipeline(db, job, "done")

        assert {x.status for x in rows(db, b)} == {"accepted"}
        assert loaded


def test_a_held_scene_splits_the_chunks_of_every_stage(ctx, make_job_ctx):
    scripts(ctx, a=SCENE, b=["前1", "前2", "前3", *SCENE, "後1", "後2", "後3"])
    draft, review, fluency = FakeRunner(), FakeReviewRunner(), FakeFluencyRunner()

    job_id = run(ctx, make_job_ctx, draft, review_runner=review, fluency_runner=fluency)

    assert [len(r.requests) for r in (draft, review, fluency)] == [3, 3, 3]
    with ctx.Session() as db:
        logged = messages(db, job_id)
        assert "Draft: 16 lines, 3 chunks of up to 30 lines" in logged
        assert "Review: 16 lines, 3 chunks of up to 30 lines" in logged
        assert "Fluency: 16 lines, 3 chunks of up to 10 lines" in logged


def test_a_flagged_first_copy_gives_a_flagged_draft(ctx, make_job_ctx):
    a, b = scripts(ctx, a=SCENE, b=SCENE)
    review = FakeReviewRunner(actions={a[2]: {"action": "flag", "note": "unsure"}})

    run(ctx, make_job_ctx, FakeRunner(), review_runner=review)

    with ctx.Session() as db:
        first, copy = db.get(Line, a[2]), db.get(Line, b[2])
        assert copy.status == "drafted" and copy.flags == first.flags != []
        assert {a[2], b[2]} <= needs_you(db)
        assert {x.status for x in rows(db, b) if x.id != b[2]} == {"accepted"}


def test_a_first_copy_that_failed_leaves_its_copy_in_triage(ctx, make_job_ctx):
    a, b = scripts(ctx, a=SCENE, b=SCENE)

    job_id = run(ctx, make_job_ctx, FakeRunner(drop=[a[4]]))

    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert [x.status for x in rows(db, [a[4], b[4]])] == ["untranslated", "untranslated"]
        assert job.log[-1]["line_ids"] == [b[4]]
        assert {a[4], b[4]} <= needs_you(db)
        assert job.status == "done_with_errors"


def test_an_owner_edit_during_the_run_is_kept(ctx, make_job_ctx):
    a, b = scripts(ctx, a=SCENE, b=SCENE)

    class Editing(FakeFluencyRunner):
        def translate(self, req, on_retry=None):
            if not self.requests:
                with ctx.Session() as db:
                    for line_id, text in ((a[0], "Owner A"), (b[1], "Owner B")):
                        line = db.get(Line, line_id)
                        line.translation, line.status = text, "reviewed"
                        apply_qc(line, SAMPLE_CONFIG)
                    db.commit()
            return super().translate(req, on_retry)

    run(ctx, make_job_ctx, FakeRunner(), fluency_runner=Editing())

    with ctx.Session() as db:
        first, second = rows(db, b[:2])
        assert (first.status, first.translation) == ("accepted", "Owner A")
        assert (second.status, second.translation) == ("reviewed", "Owner B")
        assert db.query(Revision).filter_by(line_id=b[1], stage="tm").count() == 0


def test_a_run_of_only_copies_makes_no_call(ctx, make_job_ctx):
    with ctx.Session() as db:
        add_script(db, "a.ks", SCENE, status="accepted", translation="Done.")
        b = add_script(db, "b.ks", SCENE)
        scope = {"file_ids": [db.get(Line, b[0]).file_id]}
    runners = [FakeRunner(), FakeReviewRunner(), FakeFluencyRunner(), FakeEscalateRunner()]

    job_id = run(ctx, make_job_ctx, runners[0], scope=scope, review_runner=runners[1], fluency_runner=runners[2],
                 escalate_runner=runners[3])

    assert [r.requests for r in runners] == [[], [], [], []]
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert {x.status for x in rows(db, b)} == {"accepted"}
        assert job.status == "done" and job.summary["files"] == {"b.ks": 10}


def test_a_second_run_does_nothing(ctx, make_job_ctx):
    a, b = scripts(ctx, a=SCENE, b=SCENE)
    run(ctx, make_job_ctx, FakeRunner(), review_runner=FakeReviewRunner(), fluency_runner=polishing(a[0]))
    runners = [FakeRunner(), FakeReviewRunner(), FakeFluencyRunner()]

    run(ctx, make_job_ctx, runners[0], review_runner=runners[1], fluency_runner=runners[2])

    assert [r.requests for r in runners] == [[], [], []]
    with ctx.Session() as db:
        assert db.query(Revision).filter(Revision.line_id.in_(b), Revision.stage == "tm").count() == 10


def test_a_halt_in_escalate_copies_nothing(ctx, make_job_ctx, monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    a, b = scripts(ctx, a=SCENE, b=SCENE)
    review = FakeReviewRunner(actions={i: {"action": "flag", "note": "unsure"} for i in a[:2]})

    class Halting(FakeEscalateRunner):
        def translate(self, req, on_retry=None):
            raise RunnerError("boom", reason="failed")

    job_id = run(ctx, make_job_ctx, FakeRunner(), review_runner=review, escalate_runner=Halting())

    with ctx.Session() as db:
        assert db.get(Job, job_id).status == "failed"
        assert {x.status for x in rows(db, b)} == {"untranslated"}


def test_without_a_repeat_nothing_changes(ctx, make_job_ctx):
    scripts(ctx, a=[f"行{n}" for n in range(35)])
    draft = FakeRunner()

    job_id = run(ctx, make_job_ctx, draft)

    assert sorted(len(req.line_ids) for req in draft.requests) == [5, 30]
    with ctx.Session() as db:
        assert not [m for m in messages(db, job_id) if m.startswith(("Held", "Copied"))]


def test_a_single_stage_job_holds_nothing(ctx, make_job_ctx):
    a, b = scripts(ctx, a=SCENE, b=SCENE)
    draft = FakeRunner()

    run_job(ctx, make_job_ctx(ctx, stage="draft", options={}), draft)

    assert set(sent(draft)) == set(a + b)
