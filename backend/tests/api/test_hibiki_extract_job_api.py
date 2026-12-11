"""POST /extract/cxdec (Extract with bundled tools) starts the hibiki import as a streaming job, with no host-action
gate; the job writes the adapter's events into the live log and imports the lines. Kirikiri's dump and agent extraction
still refuse a hibiki project."""

from types import SimpleNamespace

import pytest

from app.db.models import Job, JobEvent, Line
from app.hibiki_extract import run_hibiki_extract, start_hibiki_extract
from app.translation.events import record as real_record
from tests.engines.hibiki.test_adapter import write_game

INIT = '@addarc path="arc/system.dat"\n'
ONE = [("arc/system.dat", {"only.ks": "こんにちは[np]\n"}, True)]
BAD = [("arc/system.dat", {"bad.ks": b"\x81"}, True)]


@pytest.fixture
def hibiki(tmp_path, client, monkeypatch):
    """A `make(...)` that writes a synthetic hibiki game, creates the project through the API and returns its slug.

    `threading.Thread` is stubbed so `start_hibiki_extract` records the worker instead of running it: the tests run
    `run_hibiki_extract` inline. `make.started` holds the captured Thread kwargs.
    """
    started = []
    monkeypatch.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: started.append(kw)))

    def make(archives=ONE, *, name="Hibiki", init_text=INIT):
        game = write_game(tmp_path / name, archives=archives, init_text=init_text)
        r = client.post("/api/projects", json={"title": name, "game_path": str(game), "game_exe": "bride.exe"})
        assert r.status_code == 201
        return r.json()["id"], game

    make.started = started
    return make


def test_a_lan_device_without_host_actions_starts_hibiki_import_job(hibiki, lan_client, db_for):
    slug, _ = hibiki()
    url = f"/api/projects/{slug}"
    r = lan_client.post(f"{url}/extract/cxdec")
    assert r.status_code == 201
    job_id = r.json()["job_id"]
    with db_for(slug) as db:
        assert db.get_one(Job, job_id).options == {"extract": True, "method": "cxdec"}
    assert hibiki.started[0]["target"] is run_hibiki_extract and hibiki.started[0]["args"][2] == job_id


def test_get_extract_reports_the_hibiki_job_as_cxdec(hibiki, client):
    slug, _ = hibiki()
    url = f"/api/projects/{slug}"
    job_id = client.post(f"{url}/extract/cxdec").json()["job_id"]
    body = client.get(f"{url}/extract").json()
    assert body["job_id"] == job_id and body["method"] == "cxdec"


def test_start_refuses_while_a_run_is_active(hibiki, client):
    slug, _ = hibiki()
    url = f"/api/projects/{slug}"
    assert client.post(f"{url}/extract/cxdec").status_code == 201
    r = client.post(f"{url}/extract/cxdec")
    assert (r.status_code, r.json()["detail"]) == (409, "a run is already active")


def test_run_hibiki_extract_streams_job_events_and_imports_lines(hibiki, ctx_for, db_for, app):
    slug, _ = hibiki()
    ctx, settings = ctx_for(slug), app.state.settings
    job_id = start_hibiki_extract(ctx, settings)
    run_hibiki_extract(ctx, settings, job_id)

    with db_for(slug) as db:
        assert db.get_one(Job, job_id).status == "done"
        assert db.get_one(Job, job_id).summary["import"] == {
            "new": 1, "kept": 0, "moved": 0, "orphaned": 0, "unreadable": []}
        events = db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id).all()
        assert any(e.data.get("exe") == "bride.exe" for e in events)
        assert any("key_method" in e.data for e in events)
        assert any(e.message.startswith("patch slot ") for e in events)
        imported = next(e for e in events if e.message.startswith("Imported: "))
        assert any(e.message.startswith("saving ") for e in events)
        assert "events" not in imported.data
        assert imported.message == "Imported: 1 new, 0 kept, 0 moved, 0 orphaned lines"
        assert (imported.data["new"], imported.data["kept"]) == (1, 0)
        assert imported.decision is True
        assert db.query(Line).count() == 1


def test_run_hibiki_extract_logs_single_failed_event_on_import_error(hibiki, ctx_for, db_for, app):
    slug, _ = hibiki(BAD)
    ctx, settings = ctx_for(slug), app.state.settings
    job_id = start_hibiki_extract(ctx, settings)
    run_hibiki_extract(ctx, settings, job_id)

    with db_for(slug) as db:
        assert db.get_one(Job, job_id).status == "failed"
        failed = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").all()
        assert len(failed) == 1  # the adapter's own event, not a second one from the job
        assert "bad.ks" in failed[0].message


def test_run_hibiki_extract_stops_cleanly_when_cancelled(hibiki, ctx_for, db_for, app, monkeypatch):
    import app.hibiki_extract as hibiki_extract

    slug, _ = hibiki()
    ctx, settings = ctx_for(slug), app.state.settings
    job_id = start_hibiki_extract(ctx, settings)

    calls = {"n": 0}

    def cancel_after_first(db, recorded_job_id, *args, **kwargs):
        event = real_record(db, recorded_job_id, *args, **kwargs)
        calls["n"] += 1
        if calls["n"] == 1:  # as a Stop would: the worker polls Job.status between steps
            db.get(Job, recorded_job_id).status = "cancelled"
        return event

    monkeypatch.setattr(hibiki_extract, "record", cancel_after_first)
    run_hibiki_extract(ctx, settings, job_id)

    with db_for(slug) as db:
        assert db.get_one(Job, job_id).status == "cancelled"
        assert db.query(Line).count() == 0
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="failed").count() == 0
