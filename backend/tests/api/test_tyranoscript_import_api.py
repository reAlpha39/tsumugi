"""POST /extract/cxdec starts the streamed import job for a TyranoScript game too: no host-action gate, the adapter's
events in the live log and Stop. A new project starts with the game's own text box."""

import hashlib
import json
from types import SimpleNamespace

import pytest

from app.db.models import Character, Job, JobEvent, Line, Project
from app.stream_import import run_stream_import, start_stream_import
from app.translation.events import record as real_record
from tests.engines.tyranoscript.helpers import make_asar, write_game
from tests.engines.tyranoscript.test_adapter import CHARAS, FILES, META_FILE, make_game
from tests.engines.tyranoscript.test_game_files import patched


def create(client, game):
    r = client.post("/api/projects", json={"title": "TyranoScript", "game_path": str(game), "game_exe": "game.exe"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture
def tyrano(tmp_path, client, monkeypatch):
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


def translate_first_line(db_for, slug) -> int:
    with db_for(slug) as db:
        line = db.query(Line).order_by(Line.id).first()
        line.translation = "Morning."
        db.commit()
        return line.id


def test_a_new_project_starts_with_the_games_own_box(tyrano, client):
    assert box(client, tyrano) == (90, 3, {"bgi_default_font_size": 24})


def test_a_game_whose_box_is_unknown_still_makes_a_project(client, tmp_path):
    game = make_game(tmp_path / "game", {"data/scenario/title.ks": CHARAS.encode()})
    columns = Project.__table__.columns
    assert box(client, create(client, game)) == (
        columns.chars_per_line.default.arg, columns.lines_per_box.default.arg, {})


def test_a_lan_device_without_host_actions_may_start_it(tyrano, lan_client):
    assert lan_client.post(f"/api/projects/{tyrano}/extract/cxdec").status_code == 201


def test_the_job_imports_the_lines_and_a_second_run_keeps_them(tyrano, ctx_for, db_for, app):
    ctx, settings = ctx_for(tyrano), app.state.settings
    job_id = import_once(ctx, settings)
    with db_for(tyrano) as db:
        job = db.get_one(Job, job_id)
        assert (job.status, job.summary["import"]["new"]) == ("done", 5)
        assert "reading resources/app.asar" in [e.message for e in db.query(JobEvent).filter_by(job_id=job_id)]
    line_id = translate_first_line(db_for, tyrano)

    job_id = import_once(ctx, settings)
    with db_for(tyrano) as db:
        summary = db.get_one(Job, job_id).summary["import"]
        assert (summary["kept"], summary["new"], summary["orphaned"]) == (5, 0, 0)
        assert db.get_one(Line, line_id).translation == "Morning."


def test_a_reimport_while_a_patch_is_installed_reads_the_japanese(tyrano, ctx_for, db_for, app, tmp_path):
    ctx, settings = ctx_for(tyrano), app.state.settings
    game = tmp_path / "game"
    original = (game / "resources/app.asar").read_bytes()
    import_once(ctx, settings)
    patched(game, original)  # English with our marker, and the original beside it

    job_id = import_once(ctx, settings)
    with db_for(tyrano) as db:
        summary = db.get_one(Job, job_id).summary["import"]
        assert (summary["kept"], summary["new"], summary["orphaned"]) == (5, 0, 0)
    saved = json.loads((ctx.dir / "source" / META_FILE).read_text(encoding="utf-8"))
    assert (saved["size"], saved["sha256"]) == (len(original), hashlib.sha256(original).hexdigest())


def test_stop_keeps_the_lines_that_were_there(tyrano, ctx_for, db_for, app, tmp_path, monkeypatch):
    import app.stream_import as stream_import

    ctx, settings = ctx_for(tyrano), app.state.settings
    import_once(ctx, settings)
    line_id = translate_first_line(db_for, tyrano)
    write_game(tmp_path / "game", {**FILES, "data/scenario/b.ks": "あ[l]\n".encode()})

    def cancel_on_record(db, recorded_job_id, *args, **kwargs):
        event = real_record(db, recorded_job_id, *args, **kwargs)
        db.get(Job, recorded_job_id).status = "cancelled"  # as a Stop would
        return event

    monkeypatch.setattr(stream_import, "record", cancel_on_record)
    job_id = import_once(ctx, settings)

    with db_for(tyrano) as db:
        assert db.get_one(Job, job_id).status == "cancelled"
        assert db.query(Line).count() == 5
        assert db.get_one(Line, line_id).translation == "Morning."
        assert db.query(JobEvent).filter_by(job_id=job_id, kind="failed").count() == 0
    assert not (ctx.dir / "source.new").exists()


def test_a_larger_line_gets_a_smaller_box(client, ctx_for, db_for, app, tmp_path, monkeypatch):
    monkeypatch.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: None))
    change = {"data/scenario/a.ks": "[font size=48]あ[l]\n".encode()}
    slug = create(client, make_game(tmp_path / "game", change))
    import_once(ctx_for(slug), app.state.settings)
    with db_for(slug) as db:
        line = db.query(Line).filter_by(font_size=48).one()
        line.translation = "word " * 12  # 60 characters
        line_id = line.id
        db.commit()

    items = client.get(f"/api/projects/{slug}/lines").json()["items"]
    (preview,) = [item["preview"] for item in items if item["id"] == line_id]

    assert (preview["chars_per_line"], preview["lines_per_box"]) == (45, 1)
    assert (len(preview["lines"]), preview["fits"]) == (2, False)


def test_build_writes_the_patch_folder(tyrano, client, ctx_for, db_for, app):
    ctx = ctx_for(tyrano)
    import_once(ctx, app.state.settings)
    url = f"/api/projects/{tyrano}/patch"
    r = client.post(f"{url}/build")
    assert (r.status_code, r.json()["detail"]) == (409, "nothing_to_export")

    with db_for(tyrano) as db:
        line = db.query(Line).order_by(Line.id).first()
        line.translation, line.status = "Morning.", "accepted"
        db.add(Character(name_jp="ジク", speaker_en="Jikrid"))
        db.commit()

    r = client.post(f"{url}/build")

    assert r.status_code == 200, r.text
    assert client.get(f"{url}/readiness").json()["build"]["state"] == "current"
    assert 'jname="Jikrid"' in (ctx.dir / "build" / "scripts" / "title.ks").read_text(encoding="utf-8")


def test_build_install_reimport_and_uninstall(tyrano, client, ctx_for, db_for, app, tmp_path):
    ctx, settings = ctx_for(tyrano), app.state.settings
    archive = tmp_path / "game" / "resources" / "app.asar"
    url = f"/api/projects/{tyrano}/patch"
    shipped = archive.read_bytes()
    import_once(ctx, settings)
    with db_for(tyrano) as db:
        line = db.query(Line).order_by(Line.id).first()
        line.translation, line.status = "Morning.", "accepted"
        db.commit()

    r = client.post(f"{url}/build")
    assert r.status_code == 200, r.text
    r = client.post(f"{url}/install")
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "app.asar"
    assert archive.read_bytes() != shipped

    job_id = import_once(ctx, settings)
    with db_for(tyrano) as db:
        summary = db.get_one(Job, job_id).summary["import"]
        assert (summary["kept"], summary["new"], summary["orphaned"]) == (5, 0, 0)
    assert client.get(f"{url}/readiness").json()["build"]["state"] == "current"

    r = client.post(f"{url}/uninstall")
    assert r.status_code == 204, r.text
    assert archive.read_bytes() == shipped
    assert [path.name for path in archive.parent.iterdir()] == ["app.asar"]

    archive.write_bytes(make_asar({**FILES, "data/scenario/b.ks": b"new"}))
    r = client.post(f"{url}/install")
    assert (r.status_code, r.json()["detail"]) == (409, "the game's archive changed; import the game again, then build")
