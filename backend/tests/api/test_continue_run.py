"""Continue: a stopped or failed pipeline run goes on from the stage it had reached, as the same run."""

import pytest
from sqlalchemy import func

from app.api import jobs
from app.core import proc as procs
from app.db.models import Job, JobEvent, Line, Project
from app.db.session import _fail_interrupted_jobs
from app.queries import review_failed_line_ids
from app.translation import ladder
from app.translation.pipeline import run_pipeline
from app.translation.runners import RunnerError
from tests.fakes import FakeEscalateRunner, FakeFluencyRunner, FakeReviewRunner, FakeRunner
from tests.repeat_helpers import SCENE, add_script

SLOTS = {"draft": "d", "autofix": "a", "review": "r", "fluency": "f", "escalate": "e"}


class Stops:
    """Mixin: sends a Stop once `after` calls were answered (0: never)."""

    after = 0
    chunk_size = 2
    max_concurrency = 1

    def translate(self, req, on_retry=None):
        result = super().translate(req, on_retry)
        if self.after and len(self.requests) == self.after:
            with self.ctx.Session() as db:
                db.query(Job).update({"status": "cancelled"})
                db.commit()
        return result


class Draft(Stops, FakeRunner):
    pass


class Review(Stops, FakeReviewRunner):
    pass


class Fluency(Stops, FakeFluencyRunner):
    pass


class Escalate(Stops, FakeEscalateRunner):
    pass


class Project_:
    def __init__(self, client, slug, ctx, monkeypatch):
        self.client, self.slug, self.ctx = client, slug, ctx
        with ctx.Session() as db:
            db.get(Project, slug).stage_runners = SLOTS
            db.commit()
            self.ids = [i for (i,) in db.query(Line.id).order_by(Line.ordinal)]
        self.runners = {}
        self.use()
        # the worker runs in the request, so a test reads the finished run
        monkeypatch.setattr(jobs, "runner_for", lambda settings, project, stage: self.runners[stage])
        monkeypatch.setattr(jobs, "_launch", self.launch)

    def launch(self, ctx, job_id, runners):
        others = {f"{stage}_runner": r for stage, r in runners.items() if stage != "draft"}
        run_pipeline(ctx, job_id, runners["draft"], sleep=lambda s: None, **others)

    def use(self, **runners):
        """Fresh fakes, so each run's calls are counted on their own."""
        self.runners = {"draft": Draft(), "autofix": Draft(), "review": Review(), "fluency": Fluency(), "escalate": Escalate(), **runners}
        for runner in filter(None, self.runners.values()):
            runner.ctx = self.ctx
        return self.runners

    def start(self, **options):
        reply = self.client.post(f"/api/projects/{self.slug}/pipeline", json={"options": options})
        assert reply.status_code == 201, reply.text
        return reply.json()["id"]

    def go_on(self, job_id):
        return self.client.post(f"/api/projects/{self.slug}/jobs/{job_id}/continue")

    def job(self, job_id):
        return self.client.get(f"/api/projects/{self.slug}/jobs/{job_id}").json()

    def asked(self, stage):
        return [i for req in self.runners[stage].requests for i in req.line_ids]


@pytest.fixture
def run(client, project_slug, ctx_for, monkeypatch):
    return Project_(client, project_slug, ctx_for(project_slug), monkeypatch)


def rewriting(ids, after=0):
    runner = Fluency(actions={i: {"action": "rewrite", "text": f"Polished {i}.", "note": "n"} for i in ids})
    runner.after = after
    return runner


def _strip(job):
    return {s["key"]: (s["done"], s["total"]) for s in job["stages"]}


def test_a_run_stopped_in_fluency_goes_on_with_fluency_and_rereviews_both_halves(run):
    run.use(fluency=rewriting(run.ids[1:], after=1))
    jid = run.start()
    first = run.asked("fluency")
    assert run.job(jid)["status"] == "cancelled" and 0 < len(first) < len(run.ids)

    run.use(fluency=rewriting(run.ids[1:]))
    assert run.go_on(jid).status_code == 200

    assert run.asked("draft") == [] and run.runners["draft"].naming_requests == []
    second = run.asked("fluency")
    assert not set(first) & set(second)
    rewritten = {i for i in first + second if i != run.ids[0]}
    assert rewritten <= set(run.asked("review"))  # the re-review reads what Fluency changed before the Stop too
    with run.ctx.Session() as db:
        kinds = [m for (m,) in db.query(JobEvent.message).filter(JobEvent.job_id == jid)]
        assert sum(m.startswith("Review: ") and "chunk" in m for m in kinds) == 1  # first Review did not run again
        assert db.query(func.count(Job.id)).scalar() == 1
        assert {db.get(Line, i).status for i in run.ids[1:]} == {"accepted"}
    job = run.job(jid)
    assert job["status"].startswith("done") and job["finished_at"]
    assert job["chunks_done"] == job["chunks_total"]
    done, total = _strip(job)["fluency"]
    assert done == total == len(first) + len(second)
    assert job["summary"]["fluency"]["rewrote"] == len(rewritten)


def test_a_run_stopped_in_draft_drafts_only_what_is_left(run):
    draft = Draft()
    draft.after = 1
    run.use(draft=draft)
    jid = run.start()
    first = run.asked("draft")

    run.use()
    assert run.go_on(jid).status_code == 200

    assert sorted(first + run.asked("draft")) == sorted(run.ids)
    assert _strip(run.job(jid))["draft"] == (len(run.ids), len(run.ids))
    assert run.job(jid)["files"][0]["total"] == len(run.ids)


def test_a_blank_source_stays_in_the_figures_of_a_continued_run(run):
    with run.ctx.Session() as db:
        last = db.get(Line, run.ids[-1])
        db.add(Line(file_id=last.file_id, ordinal=last.ordinal + 1, line_type="narration", source_raw="　",
                    source_hash="blank"))
        db.commit()
    everything = len(run.ids) + 1
    draft = Draft()
    draft.after = 1
    run.use(draft=draft)
    jid = run.start()
    stopped = run.job(jid)
    assert stopped["files"][0]["total"] == everything and _strip(stopped)["draft"] == (1 + 2, everything)

    run.use()
    assert run.go_on(jid).status_code == 200

    done = run.job(jid)
    assert [(f["total"], f["processed"]) for f in done["files"]] == [(everything, everything)]
    assert _strip(done)["draft"] == (everything, everything)


def test_the_files_of_a_continued_run_follow_what_changed_in_between(run):
    """Review is switched off after the stop, so its lines go to Fluency: still each line once."""
    run.use(review=None, fluency=None)
    run.start()
    with run.ctx.Session() as db:
        db.query(Line).filter(Line.id.in_(run.ids)).update({"status": "drafted"})
        db.commit()
    review = Review()
    review.after = 1
    run.use(review=review)
    jid = run.start()
    assert run.job(jid)["status"] == "cancelled"
    sent = {i for stage in run.runners for i in run.asked(stage)}

    run.use(review=None)
    assert run.go_on(jid).status_code == 200

    sent |= {i for stage in ("draft", "autofix", "fluency", "escalate") for i in run.asked(stage)}
    assert [(f["total"], f["processed"]) for f in run.job(jid)["files"]] == [(len(sent), len(sent))]


def test_a_halted_run_keeps_the_lines_no_call_reached_in_its_files(run, monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    with run.ctx.Session() as db:
        db.query(Line).filter(Line.id.in_(run.ids)).update(
            {"status": "drafted", "translation": "Text.", "flags": [{"note": "Who speaks?"}]})
        db.query(Project).update({"escalate_group_size": 1})
        db.commit()

    def boom(req, on_retry=None):
        raise RunnerError("boom", reason="failed")
    escalate = Escalate()
    escalate.translate = boom
    run.use(review=None, fluency=None, escalate=escalate)
    jid = run.start()

    job = run.job(jid)
    assert job["status"] == "failed" and len(job["log"]) < len(run.ids)
    assert job["summary"]["files"] == {"scenario/first.ks": len(run.ids)}


def test_again_options_do_not_ask_a_line_twice(run):
    run.use()
    run.start()
    run.use(fluency=rewriting([], after=1))
    jid = run.start(fluency_again=True, fluency_accepted=True)
    first = run.asked("fluency")
    assert first

    run.use()
    assert run.go_on(jid).status_code == 200

    assert run.asked("fluency") and not set(first) & set(run.asked("fluency"))


def test_a_stop_on_the_last_fluency_call_keeps_its_counts_and_still_rereviews(run):
    calls = rewriting(run.ids[1:])
    run.use(fluency=calls)
    # stop on the last call: count the calls of the 7 lines at 2 per call
    calls.after = -(-len(run.ids) // 2)
    jid = run.start()
    assert run.job(jid)["status"] == "cancelled"

    run.use()
    run.go_on(jid)

    job = run.job(jid)
    assert run.asked("fluency") == []
    assert job["summary"]["fluency"]["rewrote"] > 0 and _strip(job)["fluency"][1] == len(run.ids)
    assert run.asked("review")


def test_a_failed_run_tries_its_failed_lines_again_and_clears_them(run, monkeypatch):
    class Down(Review):
        def translate(self, req, on_retry=None):
            self.requests.append(req)
            raise RunnerError("no answer", reason="failed")

    monkeypatch.setattr("app.translation.ladder.FAILED_LIMIT", 2)
    run.use(review=Down())
    jid = run.start()
    assert run.job(jid)["status"] == "failed"
    assert run.job(jid)["log"]

    run.use()
    assert run.go_on(jid).status_code == 200

    assert run.asked("draft") == [] and sorted(set(run.asked("review"))) == sorted(run.ids)
    job = run.job(jid)
    assert job["log"] == [] and job["status"] == "done"


def test_a_run_a_server_restart_ended_can_continue(run):
    run.use(fluency=rewriting(run.ids[1:], after=1))
    jid = run.start()
    with run.ctx.Session() as db:
        job = db.get(Job, jid)
        job.status, job.finished_at = "running", None
        db.commit()
    _fail_interrupted_jobs(run.ctx.Session)
    assert run.job(jid)["status"] == "failed"

    run.use()
    assert run.go_on(jid).status_code == 200
    assert run.asked("draft") == [] and run.job(jid)["status"].startswith("done")


@pytest.mark.parametrize("stage", ["review", "escalate"])
def test_a_continued_run_can_be_stopped_and_continued_again(run, stage):
    stopper = {"review": Review, "escalate": Escalate}[stage]
    # a flag keeps lines for Escalate
    flags = {i: {"action": "flag", "note": "unsure"} for i in run.ids}

    def fakes(after):
        review = Review(actions=flags) if stage == "escalate" else Review()
        runners = {"review": review}
        runners.setdefault(stage, stopper())
        runners[stage].after = after
        return run.use(**runners)

    fakes(1)
    jid = run.start()
    asked = list(run.asked(stage))
    fakes(1)
    run.go_on(jid)
    asked += run.asked(stage)
    assert run.job(jid)["status"] == "cancelled"
    fakes(0)
    run.go_on(jid)

    asked += run.asked(stage)
    assert run.job(jid)["status"].startswith("done")
    assert len(asked) == len(set(asked))
    done, total = _strip(run.job(jid))[stage]
    assert done == total


def test_the_reopened_job_is_live_with_its_scope_and_the_current_runners(run, monkeypatch):
    run.use(fluency=rewriting([], after=1))
    jid = run.start()
    monkeypatch.setattr(jobs, "_launch", lambda *a: None)
    with run.ctx.Session() as db:
        db.get(Project, run.slug).stage_runners = {**SLOTS, "escalate": ""}
        db.commit()
    dropped = []
    monkeypatch.setattr(procs, "drop_owner", dropped.append)

    out = run.go_on(jid).json()

    assert out["status"] == "queued" and out["finished_at"] is None
    assert "figures" not in out["summary"] and "escalate" not in out["summary"]["runners"]
    assert dropped == [(run.slug, jid)]
    assert run.go_on(jid).json()["detail"] == "a run is already active"


@pytest.mark.parametrize("status", ["done", "done_with_errors"])
def test_a_finished_run_cannot_continue(run, make_job_ctx, status):
    jid = make_job_ctx(run.ctx, stage="draft", options={"pipeline": True}, status=status)
    assert run.go_on(jid).status_code == 409


def test_a_run_still_stopping_or_an_older_one_cannot_continue(run, make_job_ctx):
    jid = make_job_ctx(run.ctx, stage="draft", options={"pipeline": True}, status="cancelled")  # finished_at unset
    assert run.go_on(jid).json()["detail"] == "a run is already active"
    with run.ctx.Session() as db:
        db.get(Job, jid).finished_at = func.now()
        db.commit()
    make_job_ctx(run.ctx, stage="draft", options={"pipeline": True}, status="failed")
    assert run.go_on(jid).json()["detail"] == "only the latest pipeline run can continue"


def test_a_run_that_ended_before_draft_starts_from_the_top(run, make_job_ctx):
    jid = make_job_ctx(run.ctx, stage="draft", options={"pipeline": True}, status="failed")
    assert run.go_on(jid).status_code == 200
    assert sorted(run.asked("draft")) == sorted(run.ids)


def test_a_failure_of_an_earlier_stage_stays_in_the_log(run):
    failing = run.ids[-1]

    class Review1(Review):
        chunk_size = 1

        def translate(self, req, on_retry=None):
            if failing in req.line_ids:
                raise RunnerError("no answer", reason="failed")
            return super().translate(req, on_retry)

    run.use(review=Review1(), fluency=rewriting([], after=1))
    jid = run.start()
    assert failing not in run.asked("fluency")
    run.use()
    run.go_on(jid)

    assert failing in run.asked("fluency")
    with run.ctx.Session() as db:
        assert failing in review_failed_line_ids(db)
    assert run.job(jid)["status"] == "done_with_errors"


def test_a_stop_during_speaker_naming_asks_for_the_names_again(run):
    class NamingStop(Draft):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            with self.ctx.Session() as db:
                db.query(Job).update({"status": "cancelled"})
                db.commit()
            return result

    run.use(draft=NamingStop())
    jid = run.start()
    assert run.runners["draft"].naming_requests and run.asked("draft") == []
    run.use()
    run.go_on(jid)
    assert run.runners["draft"].naming_requests and sorted(run.asked("draft")) == sorted(run.ids)


LONG = "overflow " * 30


def overflowing(run, **autofix):
    """Review makes every line too long, so Auto-fix has work; Fluency rewrites nothing."""
    review = Review(actions={i: {"action": "rewrite", "text": LONG, "note": "n"} for i in run.ids})
    fix = Draft()
    fix.after = autofix.get("after", 0)
    return run.use(review=review, autofix=fix)


@pytest.mark.parametrize("last_call", [False, True])
def test_a_run_stopped_in_autofix_goes_on_there_and_rereviews_every_repair(run, last_call):
    overflowing(run, after=-(-len(run.ids) // 2) if last_call else 1)
    jid = run.start()
    first = run.asked("autofix")
    assert run.job(jid)["status"] == "cancelled" and first
    assert (len(first) == len(run.ids)) == last_call

    run.use()
    assert run.go_on(jid).status_code == 200

    second = run.asked("autofix")
    assert not set(first) & set(second) and sorted(first + second) == sorted(run.ids)
    assert run.asked("fluency") == [] and set(run.ids[1:]) <= set(run.asked("review"))
    job = run.job(jid)
    assert job["summary"]["autofix"]["selected"] == len(run.ids)
    assert _strip(job)["autofix"] == (len(run.ids), len(run.ids))
    assert job["status"].startswith("done")


def test_a_run_stopped_in_the_rereview_goes_on_there(run):
    # first Review takes 4 calls for the 7 lines, so the 5th is the re-review's first
    review = Review()
    review.after = -(-len(run.ids) // 2) + 1
    run.use(review=review, fluency=rewriting(run.ids[1:]))
    jid = run.start()
    job = run.job(jid)
    assert job["status"] == "cancelled" and job["summary"]["stage"] == "rereview"
    first = run.asked("review")[len(run.ids):]

    run.use()
    run.go_on(jid)

    second = run.asked("review")
    assert first and second and not set(first) & set(second)
    assert run.asked("fluency") == run.asked("autofix") == []
    done, total = _strip(run.job(jid))["rereview"]
    assert done == total == len(first) + len(second)


def test_a_resumed_run_copies_the_repeated_scene(run):
    with run.ctx.Session() as db:
        a, b = add_script(db, "a.ks", SCENE), add_script(db, "b.ks", SCENE)
    run.use(fluency=Fluency())
    run.runners["fluency"].after = 1
    jid = run.start()
    assert run.job(jid)["status"] == "cancelled"
    with run.ctx.Session() as db:
        assert {db.get(Line, i).status for i in b} == {"untranslated"}
    first = {i for stage in SLOTS for i in run.asked(stage)}

    run.use()
    assert run.go_on(jid).status_code == 200

    assert not set(b) & (first | {i for stage in SLOTS for i in run.asked(stage)})
    with run.ctx.Session() as db:
        copies = [db.get(Line, i) for i in b]
        assert {line.status for line in copies} == {"accepted"}
        assert [line.translation for line in copies] == [db.get(Line, i).translation for i in a]
