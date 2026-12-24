"""POST /extract/cxdec starts the streamed import job for an NScripter2 game too: no host-action gate, the adapter's
events in the live log and Stop. A new project starts with the game's own text box."""

import hashlib
from types import SimpleNamespace

import pytest

from app.db.models import Job, JobEvent, Line, Project
from app.stream_import import run_stream_import, start_stream_import
from app.translation.events import record as real_record
from tests.engines.nscripter2.helpers import ROOT, UI, script
from tests.engines.nscripter2.test_adapter import make_game


def create(client, game):
    r = client.post("/api/projects", json={"title": "NScripter2", "game_path": str(game), "game_exe": "game.exe"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture
def nscripter2(tmp_path, client, monkeypatch):
    """The slug of a project on a made-up game. `threading.Thread` is stubbed: the tests run the worker inline."""
    monkeypatch.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: None))
    return create(client, make_game(tmp_path / "game"))


def import_once(ctx, settings) -> int:
    job_id = start_stream_import(ctx, settings)
    run_stream_import(ctx, settings, job_id)
    return job_id


def box(client, slug):
    project = client.get(f"/api/projects/{slug}").json()
    return project["chars_per_line"], project["lines_per_box"], project["parser_config"]


def test_a_new_project_starts_with_the_games_own_box(nscripter2, client, tmp_path):
    assert box(client, nscripter2) == (59, 5, {})

    game = make_game(tmp_path / "narrow", {"00.txt": UI.replace(b"w=30,h=5", b"w=25,h=6")})
    assert box(client, create(client, game)) == (49, 6, {})


@pytest.mark.parametrize("change", [{"00.txt": None}, {"00.txt": script("wait 1")}, {"00.txt": b"\x82\r\n"}])
def test_a_game_that_does_not_say_its_box_starts_with_the_smallest(change, client, tmp_path):
    assert box(client, create(client, make_game(tmp_path / "game", change))) == (49, 5, {})


def test_a_game_whose_box_is_unknown_still_makes_a_project(client, tmp_path):
    game = make_game(tmp_path / "game")
    (game / "00.ns2").write_bytes(b"\xa1\xd6\x81#")
    assert box(client, create(client, game)) == (49, 5, {})


def test_the_job_imports_the_lines_and_a_second_run_keeps_them(nscripter2, ctx_for, db_for, app):
    ctx, settings = ctx_for(nscripter2), app.state.settings
    job_id = import_once(ctx, settings)
    with db_for(nscripter2) as db:
        job = db.get_one(Job, job_id)
        assert (job.status, job.summary["import"]["new"]) == ("done", 5)
        messages = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id)]
        assert "reading 00.ns2" in messages
        line_id = db.query(Line.id).order_by(Line.id).first()[0]
        db.get_one(Line, line_id).translation = "Morning."
        db.commit()

    job_id = import_once(ctx, settings)
    with db_for(nscripter2) as db:
        summary = db.get_one(Job, job_id).summary["import"]
        assert (summary["kept"], summary["new"], summary["orphaned"]) == (5, 0, 0)
        assert db.get_one(Line, line_id).translation == "Morning."


def test_a_reimport_while_a_patch_is_installed_reads_the_japanese(nscripter2, ctx_for, db_for, app, tmp_path):
    ctx, settings = ctx_for(nscripter2), app.state.settings
    import_once(ctx, settings)
    (tmp_path / "game" / "02.txt").write_bytes(b"english")
    with db_for(nscripter2) as db:
        db.get_one(Project, nscripter2).installed_files = {"02.txt": hashlib.sha256(b"english").hexdigest()}
        db.commit()

    job_id = import_once(ctx, settings)
    with db_for(nscripter2) as db:
        summary = db.get_one(Job, job_id).summary["import"]
        assert (summary["kept"], summary["orphaned"]) == (5, 0)


def test_a_lan_device_without_host_actions_may_start_it(nscripter2, lan_client):
    assert lan_client.post(f"/api/projects/{nscripter2}/extract/cxdec").status_code == 201


def test_stop_imports_nothing(nscripter2, ctx_for, db_for, app, monkeypatch):
    import app.stream_import as stream_import

    ctx, settings = ctx_for(nscripter2), app.state.settings
    job_id = start_stream_import(ctx, settings)

    def cancel_on_record(db, recorded_job_id, *args, **kwargs):
        event = real_record(db, recorded_job_id, *args, **kwargs)
        db.get(Job, recorded_job_id).status = "cancelled"  # as a Stop would
        return event

    monkeypatch.setattr(stream_import, "record", cancel_on_record)
    run_stream_import(ctx, settings, job_id)

    with db_for(nscripter2) as db:
        assert db.get_one(Job, job_id).status == "cancelled"
        assert db.query(Line).count() == 0
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="failed").count() == 0


def test_build_writes_the_patch_folder(nscripter2, client, ctx_for, db_for, app):
    import_once(ctx_for(nscripter2), app.state.settings)
    with db_for(nscripter2) as db:
        line = db.query(Line).order_by(Line.id).first()
        line.translation, line.status = "Morning.", "accepted"
        db.commit()
    r = client.post(f"/api/projects/{nscripter2}/patch/build")
    assert r.status_code == 200, r.text
    scripts = ctx_for(nscripter2).dir / "build" / "scripts"
    assert sorted(path.name for path in scripts.iterdir()) == ["02.txt", "system.lua"]


def test_build_install_reimport_and_uninstall(nscripter2, client, ctx_for, db_for, app, tmp_path):
    ctx, settings = ctx_for(nscripter2), app.state.settings
    game = tmp_path / "game"
    url = f"/api/projects/{nscripter2}/patch"

    def listing() -> dict[str, str]:
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in game.iterdir()}

    shipped = listing()
    import_once(ctx, settings)
    with db_for(nscripter2) as db:
        lines = db.query(Line).order_by(Line.id).all()
        for line, english in ((lines[0], "Morning \u2665"), (next(x for x in lines if x.line_type == "choice"), "Go")):
            line.translation, line.status = english, "accepted"
        db.commit()

    r = client.post(f"{url}/build")
    assert r.status_code == 200, r.text
    r = client.post(f"{url}/install")
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "2 files"
    assert "Morning \u3013".encode("cp932") in (game / "02.txt").read_bytes()

    job_id = import_once(ctx, settings)
    with db_for(nscripter2) as db:
        summary = db.get_one(Job, job_id).summary["import"]
        assert (summary["kept"], summary["new"], summary["orphaned"]) == (5, 0, 0)
    assert client.get(f"{url}/readiness").json()["build"]["state"] == "current"

    r = client.post(f"{url}/uninstall")
    assert r.status_code == 204, r.text
    assert listing() == shipped

    (game / "root.lua").write_bytes(ROOT + b"-- new\r\n")
    r = client.post(f"{url}/install")
    assert (r.status_code, r.json()["detail"]) == (409, "the game's files changed; import the game again, then build")


def test_build_refuses_a_row_that_does_not_fit(nscripter2, client, ctx_for, db_for, app):
    import_once(ctx_for(nscripter2), app.state.settings)
    with db_for(nscripter2) as db:
        db.get_one(Project, nscripter2).chars_per_line = 80
        line = db.query(Line).order_by(Line.id).first()
        line.translation, line.status = "a" * 70, "accepted"
        db.commit()
    r = client.post(f"/api/projects/{nscripter2}/patch/build")
    assert r.status_code == 409, r.text
    assert r.json()["detail"].startswith("1 line does not fit")
