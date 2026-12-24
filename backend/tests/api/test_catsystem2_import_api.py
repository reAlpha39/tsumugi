"""POST /extract/cxdec starts the streamed import job for a CatSystem2 game too: no host-action gate, the adapter's
events in the live log, Stop, and the Build and Install of what it imported."""

import hashlib
from types import SimpleNamespace

import pytest

from app.db.models import Job, JobEvent, Line
from app.engines.catsystem2.cst import read_strings
from app.engines.catsystem2.kif import find_seed, open_archive
from app.stream_import import run_stream_import, start_stream_import
from app.translation.events import record as real_record
from tests.engines.catsystem2.helpers import make_cst, write_archive, write_game
from tests.engines.hibiki.test_adapter import write_game as write_hibiki_game

T, S, C, W = 0x20, 0x21, 0x30, 0x02
SCENE = make_cst([
    (S, "りんか"), (T, "「なにが！？」"), (W, ""), (T, "雪だ。"), (W, ""), (C, "fselect"), (C, "0 a 行く"),
])


@pytest.fixture
def catsystem2(tmp_path, client, monkeypatch):
    """The slug of a project on a made-up game. `threading.Thread` is stubbed: the tests run the worker inline."""
    monkeypatch.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: None))
    game = write_game(tmp_path / "CatSystem2", {"a.cst": SCENE})
    r = client.post("/api/projects", json={"title": "CatSystem2", "game_path": str(game), "game_exe": "game.exe"})
    assert r.status_code == 201
    return r.json()["id"]


def import_once(ctx, settings) -> int:
    job_id = start_stream_import(ctx, settings)
    run_stream_import(ctx, settings, job_id)
    return job_id


def box(client, slug):
    project = client.get(f"/api/projects/{slug}").json()
    return project["chars_per_line"], project["lines_per_box"], project["parser_config"]


def test_a_new_project_starts_with_the_small_size_box(catsystem2, client, tmp_path):
    assert box(client, catsystem2) == (80, 2, {"cs2_normal_chars": 68})

    game = write_hibiki_game(tmp_path / "Hibiki")
    r = client.post("/api/projects", json={"title": "Hibiki", "game_path": str(game), "game_exe": "game.exe"})
    assert r.status_code == 201, r.text
    assert box(client, r.json()["id"]) == (60, 3, {})


def test_the_job_imports_the_lines_and_a_second_run_keeps_them(catsystem2, ctx_for, db_for, app):
    ctx, settings = ctx_for(catsystem2), app.state.settings
    job_id = import_once(ctx, settings)
    with db_for(catsystem2) as db:
        job = db.get_one(Job, job_id)
        assert (job.status, job.summary["import"]["new"]) == ("done", 3)
        messages = [e.message for e in db.query(JobEvent).filter_by(job_id=job_id)]
        assert "found game executable game.exe" in messages
        line_id = db.query(Line.id).order_by(Line.id).first()[0]
        db.get_one(Line, line_id).translation = "What!?"
        db.commit()

    job_id = import_once(ctx, settings)
    with db_for(catsystem2) as db:
        summary = db.get_one(Job, job_id).summary["import"]
        assert (summary["kept"], summary["new"], summary["orphaned"]) == (3, 0, 0)
        assert db.get_one(Line, line_id).translation == "What!?"


def test_a_lan_device_without_host_actions_may_start_it(catsystem2, lan_client):
    assert lan_client.post(f"/api/projects/{catsystem2}/extract/cxdec").status_code == 201


def test_stop_imports_nothing(catsystem2, ctx_for, db_for, app, monkeypatch):
    import app.stream_import as stream_import

    ctx, settings = ctx_for(catsystem2), app.state.settings
    job_id = start_stream_import(ctx, settings)

    def cancel_on_record(db, recorded_job_id, *args, **kwargs):
        event = real_record(db, recorded_job_id, *args, **kwargs)
        db.get(Job, recorded_job_id).status = "cancelled"  # as a Stop would
        return event

    monkeypatch.setattr(stream_import, "record", cancel_on_record)
    run_stream_import(ctx, settings, job_id)

    with db_for(catsystem2) as db:
        assert db.get_one(Job, job_id).status == "cancelled"
        assert db.query(Line).count() == 0
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="failed").count() == 0


def test_build_packs_the_imported_scripts(catsystem2, client, ctx_for, db_for, app):
    import_once(ctx_for(catsystem2), app.state.settings)
    with db_for(catsystem2) as db:
        line = db.query(Line).order_by(Line.id).first()
        line.translation, line.status = "What!?", "accepted"
        db.commit()
    r = client.post(f"/api/projects/{catsystem2}/patch/build")
    assert r.status_code == 200, r.text
    assert (ctx_for(catsystem2).dir / "build/patch.int").is_file()


def test_build_install_reimport_and_uninstall(catsystem2, client, ctx_for, db_for, app, tmp_path):
    ctx, settings = ctx_for(catsystem2), app.state.settings
    game = tmp_path / "CatSystem2"

    def listing() -> dict[str, str]:
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in game.iterdir()}

    shipped = listing()
    import_once(ctx, settings)
    translations = {"「なにが！？」": "What!?", "行く": "Go"}
    with db_for(catsystem2) as db:
        for line in db.query(Line).filter(Line.source_raw.in_(translations)):
            line.translation, line.status = translations[line.source_raw], "accepted"
        db.commit()

    r = client.post(f"/api/projects/{catsystem2}/patch/build")
    assert r.status_code == 200, r.text
    r = client.post(f"/api/projects/{catsystem2}/patch/install")
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "update01.int"
    assert {name: digest for name, digest in listing().items() if name != "update01.int"} == shipped
    scene, _ = find_seed(game, game / "scene.int")
    archive = open_archive(game / "update01.int", scene)
    text = " ".join(s.text for s in read_strings(archive.read(archive.entries[0])))
    assert "[What!?]" in text and "Go" in text

    job_id = import_once(ctx, settings)
    with db_for(catsystem2) as db:
        summary = db.get_one(Job, job_id).summary["import"]
        assert (summary["kept"], summary["new"], summary["orphaned"]) == (3, 0, 0)
        kept = {line.source_raw: line.translation for line in db.query(Line) if line.translation}
        assert kept == translations
    state = client.get(f"/api/projects/{catsystem2}/patch/readiness").json()["build"]["state"]
    assert state == "current"  # our own patch is no change to the game

    r = client.post(f"/api/projects/{catsystem2}/patch/uninstall")
    assert r.status_code == 204, r.text
    assert listing() == shipped


def test_a_new_import_after_a_game_update_marks_the_patch_out_of_date(catsystem2, client, ctx_for, db_for, app, tmp_path):
    ctx, settings = ctx_for(catsystem2), app.state.settings
    url = f"/api/projects/{catsystem2}/patch"
    import_once(ctx, settings)
    with db_for(catsystem2) as db:
        line = db.query(Line).order_by(Line.id).first()
        line.translation, line.status = "What!?", "accepted"
        db.commit()
    assert client.post(f"{url}/build").status_code == 200

    write_archive(tmp_path / "CatSystem2" / "UPDATE01.INT", {"b.cst": make_cst([(T, "新しい。"), (W, "")])})
    r = client.post(f"{url}/install")
    assert (r.status_code, "import the game again" in r.text) == (409, True), r.text

    import_once(ctx, settings)
    assert client.get(f"{url}/readiness").json()["build"]["state"] == "stale"
    assert client.post(f"{url}/build").status_code == 200
    r = client.post(f"{url}/install")
    assert (r.status_code, r.json()["name"]) == (200, "update02.int"), r.text
