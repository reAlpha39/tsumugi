import threading
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

import app.api.projects as projects_api
from app.api.jobs import _events
from app.core import proc as procs
from app.core.config import RunnerConfig
from app.db.models import AiResponse, Job, Line, Project, Revision, ScriptFile
from app.qc.rules import apply_qc
from app.translation.agy_runner import AgyRunner
from app.translation.codex_runner import CodexRunner
from app.translation.runners import Reply, RunnerError, RunnerResult
from tests.fakes import FakeRunner
from tests.fixtures import SAMPLE_CONFIG
from tests.repeat_helpers import add_script


def stream(client, slug, jid, headers=None):
    return [l for l in client.get(f"/api/projects/{slug}/jobs/{jid}/stream", headers=headers or {}).iter_lines()
            if l.startswith(("id:", "event:", "data:"))]

def test_pipeline_stream_and_stats(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    jid = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}}).json()["id"]
    lines = stream(client, project_slug, jid)
    assert "event: log" in lines and "event: job" in lines
    job = client.get(f"/api/projects/{project_slug}/jobs/latest").json()
    assert job["id"] == jid and job["status"] == "done" and job["finished_at"] is not None
    assert job["stats"]["lines_processed"] == 7 and job["stats"]["tokens_in"] == 300  # the draft and the naming call
    assert job["stats"]["accepted"] == 6  # the voice-tag line fails QC: FakeRunner drops [[T0]]
    assert job["files"] == [{"path": "scenario/first.ks", "total": 7, "processed": 7}]
    log = client.get(f"/api/projects/{project_slug}/jobs/{jid}/log", params={"limit": 500}).json()
    assert log[-1]["message"] == "Accepted 6 lines"  # streamed before the stream ended

def test_a_finished_pipeline_run_records_its_runners_and_by_stage(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    jid = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}}).json()["id"]
    stream(client, project_slug, jid)
    job = client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()
    fake = {"name": "fake", "kind": "api"}
    assert job["summary"]["runners"] == {"draft": fake, "autofix": fake, "names": fake}
    assert job["summary"]["figures"]["by_stage"]["draft"]["calls"] >= 1


def test_a_direct_draft_job_records_only_its_draft_runner(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    jid = client.post(f"/api/projects/{project_slug}/jobs", json={"stage": "draft", "scope": {}, "options": {}}).json()["id"]
    stream(client, project_slug, jid)
    job = client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()
    assert job["summary"]["runners"] == {"draft": {"name": "fake", "kind": "api"}}


def test_job_stats_do_not_carry_by_stage(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    jid = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}}).json()["id"]
    stream(client, project_slug, jid)
    job = client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()
    assert "by_stage" in job["summary"]["figures"] and "by_stage" not in job["stats"]
    assert job["stats"]["tokens_in"] == 300  # the other figures are still there


def test_stream_resumes_after_last_event_id(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    jid = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}}).json()["id"]
    ids = [int(l[3:]) for l in stream(client, project_slug, jid) if l.startswith("id:")]
    again = stream(client, project_slug, jid, headers={"Last-Event-ID": str(ids[-2])})
    assert [int(l[3:]) for l in again if l.startswith("id:")] == ids[-1:]

def test_idle_stream_pings_each_quiet_poll(project_slug, ctx_for, make_job_ctx, monkeypatch):
    # A disconnect is noticed only at a yield, so a paused job's stream must not go silent.
    monkeypatch.setattr("app.api.jobs.POLL_S", 0)
    ctx = ctx_for(project_slug)
    events = _events(ctx, make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="paused"), 0, lambda: True)
    assert next(events).startswith("event: job\n")
    assert next(events) == next(events) == ": ping\n\n"
    events.close()

def test_stream_ends_when_its_session_ends(app, client, project_slug, ctx_for, make_job_ctx, monkeypatch):
    ctx = ctx_for(project_slug)
    jid = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="paused")
    polls = []
    def sleep(_):  # the host regenerates the token while the stream waits on a paused job
        polls.append(1)
        app.state.sessions.clear()
        if len(polls) == 5:  # without the check the stream would go on; end the job so a regression fails, not hangs
            with ctx.Session() as db: db.get(Job, jid).finished_at = datetime.now(UTC); db.commit()
    monkeypatch.setattr("app.api.jobs.time", SimpleNamespace(sleep=sleep))
    lines = stream(client, project_slug, jid)
    assert len(polls) == 1 and [l for l in lines if l.startswith("event:")] == ["event: job"]

def test_controls_and_invalid_transitions(client, project_slug, ctx_for, make_job_ctx):
    jid = make_job_ctx(ctx_for(project_slug), stage="draft", options={"pipeline": True}, status="running")
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/resume").status_code == 409
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/pause").json()["status"] == "paused"
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/resume").json()["status"] == "running"
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/stop").json()["status"] == "cancelled"
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/pause").status_code == 409

def _run_flags(client, slug):
    """`pausing` as Logs and Overview read it."""
    return [client.get(f"/api/projects/{slug}/jobs").json()["items"][0]["pausing"],
            client.get(f"/api/projects/{slug}/overview").json()["last_run"]["pausing"]]


def test_a_paused_job_is_pausing_while_a_call_is_in_flight(client, project_slug, ctx_for, make_job_ctx):
    jid = make_job_ctx(ctx_for(project_slug), stage="draft", options={"pipeline": True}, status="running")
    url = f"/api/projects/{project_slug}/jobs/{jid}"
    with procs.owned_by((project_slug, jid)), procs.calling():
        assert client.get(url).json()["pausing"] is False  # running, not pausing
        assert client.post(f"{url}/pause").json()["pausing"] is True
        assert _run_flags(client, project_slug) == [True, True]
    assert client.get(url).json()["pausing"] is False
    assert _run_flags(client, project_slug) == [False, False]

def test_second_run_rejected_while_active(client, project_slug, ctx_for, make_job_ctx, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    make_job_ctx(ctx_for(project_slug), stage="draft", options={"pipeline": True}, status="paused")
    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})
    assert r.status_code == 409 and r.json()["detail"] == "a run is already active"

def test_failed_lines_reach_needs_you(client, project_slug, monkeypatch):
    first_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][2]["id"]
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner(drop={first_id}))
    jid = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}}).json()["id"]
    stream(client, project_slug, jid)
    needs = {i["id"]: i["reasons"] for i in client.get(f"/api/projects/{project_slug}/lines", params={"needs_you": "true"}).json()["items"]}
    assert needs[first_id] == ["Invalid reply"]
    decisions = client.get(f"/api/projects/{project_slug}/jobs/{jid}/log", params={"decisions": "true"}).json()
    assert [(e["kind"], e["decision"], e["line_ids"]) for e in decisions] == [
        ("failed", True, [first_id]),
        ("flagged", True, [1]),
    ]

def test_single_stage_job_only_draft(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    assert client.post(f"/api/projects/{project_slug}/jobs", json={"stage": "review", "scope": {}, "options": {}}).status_code == 422

def test_retranslate_bypasses_lock(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.lines.runner_for", lambda *a: FakeRunner())
    line = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]
    client.patch(f"/api/projects/{project_slug}/lines/{line['id']}", json={"translation": "Mine"})
    out = client.post(f"/api/projects/{project_slug}/lines/{line['id']}/retranslate").json()
    assert out["status"] == "drafted" and out["translation"] == f"EN{line['id']}" and out["note"] == f"note {line['id']}"


# Rulings for Task 16B: no draft runner, the import lock, orphans.

def test_no_draft_runner_is_409(client, project_slug):  # the project has no stage_runners
    line_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]["id"]
    for url in (f"/api/projects/{project_slug}/pipeline", f"/api/projects/{project_slug}/lines/{line_id}/retranslate"):
        r = client.post(url, json={"scope": {}, "options": {}})
        assert (r.status_code, r.json()["detail"]) == (409, "no draft runner")

@pytest.mark.parametrize("agy_path", [None, "/no/such/agy"], ids=["unset", "does not resolve"])
def test_an_agy_runner_without_a_usable_agy_path_is_409_before_any_job(client, app, project_slug, agy_path):
    agy = {"name": "agy", "type": "agy", "base_url": None, "model": "gemini-3.8-flash-medium"}
    assert client.put("/api/settings/runners", json=[agy]).status_code == 200
    app.state.settings = app.state.settings.model_copy(update={"agy_path": agy_path})
    assert client.patch(f"/api/projects/{project_slug}", json={"stage_runners": {"draft": "agy"}}).status_code == 200
    line_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]["id"]
    for url in (f"/api/projects/{project_slug}/pipeline", f"/api/projects/{project_slug}/lines/{line_id}/retranslate"):
        r = client.post(url, json={"scope": {}, "options": {}})
        assert (r.status_code, r.json()["detail"]) == (409, "set the agy path in Settings")
    assert client.get(f"/api/projects/{project_slug}/jobs/latest").status_code == 404  # no job was created

def test_run_refused_while_import_runs(client, project_slug, ctx_for, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    with projects_api._import_lock(ctx_for(project_slug).dir):
        r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})
    assert r.status_code == 409 and client.get(f"/api/projects/{project_slug}/jobs/latest").status_code == 404

def test_single_stage_job_runs_without_acceptance(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner(retries=2))
    r = client.post(f"/api/projects/{project_slug}/jobs", json={"stage": "draft", "scope": {}, "options": {}})
    stream(client, project_slug, r.json()["id"])
    job = client.get(f"/api/projects/{project_slug}/jobs/{r.json()['id']}").json()
    assert r.status_code == 201 and job["status"] == "done" and job["stats"] == {
        "lines_processed": 7, "accepted": 0, "retries": 2, "tokens_in": 100, "tokens_out": 20, "avg_latency_ms": 5,
        "cost": None, "batch_cost": None, "cost_partial": True}
    assert client.get(f"/api/projects/{project_slug}/jobs/latest").status_code == 404  # latest is pipeline runs only

def test_retranslate_refuses_orphans(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.lines.runner_for", lambda *a: FakeRunner())
    line_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]["id"]
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.status, line.ordinal, line.translation = "orphaned", -line.id, "Old"
        db.commit()
    assert client.post(f"/api/projects/{project_slug}/lines/{line_id}/retranslate").status_code == 409
    with db_for(project_slug) as db:
        assert (db.get(Line, line_id).status, db.get(Line, line_id).translation) == ("orphaned", "Old")


def test_autofix_repairs_an_approved_line_and_sets_it_drafted(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.lines.runner_for", lambda *a: FakeRunner())
    line_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]["id"]
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.status = "approved"
        line.translation = "Too long text …"
        apply_qc(line, SAMPLE_CONFIG)
        assert line.qc_status != "clean"
        db.commit()

    r = client.post(f"/api/projects/{project_slug}/lines/{line_id}/autofix")
    assert r.status_code == 200
    data = r.json()
    assert data["outcome"] == "fixed"
    assert data["note"] == f"note {line_id}"
    assert data["line"]["id"] == line_id
    assert data["line"]["status"] == "drafted"
    assert data["line"]["translation"] == f"EN{line_id}"
    assert data["line"]["qc_status"] == "clean"

    with db_for(project_slug) as db:
        l = db.get(Line, line_id)
        assert l.status == "drafted"
        assert l.translation == f"EN{line_id}"
        rev = db.query(Revision).filter_by(line_id=line_id, stage="autofix").one()
        assert rev.text == f"EN{line_id}"
        ai_resp = db.query(AiResponse).filter_by(line_id=line_id, stage="autofix").one()
        assert ai_resp.action == "fixed"
        assert ai_resp.note == f"note {line_id}"


def test_autofix_with_a_kept_outcome_changes_nothing_and_returns_the_note(client, project_slug, db_for, monkeypatch):
    class UnhelpfulRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            return RunnerResult({i: Reply("Still bad …", "cannot fix") for i in req.line_ids}, 10, 5, 2, "fake")

    monkeypatch.setattr("app.api.lines.runner_for", lambda *a: UnhelpfulRunner())
    line_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]["id"]
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.status = "approved"
        line.translation = "Still bad …"
        apply_qc(line, SAMPLE_CONFIG)
        assert line.qc_status != "clean"
        db.commit()

    r = client.post(f"/api/projects/{project_slug}/lines/{line_id}/autofix")
    assert r.status_code == 200
    data = r.json()
    assert data["outcome"] == "kept"
    assert "Kept the old text" in data["note"]
    assert data["line"]["translation"] == "Still bad …"
    assert data["line"]["status"] == "approved"

    with db_for(project_slug) as db:
        l = db.get(Line, line_id)
        assert l.status == "approved"
        assert l.translation == "Still bad …"
        assert db.query(Revision).filter_by(line_id=line_id, stage="autofix").count() == 0
        ai_resp = db.query(AiResponse).filter_by(line_id=line_id, stage="autofix").one()
        assert ai_resp.action == "flagged"
        assert ai_resp.note == data["note"]


def test_autofix_on_a_clean_line_is_a_409(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.lines.runner_for", lambda *a: FakeRunner())
    line = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    assert line["qc_status"] == "clean"
    r = client.post(f"/api/projects/{project_slug}/lines/{line['id']}/autofix")
    assert r.status_code == 409
    assert r.json()["detail"] == "nothing to fix"


def test_autofix_on_a_line_cleaned_while_the_runner_worked_is_a_409_and_writes_nothing(
    client, project_slug, db_for, monkeypatch
):
    line_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]["id"]
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.translation = "Old …"
        apply_qc(line, SAMPLE_CONFIG)
        assert line.qc_status != "clean"
        db.commit()

    class OwnerDismisses(FakeRunner):
        def translate(self, req, on_retry=None):
            with db_for(project_slug) as db:  # the same warning is dismissed while the call is out
                line = db.get(Line, line_id)
                line.qc_ignored = [issue["rule"] for issue in line.qc_issues]
                apply_qc(line, SAMPLE_CONFIG)
                db.commit()
            return super().translate(req, on_retry)

    monkeypatch.setattr("app.api.lines.runner_for", lambda *a: OwnerDismisses())
    r = client.post(f"/api/projects/{project_slug}/lines/{line_id}/autofix")

    assert (r.status_code, r.json()["detail"]) == (409, "nothing to fix")
    with db_for(project_slug) as db:
        assert db.get(Line, line_id).translation == "Old …"
        assert db.query(AiResponse).filter_by(line_id=line_id, stage="autofix").count() == 0
        assert db.query(Revision).filter_by(line_id=line_id, stage="autofix").count() == 0


def test_autofix_on_a_line_orphaned_while_the_runner_worked_is_a_409_and_writes_nothing(
    client, project_slug, db_for, monkeypatch
):
    line_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]["id"]
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.translation = "Old …"
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()

    class ImportOrphans(FakeRunner):
        def translate(self, req, on_retry=None):
            with db_for(project_slug) as db:  # a re-import parks the line while the call is out
                line = db.get(Line, line_id)
                line.status, line.ordinal = "orphaned", -line.id
                db.commit()
            return super().translate(req, on_retry)

    monkeypatch.setattr("app.api.lines.runner_for", lambda *a: ImportOrphans())
    r = client.post(f"/api/projects/{project_slug}/lines/{line_id}/autofix")

    assert r.status_code == 409
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        assert (line.status, line.translation) == ("orphaned", "Old …")
        assert db.query(AiResponse).filter_by(line_id=line_id, stage="autofix").count() == 0
        assert db.query(Revision).filter_by(line_id=line_id, stage="autofix").count() == 0


def test_autofix_on_a_line_approved_while_the_runner_worked_replaces_it_like_retranslate(
    client, project_slug, db_for, monkeypatch
):
    line_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]["id"]
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.status, line.translation = "drafted", "Old …"
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()

    class OwnerApproves(FakeRunner):
        def translate(self, req, on_retry=None):
            with db_for(project_slug) as db:
                db.get(Line, line_id).status = "approved"
                db.commit()
            return super().translate(req, on_retry)

    monkeypatch.setattr("app.api.lines.runner_for", lambda *a: OwnerApproves())
    r = client.post(f"/api/projects/{project_slug}/lines/{line_id}/autofix")

    assert r.status_code == 200 and r.json()["outcome"] == "fixed"
    with db_for(project_slug) as db:  # read under the lock, so the status is the fix's, not the stale read's
        line = db.get(Line, line_id)
        assert (line.status, line.translation) == ("drafted", f"EN{line_id}")


def test_autofix_refuses_orphans(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.lines.runner_for", lambda *a: FakeRunner())
    line_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]["id"]
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.status, line.ordinal, line.translation = "orphaned", -line.id, "Old …"
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()
    r = client.post(f"/api/projects/{project_slug}/lines/{line_id}/autofix")
    assert r.status_code == 409
    with db_for(project_slug) as db:
        assert (db.get(Line, line_id).status, db.get(Line, line_id).translation) == ("orphaned", "Old …")


def test_autofix_runner_error_is_a_502(client, project_slug, db_for, monkeypatch):
    line_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]["id"]
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.translation = "Old …"
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()

    class BrokenRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            raise RunnerError("runner failed")

    monkeypatch.setattr("app.api.lines.runner_for", lambda *a: BrokenRunner())
    r = client.post(f"/api/projects/{project_slug}/lines/{line_id}/autofix")
    assert r.status_code == 502
    assert r.json()["detail"] == "Runner error: runner failed"

    monkeypatch.setattr("app.api.lines.runner_for", lambda *a: FakeRunner(drop={line_id}))
    r2 = client.post(f"/api/projects/{project_slug}/lines/{line_id}/autofix")
    assert r2.status_code == 502
    assert r2.json()["detail"] == "Invalid reply: no valid entry for the line"


def test_autofix_keeps_a_dismissed_rule_dismissed(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.lines.runner_for", lambda *a: FakeRunner())
    line_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]["id"]
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.translation = "Old …"
        line.qc_ignored = ["BOX_OVERFLOW"]
        apply_qc(line, SAMPLE_CONFIG)
        assert line.qc_status != "clean"
        db.commit()

    r = client.post(f"/api/projects/{project_slug}/lines/{line_id}/autofix")
    assert r.status_code == 200
    assert r.json()["outcome"] == "fixed"

    with db_for(project_slug) as db:
        l = db.get(Line, line_id)
        assert l.qc_ignored == ["BOX_OVERFLOW"]


def test_autofix_without_any_runner_is_a_409(client, project_slug, db_for):
    line_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]["id"]
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.translation = "Old …"
        apply_qc(line, SAMPLE_CONFIG)
        assert line.qc_status != "clean"
        db.commit()

    r = client.post(f"/api/projects/{project_slug}/lines/{line_id}/autofix")
    assert r.status_code == 409
    assert r.json()["detail"] == "no autofix runner"


def test_stop_kills_the_jobs_processes_after_the_status_is_written(client, project_slug, ctx_for, make_job_ctx, monkeypatch):
    calls = []
    ctx = ctx_for(project_slug)
    def fake_kill(owner):
        with ctx.Session() as db:
            status = db.get(Job, owner[1]).status
        calls.append((owner, status))
    monkeypatch.setattr("app.api.jobs.procs.kill_owned", fake_kill)
    jid = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="running")
    res = client.post(f"/api/projects/{project_slug}/jobs/{jid}/stop")
    assert res.status_code == 200
    assert calls == [((project_slug, jid), "cancelled")]


def test_pause_resume_and_a_refused_stop_kill_nothing(client, project_slug, ctx_for, make_job_ctx, monkeypatch):
    calls = []
    monkeypatch.setattr("app.api.jobs.procs.kill_owned", lambda owner: calls.append(owner))
    ctx = ctx_for(project_slug)
    jid = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="running")
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/pause").status_code == 200
    assert calls == []
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/resume").status_code == 200
    assert calls == []
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/stop").status_code == 200
    assert calls == [(project_slug, jid)]
    r = client.post(f"/api/projects/{project_slug}/jobs/{jid}/stop")
    assert r.status_code == 409
    assert r.json()["detail"] == "cannot stop a job that is cancelled"
    assert calls == [(project_slug, jid)]


def test_a_failing_kill_does_not_fail_the_stop(client, project_slug, ctx_for, make_job_ctx, monkeypatch):
    import app.core.proc as proc_mod

    class FakeProcess:
        pid = 99999
        def poll(self):
            return None

    fake = FakeProcess()
    ctx = ctx_for(project_slug)
    jid = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="running")
    monkeypatch.setattr(proc_mod, "_live", {fake: (project_slug, jid)})

    def fail_kill(p):
        raise OSError("taskkill failed: Access is denied")

    monkeypatch.setattr(proc_mod, "kill_tree", fail_kill)
    res = client.post(f"/api/projects/{project_slug}/jobs/{jid}/stop")
    assert res.status_code == 200
    assert res.json()["status"] == "cancelled"
    assert fake in proc_mod._live


def test_stats_come_from_the_saved_figures_once_the_events_are_gone(client, project_slug, db_for, monkeypatch):
    from sqlalchemy import delete
    from app.db.models import JobEvent
    from app.translation.speakers import SYSTEM_PREFIX

    class OnlyChunkRetries(FakeRunner):
        def translate(self, req, on_retry=None):
            naming = req.system.startswith(SYSTEM_PREFIX)
            return super().translate(req, None if naming else on_retry)

    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: OnlyChunkRetries(retries=2))
    jid = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}}).json()["id"]
    stream(client, project_slug, jid)
    expected_stats = {
        "lines_processed": 7,
        "accepted": 6,
        "retries": 4,
        "tokens_in": 300,
        "tokens_out": 60,
        "avg_latency_ms": 5,
        "cost": None,
        "batch_cost": None,
        "cost_partial": True,
    }
    first = client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()
    assert first["stats"] == expected_stats
    with db_for(project_slug) as db:
        db.execute(delete(JobEvent).where(JobEvent.job_id == jid, JobEvent.kind.in_(["reply", "retry"])))
        db.commit()
    again = client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()
    assert again["stats"] == expected_stats
    assert again["summary"]["figures"] == {
        "retries": 4,
        "tokens_in": 300,
        "tokens_out": 60,
        "avg_latency_ms": 5,
        "cost": None,
        "batch_cost": None,
        "cost_partial": True,
        "by_stage": {
            "autofix": {"calls": 1, "tokens_in": 100, "tokens_out": 20, "cost": None},
            "draft": {"calls": 1, "tokens_in": 100, "tokens_out": 20, "cost": None},
            "names": {"calls": 1, "tokens_in": 100, "tokens_out": 20, "cost": None},
        },
    }


def test_a_run_pruned_before_this_change_returns_null_figures(client, project_slug, ctx_for, make_job_ctx):
    ctx = ctx_for(project_slug)
    jid = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="done")
    res = client.get(f"/api/projects/{project_slug}/jobs/{jid}")
    assert res.status_code == 200
    assert res.json()["stats"] == {
        "lines_processed": 0,
        "accepted": 0,
        "retries": 0,
        "tokens_in": None,
        "tokens_out": None,
        "avg_latency_ms": None,
        "cost": None,
        "batch_cost": None,
        "cost_partial": False,
    }


def test_a_running_run_still_reads_its_figures_from_the_events(client, project_slug, ctx_for, db_for, make_job_ctx):
    from app.translation.events import record

    ctx = ctx_for(project_slug)
    jid = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="running")
    with db_for(project_slug) as db:
        record(db, jid, "draft", "reply", "reply", data={"latency_ms": 4000, "tokens_in": 7, "tokens_out": 3})
        db.commit()
    res = client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()
    assert "figures" not in res["summary"]
    assert res["stats"]["tokens_in"] == 7
    assert res["stats"]["tokens_out"] == 3
    assert res["stats"]["avg_latency_ms"] == 4000


def test_job_out_carries_the_runner(client, project_slug, ctx_for, make_job_ctx, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    jid = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}}).json()["id"]
    stream(client, project_slug, jid)
    job = client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()
    assert job["runner"] == {"name": "fake", "model": "fake-model"}

    ctx = ctx_for(project_slug)
    blank_jid = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="done")
    blank_job = client.get(f"/api/projects/{project_slug}/jobs/{blank_jid}").json()
    assert blank_job["runner"] == {}


def add_job(ctx, **fields) -> int:
    data = {"stage": "draft", "runner": {}, "scope": {}, "options": {"pipeline": True}, "log": []}
    data.update(fields)
    with ctx.Session() as db:
        job = Job(**data)
        db.add(job)
        db.commit()
        return job.id


def test_jobs_list_is_newest_first_and_only_listed_runs(client, project_slug, ctx_for):
    ctx = ctx_for(project_slug)
    j1 = add_job(ctx)
    j2 = add_job(ctx)
    j3 = add_job(ctx, options={"extract": True})
    add_job(ctx, options={})
    j5 = add_job(ctx)
    res = client.get(f"/api/projects/{project_slug}/jobs")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 4
    assert [i["id"] for i in body["items"]] == [j5, j3, j2, j1]


def test_list_includes_every_run_kind(client, project_slug, ctx_for):
    ctx = ctx_for(project_slug)
    for flag in ("pipeline", "prepare", "audit", "name_speakers", "extract"):
        add_job(ctx, options={flag: True})
    body = client.get(f"/api/projects/{project_slug}/jobs").json()
    assert body["total"] == 5
    assert [i["kind"] for i in body["items"]] == ["extract", "names", "audit", "prepare", "pipeline"]


def test_list_leaves_out_assistant_and_single_stage_jobs(client, project_slug, ctx_for):
    ctx = ctx_for(project_slug)
    add_job(ctx, stage="assistant", options={"assistant": True})
    add_job(ctx, options={})
    body = client.get(f"/api/projects/{project_slug}/jobs").json()
    assert body == {"items": [], "total": 0}


def test_jobs_list_pages(client, project_slug, ctx_for):
    ctx = ctx_for(project_slug)
    jids = [add_job(ctx) for _ in range(5)]
    r = client.get(f"/api/projects/{project_slug}/jobs", params={"limit": 2})
    assert r.status_code == 200
    assert r.json()["total"] == 5
    assert [i["id"] for i in r.json()["items"]] == [jids[4], jids[3]]

    r = client.get(f"/api/projects/{project_slug}/jobs", params={"limit": 2, "offset": 2})
    assert r.status_code == 200
    assert [i["id"] for i in r.json()["items"]] == [jids[2], jids[1]]

    r = client.get(f"/api/projects/{project_slug}/jobs", params={"offset": 4})
    assert r.status_code == 200
    assert [i["id"] for i in r.json()["items"]] == [jids[0]]

    r = client.get(f"/api/projects/{project_slug}/jobs", params={"offset": 10})
    assert r.status_code == 200
    assert r.json()["total"] == 5
    assert r.json()["items"] == []

    assert client.get(f"/api/projects/{project_slug}/jobs", params={"limit": 0}).status_code == 422
    assert client.get(f"/api/projects/{project_slug}/jobs", params={"limit": -1}).status_code == 422
    assert client.get(f"/api/projects/{project_slug}/jobs", params={"offset": -1}).status_code == 422

    r = client.get(f"/api/projects/{project_slug}/jobs", params={"limit": 100000})
    assert r.status_code == 200
    assert [i["id"] for i in r.json()["items"]] == list(reversed(jids))


def test_jobs_list_item_fields(client, project_slug, ctx_for):
    ctx = ctx_for(project_slug)
    created = datetime(2026, 10, 24, 12, 38, tzinfo=UTC)
    started = datetime(2026, 10, 24, 12, 39, tzinfo=UTC)
    finished = datetime(2026, 10, 24, 12, 45, tzinfo=UTC)
    jid = add_job(
        ctx,
        runner={"name": "agy-gemini", "model": "m"},
        status="done_with_errors",
        summary={"files": {"a.ks": 10, "b.ks": 5}, "accepted": 12},
        log=[{"line_ids": [1], "error": "e1"}, {"line_ids": [2], "error": "e2"}],
        created_at=created,
        started_at=started,
        finished_at=finished,
    )
    res = client.get(f"/api/projects/{project_slug}/jobs")
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 1
    item = items[0]
    assert item["runner"] == "agy-gemini"
    assert item["files"] == 2
    assert item["lines"] == 15
    assert item["failed_chunks"] == 2
    assert item["accepted"] == 12
    assert item["status"] == "done_with_errors"
    assert item["stage"] == "draft"
    assert datetime.fromisoformat(item["created_at"]) == created
    assert datetime.fromisoformat(item["started_at"]) == started
    assert datetime.fromisoformat(item["finished_at"]) == finished
    assert item["kind"] == "pipeline"
    assert set(item.keys()) == {
        "id",
        "kind",
        "stage",
        "status",
        "pausing",
        "created_at",
        "started_at",
        "finished_at",
        "runner",
        "files",
        "lines",
        "failed_chunks",
        "accepted",
    }


def test_a_job_that_never_started_lists_with_zeros_and_nulls(client, project_slug, ctx_for):
    ctx = ctx_for(project_slug)
    jid = add_job(ctx)
    res = client.get(f"/api/projects/{project_slug}/jobs")
    assert res.status_code == 200
    item = res.json()["items"][0]
    assert item["id"] == jid
    assert item["runner"] is None
    assert item["files"] == 0
    assert item["lines"] == 0
    assert item["failed_chunks"] == 0
    assert item["accepted"] is None
    assert item["started_at"] is None
    assert item["finished_at"] is None


@pytest.mark.parametrize(
    "status",
    ["queued", "running", "paused", "done", "done_with_errors", "failed", "cancelled"],
)
def test_jobs_list_passes_every_status_through(client, project_slug, ctx_for, status):
    ctx = ctx_for(project_slug)
    jid = add_job(ctx, status=status)
    res = client.get(f"/api/projects/{project_slug}/jobs")
    assert res.status_code == 200
    item = res.json()["items"][0]
    assert item["id"] == jid
    assert item["status"] == status


def test_a_finished_run_keeps_the_number_of_lines_it_accepted(client, project_slug, ctx_for, monkeypatch):
    """Approving one of its lines, or sending it back, does not change what the run did."""
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    jid = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}}).json()["id"]
    stream(client, project_slug, jid)
    accepted = lambda: client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()["stats"]["accepted"]  # noqa: E731
    before = accepted()
    assert before > 0
    ctx = ctx_for(project_slug)
    with ctx.Session() as db:
        db.query(Line).filter_by(status="accepted").update({"status": "approved"})
        db.commit()
    assert accepted() == before
    with ctx.Session() as db:  # a stopped run has accepted nothing yet: its figure is what stands now
        db.get(Job, jid).status = "cancelled"
        db.commit()
    assert accepted() == 0


def test_failed_chunks_counts_run_level_log_entries_too(client, project_slug, ctx_for):
    ctx = ctx_for(project_slug)
    add_job(
        ctx,
        log=[{"line_ids": [1, 2], "error": "x"}, {"line_ids": [], "error": "server restarted"}],
    )
    res = client.get(f"/api/projects/{project_slug}/jobs")
    assert res.status_code == 200
    assert res.json()["items"][0]["failed_chunks"] == 2


def test_the_list_does_not_run_the_per_job_statistics(client, project_slug, ctx_for, monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("per-job stats/files should not be called")

    monkeypatch.setattr("app.api.jobs._stats", boom)
    monkeypatch.setattr("app.api.jobs._files", boom)

    ctx = ctx_for(project_slug)
    add_job(ctx)
    add_job(ctx)
    big_log = [{"line_ids": [i], "error": f"err {i}"} for i in range(500)]
    add_job(ctx, log=big_log)

    res = client.get(f"/api/projects/{project_slug}/jobs")
    assert res.status_code == 200
    assert res.json()["total"] == 3


def test_jobs_list_of_an_empty_project(client, project_slug):
    res = client.get(f"/api/projects/{project_slug}/jobs")
    assert res.status_code == 200
    assert res.json() == {"items": [], "total": 0}


def test_a_run_pruned_before_this_change_lists_without_error(client, project_slug, ctx_for):
    ctx = ctx_for(project_slug)
    add_job(ctx, status="done", log=[])
    res = client.get(f"/api/projects/{project_slug}/jobs")
    assert res.status_code == 200
    assert res.json()["items"][0]["failed_chunks"] == 0


def test_starting_a_run_with_an_unknown_autofix_runner_is_a_409(client, app, project_slug, db_for):
    app.state.settings = app.state.settings.model_copy(
        update={"runners": [RunnerConfig(name="fake", base_url="http://x/v1", model="m")]}
    )
    with db_for(project_slug) as db:
        project = db.get(Project, project_slug)
        project.stage_runners = {"draft": "fake", "autofix": "nonexistent"}
        db.commit()
    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})
    assert r.status_code == 409
    assert r.json()["detail"] == "no autofix runner"


def test_progress_counts_distinct_lines_across_both_stages(client, project_slug, db_for):
    with db_for(project_slug) as db:
        line = db.query(Line).first()
        job = Job(
            stage="draft",
            runner={"name": "fake", "model": "fake-model"},
            scope={},
            options={"pipeline": True},
            log=[],
            summary={"files": {"scenario/first.ks": 1}},
        )
        db.add(job)
        db.flush()
        db.add(AiResponse(line_id=line.id, job_id=job.id, stage="draft", author="fake", action="translated", note=""))
        db.add(AiResponse(line_id=line.id, job_id=job.id, stage="autofix", author="fake", action="fixed", note=""))
        db.commit()
        jid = job.id
    resp = client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()
    assert resp["stats"]["lines_processed"] == 1
    assert resp["files"][0]["processed"] == 1



def test_files_follow_the_current_stage(client, project_slug, db_for):
    with db_for(project_slug) as db:
        first, second = db.query(Line).order_by(Line.id).limit(2).all()
        job = Job(stage="draft", runner={"name": "fake"}, scope={}, options={"pipeline": True}, log=[], summary={})
        db.add(job)
        db.flush()
        for line in (first, second):
            db.add(AiResponse(line_id=line.id, job_id=job.id, stage="draft", author="fake", action="translated", note=""))
        db.flush()
        after = db.query(AiResponse.id).order_by(AiResponse.id.desc()).first()[0]
        db.add(AiResponse(line_id=first.id, job_id=job.id, stage="judge", author="fake", action="kept", note=""))
        db.add(AiResponse(line_id=second.id, job_id=job.id, stage="review", author="fake", action="kept", note=""))
        job.summary = {
            "files": {"scenario/first.ks": 2, "scenario/other.ks": 3},
            "stage": "review",
            "stage_files": {"scenario/first.ks": 2},
            "stage_after": after,
        }
        db.commit()
        jid = job.id
    files = client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()["files"]
    # Review has answered one of the file's two lines (the judge's answer is not the stage's); the other file has
    # nothing in Review
    assert files == [
        {"path": "scenario/first.ks", "total": 2, "processed": 1},
        {"path": "scenario/other.ks", "total": 0, "processed": 0},
    ]


@pytest.mark.parametrize(("status", "order"), [
    ("running", ["c.ks", "d.ks", "b.ks", "a.ks"]),  # done before a Stop, as handed out, nothing to do in the stage
    ("cancelled", ["c.ks", "d.ks", "b.ks", "a.ks"]),
    ("done", ["a.ks", "b.ks", "c.ks", "d.ks"]),
])
def test_files_are_listed_in_the_order_the_stage_hands_them_out(client, project_slug, db_for, status, order):
    with db_for(project_slug) as db:
        job = Job(stage="draft", status=status, runner={"name": "fake"}, scope={}, options={"pipeline": True}, log=[],
                  summary={"files": {"a.ks": 4, "b.ks": 5, "c.ks": 2, "d.ks": 9}, "stage": "fluency",
                           "stage_files": {"b.ks": 5, "c.ks": 2, "d.ks": 9}, "stage_after": 0,
                           "stage_order": ["d.ks", "b.ks"]})
        db.add(job)
        db.commit()
        jid = job.id
    files = client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()["files"]
    assert [file["path"] for file in files] == order


def test_a_finished_run_lists_its_files_in_the_order_of_the_routes(client, project_slug, db_for):
    """The files of a run are saved by id, which is the order of the import. A file on no route comes last, and a
    script of a route that had nothing to do in the run is not in the list."""
    with db_for(project_slug) as db:
        scripts = {name: ScriptFile(relative_path=f"{name}.ks", source_sha256="x") for name in "abcde"}
        db.add_all(scripts.values())
        db.flush()
        routes = [{"name": "Later", "before": ["Nana"], "scripts": [scripts["a"].id]},
                  {"name": "Nana", "before": [], "scripts": [scripts[name].id for name in "deb"]}]
        job = Job(stage="draft", status="done", runner={"name": "fake"}, scope={}, log=[],
                  options={"pipeline": True, "routes": routes}, summary={"files": {f"{name}.ks": 4 for name in "abcd"}})
        db.add(job)
        db.commit()
        jid = job.id
    files = client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()["files"]
    assert [file["path"] for file in files] == ["d.ks", "b.ks", "a.ks", "c.ks"]


def test_a_pipeline_run_hands_the_autofix_runner_to_the_pipeline_thread(client, project_slug, monkeypatch):
    draft_runner, autofix_runner = FakeRunner(), FakeRunner()
    runners = {"draft": draft_runner, "autofix": autofix_runner}
    monkeypatch.setattr("app.api.jobs.runner_for", lambda settings, project, stage: runners[stage])
    started = threading.Event()
    calls = []

    def fake_run_pipeline(*args, **kwargs):
        calls.append((args, kwargs))
        started.set()

    monkeypatch.setattr("app.api.jobs.run_pipeline", fake_run_pipeline)
    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert r.status_code == 201
    assert started.wait(5)
    (args, kwargs), = calls
    assert args[1:] == (r.json()["id"], draft_runner)
    assert kwargs == {
        "autofix_runner": autofix_runner,
        "review_runner": None,
        "fluency_runner": None,
        "escalate_runner": None,
        "fallback_runner": None,
        "judge_runner": None,
    }


def test_an_unusable_agy_path_on_the_autofix_runner_is_a_409_before_any_job(client, app, project_slug):
    api = {"name": "fake", "type": "api", "base_url": "http://x/v1", "model": "m"}
    agy = {"name": "agy", "type": "agy", "base_url": None, "model": "gemini-3.8-flash-medium"}
    assert client.put("/api/settings/runners", json=[api, agy]).status_code == 200
    app.state.settings = app.state.settings.model_copy(update={"agy_path": "/no/such/agy"})
    stage_runners = {"draft": "fake", "autofix": "agy"}
    assert client.patch(f"/api/projects/{project_slug}", json={"stage_runners": stage_runners}).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert (r.status_code, r.json()["detail"]) == (409, "set the agy path in Settings")
    assert client.get(f"/api/projects/{project_slug}/jobs/latest").status_code == 404  # no job was created


def test_pipeline_accepts_review_options_and_stores_them(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    monkeypatch.setattr("app.api.jobs.run_pipeline", lambda *a, **k: None)
    r = client.post(
        f"/api/projects/{project_slug}/pipeline",
        json={"scope": {}, "options": {"review_accepted": True, "review_again": True}},
    )
    assert r.status_code == 201
    jid = r.json()["id"]
    with db_for(project_slug) as db:
        job = db.get(Job, jid)
        assert job.options.get("review_accepted") is True
        assert job.options.get("review_again") is True


def test_pipeline_options_review_flag_tracks_review_runner(client, project_slug, db_for, monkeypatch):
    draft_runner, autofix_runner, review_runner = FakeRunner(), FakeRunner(), FakeRunner()
    runners = {"draft": draft_runner, "autofix": autofix_runner, "review": review_runner}
    monkeypatch.setattr("app.api.jobs.runner_for", lambda settings, project, stage: runners[stage])
    monkeypatch.setattr("app.api.jobs.run_pipeline", lambda *a, **k: None)

    # Without review runner set
    r1 = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})
    assert r1.status_code == 201
    with db_for(project_slug) as db:
        job1 = db.get(Job, r1.json()["id"])
        assert job1.options.get("review") is False
        job1.status = "done"
        db.commit()

    # With review runner configured
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": {"draft": "fake", "review": "fake-review"}},
    ).status_code == 200

    r2 = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})
    assert r2.status_code == 201
    with db_for(project_slug) as db:
        job2 = db.get(Job, r2.json()["id"])
        assert job2.options.get("review") is True



def test_pipeline_run_hands_review_runner_to_pipeline_thread(client, project_slug, monkeypatch):
    draft_runner, autofix_runner, review_runner = FakeRunner(), FakeRunner(), FakeRunner()
    runners = {"draft": draft_runner, "autofix": autofix_runner, "review": review_runner}
    monkeypatch.setattr("app.api.jobs.runner_for", lambda settings, project, stage: runners[stage])
    started = threading.Event()
    calls = []

    def fake_run_pipeline(*args, **kwargs):
        calls.append((args, kwargs))
        started.set()

    monkeypatch.setattr("app.api.jobs.run_pipeline", fake_run_pipeline)
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": {"draft": "fake", "review": "fake-review"}},
    ).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert r.status_code == 201
    assert started.wait(5)
    (args, kwargs), = calls
    assert args[1:] == (r.json()["id"], draft_runner)
    assert kwargs == {
        "autofix_runner": autofix_runner,
        "review_runner": review_runner,
        "fluency_runner": None,
        "escalate_runner": None,
        "fallback_runner": None,
        "judge_runner": None,
    }


@pytest.mark.parametrize("review_setting", [None, ""], ids=["unset", "empty string"])
def test_pipeline_run_passes_none_when_review_runner_unset_or_empty(client, project_slug, review_setting, monkeypatch):
    draft_runner, autofix_runner = FakeRunner(), FakeRunner()
    runners = {"draft": draft_runner, "autofix": autofix_runner}
    monkeypatch.setattr("app.api.jobs.runner_for", lambda settings, project, stage: runners[stage])
    started = threading.Event()
    calls = []

    def fake_run_pipeline(*args, **kwargs):
        calls.append((args, kwargs))
        started.set()

    monkeypatch.setattr("app.api.jobs.run_pipeline", fake_run_pipeline)
    stage_runners = {"draft": "fake"}
    if review_setting is not None:
        stage_runners["review"] = review_setting
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": stage_runners},
    ).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert r.status_code == 201
    assert started.wait(5)
    (args, kwargs), = calls
    assert kwargs == {
        "autofix_runner": autofix_runner,
        "review_runner": None,
        "fluency_runner": None,
        "escalate_runner": None,
        "fallback_runner": None,
        "judge_runner": None,
    }


def test_unknown_review_runner_is_409_before_job(client, project_slug):
    api = {"name": "fake", "type": "api", "base_url": "http://x/v1", "model": "m"}
    assert client.put("/api/settings/runners", json=[api]).status_code == 200
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": {"draft": "fake", "review": "unknown-runner"}},
    ).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert r.status_code == 409
    assert r.json()["detail"] == "no review runner"
    assert client.get(f"/api/projects/{project_slug}/jobs/latest").status_code == 404


NEEDS_REVIEW = "Read-through needs a Review runner."


@pytest.fixture
def routed(client, project_slug, db_for, monkeypatch):
    """Starts a run of a project whose script 1 is in the route Nana, with no worker; returns the answer."""
    with db_for(project_slug) as db:
        other = add_script(db, "other.ks", ["雨。"])
        files = {"route": db.query(Line.file_id).order_by(Line.id).first()[0], "other": db.get(Line, other[0]).file_id}
    monkeypatch.setattr("app.api.jobs._launch", lambda *a: None)
    codex = CodexRunner(RunnerConfig(name="cx", type="codex", model="m"), None)
    agy = AgyRunner(RunnerConfig(name="hy", type="agy", model="m"), None)

    def start(*, review="codex", switch=True, routes=("route",), scope=None, kind="pipeline"):
        runners = {"review": {"codex": codex, "agy": agy, "api": FakeRunner(), None: None}[review]}
        monkeypatch.setattr("app.api.jobs.runner_for", lambda _s, _p, stage: runners.get(stage, FakeRunner()))
        slots = {"draft": "d", **({"review": "r"} if review else {})}
        stories = [] if routes is None else [{"name": "Nana", "before": [], "scripts": [files[f] for f in routes]}]
        with db_for(project_slug) as db:
            db.query(Project).update({"route_review": switch, "routes": stories, "stage_runners": slots})
            db.commit()
        body = {"scope": {"file_ids": [files[name] for name in scope]}} if scope is not None else {}
        body |= {"stage": "draft"} if kind == "jobs" else {}
        return client.post(f"/api/projects/{project_slug}/{kind}", json=body)
    return start


@pytest.mark.parametrize("how", [{}, {"scope": ["route"]}, {"scope": ["other", "route"]}])
def test_a_run_that_would_read_a_route_with_review_off_is_a_409_before_any_job(client, project_slug, routed, how):
    reply = routed(review=None, **how)
    assert (reply.status_code, reply.json()["detail"]) == (409, NEEDS_REVIEW)
    assert client.get(f"/api/projects/{project_slug}/jobs/latest").status_code == 404


@pytest.mark.parametrize("how", [
    {}, {"scope": ["route"]}, {"review": "api"}, {"review": "agy"}, {"review": None, "switch": False},
    {"review": None, "routes": None}, {"review": None, "routes": ()}, {"review": None, "scope": ["other"]},
    {"review": None, "kind": "jobs"},
])
def test_any_other_run_starts_whatever_its_review_runner(routed, how):
    assert routed(**how).status_code == 201


@pytest.mark.parametrize("guard", [None, True, False])
def test_a_run_keeps_the_routes_and_the_content_guard_of_its_start(client, routed, project_slug, db_for, guard):
    if guard is not None:
        assert client.put("/api/settings/cli-content-guard", json={"cli": "codex", "enabled": guard}).is_success
    jid = routed().json()["id"]
    with db_for(project_slug) as db:
        options = db.get(Job, jid).options
        assert options["routes"] == db.query(Project).one().routes and options["routes"][0]["name"] == "Nana"
        assert (options["route_review"], options["route_guard"]) == (True, guard is True)


@pytest.mark.parametrize("review, guarded, is_on", [
    ("agy", "agy", True), ("agy", "codex", False), ("codex", "agy", False), ("api", "agy", False),
])
def test_the_guard_of_a_run_s_routes_is_that_of_the_cli_that_reads_them(
    client, routed, project_slug, db_for, review, guarded, is_on,
):
    assert client.put("/api/settings/cli-content-guard", json={"cli": guarded, "enabled": True}).is_success
    jid = routed(review=review).json()["id"]
    with db_for(project_slug) as db:
        assert db.get(Job, jid).options["route_guard"] is is_on


@pytest.mark.parametrize("engine, path, listed", [
    ("kirikiri", "nana_01h.ks", {}), ("yuris", "yst00001.ybn", {"yst00001": "nana_01h.txt"}),
])
@pytest.mark.parametrize("included, guard, is_left_out", [
    (False, False, True), (True, False, False), (False, True, True), (True, True, True),
])
def test_a_run_writes_down_the_explicit_scripts_its_routes_leave_out(
    client, routed, project_slug, db_for, monkeypatch, engine, path, listed, included, guard, is_left_out,
):
    monkeypatch.setattr("app.explicit_scripts.script_names", lambda source: listed)
    assert client.put("/api/settings/cli-content-guard", json={"cli": "codex", "enabled": guard}).is_success
    with db_for(project_slug) as db:
        script = db.get(Line, 1).file_id
        db.query(ScriptFile).filter_by(id=script).update({"relative_path": path})
        db.query(Project).update({"engine": engine, "route_explicit": included})
        db.commit()
    jid = routed(routes=("route", "other")).json()["id"]
    with db_for(project_slug) as db:
        options = db.get(Job, jid).options
        assert options["route_skip"] == ([script] if is_left_out else [])
        assert options["lines_for"] == (["review", "route_review"] if is_left_out else ["route_review"])


def test_the_explicit_scripts_of_a_run_stay_as_they_were_at_its_start(client, routed, project_slug, db_for):
    with db_for(project_slug) as db:
        script = db.get(Line, 1).file_id
        db.query(ScriptFile).filter_by(id=script).update({"relative_path": "nana_01h.ks"})
        db.commit()
    jid = routed().json()["id"]
    assert client.patch(f"/api/projects/{project_slug}", json={"route_explicit": True}).is_success
    jobs = f"/api/projects/{project_slug}/jobs/{jid}"
    client.post(f"{jobs}/stop")
    with db_for(project_slug) as db:  # its worker, absent here, is what ends a stopped run
        db.get(Job, jid).finished_at = datetime.now(UTC)
        db.commit()
    assert client.post(f"{jobs}/continue").is_success
    with db_for(project_slug) as db:
        assert db.get(Job, jid).options["route_skip"] == [script]


@pytest.mark.parametrize("how, lines_for", [
    ({}, ["review", "route_review"]),
    ({"scope": ["route"]}, ["route_review"]),
    ({"scope": ["other"]}, ["review"]),
    ({"routes": ("route", "other")}, ["route_review"]),
])
def test_a_run_writes_down_whether_review_and_read_through_have_lines(routed, project_slug, db_for, client, how, lines_for):
    jid = routed(**how).json()["id"]
    with db_for(project_slug) as db:
        assert db.get(Job, jid).options["lines_for"] == lines_for
    listed = [stage["key"] for stage in client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()["stages"]]
    assert [key for key in listed if key in ("review", "route_review")] == lines_for


@pytest.mark.parametrize("how, is_on", [({"switch": False}, False), ({"routes": None}, True)])
def test_without_the_switch_or_without_routes_a_run_holds_no_routes(routed, project_slug, db_for, how, is_on):
    jid = routed(**how).json()["id"]
    with db_for(project_slug) as db:
        options = db.get(Job, jid).options
        assert options["route_review"] is is_on and options.keys().isdisjoint({"routes", "route_guard", "route_skip", "lines_for"})


def test_the_routes_of_a_run_are_not_sent_to_the_browser(client, routed, project_slug, ctx_for):
    """The run's state goes out twice a second, and a story can have hundreds of scripts."""
    jid = routed().json()["id"]
    jobs = f"/api/projects/{project_slug}/jobs"
    sent = [client.get(f"{jobs}/{jid}").text, client.get(f"{jobs}/latest").text, client.get(jobs).text,
            client.post(f"{jobs}/{jid}/pause").text, next(_events(ctx_for(project_slug), jid, 0, lambda: True))]
    assert not any("routes" in text or "route_skip" in text or "Nana" in text for text in sent)


@pytest.mark.parametrize("switch", [True, False])
@pytest.mark.parametrize("scope, names", [
    (None, ["Whole game"]), (["route"], ["Nana"]), (["route", "other"], ["Nana", "Scripts not in a route"]),
])
def test_a_started_run_has_the_names_of_its_routes(client, routed, project_slug, switch, scope, names):
    jid = routed(switch=switch, scope=scope).json()["id"]
    assert client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()["summary"]["scope_names"] == names


@pytest.mark.parametrize("how", [{"routes": None}, {"kind": "jobs"}])
def test_a_run_without_routes_or_of_one_stage_has_no_route_names(client, routed, project_slug, ctx_for, how):
    jid = routed(**how).json()["id"]
    with ctx_for(project_slug).Session() as db:
        assert "scope_names" not in db.get(Job, jid).summary


def test_the_route_names_of_a_run_stay_after_a_rename_stop_and_continue(client, routed, project_slug, db_for):
    jid = routed(scope=["route"]).json()["id"]
    with db_for(project_slug) as db:
        story = db.query(Project).one().routes[0]
        db.query(Project).update({"routes": [{**story, "name": "Haru"}]})
        db.commit()
    jobs = f"/api/projects/{project_slug}/jobs/{jid}"
    assert client.post(f"{jobs}/stop").json()["summary"]["scope_names"] == ["Nana"]
    with db_for(project_slug) as db:  # its worker, absent here, is what ends a stopped run
        db.get(Job, jid).finished_at = datetime.now(UTC)
        db.commit()
    assert client.post(f"{jobs}/continue").json()["summary"]["scope_names"] == ["Nana"]


def test_an_unusable_agy_path_on_the_review_runner_is_a_409_before_any_job(client, app, project_slug):
    api = {"name": "fake", "type": "api", "base_url": "http://x/v1", "model": "m"}
    agy = {"name": "agy", "type": "agy", "base_url": None, "model": "gemini-3.8-flash-medium"}
    assert client.put("/api/settings/runners", json=[api, agy]).status_code == 200
    app.state.settings = app.state.settings.model_copy(update={"agy_path": "/no/such/agy"})
    stage_runners = {"draft": "fake", "review": "agy"}
    assert client.patch(f"/api/projects/{project_slug}", json={"stage_runners": stage_runners}).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert (r.status_code, r.json()["detail"]) == (409, "set the agy path in Settings")
    assert client.get(f"/api/projects/{project_slug}/jobs/latest").status_code == 404


def test_post_jobs_ignores_review_runner(client, project_slug, monkeypatch):
    api = {"name": "fake", "type": "api", "base_url": "http://x/v1", "model": "m"}
    assert client.put("/api/settings/runners", json=[api]).status_code == 200
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": {"draft": "fake", "review": "unknown-runner"}},
    ).status_code == 200
    monkeypatch.setattr("app.api.jobs.run_job", lambda *a, **k: None)

    r = client.post(
        f"/api/projects/{project_slug}/jobs",
        json={"stage": "draft", "scope": {}, "options": {"review_accepted": True}},
    )
    assert r.status_code == 201


def test_pipeline_accepts_fluency_options_and_stores_them(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    monkeypatch.setattr("app.api.jobs.run_pipeline", lambda *a, **k: None)
    r = client.post(
        f"/api/projects/{project_slug}/pipeline",
        json={"scope": {}, "options": {"fluency_accepted": True, "fluency_again": True}},
    )
    assert r.status_code == 201
    jid = r.json()["id"]
    with db_for(project_slug) as db:
        job = db.get(Job, jid)
        assert job.options.get("fluency_accepted") is True
        assert job.options.get("fluency_again") is True


def test_pipeline_options_fluency_flag_tracks_fluency_runner(client, project_slug, db_for, monkeypatch):
    draft_runner, autofix_runner, fluency_runner = FakeRunner(), FakeRunner(), FakeRunner()
    runners = {"draft": draft_runner, "autofix": autofix_runner, "fluency": fluency_runner}
    monkeypatch.setattr("app.api.jobs.runner_for", lambda settings, project, stage: runners[stage])
    monkeypatch.setattr("app.api.jobs.run_pipeline", lambda *a, **k: None)

    # Without fluency runner set
    r1 = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})
    assert r1.status_code == 201
    with db_for(project_slug) as db:
        job1 = db.get(Job, r1.json()["id"])
        assert job1.options.get("fluency") is False
        job1.status = "done"
        db.commit()

    # With fluency runner configured
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": {"draft": "fake", "fluency": "fake-fluency"}},
    ).status_code == 200

    r2 = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})
    assert r2.status_code == 201
    with db_for(project_slug) as db:
        job2 = db.get(Job, r2.json()["id"])
        assert job2.options.get("fluency") is True


def test_pipeline_run_hands_fluency_runner_to_pipeline_thread(client, project_slug, monkeypatch):
    draft_runner, autofix_runner, fluency_runner = FakeRunner(), FakeRunner(), FakeRunner()
    runners = {"draft": draft_runner, "autofix": autofix_runner, "fluency": fluency_runner}
    monkeypatch.setattr("app.api.jobs.runner_for", lambda settings, project, stage: runners[stage])
    started = threading.Event()
    calls = []

    def fake_run_pipeline(*args, **kwargs):
        calls.append((args, kwargs))
        started.set()

    monkeypatch.setattr("app.api.jobs.run_pipeline", fake_run_pipeline)
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": {"draft": "fake", "fluency": "fake-fluency"}},
    ).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert r.status_code == 201
    assert started.wait(5)
    (args, kwargs), = calls
    assert args[1:] == (r.json()["id"], draft_runner)
    assert kwargs == {
        "autofix_runner": autofix_runner,
        "review_runner": None,
        "fluency_runner": fluency_runner,
        "escalate_runner": None,
        "fallback_runner": None,
        "judge_runner": None,
    }


@pytest.mark.parametrize("fluency_setting", [None, ""], ids=["unset", "empty string"])
def test_pipeline_run_passes_none_when_fluency_runner_unset_or_empty(
    client, project_slug, fluency_setting, monkeypatch
):
    draft_runner, autofix_runner = FakeRunner(), FakeRunner()
    runners = {"draft": draft_runner, "autofix": autofix_runner}
    monkeypatch.setattr("app.api.jobs.runner_for", lambda settings, project, stage: runners[stage])
    started = threading.Event()
    calls = []

    def fake_run_pipeline(*args, **kwargs):
        calls.append((args, kwargs))
        started.set()

    monkeypatch.setattr("app.api.jobs.run_pipeline", fake_run_pipeline)
    stage_runners = {"draft": "fake"}
    if fluency_setting is not None:
        stage_runners["fluency"] = fluency_setting
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": stage_runners},
    ).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert r.status_code == 201
    assert started.wait(5)
    (args, kwargs), = calls
    assert kwargs == {
        "autofix_runner": autofix_runner,
        "review_runner": None,
        "fluency_runner": None,
        "escalate_runner": None,
        "fallback_runner": None,
        "judge_runner": None,
    }


def test_unknown_fluency_runner_is_409_before_job(client, project_slug):
    api = {"name": "fake", "type": "api", "base_url": "http://x/v1", "model": "m"}
    assert client.put("/api/settings/runners", json=[api]).status_code == 200
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": {"draft": "fake", "fluency": "unknown-runner"}},
    ).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert r.status_code == 409
    assert r.json()["detail"] == "no fluency runner"
    assert client.get(f"/api/projects/{project_slug}/jobs/latest").status_code == 404


def test_an_unusable_agy_path_on_the_fluency_runner_is_a_409_before_any_job(client, app, project_slug):
    api = {"name": "fake", "type": "api", "base_url": "http://x/v1", "model": "m"}
    agy = {"name": "agy", "type": "agy", "base_url": None, "model": "gemini-3.8-flash-medium"}
    assert client.put("/api/settings/runners", json=[api, agy]).status_code == 200
    app.state.settings = app.state.settings.model_copy(update={"agy_path": "/no/such/agy"})
    stage_runners = {"draft": "fake", "fluency": "agy"}
    assert client.patch(f"/api/projects/{project_slug}", json={"stage_runners": stage_runners}).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert (r.status_code, r.json()["detail"]) == (409, "set the agy path in Settings")
    assert client.get(f"/api/projects/{project_slug}/jobs/latest").status_code == 404


def test_post_jobs_ignores_fluency_runner(client, project_slug, monkeypatch):
    api = {"name": "fake", "type": "api", "base_url": "http://x/v1", "model": "m"}
    assert client.put("/api/settings/runners", json=[api]).status_code == 200
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": {"draft": "fake", "fluency": "unknown-runner"}},
    ).status_code == 200
    monkeypatch.setattr("app.api.jobs.run_job", lambda *a, **k: None)

    r = client.post(
        f"/api/projects/{project_slug}/jobs",
        json={"stage": "draft", "scope": {}, "options": {"fluency_accepted": True}},
    )
    assert r.status_code == 201


def test_pipeline_accepts_escalate_again_and_stores_it(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    monkeypatch.setattr("app.api.jobs.run_pipeline", lambda *a, **k: None)
    r = client.post(
        f"/api/projects/{project_slug}/pipeline",
        json={"scope": {}, "options": {"escalate_again": True}},
    )
    assert r.status_code == 201
    with db_for(project_slug) as db:
        assert db.get(Job, r.json()["id"]).options.get("escalate_again") is True


def test_pipeline_options_escalate_flag_tracks_escalate_runner(client, project_slug, db_for, monkeypatch):
    runners = {"draft": FakeRunner(), "autofix": FakeRunner(), "escalate": FakeRunner()}
    monkeypatch.setattr("app.api.jobs.runner_for", lambda settings, project, stage: runners[stage])
    monkeypatch.setattr("app.api.jobs.run_pipeline", lambda *a, **k: None)

    # Without an escalate runner set
    r1 = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})
    assert r1.status_code == 201
    with db_for(project_slug) as db:
        job1 = db.get(Job, r1.json()["id"])
        assert job1.options.get("escalate") is False
        assert job1.options.get("escalate_again") is False
        job1.status = "done"
        db.commit()

    # With an escalate runner configured
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": {"draft": "fake", "escalate": "fake-escalate"}},
    ).status_code == 200

    r2 = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})
    assert r2.status_code == 201
    with db_for(project_slug) as db:
        assert db.get(Job, r2.json()["id"]).options.get("escalate") is True


def test_pipeline_run_hands_escalate_runner_to_pipeline_thread(client, project_slug, monkeypatch):
    draft_runner, autofix_runner, escalate_runner = FakeRunner(), FakeRunner(), FakeRunner()
    runners = {"draft": draft_runner, "autofix": autofix_runner, "escalate": escalate_runner}
    monkeypatch.setattr("app.api.jobs.runner_for", lambda settings, project, stage: runners[stage])
    started = threading.Event()
    calls = []

    def fake_run_pipeline(*args, **kwargs):
        calls.append((args, kwargs))
        started.set()

    monkeypatch.setattr("app.api.jobs.run_pipeline", fake_run_pipeline)
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": {"draft": "fake", "escalate": "fake-escalate"}},
    ).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert r.status_code == 201
    assert started.wait(5)
    (args, kwargs), = calls
    assert args[1:] == (r.json()["id"], draft_runner)
    assert kwargs == {
        "autofix_runner": autofix_runner,
        "review_runner": None,
        "fluency_runner": None,
        "escalate_runner": escalate_runner,
        "fallback_runner": None,
        "judge_runner": None,
    }


@pytest.mark.parametrize("escalate_setting", [None, ""], ids=["unset", "empty string"])
def test_pipeline_run_passes_none_when_escalate_runner_unset_or_empty(
    client, project_slug, escalate_setting, monkeypatch
):
    draft_runner, autofix_runner = FakeRunner(), FakeRunner()
    runners = {"draft": draft_runner, "autofix": autofix_runner}  # a lookup of "escalate" would KeyError
    monkeypatch.setattr("app.api.jobs.runner_for", lambda settings, project, stage: runners[stage])
    started = threading.Event()
    calls = []

    def fake_run_pipeline(*args, **kwargs):
        calls.append((args, kwargs))
        started.set()

    monkeypatch.setattr("app.api.jobs.run_pipeline", fake_run_pipeline)
    stage_runners = {"draft": "fake"}
    if escalate_setting is not None:
        stage_runners["escalate"] = escalate_setting
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": stage_runners},
    ).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert r.status_code == 201
    assert started.wait(5)
    (args, kwargs), = calls
    assert kwargs == {
        "autofix_runner": autofix_runner,
        "review_runner": None,
        "fluency_runner": None,
        "escalate_runner": None,
        "fallback_runner": None,
        "judge_runner": None,
    }


def test_escalate_again_without_an_escalate_runner_starts_normally(client, project_slug, db_for, monkeypatch):
    draft_runner, autofix_runner = FakeRunner(), FakeRunner()
    runners = {"draft": draft_runner, "autofix": autofix_runner}
    monkeypatch.setattr("app.api.jobs.runner_for", lambda settings, project, stage: runners[stage])
    monkeypatch.setattr("app.api.jobs.run_pipeline", lambda *a, **k: None)

    r = client.post(
        f"/api/projects/{project_slug}/pipeline",
        json={"scope": {}, "options": {"escalate_again": True}},
    )

    assert r.status_code == 201
    with db_for(project_slug) as db:
        options = db.get(Job, r.json()["id"]).options
        assert options.get("escalate") is False
        assert options.get("escalate_again") is True


def test_unknown_escalate_runner_is_409_before_job(client, project_slug):
    api = {"name": "fake", "type": "api", "base_url": "http://x/v1", "model": "m"}
    assert client.put("/api/settings/runners", json=[api]).status_code == 200
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": {"draft": "fake", "escalate": "unknown-runner"}},
    ).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert r.status_code == 409
    assert r.json()["detail"] == "no escalate runner"
    assert client.get(f"/api/projects/{project_slug}/jobs/latest").status_code == 404


def test_an_unusable_agy_path_on_the_escalate_runner_is_a_409_before_any_job(client, app, project_slug):
    api = {"name": "fake", "type": "api", "base_url": "http://x/v1", "model": "m"}
    agy = {"name": "agy", "type": "agy", "base_url": None, "model": "gemini-3.8-flash-medium"}
    assert client.put("/api/settings/runners", json=[api, agy]).status_code == 200
    app.state.settings = app.state.settings.model_copy(update={"agy_path": "/no/such/agy"})
    stage_runners = {"draft": "fake", "escalate": "agy"}
    assert client.patch(f"/api/projects/{project_slug}", json={"stage_runners": stage_runners}).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert (r.status_code, r.json()["detail"]) == (409, "set the agy path in Settings")
    assert client.get(f"/api/projects/{project_slug}/jobs/latest").status_code == 404


def test_post_jobs_ignores_escalate_runner(client, project_slug, monkeypatch):
    api = {"name": "fake", "type": "api", "base_url": "http://x/v1", "model": "m"}
    assert client.put("/api/settings/runners", json=[api]).status_code == 200
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": {"draft": "fake", "escalate": "unknown-runner"}},
    ).status_code == 200
    monkeypatch.setattr("app.api.jobs.run_job", lambda *a, **k: None)

    r = client.post(
        f"/api/projects/{project_slug}/jobs",
        json={"stage": "draft", "scope": {}, "options": {"escalate_again": True}},
    )
    assert r.status_code == 201


def test_job_out_carries_stages(client, project_slug, db_for):
    with db_for(project_slug) as db:
        job = Job(
            stage="draft",
            status="running",
            options={"review": True},
            summary={"draft": {"selected": 10}},
        )
        db.add(job)
        db.commit()
        job_id = job.id

    r = client.get(f"/api/projects/{project_slug}/jobs/{job_id}")
    assert r.status_code == 200
    data = r.json()
    assert "stages" in data
    assert [s["key"] for s in data["stages"]] == ["draft", "review", "qc"]
    assert data["stages"][0] == {"key": "draft", "label": "Draft", "state": "current", "done": 0, "total": 10}



def _record_replies(db_for, slug, jid, *replies):
    from app.translation.events import record

    with db_for(slug) as db:
        for data in replies:
            record(db, jid, "draft", "reply", "reply", data=data)
        db.commit()


def test_job_out_has_cost_figures(client, project_slug, ctx_for, db_for, make_job_ctx):
    jid = make_job_ctx(ctx_for(project_slug), stage="draft", options={"pipeline": True}, status="done")
    _record_replies(
        db_for,
        project_slug,
        jid,
        {"latency_ms": 1000, "tokens_in": 10, "tokens_out": 5, "cost": 0.25},
        {"tokens_in": 10, "tokens_out": 5, "cost": 0.5, "batch": True},
    )
    stats = client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()["stats"]
    assert stats["cost"] == pytest.approx(0.75)
    assert stats["batch_cost"] == pytest.approx(0.5)
    assert stats["cost_partial"] is False


def test_job_out_summary_batch_passes_through(client, project_slug, ctx_for):
    batch = [{"id": "b1", "chunks": 3, "status": "in_progress", "done": 1, "total": 3}]
    jid = add_job(ctx_for(project_slug), status="running", summary={"batch": batch})
    assert client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()["summary"]["batch"] == batch


def test_a_batch_reply_without_latency_does_not_count_in_the_average_reply(
    client, project_slug, ctx_for, db_for, make_job_ctx
):
    jid = make_job_ctx(ctx_for(project_slug), stage="draft", options={"pipeline": True}, status="done")
    _record_replies(
        db_for,
        project_slug,
        jid,
        {"latency_ms": 2000, "tokens_in": 1, "tokens_out": 1},
        {"tokens_in": 1, "tokens_out": 1, "batch": True},
    )
    stats = client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()["stats"]
    assert stats["avg_latency_ms"] == 2000
    assert stats["tokens_in"] == 2


def test_start_resolves_the_judge_runner_or_answers_409(client, project_slug, db_for, monkeypatch):
    draft_runner, autofix_runner, judge_runner = FakeRunner(), FakeRunner(), FakeRunner()
    runners = {"draft": draft_runner, "autofix": autofix_runner, "judge": judge_runner}
    monkeypatch.setattr("app.api.jobs.runner_for", lambda settings, project, stage: runners[stage])
    started = threading.Event()
    calls = []

    def fake_run_pipeline(*args, **kwargs):
        calls.append(kwargs)
        started.set()

    monkeypatch.setattr("app.api.jobs.run_pipeline", fake_run_pipeline)
    assert client.patch(
        f"/api/projects/{project_slug}",
        json={"stage_runners": {"draft": "fake", "judge": "fake-judge"}},
    ).status_code == 200

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert r.status_code == 201
    assert started.wait(5)
    assert calls[0]["judge_runner"] is judge_runner
    with db_for(project_slug) as db:
        job = db.get(Job, r.json()["id"])
        assert job.options["judge"] is True
        assert job.summary["runners"]["judge"]["name"] == "fake"
        job.status = "done"
        db.commit()

    def lookup(settings, project, stage):
        if stage == "judge":
            raise LookupError("no runner named unknown-runner")
        return runners[stage]

    monkeypatch.setattr("app.api.jobs.runner_for", lookup)
    bad = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})
    assert bad.status_code == 409
    assert bad.json()["detail"] == "no judge runner"


def test_judge_runner_is_off_when_unset(client, project_slug, db_for, monkeypatch):
    runners = {"draft": FakeRunner(), "autofix": FakeRunner()}  # a lookup of "judge" would KeyError
    monkeypatch.setattr("app.api.jobs.runner_for", lambda settings, project, stage: runners[stage])
    calls = []
    monkeypatch.setattr("app.api.jobs.run_pipeline", lambda *args, **kwargs: calls.append(kwargs))

    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})

    assert r.status_code == 201
    with db_for(project_slug) as db:
        job = db.get(Job, r.json()["id"])
        assert job.options["judge"] is False
        assert "judge" not in job.summary["runners"]


def _job_with_quota(ctx, make_job_ctx, quota, status="running"):
    jid = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status=status)
    with ctx.Session() as db:
        db.get(Job, jid).quota = quota
        db.commit()
    return jid


OPEN_QUOTA = {"runner": "agy", "resets_at": "2026-11-07T10:00:00+00:00", "fallback": "api-b"}


def test_a_job_reports_no_quota_question_by_default(client, project_slug, ctx_for, make_job_ctx):
    jid = make_job_ctx(ctx_for(project_slug), stage="draft", options={}, status="running")
    assert client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()["quota"] is None


def test_quota_answers_once(client, project_slug, ctx_for, make_job_ctx):
    jid = _job_with_quota(ctx_for(project_slug), make_job_ctx, OPEN_QUOTA)
    url = f"/api/projects/{project_slug}/jobs/{jid}/quota"
    assert client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()["quota"] == {**OPEN_QUOTA, "decided": None}
    res = client.post(url, json={"choice": "fallback"})
    assert res.status_code == 200 and res.json()["quota"] == {**OPEN_QUOTA, "decided": "fallback"}
    second = client.post(url, json={"choice": "wait"})
    assert second.status_code == 409 and second.json()["detail"] == "no open quota question"


def test_quota_accepts_a_paused_job(client, project_slug, ctx_for, make_job_ctx):
    jid = _job_with_quota(ctx_for(project_slug), make_job_ctx, OPEN_QUOTA, status="paused")
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/quota", json={"choice": "wait"}).status_code == 200


def test_quota_refuses_a_job_with_no_open_question(client, project_slug, ctx_for, make_job_ctx):
    jid = make_job_ctx(ctx_for(project_slug), stage="draft", options={}, status="running")
    res = client.post(f"/api/projects/{project_slug}/jobs/{jid}/quota", json={"choice": "wait"})
    assert res.status_code == 409 and res.json()["detail"] == "no open quota question"


def test_quota_refuses_a_finished_job(client, project_slug, ctx_for, make_job_ctx):
    jid = _job_with_quota(ctx_for(project_slug), make_job_ctx, OPEN_QUOTA, status="done")
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/quota", json={"choice": "wait"}).status_code == 409


def test_quota_refuses_fallback_when_the_question_offers_none(client, project_slug, ctx_for, make_job_ctx):
    jid = _job_with_quota(ctx_for(project_slug), make_job_ctx, {**OPEN_QUOTA, "fallback": None})
    url = f"/api/projects/{project_slug}/jobs/{jid}/quota"
    res = client.post(url, json={"choice": "fallback"})
    assert res.status_code == 422 and res.json()["detail"] == "this run has no fallback runner"
    assert client.get(f"/api/projects/{project_slug}/jobs/{jid}").json()["quota"]["decided"] is None  # still open
    assert client.post(url, json={"choice": "wait"}).status_code == 200


def test_quota_refuses_an_unknown_choice_and_an_unknown_job(client, project_slug, ctx_for, make_job_ctx):
    jid = _job_with_quota(ctx_for(project_slug), make_job_ctx, OPEN_QUOTA)
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/quota", json={"choice": "never"}).status_code == 422
    assert client.post(f"/api/projects/{project_slug}/jobs/9999/quota", json={"choice": "wait"}).status_code == 404


def test_quota_follows_the_stop_access_rules(app, lan_client, project_slug, ctx_for, make_job_ctx):
    # /stop has no route of its own beyond the session gate (tests/core/test_security.py sweeps every route for
    # a 401 without a session); /quota repeats both halves: open to a LAN session, closed without one.
    from fastapi.testclient import TestClient

    base = "http://127.0.0.1:8765"
    jid = _job_with_quota(ctx_for(project_slug), make_job_ctx, OPEN_QUOTA)
    url = f"/api/projects/{project_slug}/jobs/{jid}/quota"
    anonymous = TestClient(app, base_url=base, headers={"Origin": base})
    assert anonymous.post(url, json={"choice": "wait"}).status_code == 401
    assert lan_client.post(url, json={"choice": "wait"}).status_code == 200


def test_quota_refuses_a_job_whose_question_was_cleared_to_none(client, project_slug, ctx_for, make_job_ctx):
    ctx = ctx_for(project_slug)
    jid = _job_with_quota(ctx, make_job_ctx, OPEN_QUOTA)
    with ctx.Session() as db:
        db.get(Job, jid).quota = None  # may be stored as JSON null, not SQL NULL
        db.commit()
    res = client.post(f"/api/projects/{project_slug}/jobs/{jid}/quota", json={"choice": "wait"})
    assert res.status_code == 409 and res.json()["detail"] == "no open quota question"


def test_a_job_detail_carries_its_kind(client, project_slug, ctx_for):
    ctx = ctx_for(project_slug)
    audit = add_job(ctx, options={"audit": True})
    other = add_job(ctx, options={})
    assert client.get(f"/api/projects/{project_slug}/jobs/{audit}").json()["kind"] == "audit"
    assert client.get(f"/api/projects/{project_slug}/jobs/{other}").json()["kind"] is None


def test_pipeline_routes_answers_routes_and_counts(client, project_slug, db_for):
    url = f"/api/projects/{project_slug}/pipeline/routes"
    with db_for(project_slug) as db:
        [file_id] = [row.id for row in db.query(ScriptFile)]
    count = {"id": file_id, "left": 7, "review": 0, "polish": 0, "both": 0, "blocks": True}
    assert client.get(url).json() == {"routes": [], "route_review": False, "scripts": [count]}

    routes = [{"name": "Aki", "before": [], "scripts": [file_id]}]
    with db_for(project_slug) as db:
        row = db.query(Project).one()
        row.routes, row.route_review = routes, True
        db.commit()
    assert client.get(url).json() == {"routes": routes, "route_review": True, "scripts": [count]}


def test_pipeline_routes_is_open_to_the_lan_and_needs_a_session(app, lan_client, project_slug):
    from fastapi.testclient import TestClient

    base = "http://127.0.0.1:8765"
    url = f"/api/projects/{project_slug}/pipeline/routes"
    assert TestClient(app, base_url=base, headers={"Origin": base}).get(url).status_code == 401
    assert lan_client.get(url).status_code == 200
